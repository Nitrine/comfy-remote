"""처음 설정 마법사: ComfyUI 찾기, 갤러리·워크플로·접속 설정, config.toml 저장

화면은 static/setup.html. API는 이 PC(127.0.0.1)에서 열 때만 받아요.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import secrets
import shutil
import socket
import subprocess
import time
import uuid
from pathlib import Path

import httpx
from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel

from . import __version__
from .auth import COOKIE, check_password, cookie_token, hash_password, is_local
from .config import PACKAGE_DIR, STATIC_DIR
from .db import Job
from .inspect import add_workflow_file

log = logging.getLogger("setup")

TEMPLATES = PACKAGE_DIR / "templates"
CANDIDATE_URLS = ["http://127.0.0.1:8188", "http://127.0.0.1:8000"]
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
IMPORT_WORKFLOW = "imported"  # 예전 그림을 불러온 기록의 워크플로 이름
# 모델을 읽는 노드 → (입력 이름, ComfyUI 모델 폴더)
MODEL_LOADERS = {
    "CheckpointLoaderSimple": ("ckpt_name", "checkpoints"),
    "UNETLoader": ("unet_name", "diffusion_models"),
    "CLIPLoader": ("clip_name", "text_encoders"),
    "VAELoader": ("vae_name", "vae"),
    "UpscaleModelLoader": ("model_name", "upscale_models"),
    "LoraLoader": ("lora_name", "loras"),
}


# ---------- ComfyUI 찾기 ----------
def _gpu_name(dev: dict) -> str:
    name = dev.get("name", "")
    name = re.sub(r"^\w+:\d+\s+", "", name).split(" : ")[0]
    return name.replace("NVIDIA GeForce ", "").replace("NVIDIA ", "").strip()


def _arg(argv: list[str], flag: str) -> str:
    for i, a in enumerate(argv):
        if a == flag and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(flag + "="):
            return a.split("=", 1)[1]
    return ""


async def probe(url: str, timeout: float = 2.5) -> dict:
    """ComfyUI 한 곳에 물어보기. 응답이 없으면 ok=False"""
    url = url.strip().rstrip("/")
    if url and "://" not in url:
        url = "http://" + url
    out: dict = {"url": url, "ok": False}
    try:
        async with httpx.AsyncClient(base_url=url, timeout=timeout) as c:
            t = time.perf_counter()
            r = await c.get("/system_stats")
            out["ms"] = round((time.perf_counter() - t) * 1000)
            r.raise_for_status()
            d = r.json()
            sysd, devs = d.get("system", {}), d.get("devices", [])
            argv = [str(a) for a in sysd.get("argv", [])]
            env = str(sysd.get("deploy_environment", ""))
            out.update(
                ok=True,
                version=sysd.get("comfyui_version", ""),
                python=str(sysd.get("python_version", "")).split(" ")[0],
                kind="desktop" if "desktop" in env else "portable" if sysd.get("embedded_python") else "other",
                gpu=_gpu_name(devs[0]) if devs else "",
                vram_gb=round(devs[0].get("vram_total", 0) / 1024 ** 3) if devs else 0,
            )
            root = ""
            try:
                fp = (await c.get("/internal/folder_paths")).json()
                for p in fp.get("checkpoints", []):
                    pp = Path(p)
                    if pp.name == "checkpoints" and pp.parent.name == "models":
                        root = str(pp.parent.parent)
                        break
            except Exception:
                pass
            base = _arg(argv, "--base-directory")
            output = _arg(argv, "--output-directory") or (
                str(Path(base) / "output") if base else str(Path(root) / "output") if root else "")
            out["root"] = root
            out["output_dir"] = output
            out["output_exists"] = bool(output) and Path(output).is_dir()
            try:
                out["checkpoints"] = (await c.get("/models/checkpoints")).json()
            except Exception:
                out["checkpoints"] = []
    except Exception as e:
        out["error"] = type(e).__name__
    return out


async def model_lists(url: str, folders: set[str]) -> dict[str, list[str]]:
    res: dict[str, list[str]] = {}
    async with httpx.AsyncClient(base_url=url.rstrip("/"), timeout=5) as c:
        for f in folders:
            try:
                res[f] = (await c.get(f"/models/{f}")).json()
            except Exception:
                res[f] = []
    return res


def required_models(graph: dict) -> list[tuple[str, str]]:
    out = []
    for n in graph.values():
        spec = MODEL_LOADERS.get(n.get("class_type", ""))
        if spec and isinstance(n.get("inputs", {}).get(spec[0]), str):
            out.append((spec[1], n["inputs"][spec[0]]))
    return out


def _windows_processes() -> list[dict]:
    if os.name != "nt":
        return []
    cmd = ("Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'comfy|python' } | "
           "Select-Object Name,ExecutablePath,CommandLine | ConvertTo-Json -Compress")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, timeout=15,
                           creationflags=0x08000000)
        d = json.loads(r.stdout.decode("utf-8", "replace") or "[]")
        return d if isinstance(d, list) else [d]
    except Exception:
        return []


def find_launchers(root: str = "") -> list[dict]:
    """ComfyUI를 켜는 파일 후보: 데스크톱 앱 exe, 포터블 run_*.bat"""
    found: dict[str, dict] = {}

    def add(path: Path, label: str):
        if path.is_file():
            found.setdefault(str(path).lower(), {"path": str(path), "label": label})

    for p in _windows_processes():
        exe, name = p.get("ExecutablePath") or "", (p.get("Name") or "").lower()
        if exe and ("comfy desktop" in name or name == "comfyui.exe"):
            add(Path(exe), "데스크톱 앱 (실행 중)")
        cl = p.get("CommandLine") or ""
        m = re.search(r'([A-Za-z]:\\[^"]*?)\\main\.py', cl)
        if m and not root:
            root = m.group(1)
    if root:
        r = Path(root)
        for d in (r.parent, r):
            for bat in sorted(d.glob("run_*.bat")):
                add(bat, "포터블")
    la = os.environ.get("LOCALAPPDATA", "")
    if la:
        for rel in (r"Programs\@comfyorgcomfyui-electron\ComfyUI.exe", r"Programs\ComfyUI\ComfyUI.exe",
                    r"Programs\Comfy Desktop\Comfy Desktop.exe"):
            add(Path(la) / rel, "데스크톱 앱")
    return list(found.values())


def launch_cmd_for(path: str) -> tuple[list[str], str]:
    p = Path(path)
    if p.suffix.lower() == ".lnk":  # 바로가기는 Windows 'start' 로 열어요
        return ["cmd", "/c", "start", "", str(p)], str(p.parent)
    return [str(p)], str(p.parent)


def local_ip() -> str:
    """같은 와이파이의 폰이 쓸 이 PC 주소 (실제로 패킷을 보내지는 않음)"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.254.254.254", 1))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


# ---------- 갤러리 ----------
def iter_images(base: Path, limit: int = 200_000):
    n = 0
    for dirpath, dirnames, files in os.walk(base):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for f in files:
            if Path(f).suffix.lower() in IMAGE_EXT:
                yield Path(dirpath) / f
                n += 1
                if n >= limit:
                    return


def _prompt_from_png(p: Path) -> str:
    """ComfyUI가 PNG에 넣어 둔 그래프에서 긍정 프롬프트 찾기 (검색용, 없으면 빈 문자열)"""
    if p.suffix.lower() != ".png":
        return ""
    try:
        from PIL import Image
        with Image.open(p) as im:
            raw = im.info.get("prompt")
        g = json.loads(raw) if raw else None
        if not isinstance(g, dict):
            return ""
        for n in g.values():
            pos = n.get("inputs", {}).get("positive") if isinstance(n, dict) else None
            if isinstance(pos, list) and str(pos[0]) in g:
                for _ in range(4):  # 문자열 노드를 몇 단계 거슬러 올라감
                    src = g[str(pos[0])]["inputs"]
                    t = src.get("text", src.get("value"))
                    if isinstance(t, str):
                        return t.strip()[:2000]
                    if isinstance(t, list) and str(t[0]) in g:
                        pos = t
                    else:
                        break
    except Exception:
        pass
    return ""


def import_outputs(db, output_dir: str) -> int:
    """output 폴더의 예전 그림을 갤러리 기록으로 추가 (이미 있는 건 건너뜀). 파일은 건드리지 않아요"""
    base = Path(output_dir)
    if not base.is_dir():
        return 0
    have = {(im.get("subfolder", "").replace("\\", "/"), im["filename"]) for j in db.all_done() for im in j.images}
    added, batch = 0, []
    for p in iter_images(base):
        sub = p.parent.relative_to(base).as_posix()
        sub = "" if sub == "." else sub
        if (sub, p.name) in have:
            continue
        t = p.stat().st_mtime
        jid = uuid.uuid4().hex[:12]
        batch.append(Job(id=jid, group=jid, workflow=IMPORT_WORKFLOW, source="import",
                         params={"prompt": _prompt_from_png(p), "imported": True}, status="done", stage="완료",
                         images=[{"filename": p.name, "subfolder": sub, "type": "output"}],
                         created=t, finished=t, updated=t))
        if len(batch) >= 500:
            db.save_many(batch)
            added += len(batch)
            batch = []
    if batch:
        db.save_many(batch)
        added += len(batch)
    return added


# ---------- config.toml 쓰기 ----------
def _toml_value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_toml_value(x) for x in v) + "]"
    return json.dumps(str(v), ensure_ascii=False)


def dump_toml(d: dict) -> str:
    lines: list[str] = []

    def section(name: str, tbl: dict):
        simple = {k: v for k, v in tbl.items() if not isinstance(v, dict)}
        subs = {k: v for k, v in tbl.items() if isinstance(v, dict)}
        if name and (simple or not subs):
            lines.append(f"\n[{name}]")
        for k, v in simple.items():
            key = k if re.fullmatch(r"[A-Za-z0-9_-]+", k) else json.dumps(k, ensure_ascii=False)
            lines.append(f"{key} = {_toml_value(v)}")
        for k, v in subs.items():
            key = k if re.fullmatch(r"[A-Za-z0-9_-]+", k) else json.dumps(k, ensure_ascii=False)
            section(f"{name}.{key}" if name else key, v)

    lines.append("# Comfy Remote 설정. 처음 설정 화면(/setup.html)에서 다시 바꿀 수 있어요.")
    section("", d)
    return "\n".join(lines).strip() + "\n"


class ConsoleReq(BaseModel):
    hide: bool


class PasswordReq(BaseModel):
    password: str


class FinishReq(BaseModel):
    lang: str = "ko"
    comfy_url: str
    output_dir: str = ""
    launch_on_start: bool = False
    launch_path: str = ""
    cache_dir: str = ""
    import_old: bool = False
    workflows: list[str] = []      # basic, edit
    checkpoint: str = ""
    lan: bool = False
    password: str = ""             # 비워 두면 예전 비밀번호 그대로
    check_updates: bool = True


class ProbeReq(BaseModel):
    url: str = ""


class LaunchReq(BaseModel):
    path: str


class LoginReq(BaseModel):
    password: str


def template_keys() -> list[str]:
    return sorted(p.name[:-len(".map.json")] for p in TEMPLATES.glob("*.map.json"))


def install_template(key: str, dest: Path, checkpoint: str = "") -> str:
    """패키지에 든 워크플로 견본을 workflows 폴더로 복사. 이미 같은 이름이 있으면 덮어쓰지 않음"""
    dest.mkdir(parents=True, exist_ok=True)
    g = json.loads((TEMPLATES / f"{key}.json").read_text(encoding="utf-8"))
    m = json.loads((TEMPLATES / f"{key}.map.json").read_text(encoding="utf-8"))
    if (dest / f"{key}.map.json").exists():
        return "kept"
    if checkpoint:
        for n in g.values():
            if n.get("class_type") == "CheckpointLoaderSimple":
                n["inputs"]["ckpt_name"] = checkpoint
    (dest / f"{key}.json").write_text(json.dumps(g, ensure_ascii=False, indent=2), encoding="utf-8")
    (dest / f"{key}.map.json").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
    return "installed"


def setup_router(core) -> APIRouter:
    r = APIRouter()
    cfg = core.cfg

    def local_only(request: Request):
        if not is_local(request.client.host if request.client else None):
            raise HTTPException(403, "설정은 Comfy Remote가 켜진 PC에서만 바꿀 수 있어요")

    # ---- 로그인 (폰 등 이 PC 밖에서 열 때) ----
    @r.get("/login", include_in_schema=False)
    async def login_page():
        return FileResponse(STATIC_DIR / "login.html", headers={"Cache-Control": "no-cache"})

    @r.post("/api/login")
    async def login(req: LoginReq):
        if not cfg.password_hash or not check_password(req.password, cfg.password_hash):
            await asyncio.sleep(1)  # 마구 넣어 보기 늦추기
            raise HTTPException(401, "비밀번호가 맞지 않아요")
        resp = JSONResponse({"ok": True})
        resp.set_cookie(COOKIE, cookie_token(cfg.secret, cfg.password_hash), max_age=365 * 86400,
                        httponly=True, samesite="lax")
        return resp

    # ---- 마법사 ----
    @r.get("/api/setup/status")
    async def status(request: Request):
        local = is_local(request.client.host if request.client else None)
        return {"needs_setup": not cfg.exists, "local": local, "version": __version__,
                "update": core.update_info}

    @r.get("/api/setup/info")
    async def info(request: Request):
        local_only(request)
        existing = sorted(p.name[:-len(".map.json")] for p in cfg.workflows_dir.glob("*.map.json")) \
            if cfg.workflows_dir.is_dir() else []
        return {
            "exists": cfg.exists, "lang": cfg.lang, "version": __version__,
            "comfy_url": cfg.comfy_url, "output_dir": cfg.output_dir,
            "launch_on_start": cfg.launch_on_start, "launch_path": cfg.launch_cmd[0] if cfg.launch_cmd else "",
            "cache_dir": str(cfg.cache_dir), "lan": cfg.host not in ("127.0.0.1", "localhost"),
            "has_password": bool(cfg.password_hash), "check_updates": cfg.check_updates,
            "port": cfg.port, "ip": local_ip(), "workflows": existing,
            "templates": {k: json.loads((TEMPLATES / f"{k}.map.json").read_text(encoding="utf-8"))["name"]
                          for k in template_keys()},
        }

    @r.post("/api/setup/probe")
    async def do_probe(req: ProbeReq, request: Request):
        local_only(request)
        urls = [req.url] if req.url.strip() else list(dict.fromkeys([cfg.comfy_url, *CANDIDATE_URLS]))
        results = await asyncio.gather(*(probe(u) for u in urls))
        root = next((x.get("root", "") for x in results if x.get("ok")), "")
        launchers = await asyncio.to_thread(find_launchers, root)
        return {"results": results, "launchers": launchers}

    @r.post("/api/setup/launch")
    async def launch(req: LaunchReq, request: Request):
        """자동 실행 파일을 지금 한 번 켜 보고, ComfyUI가 응답할 때까지 기다림"""
        local_only(request)
        p = Path(req.path)
        if not p.is_file() or p.suffix.lower() not in (".exe", ".bat", ".cmd", ".lnk"):
            raise HTTPException(400, "실행 파일(.exe, .bat)을 찾을 수 없어요")
        cmd, cwd = launch_cmd_for(req.path)
        subprocess.Popen(cmd, cwd=cwd, creationflags=0x00000010 if os.name == "nt" else 0)  # 새 콘솔 창
        deadline = time.monotonic() + 150
        while time.monotonic() < deadline:
            for u in CANDIDATE_URLS:
                res = await probe(u, timeout=1.5)
                if res["ok"]:
                    return {"ok": True, "result": res}
            await asyncio.sleep(2)
        return {"ok": False}

    @r.get("/api/setup/gallery")
    async def gallery_info(request: Request, output_dir: str = ""):
        local_only(request)
        d = Path(output_dir) if output_dir else None
        if not d or not d.is_dir():
            return {"exists": False, "count": 0}

        def count():
            n = 0
            for _ in iter_images(d, 100_000):
                n += 1
            return n

        n = await asyncio.to_thread(count)
        return {"exists": True, "count": n, "already": core.db.count_images_since(0)}

    @r.get("/api/setup/models")
    async def models(request: Request, url: str):
        """견본 워크플로마다 필요한 모델이 ComfyUI에 있는지"""
        local_only(request)
        out = {}
        need = {k: required_models(json.loads((TEMPLATES / f"{k}.json").read_text(encoding="utf-8")))
                for k in template_keys()}
        lists = await model_lists(url, {f for v in need.values() for f, _ in v})
        for k, v in need.items():
            if k == "basic":  # 체크포인트는 고를 수 있어서 하나라도 있으면 됨
                out[k] = {"missing": [] if lists.get("checkpoints") else ["checkpoints/*.safetensors"]}
            else:
                out[k] = {"missing": [f"{f}/{n}" for f, n in v if n not in lists.get(f, [])]}
        return out

    @r.post("/api/setup/upload-workflow")
    async def upload_workflow(request: Request, file: UploadFile = File(...)):
        local_only(request)
        try:
            key, m = add_workflow_file(cfg.workflows_dir, file.filename or "workflow", await file.read())
        except ValueError as e:
            raise HTTPException(422, str(e))
        core.registry.reload()
        wf = core.registry.get(key)
        return {"key": key, "name": m["name"], "kind": m["kind"], "inputs": sorted(m["inputs"]),
                "problems": wf.problems if wf else ["불러오지 못했어요"]}

    @r.get("/api/setup/qr")
    async def qr(text: str):
        import segno
        import io
        buf = io.BytesIO()
        segno.make(text[:300], error="m").save(buf, kind="svg", scale=4, border=2, dark="#0F1115", light="#FFFFFF")
        return Response(buf.getvalue(), media_type="image/svg+xml")

    @r.post("/api/setup/console")
    async def set_console(req: ConsoleReq, request: Request):
        """관리 탭: Comfy Remote가 켜는 ComfyUI 콘솔창을 숨길지 (다음에 켤 때부터)"""
        local_only(request)
        raw = json.loads(json.dumps(cfg.raw)) if cfg.raw else {}
        comfy = raw.setdefault("comfy", {})
        if req.hide:
            comfy["hide_console"] = True
        else:
            comfy.pop("hide_console", None)
        path = cfg.home / "config.toml"
        if path.exists():
            shutil.copy2(path, path.with_suffix(".toml.bak"))
        path.write_text(dump_toml(raw), encoding="utf-8")
        cfg.raw = raw
        cfg.hide_console = core.proc.hide_console = req.hide
        return {"ok": True, "hide_console": req.hide}

    @r.post("/api/setup/password")
    async def change_password(req: PasswordReq, request: Request):
        """관리 탭에서 폰 접속 비밀번호만 바꾸기 (다시 켜지 않아요. 폰은 새 비밀번호로 다시 로그인)"""
        local_only(request)
        if cfg.host in ("127.0.0.1", "localhost", "::1"):
            raise HTTPException(422, "폰 접속이 꺼져 있어요")
        if len(req.password) < 4:
            raise HTTPException(422, "비밀번호는 4글자 이상으로 해 주세요")
        raw = json.loads(json.dumps(cfg.raw)) if cfg.raw else {}
        server = raw.setdefault("server", {})
        server["password_hash"] = hash_password(req.password)
        server["secret"] = secrets.token_hex(24)
        path = cfg.home / "config.toml"
        if path.exists():
            shutil.copy2(path, path.with_suffix(".toml.bak"))
        path.write_text(dump_toml(raw), encoding="utf-8")
        cfg.raw = raw
        cfg.password_hash, cfg.secret = server["password_hash"], server["secret"]
        return {"ok": True}

    @r.post("/api/setup/finish")
    async def finish(req: FinishReq, request: Request):
        local_only(request)
        if req.lan and not (req.password or cfg.password_hash):
            raise HTTPException(422, "폰에서 접속하려면 비밀번호를 정해 주세요")
        if req.lan and req.password and len(req.password) < 4:
            raise HTTPException(422, "비밀번호는 4글자 이상으로 해 주세요")
        raw = json.loads(json.dumps(cfg.raw)) if cfg.raw else {}
        server, comfy, paths, app = (raw.setdefault(k, {}) for k in ("server", "comfy", "paths", "app"))
        server["host"] = "0.0.0.0" if req.lan else "127.0.0.1"
        server.setdefault("port", cfg.port)
        if req.lan and req.password:
            server["password_hash"] = hash_password(req.password)
            server["secret"] = secrets.token_hex(24)
        elif not req.lan:  # 이 PC에서만 열면 비밀번호가 필요 없어요
            server.pop("password_hash", None)
            server.pop("secret", None)
        comfy["url"] = req.comfy_url.strip().rstrip("/") or "http://127.0.0.1:8188"
        comfy["output_dir"] = req.output_dir.strip()
        if req.launch_path.strip():
            cmd, cwd = launch_cmd_for(req.launch_path.strip())
            comfy["launch_cmd"], comfy["launch_cwd"] = cmd, cwd
        elif not req.launch_on_start:
            comfy.setdefault("launch_cmd", [])
        comfy["launch_on_start"] = bool(req.launch_on_start and req.launch_path.strip())
        cache = req.cache_dir.strip()
        if cache and Path(cache) != cfg.home / "cache":
            paths["cache_dir"] = cache
        elif cache:
            paths.pop("cache_dir", None)
        app["lang"] = req.lang if req.lang in ("ko", "en") else "ko"
        app["check_updates"] = req.check_updates
        app["open_browser"] = True if not cfg.exists else app.get("open_browser", True)

        wf_result = {}
        for key in req.workflows:
            if key in template_keys():
                wf_result[key] = install_template(key, cfg.workflows_dir, req.checkpoint if key == "basic" else "")
            if key == "basic" and req.checkpoint and wf_result[key] == "kept":
                # 이미 있으면 체크포인트만 바꿔 줌
                p = cfg.workflows_dir / "basic.json"
                g = json.loads(p.read_text(encoding="utf-8"))
                for n in g.values():
                    if n.get("class_type") == "CheckpointLoaderSimple":
                        n["inputs"]["ckpt_name"] = req.checkpoint
                p.write_text(json.dumps(g, ensure_ascii=False, indent=2), encoding="utf-8")

        imported = 0
        if req.import_old and req.output_dir.strip():
            imported = await asyncio.to_thread(import_outputs, core.db, req.output_dir.strip())

        path = cfg.home / "config.toml"
        if path.exists():
            shutil.copy2(path, path.with_suffix(".toml.bak"))
        path.write_text(dump_toml(raw), encoding="utf-8")
        log.info("설정 저장: %s (불러온 예전 그림 %d장)", path, imported)
        core.request_restart()
        return {"ok": True, "imported": imported, "workflows": wf_result, "port": server["port"]}

    return r
