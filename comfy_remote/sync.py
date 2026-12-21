"""지난 결과의 원본을 사본 폴더(store_dir)로 한 번에 받아오기

  python -m comfy_remote.sync                 # 빠진 것만 받기
  python -m comfy_remote.sync --dry-run       # 몇 개가 빠졌는지만 보기
  python -m comfy_remote.sync --fix-paths     # 예전 버전이 리눅스에서 만든 'a\\b\\c' 이름 폴더를 a/b/c 로 옮기기
                                              # (--dry-run 과 같이 쓰면 옮길 개수만 봐요)

백엔드가 돌고 있어도 같이 실행해도 돼요. 받기는 ComfyUI(AI서버)가 켜져 있어야 해요.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

import httpx

from .comfy import ComfyClient
from .config import load_config
from .db import DB


def _norm(sub: str) -> str:
    return (sub or "").replace("\\", "/")


def fix_paths(base: Path, dry: bool) -> int:
    """store_dir 바로 아래의 '\\' 가 들어간 폴더 이름을 진짜 하위 폴더로 옮김"""
    if os.name == "nt":
        print("Windows에서는 이 문제가 생기지 않아요.")
        return 0
    moved = skipped = 0
    for d in sorted(p for p in base.iterdir() if p.is_dir() and "\\" in p.name):
        target = base.joinpath(*[x for x in d.name.split("\\") if x])
        for f in sorted(d.rglob("*")):
            if not f.is_file():
                continue
            dest = target / f.relative_to(d)
            if dest.exists():
                skipped += 1
                continue
            moved += 1
            if not dry:
                dest.parent.mkdir(parents=True, exist_ok=True)
                os.replace(f, dest)
        if not dry:
            for sub in sorted((p for p in d.rglob("*") if p.is_dir()), reverse=True):
                try:
                    sub.rmdir()
                except OSError:
                    pass
            try:
                d.rmdir()
            except OSError:
                print(f"  남은 파일이 있어서 지우지 않음: {d.name}")
    print(f"{'옮길' if dry else '옮김'} {moved}개, 이미 같은 자리에 있어서 건너뜀 {skipped}개")
    return 0


async def main(dry: bool, fix: bool) -> int:
    cfg = load_config()
    if not cfg.store_dir:
        print("config.toml [paths] store_dir 가 비어 있어요. 사본 보관 폴더를 먼저 정하세요.")
        return 1
    base = cfg.store_dir.resolve()
    if fix:
        return fix_paths(base, dry)

    db = DB(cfg.db_path)
    comfy = ComfyClient(cfg.comfy_url)
    todo = []
    for job in db.all_done():
        for im in job.images:
            dest = (base / _norm(im.get("subfolder", "")) / im["filename"]).resolve()
            legacy = (base / (im.get("subfolder") or "") / im["filename"]).resolve()
            have = any(p.is_file() and p.stat().st_size > 0 for p in {dest, legacy})
            if dest.is_relative_to(base) and not have:
                todo.append((im, dest))
    print(f"사본이 없는 원본: {len(todo)}개 → {base}")
    if dry or not todo:
        await comfy.close()
        return 0
    if not await comfy.ping():
        print("ComfyUI에 연결할 수 없어요. AI서버와 ComfyUI가 켜져 있는지 확인하세요.")
        await comfy.close()
        return 1

    copied = gone = failed = 0
    size = 0
    for i, (im, dest) in enumerate(todo, 1):
        try:
            data = await comfy.view(im["filename"], im.get("subfolder", ""), im.get("type", "output"))
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                gone += 1  # AI서버에서도 지워진 파일
            else:
                failed += 1
            continue
        except Exception:
            failed += 1
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        tmp.write_bytes(data)
        os.replace(tmp, dest)
        copied += 1
        size += len(data)
        if i % 20 == 0 or i == len(todo):
            print(f"  {i}/{len(todo)}  받음 {copied}  ({size / 1024**2:.0f} MB)")
    await comfy.close()
    print(f"끝: 받음 {copied}, AI서버에도 없음 {gone}, 실패 {failed}")
    return 0 if not failed else 2


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="실제로 하지 않고 개수만 확인")
    ap.add_argument("--fix-paths", action="store_true", help="예전 '\\' 이름 폴더를 하위 폴더로 옮기기")
    a = ap.parse_args()
    sys.exit(asyncio.run(main(a.dry_run, a.fix_paths)))
