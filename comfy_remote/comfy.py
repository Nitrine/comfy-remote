"""ComfyUI HTTP/WebSocket 클라이언트와 프로세스 관리(게임 모드용)"""
from __future__ import annotations

import asyncio
import socket
import json
import logging
import os
import subprocess
import time
import uuid
from pathlib import Path
from typing import Awaitable, Callable

import httpx
import websockets

log = logging.getLogger("comfy")


class ComfyError(Exception):
    pass


class ComfyClient:
    def __init__(self, base_url: str):
        self.base = base_url.rstrip("/")
        self.client_id = uuid.uuid4().hex
        self.http = httpx.AsyncClient(base_url=self.base, timeout=30)

    @property
    def ws_url(self) -> str:
        u = self.base.replace("https://", "wss://").replace("http://", "ws://")
        return f"{u}/ws?clientId={self.client_id}"

    async def close(self):
        await self.http.aclose()

    async def ping(self) -> bool:
        try:
            r = await self.http.get("/system_stats", timeout=3)
            return r.status_code == 200
        except Exception:
            return False

    async def queue(self, graph: dict) -> str:
        try:
            r = await self.http.post("/prompt", json={"prompt": graph, "client_id": self.client_id})
        except httpx.HTTPError as e:
            raise ComfyError(f"ComfyUI에 연결할 수 없어요: {e}") from e
        if r.status_code != 200:
            try:
                d = r.json()
                msg = d.get("error", {}).get("message") or str(d)
                errs = d.get("node_errors") or {}
                if errs:
                    first = next(iter(errs.values()))
                    detail = "; ".join(e.get("message", "") for e in first.get("errors", []))
                    msg = f"{msg} ({first.get('class_type', '')}: {detail})"
            except ValueError:
                msg = r.text
            raise ComfyError(msg)
        return r.json()["prompt_id"]

    async def history(self, prompt_id: str) -> dict | None:
        r = await self.http.get(f"/history/{prompt_id}")
        r.raise_for_status()
        return r.json().get(prompt_id)

    async def view(self, filename: str, subfolder: str = "", type_: str = "output") -> bytes:
        r = await self.http.get("/view", params={"filename": filename, "subfolder": subfolder, "type": type_})
        r.raise_for_status()
        return r.content

    async def upload(self, name: str, data: bytes, content_type: str) -> str:
        r = await self.http.post(
            "/upload/image",
            files={"image": (name, data, content_type)},
            data={"overwrite": "false"},
        )
        r.raise_for_status()
        j = r.json()
        sub = j.get("subfolder") or ""
        return f"{sub}/{j['name']}" if sub else j["name"]

    async def interrupt(self):
        await self.http.post("/interrupt")

    async def delete_queued(self, prompt_ids: list[str]):
        await self.http.post("/queue", json={"delete": prompt_ids})

    async def free(self):
        await self.http.post("/free", json={"unload_models": True, "free_memory": True})

    async def listen(self, on_event: Callable[[dict], Awaitable[None]]):
        """웹소켓 이벤트를 계속 받는다. 끊기면 3초 뒤 재연결."""
        connected = False
        while True:
            try:
                async with websockets.connect(self.ws_url, max_size=None, ping_interval=20) as ws:
                    connected = True
                    log.info("ComfyUI 웹소켓 연결됨")
                    await on_event({"type": "_connected"})
                    async for msg in ws:
                        if isinstance(msg, (bytes, bytearray)):
                            continue  # 미리보기 이미지 바이너리
                        try:
                            data = json.loads(msg)
                        except ValueError:
                            continue
                        await on_event(data)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # 연결 실패/끊김
                if connected:
                    log.info("ComfyUI 웹소켓 끊김: %s", e)
                    connected = False
                    await on_event({"type": "_disconnected"})
            await asyncio.sleep(1.5)


_last_wake = float("-inf")  # 마지막으로 쓰려고(생성, LLM 등) PC를 깨운 시각


def mark_wake():
    """바로 쓸 일이 있어서 PC를 깨운다고 표시 (이렇게 켜진 PC에는 기본 게임 모드를 걸지 않아요)"""
    global _last_wake
    _last_wake = time.monotonic()


def take_wake(seconds: float) -> bool:
    """최근에 쓰려고 깨운 것인지. 전원 버튼이나 깨우기 버튼으로 그냥 켠 것과 구분할 때 써요
    한 번 물으면 지워져요: 깨운 PC를 곧바로 재부팅하면 그 부팅은 요청으로 켠 게 아니니까"""
    global _last_wake
    woke = time.monotonic() - _last_wake < seconds
    _last_wake = float("-inf")
    return woke


def send_magic_packet(mac_hex: str, broadcast: str = "255.255.255.255", port: int = 9, mark: bool = True):
    """Wake-on-LAN 매직 패킷: FF×6 + MAC×16
    mark: 쓰려고 깨우는 것으로 표시 (확장이 직접 부를 때의 기본값. 예: LLM을 켜려고 깨우기)"""
    if mark:
        mark_wake()
    payload = b"\xff" * 6 + bytes.fromhex(mac_hex) * 16
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for p in (port, 7):
            s.sendto(payload, (broadcast, p))


class ComfyProcess:
    """ComfyUI가 꺼져 있을 때 켜는 방법: launch_cmd(같은 PC에서 직접 실행) 또는 wol_mac(다른 PC를 WOL로 깨움)"""

    def __init__(self, client: ComfyClient, cmd: list[str], cwd: str, log_dir: Path,
                 wol_mac: str = "", wol_broadcast: str = "255.255.255.255", wake_timeout: int = 180):
        self.client = client
        self.cmd = cmd
        self.cwd = cwd or None
        self.log_path = log_dir / "comfyui.log"
        self.proc: subprocess.Popen | None = None
        self._lock = asyncio.Lock()
        self.wol_mac, self.wol_broadcast, self.wake_timeout = wol_mac, wol_broadcast, wake_timeout
        self.waking = False
        self.on_change = None  # 깨우기 시작/끝을 화면에 알리는 콜백
        self.hide_console = False  # True 면 창 없이 켜고 출력은 comfyui.log 로

    @property
    def configured(self) -> bool:
        return bool(self.cmd or self.wol_mac)

    async def _notify(self):
        if self.on_change:
            try:
                await self.on_change()
            except Exception:
                log.exception("상태 알림 실패")

    async def wake(self):
        """매직 패킷을 보내고 ComfyUI가 응답할 때까지 기다림 (10초마다 다시 보냄)"""
        self.waking = True
        await self._notify()
        try:
            log.info("AI서버 깨우기: %s → %s", self.wol_mac, self.wol_broadcast)
            deadline = time.monotonic() + self.wake_timeout
            next_send = 0.0
            while time.monotonic() < deadline:
                if time.monotonic() >= next_send:
                    try:
                        send_magic_packet(self.wol_mac, self.wol_broadcast, mark=False)  # 표시는 생성 쪽에서
                    except OSError as e:
                        log.warning("매직 패킷 전송 실패: %s", e)
                    next_send = time.monotonic() + 10
                if await self.client.ping():
                    log.info("AI서버 깨어남, ComfyUI 응답 확인")
                    return
                await asyncio.sleep(2)
            raise ComfyError("AI서버를 깨웠는데 ComfyUI가 응답하지 않아요 (PC가 켜졌는지, ComfyUI가 실행 중인지 확인)")
        finally:
            self.waking = False
            await self._notify()

    @property
    def owned(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    async def start(self, timeout: float = 180):
        async with self._lock:
            if await self.client.ping():
                return
            if not self.cmd and self.wol_mac:
                return await self.wake()
            if not self.cmd:
                raise ComfyError("ComfyUI가 꺼져 있어요 (config.toml의 launch_cmd·wol_mac이 비어 있어서 자동 실행 불가)")
            if not self.owned:
                log.info("ComfyUI 실행%s: %s", " (창 숨김)" if self.hide_console else "", " ".join(self.cmd))
                if self.hide_console or os.name != "nt":
                    self.log_path.parent.mkdir(parents=True, exist_ok=True)
                    logf = open(self.log_path, "ab")
                    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
                    self.proc = subprocess.Popen(
                        self.cmd, cwd=self.cwd, stdout=logf, stderr=subprocess.STDOUT, creationflags=flags
                    )
                else:  # 자기 콘솔창에 띄워서 켜져 있는 게 보이게 (창을 닫으면 ComfyUI도 꺼져요)
                    self.proc = subprocess.Popen(self.cmd, cwd=self.cwd, creationflags=0x00000010)  # CREATE_NEW_CONSOLE
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if await self.client.ping():
                    log.info("ComfyUI 준비 완료")
                    return
                if self.proc and self.proc.poll() is not None:
                    where = f"{self.log_path} 를" if self.hide_console else "ComfyUI 창의 메시지를"
                    raise ComfyError(f"ComfyUI가 바로 종료됐어요. {where} 확인하세요")
                await asyncio.sleep(2)
            raise ComfyError("ComfyUI가 제한 시간 안에 켜지지 않았어요")

    async def stop(self):
        async with self._lock:
            if self.proc and self.proc.poll() is None:
                log.info("ComfyUI 종료")
                self.proc.terminate()
                for _ in range(40):
                    if self.proc.poll() is not None:
                        break
                    await asyncio.sleep(0.5)
                else:
                    self.proc.kill()
            self.proc = None
