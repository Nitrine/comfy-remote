"""새 버전 확인 (GitHub Releases). 알려주기만 하고 설치는 하지 않아요"""
from __future__ import annotations

import logging
import os
import re

import httpx

log = logging.getLogger("update")

# 테스트용으로 바꿀 수 있어요 (가짜 릴리스 서버)
API = os.environ.get("COMFY_REMOTE_UPDATE_API", "https://api.github.com").rstrip("/")


def parse_version(v: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", v.split("-")[0].split("+")[0])
    return tuple(int(x) for x in nums[:3]) or (0,)


async def check_latest(repo: str, current: str, quiet: bool = True) -> dict | None:
    """quiet=True: 더 새 릴리스가 있으면 {"version", "url"} 아니면 None (켤 때 자동 확인용)
    quiet=False: {"latest", "update"} 또는 {"error"} (관리 탭의 "업데이트 확인" 버튼용)"""
    try:
        async with httpx.AsyncClient(timeout=8, headers={"Accept": "application/vnd.github+json",
                                                         "User-Agent": "comfy-remote"}) as c:
            r = await c.get(f"{API}/repos/{repo}/releases/latest")
            if r.status_code != 200:
                return None if quiet else {"error": f"GitHub 응답 {r.status_code}"}
            d = r.json()
    except Exception as e:
        log.info("새 버전 확인 실패: %s", e)
        return None if quiet else {"error": "인터넷 연결을 확인해 주세요"}
    tag = str(d.get("tag_name", ""))
    upd = None
    if parse_version(tag) > parse_version(current):
        log.info("새 버전이 있어요: %s (지금 %s)", tag, current)
        upd = {"version": tag.lstrip("v"), "url": d.get("html_url", f"https://github.com/{repo}/releases")}
    return upd if quiet else {"latest": tag.lstrip("v"), "update": upd}
