"""새 버전 확인 (GitHub Releases). 알려주기만 하고 설치는 하지 않아요"""
from __future__ import annotations

import logging
import re

import httpx

log = logging.getLogger("update")


def parse_version(v: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", v.split("-")[0].split("+")[0])
    return tuple(int(x) for x in nums[:3]) or (0,)


async def check_latest(repo: str, current: str) -> dict | None:
    """더 새 릴리스가 있으면 {"version", "url"} 아니면 None"""
    try:
        async with httpx.AsyncClient(timeout=8, headers={"Accept": "application/vnd.github+json",
                                                         "User-Agent": "comfy-remote"}) as c:
            r = await c.get(f"https://api.github.com/repos/{repo}/releases/latest")
            if r.status_code != 200:
                return None
            d = r.json()
    except Exception as e:
        log.info("새 버전 확인 실패: %s", e)
        return None
    tag = str(d.get("tag_name", ""))
    if parse_version(tag) > parse_version(current):
        log.info("새 버전이 있어요: %s (지금 %s)", tag, current)
        return {"version": tag.lstrip("v"), "url": d.get("html_url", f"https://github.com/{repo}/releases")}
    return None
