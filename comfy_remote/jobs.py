"""작업 큐: 제출 → ComfyUI 이벤트 추적 → 완료 처리, 게임 모드, 이미지/썸네일/즐겨찾기"""
from __future__ import annotations

import asyncio
import os
import hashlib
import io
import logging
import random
import shutil
import time
import uuid
from pathlib import Path

from fastapi import WebSocket
from PIL import Image, ImageOps

from .comfy import ComfyClient, ComfyError, ComfyProcess, mark_wake, take_wake
from .config import Config
from .db import DB, Job
from .startmode import GAME, StartMode
from .workflows import Registry

log = logging.getLogger("jobs")

PC_OFF_SECONDS = 60    # ComfyUI가 이만큼 응답이 없으면 PC가 꺼졌다고 보고 기본값으로 걸린 게임 모드를 풂
PC_REBOOT_SECONDS = 25 # 이만큼 끊겼다 돌아오면 PC가 새로 켜졌다고 봄 (빠른 재부팅도 잡고, ComfyUI만 다시 켠 건 대부분 거름)
WAKE_SECONDS = 600     # 생성·LLM 때문에 깨운 지 이 안에 ComfyUI가 켜지면 게임 모드를 걸지 않음


class GameModeError(Exception):
    pass


class JobManager:
    def __init__(self, cfg: Config, comfy: ComfyClient, proc: ComfyProcess, registry: Registry, db: DB):
        self.cfg, self.comfy, self.proc, self.registry, self.db = cfg, comfy, proc, registry, db
        self.jobs: dict[str, Job] = {}
        self.by_pid: dict[str, str] = {}
        self.clients: set[WebSocket] = set()
        self.waiters: dict[str, list[asyncio.Future]] = {}
        self._orphans: dict[str, list[dict]] = {}  # 등록 전에 도착한 이벤트
        self.game_mode = False
        self.start_mode = StartMode(cfg.data_dir / "start-mode.json")
        self._down_since: float | None = None  # ComfyUI 응답이 끊긴 시각 (응답 중이면 None)
        self.comfy_up = False
        self.models_loaded = False
        self.last_activity = time.time()
        self.ws_ready = asyncio.Event()
        self._tasks: list[asyncio.Task] = []
        self._mirror_fail: dict[str, int] = {}  # 사본 받기 실패 횟수 (3번 넘으면 포기)
        self._ticks = 0
        # ---- 확장 기능이 끼어드는 자리 (코어는 무엇이 붙는지 몰라요) ----
        self.submit_guards: list = []      # async () -> None. 생성을 막아야 하면 ComfyError 를 던짐
        self.game_mode_hooks: list = []    # async (on: bool) -> None. 게임 모드를 켜고 끌 때
        self.state_providers: list = []    # () -> dict. 화면 상태(state)에 붙일 값
        self.hidden_sources: list[str] = []  # 이 접두사로 시작하는 source 의 작업은 웹에 안 보임 (예: "discord:")

    # ---------- 수명 ----------
    def backfill_fixed(self):
        """예전 기록에 고정 프롬프트가 없으면 지금 프리셋 내용으로 한 번 채워 넣음 (검색용)"""
        def lookup(wf_key: str, preset: str | None) -> str:
            wf = self.registry.get(wf_key)
            return wf.presets.get(preset or "", {}).get("fixed", "") if wf else ""
        n = self.db.backfill_fixed(lookup)
        if n:
            log.info("예전 기록 %d개에 고정 프롬프트를 채웠어요 (검색용)", n)

    async def start(self):
        try:
            self.backfill_fixed()
        except Exception:
            log.exception("고정 프롬프트 채우기 실패 (검색만 영향)")
        for j in reversed(self.db.recent(200)):
            self.jobs[j.id] = j
            if j.active and j.prompt_id:
                self.by_pid[j.prompt_id] = j.id
        self.comfy_up = await self.comfy.ping()
        await self._apply_on_start()
        self._tasks = [
            asyncio.create_task(self.comfy.listen(self._on_event)),
            asyncio.create_task(self._poller()),
            asyncio.create_task(self._idle_loop()),
        ]

    async def stop(self):
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    # ---------- 조회 ----------
    def get(self, job_id: str) -> Job | None:
        return self.jobs.get(job_id) or self.db.get(job_id)

    def recent(self, limit: int = 60) -> list[Job]:
        rows = self.db.recent(limit, exclude_sources=self.hidden_sources)
        return [self.jobs.get(r.id, r) for r in rows]

    def _store_low(self) -> bool:
        try:
            free = self.store_free_gb()
        except OSError:
            return False
        return free is not None and free < self.cfg.store_warn_gb

    def web_visible(self, job: Job) -> bool:
        """웹 프론트에 보여도 되는 작업인지 (확장 기능이 hidden_sources 로 숨긴 출처는 제외)"""
        return not any(job.source.startswith(p) for p in self.hidden_sources)

    def active_jobs(self, source: str | None = None) -> list[Job]:
        return [j for j in self.jobs.values() if j.active and (source is None or j.source == source)]

    def state(self) -> dict:
        st = {
            "comfy_up": self.comfy_up,
            "game_mode": self.game_mode,
            "launch_configured": self.proc.configured,
            "wol": bool(self.proc.wol_mac),
            "waking": self.proc.waking,
            "owned": self.proc.owned,
            "models_loaded": self.models_loaded,
            "store_low": self._store_low(),
            "active": len([j for j in self.active_jobs() if self.web_visible(j)]),
            "active_hidden": len([j for j in self.active_jobs() if not self.web_visible(j)]),
        }
        for fn in self.state_providers:
            try:
                st.update(fn() or {})
            except Exception:
                log.exception("상태 값 만들기 실패")
        return st

    # ---------- 제출 ----------
    async def submit(self, workflow_key: str, params: dict, count: int = 1, source: str = "web",
                     allow_wake: bool = True) -> list[Job]:
        if self.game_mode:
            raise GameModeError("게임 모드라서 생성이 꺼져 있어요")
        wf = self.registry.get(workflow_key)
        if wf is None:
            raise KeyError(f"워크플로 '{workflow_key}' 없음")
        await self._run_guards()
        if not await self.comfy.ping():
            if not allow_wake:
                raise ComfyError("AI서버가 자는 중이라 지금은 그릴 수 없어요")
            mark_wake()
            await self.proc.start()
            self.comfy_up = True
            await self.broadcast_state()
            await self._run_guards()  # 깨우고 나서 상황이 바뀌었을 수 있어서 한 번 더
        if not self.ws_ready.is_set():  # 진행률 이벤트를 놓치지 않도록 웹소켓 연결을 잠깐 기다림
            try:
                await asyncio.wait_for(self.ws_ready.wait(), 8)
            except asyncio.TimeoutError:
                log.warning("ComfyUI 웹소켓 연결 전에 작업을 보냅니다 (완료는 history 확인으로 처리)")

        params = dict(params)
        params["fixed_used"] = wf.presets.get(params.get("preset") or "", {}).get("fixed", "")  # 검색·기록용 스냅숏
        group = uuid.uuid4().hex[:12]
        base_seed = params.get("seed")
        out: list[Job] = []
        for i in range(max(1, min(int(count), 8))):
            seed = int(base_seed) + i if base_seed is not None else random.randint(0, 2**48)
            p = {**params, "seed": seed}
            job = Job(id=uuid.uuid4().hex[:16], group=group, workflow=wf.key, source=source, params=p)
            self.jobs[job.id] = job
            try:
                job.prompt_id = await self.comfy.queue(wf.build(p))
            except ComfyError as e:
                job.status, job.error, job.finished = "error", str(e), time.time()
                self.db.save(job)
                await self._emit(job)
                out.append(job)
                break
            self.by_pid[job.prompt_id] = job.id
            self.db.save(job)
            await self._emit(job)
            out.append(job)
            for ev in self._orphans.pop(job.prompt_id, []):
                await self._on_event(ev)
        self.last_activity = time.time()
        self.models_loaded = True
        await self.broadcast_state()
        return out

    async def wait(self, job_id: str, timeout: float) -> Job:
        job = self.jobs[job_id]
        if not job.active:
            return job
        fut = asyncio.get_running_loop().create_future()
        self.waiters.setdefault(job_id, []).append(fut)
        try:
            await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            pass
        return job

    async def cancel(self, job_id: str):
        job = self.jobs.get(job_id)
        if not job or not job.active:
            return
        try:
            if job.status == "running":
                await self.comfy.interrupt()
            else:
                await self.comfy.delete_queued([job.prompt_id])
        except Exception as e:
            log.warning("취소 요청 실패: %s", e)
        job.status = "canceled"
        await self._finish(job)

    # ---------- ComfyUI 이벤트 ----------
    async def _on_event(self, ev: dict):
        t = ev.get("type")
        d = ev.get("data") or {}
        if t == "_connected":
            self.ws_ready.set()
            self.comfy_up = True
            await self.broadcast_state()
            return
        if t == "_disconnected":
            self.ws_ready.clear()
            self.comfy_up = False
            await self.broadcast_state()
            return

        pid = d.get("prompt_id")
        if not pid:
            return
        job_id = self.by_pid.get(pid)
        if not job_id:
            if t in ("execution_start", "executing", "progress", "execution_success",
                     "execution_error", "execution_interrupted"):
                self._orphans.setdefault(pid, []).append(ev)
                if len(self._orphans) > 50:
                    self._orphans.pop(next(iter(self._orphans)))
            return
        job = self.jobs[job_id]
        if not job.active:
            return
        wf = self.registry.get(job.workflow)

        if t == "execution_start":
            job.status, job.stage = "running", "시작"
        elif t == "executing":
            node = d.get("node")
            if node is None:
                await self._complete(job)
                return
            job.status = "running"
            job.stage = wf.node_title(node) if wf else str(node)
            job.value = job.max = 0
        elif t == "progress":
            job.status = "running"
            job.value, job.max = int(d.get("value", 0)), int(d.get("max", 0))
            if d.get("node") and wf:
                job.stage = wf.node_title(d["node"])
        elif t == "execution_success":
            await self._complete(job)
            return
        elif t == "execution_error":
            job.status = "error"
            job.error = f"{d.get('node_type', '')}: {d.get('exception_message', '오류')}".strip(": ")
            await self._finish(job)
            return
        elif t == "execution_interrupted":
            job.status = "canceled"
            await self._finish(job)
            return
        else:
            return
        job.updated = self.last_activity = time.time()
        await self._emit(job)

    async def _complete(self, job: Job, hist: dict | None = None):
        if not job.active:
            return
        for _ in range(5):
            if hist is None:
                try:
                    hist = await self.comfy.history(job.prompt_id)
                except Exception:
                    hist = None
            if hist and hist.get("outputs"):
                break
            hist = None
            await asyncio.sleep(0.5)
        images = []
        for out in (hist or {}).get("outputs", {}).values():
            for im in out.get("images", []):
                if im.get("type", "output") == "output":
                    images.append({"filename": im["filename"], "subfolder": im.get("subfolder", ""),
                                   "type": "output"})
        job.images = images
        job.status = "done" if images else "error"
        if not images:
            job.error = job.error or "출력 이미지를 찾지 못했어요 (이미지 저장 노드가 있는지 확인)"
        job.stage, job.value, job.max = "완료", 0, 0
        if images and self.cfg.store_dir:  # 완료 알림 전에 사본부터 (웹이 바로 파이에서 읽도록)
            try:
                await asyncio.wait_for(self.mirror(job), 120)
            except asyncio.TimeoutError:
                log.warning("원본 사본 받기 시간 초과: %s (나중에 다시 시도)", job.id)
        await self._finish(job)

    async def _finish(self, job: Job):
        job.finished = job.updated = time.time()
        self.by_pid.pop(job.prompt_id, None)
        self.db.save(job)
        await self._emit(job)
        await self.broadcast_state()
        for fut in self.waiters.pop(job.id, []):
            if not fut.done():
                fut.set_result(job)

    async def _poller(self):
        """웹소켓 이벤트를 놓쳤을 때를 대비해 history를 주기적으로 확인"""
        while True:
            await asyncio.sleep(5)
            up = await self.comfy.ping()
            try:
                await self._watch_pc(up)
            except Exception:
                log.exception("PC가 켜질 때 기본 상태 적용 실패")
            if up != self.comfy_up:
                self.comfy_up = up
                await self.broadcast_state()
            if not up:
                continue
            self._ticks += 1
            if self.cfg.store_dir and self._ticks % 12 == 0:  # 1분마다 빠진 사본 보충
                try:
                    await self._mirror_missing()
                except Exception:
                    log.exception("사본 보충 실패")
            now = time.time()
            for job in list(self.active_jobs()):
                if not job.prompt_id or now - job.updated < 10:
                    continue
                try:
                    hist = await self.comfy.history(job.prompt_id)
                except Exception:
                    continue
                job.updated = now
                if not hist:
                    continue
                status = (hist.get("status") or {}).get("status_str")
                if status == "error":
                    job.status, job.error = "error", "ComfyUI 실행 오류 (로그 확인)"
                    await self._finish(job)
                else:
                    await self._complete(job, hist)

    async def _idle_loop(self):
        while True:
            await asyncio.sleep(60)
            mins = self.cfg.idle_unload_minutes
            if (mins > 0 and self.models_loaded and self.comfy_up and not self.active_jobs()
                    and time.time() - self.last_activity > mins * 60):
                try:
                    await self.comfy.free()
                    self.models_loaded = False
                    log.info("%d분 동안 사용이 없어 모델을 내렸어요", mins)
                    await self.broadcast_state()
                except Exception as e:
                    log.warning("모델 내리기 실패: %s", e)

    async def _run_guards(self):
        for guard in self.submit_guards:
            await guard()

    # ---------- 게임 모드 ----------
    async def set_game_mode(self, on: bool):
        if on:
            self.game_mode = True
            for j in list(self.active_jobs()):
                await self.cancel(j.id)
            if await self.comfy.ping():
                try:
                    await self.comfy.free()
                except Exception as e:
                    log.warning("모델 내리기 실패: %s", e)
            if self.proc.owned:
                await self.proc.stop()
            self.models_loaded = False
        else:
            self.game_mode = False
            # 같은 PC에서 직접 띄우는 경우(launch_cmd)만 미리 켜 둠. WOL로 다른 PC를 깨우는 건 생성·깨우기 버튼을 누를 때만
            if self.proc.cmd and not await self.comfy.ping():
                asyncio.create_task(self._start_quietly())
        for hook in self.game_mode_hooks:
            try:
                await hook(on)
            except Exception:
                log.exception("게임 모드 확장 처리 실패")
        await self.broadcast_state()

    @property
    def remote_pc(self) -> bool:
        """ComfyUI가 WOL로 깨우는 다른 PC에 있는지 (그 PC가 켜지는 때를 따로 봐야 함)"""
        return bool(self.proc.wol_mac) and not self.proc.cmd

    async def _apply_on_start(self):
        """이 프로그램이 켜질 때: 스스로 다시 켜진 거면 하던 상태 그대로, 아니면 정해 둔 기본 상태로"""
        resume = self.start_mode.take_resume()
        if not self.comfy_up:  # 다시 켜진 직후의 짧은 끊김을 PC가 켜진 것으로 착각하지 않게
            self._down_since = float("-inf") if resume is None else time.monotonic()
        if resume is not None:
            self.game_mode = resume
            log.info("다시 켜기 전 상태를 이어 가요: %s", "게임 모드" if resume else "생성 준비")
        elif self.start_mode.mode == GAME:
            if self.remote_pc and not self.comfy_up:
                return  # 꺼져 있는 PC엔 걸 필요가 없고, 생성을 누르면 깨울 수 있어야 해요. 켜지면 _watch_pc 가 적용
            await self._enter_default_game("프로그램 시작")

    async def _watch_pc(self, up: bool):
        """다른 PC에서 ComfyUI를 돌릴 때: 그 PC가 켜지면 기본 상태를 적용"""
        if not self.remote_pc:
            return
        now = time.monotonic()
        if not up:
            if self._down_since is None:
                self._down_since = now
            if self.game_mode and self.start_mode.mode == GAME and now - self._down_since >= PC_OFF_SECONDS:
                log.info("AI서버가 꺼져서 게임 모드를 풀어요 (다시 켜지면 기본 상태인 게임 모드로)")
                await self.set_game_mode(False)
            return
        since, self._down_since = self._down_since, None
        woke = take_wake(WAKE_SECONDS)
        if since is None or now - since < PC_REBOOT_SECONDS:
            return
        if self.start_mode.mode == GAME:
            if woke:
                log.info("생성·LLM 요청으로 깨운 AI서버라 게임 모드를 걸지 않아요")
            elif not self.game_mode:
                await self._enter_default_game("AI서버 켜짐")
        elif self.game_mode:
            log.info("AI서버가 다시 켜져서 기본 상태인 생성 준비로 바꿔요")
            await self.set_game_mode(False)

    async def _enter_default_game(self, why: str):
        """사람이 누른 게 아니므로, 이미 하고 있는 일(생성, LLM 등)이 있으면 끊지 않음"""
        busy = bool(self.active_jobs())
        if not busy:
            try:
                await self._run_guards()
            except ComfyError:
                busy = True
        if busy:
            log.info("%s: 이미 쓰는 중이라 게임 모드를 걸지 않아요", why)
            return
        log.info("%s: 기본 상태인 게임 모드로 켜요", why)
        await self.set_game_mode(True)

    async def _start_quietly(self):
        try:
            await self.proc.start()
            self.comfy_up = True
            await self.broadcast_state()
        except ComfyError as e:
            log.warning("%s", e)

    # ---------- 이미지 ----------
    @staticmethod
    def _inside(base: str | Path, im: dict) -> Path | None:
        base = Path(base).resolve()
        sub = (im.get("subfolder") or "").replace("\\", "/")  # Windows ComfyUI는 subfolder 를 \ 로 줘요
        p = (base / sub / im["filename"]).resolve()
        return p if p.is_relative_to(base) else None

    @staticmethod
    def _legacy_inside(base: str | Path, im: dict) -> Path | None:
        """예전 버전이 리눅스에서 만든 이름 (\\ 가 폴더 구분이 아니라 글자 그대로 들어간 폴더)"""
        sub = im.get("subfolder") or ""
        if os.name == "nt" or "\\" not in sub:
            return None
        base = Path(base).resolve()
        p = (base / sub / im["filename"]).resolve()
        return p if p.is_relative_to(base) else None

    def store_path(self, im: dict) -> Path | None:
        """원본 사본이 놓일 자리 (파일이 아직 없어도 경로는 돌려줌)"""
        return self._inside(self.cfg.store_dir, im) if self.cfg.store_dir else None

    def stored_file(self, im: dict) -> Path | None:
        """사본 폴더에 이미 있는 원본 (새 경로 → 예전 경로 순)"""
        if not self.cfg.store_dir:
            return None
        for p in (self.store_path(im), self._legacy_inside(self.cfg.store_dir, im)):
            if p and p.is_file() and p.stat().st_size > 0:
                return p
        return None

    def image_path(self, job: Job, idx: int) -> Path | None:
        """로컬에서 바로 읽을 수 있는 원본: 사본 보관 폴더 → ComfyUI output 폴더 순"""
        if idx >= len(job.images):
            return None
        im = job.images[idx]
        p = self.stored_file(im)
        if p:
            return p
        if self.cfg.output_dir:
            p = self._inside(self.cfg.output_dir, im)
            if p and p.is_file() and p.stat().st_size > 0:
                return p
        return None

    async def mirror(self, job: Job) -> bool:
        """원본을 ComfyUI에서 받아 사본 폴더에 보관. 전부 있으면 True"""
        if not self.cfg.store_dir:
            return True
        ok = True
        for im in job.images:
            dest = self.store_path(im)
            if dest is None or self.stored_file(im):
                continue
            try:
                data = await self.comfy.view(im["filename"], im.get("subfolder", ""), im.get("type", "output"))
            except Exception as e:
                log.warning("원본 사본 받기 실패 (%s): %s", im["filename"], e)
                ok = False
                continue

            def write():
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_name(dest.name + ".part")
                tmp.write_bytes(data)
                os.replace(tmp, dest)  # 다 쓴 다음에 이름을 바꿔서, 반쯤 쓴 파일이 남지 않게

            await asyncio.to_thread(write)
        return ok

    def store_free_gb(self) -> float | None:
        if not self.cfg.store_dir:
            return None
        self.cfg.store_dir.mkdir(parents=True, exist_ok=True)
        return shutil.disk_usage(self.cfg.store_dir).free / 1024**3

    async def _mirror_missing(self):
        """사본이 빠진 최근 작업을 다시 받아옴 (생성 직후 받기에 실패했을 때 대비)"""
        for job in list(self.jobs.values()):
            if job.status != "done" or not job.images or self._mirror_fail.get(job.id, 0) >= 3:
                continue
            if all(self.store_path(im) is None or self.stored_file(im) for im in job.images):
                continue
            if await self.mirror(job):
                self._mirror_fail.pop(job.id, None)
            else:
                self._mirror_fail[job.id] = self._mirror_fail.get(job.id, 0) + 1

    async def image_bytes(self, job: Job, idx: int = 0) -> bytes:
        p = self.image_path(job, idx)
        if p:
            return await asyncio.to_thread(p.read_bytes)
        im = job.images[idx]
        return await self.comfy.view(im["filename"], im.get("subfolder", ""), im.get("type", "output"))

    async def _resized(self, job: Job, idx: int, kind: str, max_side: int, quality: int) -> Path:
        """원본을 줄인 WebP를 SSD 캐시에 만들어 두고 경로를 돌려준다"""
        out = self.cfg.cache_dir / kind / f"{job.id}_{idx}.webp"
        if out.exists():
            return out
        data = await self.image_bytes(job, idx)

        def make():
            out.parent.mkdir(parents=True, exist_ok=True)
            tmp = out.with_name(f"{out.stem}.{uuid.uuid4().hex[:8]}.tmp")  # 같은 그림을 동시에 만들어도 안 겹치게
            with Image.open(io.BytesIO(data)) as im:
                im.thumbnail((max_side, max_side), Image.LANCZOS)
                im.convert("RGB").save(tmp, "WEBP", quality=quality, method=4)
            tmp.replace(out)  # 만드는 도중에 읽히지 않게

        await asyncio.to_thread(make)
        return out

    async def thumb(self, job: Job, idx: int = 0) -> Path:
        """기록 목록용 (긴 변 512px)"""
        return await self._resized(job, idx, "thumbs", 512, 80)

    async def preview(self, job: Job, idx: int = 0) -> Path:
        """결과 화면용 (긴 변 1600px). 원본은 탭했을 때만 연다"""
        return await self._resized(job, idx, "previews", 1600, 85)

    async def input_preview(self, name: str) -> Path:
        """편집 원본(ComfyUI input 폴더) 미리보기 (긴 변 1024px)"""
        key = hashlib.sha1(name.encode("utf-8")).hexdigest()[:20]
        out = self.cfg.cache_dir / "inputs" / f"{key}.webp"
        if out.exists():
            return out
        sub, _, fn = name.replace("\\", "/").rpartition("/")
        data = await self.comfy.view(fn, sub, "input")

        def make():
            out.parent.mkdir(parents=True, exist_ok=True)
            tmp = out.with_name(f"{out.stem}.{uuid.uuid4().hex[:8]}.tmp")  # 같은 그림을 동시에 만들어도 안 겹치게
            with Image.open(io.BytesIO(data)) as im:
                im = ImageOps.exif_transpose(im)  # 폰 사진 회전 정보 반영
                im.thumbnail((1024, 1024), Image.LANCZOS)
                im.convert("RGB").save(tmp, "WEBP", quality=85)
            tmp.replace(out)

        await asyncio.to_thread(make)
        return out

    def fav_path(self, job: Job, idx: int = 0) -> Path | None:
        """즐겨찾기 사본 이름: 날짜_원본이름 (날짜 폴더마다 번호가 다시 시작해서 이름이 겹치지 않게)"""
        if not self.cfg.favorites_dir or idx >= len(job.images):
            return None
        day = time.strftime("%Y-%m-%d", time.localtime(job.created or time.time()))
        return Path(self.cfg.favorites_dir) / f"{day}_{job.images[idx]['filename']}"

    async def favorite(self, job: Job, idx: int = 0) -> str:
        if not self.cfg.favorites_dir:
            raise ValueError("config.toml에 favorites_dir가 설정되지 않았어요")
        dest = self.fav_path(job, idx)
        src = self.image_path(job, idx)
        if src:
            await asyncio.to_thread(lambda: (dest.parent.mkdir(parents=True, exist_ok=True), shutil.copy2(src, dest)))
        else:
            data = await self.image_bytes(job, idx)
            await asyncio.to_thread(lambda: (dest.parent.mkdir(parents=True, exist_ok=True), dest.write_bytes(data)))
        job.fav = True
        self.db.save(job)
        await self._emit(job)
        return str(dest)

    async def unfavorite(self, job: Job) -> int:
        """즐겨찾기 해제 + fav 폴더 사본 삭제. 지운 파일 수를 돌려줌"""
        removed = 0
        if self.cfg.favorites_dir:
            for idx, im in enumerate(job.images):
                cands = [self.fav_path(job, idx)]
                old = Path(self.cfg.favorites_dir) / im["filename"]  # 예전 이름 규칙 (원본 이름 그대로)
                src = self.image_path(job, idx)
                if old.is_file() and src and old.stat().st_size == src.stat().st_size:
                    cands.append(old)  # 크기가 같을 때만: 이름이 겹친 다른 그림을 지우지 않게
                for p in cands:
                    if p and p.is_file():
                        await asyncio.to_thread(p.unlink)
                        removed += 1
        job.fav = False
        self.db.save(job)
        await self._emit(job)
        return removed

    def gallery(self, fav_only: bool, workflow: str | None, newest: bool, offset: int, limit: int, query: str = ""):
        total, rows, counts = self.db.gallery(fav_only, workflow, newest, offset, limit, query,
                                              exclude_sources=self.hidden_sources)
        return total, [self.jobs.get(r.id, r) for r in rows], counts

    # ---------- 최근 결과 목록에서 숨기기 ----------
    async def hide(self, job: Job):
        """원본 파일과 프롬프트 기록은 그대로 두고, 최근 결과 목록에서만 뺀다 (캐시는 정리)"""
        job.hidden = True
        for idx in range(len(job.images)):
            for kind in ("thumbs", "previews"):
                (self.cfg.cache_dir / kind / f"{job.id}_{idx}.webp").unlink(missing_ok=True)
        self.db.save(job)
        await self._emit(job)

    async def mark_shared(self, job: Job, channel: str):
        if channel not in job.shared:
            job.shared.append(channel)
        self.db.save(job)
        await self._emit(job)

    # ---------- 프론트로 중계 ----------
    async def _emit(self, job: Job):
        if self.web_visible(job):  # 숨긴 출처의 작업은 내용(프롬프트·이미지)을 웹으로 보내지 않음
            await self.broadcast({"type": "job", "job": job.public()})

    async def broadcast_state(self):
        await self.broadcast({"type": "state", "state": self.state()})

    async def broadcast(self, msg: dict):
        dead = []
        for ws in list(self.clients):
            try:
                await ws.send_json(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)
