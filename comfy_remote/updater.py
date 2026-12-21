"""포터블(zip) 판의 앱 안 업데이트.

흐름: 새 zip 받기 → 체크섬 확인 → update/new 에 풀기 → 검사 → 종료코드 75로 끝내기.
실행 중인 python 폴더는 Windows가 잠그고 있어서 직접 바꿀 수 없어요. 그래서 바꿔 끼우기는
"Comfy Remote 시작.bat" 이 종료코드 75를 보고 update/apply.cmd 로 해요.
config.toml, data, workflows 는 건드리지 않고, 예전 python 폴더는 python.old 로 남겨서
새 버전이 켜지지 않으면 되돌려요.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import shutil
import sys
import zipfile
from pathlib import Path

import httpx

from .config import PACKAGE_DIR
from .update import API

log = logging.getLogger("updater")

EXIT_CODE = 75  # 시작 bat 과 맞춰야 해요
ASSET_PREFIX = "ComfyRemote-"
ASSET_SUFFIX = "-win64.zip"


def portable_root(home: Path) -> Path | None:
    """zip 으로 받은 판이면 그 폴더 (home/python/python.exe 로 실행 중일 때)"""
    py = home / "python" / "python.exe"
    try:
        if py.exists() and Path(sys.executable).resolve() == py.resolve():
            return home
    except OSError:
        pass
    return None


class Updater:
    def __init__(self, core):
        self.core = core
        self.state: dict = {"phase": "idle"}  # idle | download | verify | extract | ready | error
        self.task: asyncio.Task | None = None

    @property
    def root(self) -> Path | None:
        return portable_root(self.core.cfg.home)

    def status(self) -> dict:
        return {**self.state, "portable": self.root is not None}

    def start(self, repo: str, current: str) -> dict:
        if not self.root:
            raise RuntimeError("zip으로 설치한 Comfy Remote에서만 앱 안에서 업데이트할 수 있어요")
        if self.task and not self.task.done():
            return self.status()
        self.state = {"phase": "download", "done": 0, "total": 0}
        self.task = asyncio.create_task(self._run(repo, current))
        return self.status()

    async def _run(self, repo: str, current: str):
        root = self.root
        work = root / "update"
        try:
            asset, version = await self._find_asset(repo)
            from .update import parse_version
            if parse_version(version) <= parse_version(current):
                raise RuntimeError("이미 최신 버전이에요")
            if work.exists():
                shutil.rmtree(work, ignore_errors=True)
            work.mkdir(parents=True)
            zpath = work / asset["name"]
            await self._download(asset["browser_download_url"], zpath, int(asset.get("size") or 0))

            self.state = {"phase": "verify", "version": version}
            digest = str(asset.get("digest") or "")
            if digest.startswith("sha256:"):
                got = await asyncio.to_thread(_sha256, zpath)
                if got != digest.split(":", 1)[1].lower():
                    raise RuntimeError("받은 파일이 손상됐어요. 다시 시도해 주세요")

            self.state = {"phase": "extract", "version": version}
            new_top = await asyncio.to_thread(_extract, zpath, work / "new")
            zpath.unlink(missing_ok=True)

            apply = new_top / "python" / "Lib" / "site-packages" / "comfy_remote" / "apply_update.cmd"
            if not apply.exists():  # 새 판에 없으면 지금 판의 것을 써요
                apply = PACKAGE_DIR / "apply_update.cmd"
            shutil.copy2(apply, work / "apply.cmd")
            (work / "ready").write_text(str(new_top), encoding="utf-8")
            self.state = {"phase": "ready", "version": version}
            log.info("업데이트 %s 준비 완료. 다시 켜면서 바꿔 끼워요", version)
            asyncio.get_running_loop().call_later(1.5, self._exit_for_update)
        except Exception as e:
            log.warning("업데이트 실패: %s", e)
            self.state = {"phase": "error", "error": str(e) or e.__class__.__name__}
            shutil.rmtree(work, ignore_errors=True)

    async def _find_asset(self, repo: str) -> tuple[dict, str]:
        async with httpx.AsyncClient(timeout=15, headers={"Accept": "application/vnd.github+json",
                                                          "User-Agent": "comfy-remote"}) as c:
            r = await c.get(f"{API}/repos/{repo}/releases/latest")
        if r.status_code != 200:
            raise RuntimeError(f"새 버전 정보를 받지 못했어요 (GitHub 응답 {r.status_code})")
        d = r.json()
        for a in d.get("assets", []):
            n = a.get("name", "")
            if n.startswith(ASSET_PREFIX) and n.endswith(ASSET_SUFFIX):
                return a, str(d.get("tag_name", "")).lstrip("v")
        raise RuntimeError("새 버전에 Windows용 zip이 없어요")

    async def _download(self, url: str, dest: Path, size: int):
        self.state = {"phase": "download", "done": 0, "total": size}
        async with httpx.AsyncClient(timeout=httpx.Timeout(30, read=60), follow_redirects=True,
                                     headers={"User-Agent": "comfy-remote"}) as c:
            async with c.stream("GET", url) as r:
                r.raise_for_status()
                total = int(r.headers.get("content-length") or size or 0)
                done = 0
                with open(dest, "wb") as f:
                    async for chunk in r.aiter_bytes(1 << 16):
                        f.write(chunk)
                        done += len(chunk)
                        self.state = {"phase": "download", "done": done, "total": total}
        if size and dest.stat().st_size != size:
            raise RuntimeError("다운로드가 중간에 끊겼어요. 다시 시도해 주세요")

    def _exit_for_update(self):
        app = self.core.app
        app.state.exit_code = EXIT_CODE
        server = getattr(app.state, "server", None)
        if server:
            server.should_exit = True


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _extract(zpath: Path, dest: Path) -> Path:
    with zipfile.ZipFile(zpath) as z:
        bad = z.testzip()
        if bad:
            raise RuntimeError(f"zip 안의 파일이 손상됐어요: {bad}")
        base = dest.resolve()
        for n in z.namelist():  # zip 밖으로 나가는 경로 막기
            if not (base / n).resolve().is_relative_to(base):
                raise RuntimeError("zip 구조가 이상해요")
        z.extractall(dest)
    tops = [p for p in dest.iterdir() if p.is_dir()]
    top = tops[0] if len(tops) == 1 else dest
    need = [top / "python" / "python.exe", top / "python" / "Lib" / "site-packages" / "comfy_remote" / "__init__.py"]
    if not all(p.exists() for p in need):
        raise RuntimeError("새 버전 zip에 필요한 파일이 없어요")
    return top
