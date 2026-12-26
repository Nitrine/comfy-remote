"""FastAPI 앱: 생성·편집·갤러리 화면 + API + 웹소켓

`create_app(cfg, extensions=[...])` 로 만들어요. 확장 기능은 ext.py 참고.
"""
from __future__ import annotations

import asyncio
import time
import logging
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import APIRouter, FastAPI, File, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__
from .auth import AuthMiddleware, is_local
from .characters import CharacterError, CharacterStore
from .comfy import ComfyClient, ComfyError, ComfyProcess, mark_wake
from .config import STATIC_DIR, Config
from .db import DB
from .ext import Extension
from .inspect import add_workflow_file
from .jobs import GameModeError, JobManager
from .setup import local_ip, setup_router
from .update import check_latest
from .updater import Updater
from .workflows import PresetError, Registry

log = logging.getLogger("app")


def setup_logging():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
                        datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)


class Core:
    """코어 부품 묶음. 확장 기능은 이걸 받아서 필요한 걸 꺼내 써요"""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.comfy = ComfyClient(cfg.comfy_url)
        self.proc = ComfyProcess(self.comfy, cfg.launch_cmd, cfg.launch_cwd, cfg.log_dir,
                                 cfg.wol_mac, cfg.wol_broadcast, cfg.wake_timeout)
        self.proc.hide_console = cfg.hide_console
        self.registry = Registry(cfg.workflows_dir, cfg.data_dir / "presets.json")
        self.db = DB(cfg.db_path)
        self.jobs = JobManager(cfg, self.comfy, self.proc, self.registry, self.db)
        self.proc.on_change = self.jobs.broadcast_state
        self.characters = CharacterStore(cfg.data_dir / "characters.json")
        self.state_refreshers: list = []  # async () -> None. /api/state 응답 직전에 확장이 값 새로고침
        self.extensions: list[Extension] = []
        self.app: FastAPI | None = None
        self.update_info: dict | None = None  # 새 버전이 있으면 {"version", "url"}
        self.setup_enabled = False  # 처음 설정 화면(/setup.html)이 붙어 있는지
        self.updater = Updater(self)
        # 확장 기능이 자기 방식의 업데이트를 맡길 때 (예: git 으로 올리는 서버). 아래 메서드를 가진 객체:
        #   start(repo, current) -> dict, status() -> dict, async check(repo, current) -> {"latest", "update"}
        #   allow_remote: bool (이 PC 밖에서도 업데이트 버튼 허용), label: str (화면 안내)
        self.update_provider = None
        self.boot_id = f"{time.time():.3f}"  # 다시 켜졌는지 화면이 알아보는 값
        self.jobs.state_providers.append(lambda: {"update": self.update_info} if self.update_info else {})

    def request_restart(self, delay: float = 0.8):
        """설정을 바꾼 뒤 다시 켜기 (python -m comfy_remote 로 띄웠을 때만 다시 켜져요)"""
        app = self.app
        app.state.restart = True
        server = getattr(app.state, "server", None)
        if server:
            asyncio.get_running_loop().call_later(delay, lambda: setattr(server, "should_exit", True))

    def job_or_404(self, job_id: str):
        job = self.jobs.get(job_id)
        if not job or not self.jobs.web_visible(job):  # 숨긴 출처의 작업은 이미지·정보·조작 모두 막음
            raise HTTPException(404, "작업 없음")
        return job


# ---------- 요청 본문 ----------
class GenerateReq(BaseModel):
    workflow: str
    prompt: str = ""
    negative: str | None = None
    preset: str | None = None
    width: int | None = None
    height: int | None = None
    count: int = 1
    seed: int | None = None
    image: str | None = None
    denoise: float | None = None
    character: str | None = None
    character_text: str | None = None  # 저장 안 하고 이번만 쓰는 캐릭터 태그
    parts: dict[str, str] | None = None  # 앞단의 자세/상황/배경/문장 칸 (다시 불러오기용, 생성엔 prompt만 씀)


class WorkflowMetaReq(BaseModel):
    name: str | None = None
    hidden: bool | None = None
    order: int | None = None


class PresetReq(BaseModel):
    label: str
    fixed: str = ""
    negative_extra: str = ""
    nsfw: bool = False


class CharacterReq(BaseModel):
    name: str
    tags: str


class GameModeReq(BaseModel):
    on: bool


class StartModeReq(BaseModel):
    mode: Literal["ready", "game"]


class NoCacheStatic(StaticFiles):
    """프론트 파일을 업데이트해도 브라우저가 옛 CSS/JS를 쓰지 않도록 매번 확인하게 함 (바뀐 게 없으면 304로 가벼움)"""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        if path.endswith((".html", ".js", ".css", ".webmanifest")) or path in ("", "."):
            resp.headers["Cache-Control"] = "no-cache"
        return resp


def core_router(core: Core) -> APIRouter:
    r = APIRouter()
    jobs, registry, comfy, proc, characters = core.jobs, core.registry, core.comfy, core.proc, core.characters
    job_or_404 = core.job_or_404

    @r.get("/api/extensions")
    async def extensions():
        return {
            "scripts": [s for e in core.extensions for s in e.scripts],
            "styles": [s for e in core.extensions for s in e.styles],
        }

    @r.get("/api/workflows")
    async def list_workflows():
        registry.refresh_if_changed()  # workflows 폴더에 파일을 넣기만 해도 나타나게
        return [w.public() for w in registry.items.values()]

    @r.post("/api/workflows/upload")
    async def upload_workflow(file: UploadFile = File(...)):
        """ComfyUI에서 내보내기(API)로 저장한 JSON을 올리면 매핑 초안까지 만들어 바로 등록"""
        try:
            key, _ = add_workflow_file(registry.dir, file.filename or "workflow", await file.read())
        except ValueError as e:
            raise HTTPException(422, str(e))
        registry.reload()
        wf = registry.get(key)
        return {"key": key, "workflow": wf.public() if wf else None,
                "workflows": [w.public() for w in registry.items.values()]}

    @r.post("/api/workflows/reload")
    async def reload_workflows():
        registry.reload()
        return [w.public() for w in registry.items.values()]

    def preset_call(fn, *args):
        try:
            return fn(*args)
        except PresetError as e:
            raise HTTPException(422, str(e))
        except KeyError as e:
            raise HTTPException(404, e.args[0] if e.args else "없음")

    @r.post("/api/workflows/{wf_key}/presets")
    async def add_preset(wf_key: str, req: PresetReq):
        key = preset_call(registry.save_preset, wf_key, None, req.label, req.fixed, req.nsfw, req.negative_extra)
        return {"key": key, "workflow": registry.get(wf_key).public()}

    @r.put("/api/workflows/{wf_key}/presets/{key}")
    async def edit_preset(wf_key: str, key: str, req: PresetReq):
        preset_call(registry.save_preset, wf_key, key, req.label, req.fixed, req.nsfw, req.negative_extra)
        return {"key": key, "workflow": registry.get(wf_key).public()}

    @r.delete("/api/workflows/{wf_key}/presets/{key}")
    async def reset_preset(wf_key: str, key: str):
        preset_call(registry.reset_preset, wf_key, key)
        return {"key": key, "workflow": registry.get(wf_key).public()}

    def char_call(fn, *args):
        try:
            return fn(*args)
        except CharacterError as e:
            raise HTTPException(422, str(e))
        except KeyError as e:
            raise HTTPException(404, e.args[0] if e.args else "없음")

    @r.get("/api/characters")
    async def list_characters():
        used = core.db.character_last_used(jobs.hidden_sources)
        return [{**c, "used": used.get(c["key"], 0)} for c in characters.list()]

    @r.post("/api/characters")
    async def add_character(req: CharacterReq):
        return char_call(characters.save, None, req.name, req.tags)

    @r.put("/api/characters/{key}")
    async def edit_character(key: str, req: CharacterReq):
        return char_call(characters.save, key, req.name, req.tags)

    @r.post("/api/characters/{key}/favorite")
    async def favorite_character(key: str):
        return char_call(characters.set_favorite, key, True)

    @r.delete("/api/characters/{key}/favorite")
    async def unfavorite_character(key: str):
        return char_call(characters.set_favorite, key, False)

    @r.delete("/api/characters/{key}")
    async def delete_character(key: str):
        char_call(characters.delete, key)
        return {"ok": True}

    def wf_list():
        return [w.public() for w in registry.items.values()]

    @r.patch("/api/workflows/{key}")
    async def edit_workflow(key: str, req: WorkflowMetaReq):
        name = req.name.strip()[:40] if req.name is not None else None
        if req.name is not None and not name:
            raise HTTPException(422, "이름을 적어 주세요")
        try:
            registry.update_meta(key, name=name, hidden=req.hidden, order=req.order)
        except KeyError:
            raise HTTPException(404, "워크플로가 없어요")
        return wf_list()

    @r.delete("/api/workflows/{key}")
    async def delete_workflow(key: str):
        try:
            trash = registry.remove(key)
        except KeyError:
            raise HTTPException(404, "워크플로가 없어요")
        return {"workflows": wf_list(), "trash": str(trash)}

    @r.get("/api/admin")
    async def admin_info(request: Request):
        cfg = core.cfg
        return {
            "version": __version__,
            "comfy_url": cfg.comfy_url,
            "output_dir": cfg.output_dir or "",
            "workflows_dir": str(registry.dir),
            "lan": cfg.host not in ("127.0.0.1", "localhost", "::1"),
            "password": bool(cfg.password_hash),
            "local": is_local(request.client.host if request.client else None),
            "setup": core.setup_enabled,
            "check_updates": cfg.check_updates,
            "update": core.update_info,
            "portable": core.updater.root is not None,
            "can_update": can_update(request),
            "update_label": getattr(core.update_provider, "label", ""),
            "launch_cmd": bool(cfg.launch_cmd),
            "hide_console": cfg.hide_console,
            "start_mode": jobs.start_mode.mode,
            "remote_pc": jobs.remote_pc,
        }

    def can_update(request: Request) -> bool:
        local = is_local(request.client.host if request.client else None)
        p = core.update_provider
        if p:
            return local or bool(getattr(p, "allow_remote", False))
        return local and core.setup_enabled and core.updater.root is not None

    def updater():
        return core.update_provider or core.updater

    @r.post("/api/update/install")
    async def update_install(request: Request):
        if not can_update(request):
            raise HTTPException(403, "여기서는 앱 안 업데이트를 할 수 없어요 (Comfy Remote가 켜진 PC의 관리 탭에서 해 주세요)")
        if jobs.active_jobs():
            raise HTTPException(409, "생성 중인 작업이 끝난 뒤에 업데이트해 주세요")
        try:
            return updater().start(core.cfg.update_repo, __version__)
        except RuntimeError as e:
            raise HTTPException(422, str(e))

    @r.get("/api/update/status")
    async def update_status():
        return {"current": __version__, "boot": core.boot_id, **updater().status()}

    @r.post("/api/update/check")
    async def update_check():
        p = core.update_provider
        info = await (p.check(core.cfg.update_repo, __version__) if p and hasattr(p, "check")
                      else check_latest(core.cfg.update_repo, __version__, quiet=False))
        if "error" in info:
            raise HTTPException(502, info["error"])
        core.update_info = info.get("update")
        return {"current": __version__, **info}

    @r.get("/api/connect")
    async def connect_info(request: Request):
        """폰에서 열 주소. 같은 와이파이용 IP 주소와, 지금 이 화면을 연 주소(루프백이 아니면)"""
        cfg = core.cfg
        lan = cfg.host not in ("127.0.0.1", "localhost", "::1")
        urls = []
        if lan:
            urls.append(f"http://{local_ip()}:{cfg.port}")
        here = str(request.base_url).rstrip("/")
        host = request.url.hostname or ""
        if host not in ("127.0.0.1", "localhost", "::1") and here not in urls:
            urls.insert(0, here)
        return {"lan": lan, "urls": urls, "local": is_local(request.client.host if request.client else None),
                "password": bool(cfg.password_hash)}

    @r.get("/api/qr")
    async def qr_code(text: str):
        import io
        import segno
        buf = io.BytesIO()
        segno.make(text[:300], error="m").save(buf, kind="svg", scale=5, border=2, dark="#0F1115", light="#FFFFFF")
        return Response(buf.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})

    @r.get("/api/state")
    async def get_state():
        jobs.comfy_up = await comfy.ping()
        for fn in core.state_refreshers:
            try:
                await fn()
            except Exception:
                log.exception("상태 새로고침 실패")
        return jobs.state()

    @r.post("/api/generate")
    async def generate(req: GenerateReq):
        params = req.model_dump(exclude={"workflow", "count"})
        if req.character:
            c = characters.get(req.character)
            if not c:
                raise HTTPException(404, "저장된 캐릭터를 찾을 수 없어요")
            params["character_tags"] = c["tags"]
        elif (req.character_text or "").strip():
            params["character_tags"] = ", ".join(
                t.strip() for t in req.character_text.replace("\n", ",").split(",") if t.strip())
        try:
            out = await jobs.submit(req.workflow, params, req.count, "web")
        except GameModeError as e:
            raise HTTPException(409, str(e))
        except KeyError as e:
            raise HTTPException(404, e.args[0] if e.args else "워크플로 없음")
        except ComfyError as e:
            raise HTTPException(503, str(e))
        return [j.public() for j in out]

    @r.get("/api/jobs")
    async def list_jobs(limit: int = 60):
        return [j.public() for j in jobs.recent(min(limit, 300))]

    @r.get("/api/jobs/{job_id}")
    async def get_job(job_id: str):
        return job_or_404(job_id).public()

    @r.post("/api/jobs/{job_id}/hide")
    async def hide_job(job_id: str):
        job = job_or_404(job_id)
        if job.active:
            raise HTTPException(409, "진행 중인 작업이에요")
        await jobs.hide(job)
        return {"ok": True}

    @r.post("/api/jobs/{job_id}/cancel")
    async def cancel_job(job_id: str):
        job_or_404(job_id)
        await jobs.cancel(job_id)
        return {"ok": True}

    @r.post("/api/jobs/{job_id}/favorite")
    async def favorite(job_id: str, idx: int = 0):
        job = job_or_404(job_id)
        if idx >= len(job.images):
            raise HTTPException(404, "이미지 없음")
        try:
            dest = await jobs.favorite(job, idx)
        except ValueError as e:
            raise HTTPException(400, str(e))
        return {"ok": True, "path": dest}

    @r.delete("/api/jobs/{job_id}/favorite")
    async def unfavorite(job_id: str):
        job = job_or_404(job_id)
        removed = await jobs.unfavorite(job)
        return {"ok": True, "removed": removed}

    @r.get("/api/gallery")
    async def gallery(mode: str = "fav", workflow: str = "", order: str = "new", offset: int = 0, limit: int = 60,
                      q: str = ""):
        total, items, counts = jobs.gallery(mode != "all", workflow or None, order != "old", max(0, offset),
                                            max(1, min(limit, 200)), q[:200])
        wfs = [{"key": k, "name": (registry.get(k).name if registry.get(k) else k), "count": n}
               for k, n in sorted(counts.items(), key=lambda kv: -kv[1])]
        return {"total": total, "items": [j.public() for j in items], "workflows": wfs}

    @r.get("/api/image/{job_id}/{idx}")
    async def image(job_id: str, idx: int):
        job = job_or_404(job_id)
        if idx >= len(job.images):
            raise HTTPException(404, "이미지 없음")
        p = jobs.image_path(job, idx)
        if p:
            return FileResponse(p, headers={"Cache-Control": "private, max-age=86400"})
        try:
            data = await jobs.image_bytes(job, idx)
        except Exception:
            raise HTTPException(503, "원본을 읽을 수 없어요 (ComfyUI 꺼짐 + output_dir 미설정)")
        return Response(data, media_type="image/png")

    async def resized_response(job_id: str, idx: int, make):
        job = job_or_404(job_id)
        if idx >= len(job.images):
            raise HTTPException(404, "이미지 없음")
        try:
            p = await make(job, idx)
        except Exception:
            log.exception("축소 이미지 생성 실패")
            raise HTTPException(503, "이미지를 만들 수 없어요")
        return FileResponse(p, media_type="image/webp", headers={"Cache-Control": "private, max-age=604800"})

    @r.get("/api/thumb/{job_id}/{idx}")
    async def thumb(job_id: str, idx: int):
        return await resized_response(job_id, idx, jobs.thumb)

    @r.get("/api/preview/{job_id}/{idx}")
    async def preview(job_id: str, idx: int):
        return await resized_response(job_id, idx, jobs.preview)

    async def ensure_comfy():
        """업로드처럼 ComfyUI가 필요한 요청 전에: 게임 모드면 거절, 꺼져 있으면 (설정돼 있을 때) 띄움"""
        if jobs.game_mode:
            raise HTTPException(409, "게임 모드라서 생성이 꺼져 있어요")
        if not await comfy.ping():
            mark_wake()
            try:
                await proc.start()
            except ComfyError as e:
                raise HTTPException(503, str(e))

    def safe_name(name: str) -> str:
        name = (name or "").strip()
        if not name or ".." in name.replace("\\", "/").split("/") or name.startswith(("/", "\\")) or ":" in name:
            raise HTTPException(400, "잘못된 파일 이름")
        return name

    @r.post("/api/upload")
    async def upload(file: UploadFile = File(...)):
        data = await file.read()
        if not data:
            raise HTTPException(400, "빈 파일이에요")
        await ensure_comfy()
        name = await comfy.upload(file.filename or "upload.png", data, file.content_type or "image/png")
        return {"name": name}

    @r.post("/api/jobs/{job_id}/to-input")
    async def to_input(job_id: str, idx: int = 0):
        """결과 이미지를 ComfyUI input 폴더로 보내서 편집 원본으로 쓰기"""
        job = job_or_404(job_id)
        if idx >= len(job.images):
            raise HTTPException(404, "이미지 없음")
        data = await jobs.image_bytes(job, idx)
        await ensure_comfy()
        name = await comfy.upload(f"remote_{job.id}_{idx}.png", data, "image/png")
        return {"name": name}

    @r.get("/api/input")
    async def input_preview(name: str):
        """편집 원본(ComfyUI input 폴더)의 축소 미리보기. 폰 메모리를 아끼려고 원본 대신 1024px WebP"""
        name = safe_name(name)
        try:
            p = await jobs.input_preview(name)
        except Exception:
            raise HTTPException(404, "원본을 찾을 수 없어요 (ComfyUI가 꺼져 있으면 미리보기를 못 만들어요)")
        return FileResponse(p, media_type="image/webp", headers={"Cache-Control": "private, max-age=604800"})

    @r.post("/api/wake")
    async def wake():
        """AI서버를 미리 깨워두기 (기다리지 않고 바로 응답, 진행은 상태 표시로)"""
        if not proc.wol_mac:
            raise HTTPException(400, "config.toml [comfy] wol_mac 이 비어 있어요")
        if await comfy.ping():
            return {"ok": True, "already": True}

        async def run():
            try:
                await proc.start()
                jobs.comfy_up = True
                await jobs.broadcast_state()
            except ComfyError as e:
                log.warning("깨우기 실패: %s", e)

        asyncio.create_task(run())
        return {"ok": True, "already": False}

    @r.post("/api/gamemode")
    async def gamemode(req: GameModeReq):
        await jobs.set_game_mode(req.on)
        return jobs.state()

    @r.put("/api/start-mode")
    async def set_start_mode(req: StartModeReq):
        """켜질 때 기본 상태. 지금 상태는 그대로 두고 다음에 켜질 때부터 적용"""
        try:
            jobs.start_mode.set(req.mode)
        except OSError as e:
            raise HTTPException(500, f"설정을 저장하지 못했어요: {e}")
        return {"start_mode": jobs.start_mode.mode}

    @r.websocket("/ws")
    async def ws_endpoint(ws: WebSocket):
        await ws.accept()
        jobs.clients.add(ws)
        try:
            await ws.send_json({"type": "state", "state": jobs.state()})
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            jobs.clients.discard(ws)

    return r


def create_app(cfg: Config, extensions: list[Extension] | tuple = (), ui_path: str = "/",
               title: str = "Comfy Remote", setup: bool = True) -> FastAPI:
    """ui_path: 생성 화면을 걸 주소. "/" 면 첫 화면, "/comfy" 처럼 주면 그 아래 (첫 화면은 확장이 씀)
    setup: 처음 설정 마법사(/setup.html, /api/setup/*)와 로그인 화면을 붙일지"""
    core = Core(cfg)
    core.extensions = list(extensions)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await core.jobs.start()
        if cfg.launch_on_start and core.proc.cmd and not core.jobs.game_mode:
            async def launch():
                if not await core.comfy.ping():
                    try:
                        await core.proc.start()
                    except ComfyError as e:
                        log.warning("ComfyUI 자동 실행 실패: %s", e)
            asyncio.create_task(launch())
        if cfg.check_updates and cfg.update_repo:
            async def check():
                core.update_info = await check_latest(cfg.update_repo, __version__)
                if core.update_info:
                    await core.jobs.broadcast_state()
            asyncio.create_task(check())
        for e in core.extensions:
            try:
                await e.startup(core)
            except Exception:
                log.exception("확장 '%s' 시작 실패", e.name)
        yield
        if app.state.restart or getattr(app.state, "exit_code", 0):  # 설정 저장·업데이트로 스스로 다시 켜는 중
            core.jobs.start_mode.keep_for_restart(core.jobs.game_mode)
        for e in reversed(core.extensions):
            try:
                await e.shutdown(core)
            except Exception:
                log.exception("확장 '%s' 종료 실패", e.name)
        await core.jobs.stop()
        await core.comfy.close()

    app = FastAPI(lifespan=lifespan, title=title)
    app.state.core = core
    app.state.restart = False
    core.app = app
    app.add_middleware(AuthMiddleware, cfg=cfg)
    app.include_router(core_router(core))
    if setup:
        core.setup_enabled = True
        app.include_router(setup_router(core))
    for e in core.extensions:  # 확장 라우트·정적 파일은 코어 화면(/ 전체를 받는 mount)보다 먼저
        e.setup(core)
        log.info("확장 기능: %s", e.name)

    ui_path = "/" + ui_path.strip("/")
    if ui_path == "/":
        app.mount("/", NoCacheStatic(directory=STATIC_DIR, html=True), name="ui")
    else:
        @app.get(ui_path, include_in_schema=False)
        async def ui_slash():
            return RedirectResponse(ui_path + "/", status_code=301)

        app.mount(ui_path, NoCacheStatic(directory=STATIC_DIR, html=True), name="ui")
    return app
