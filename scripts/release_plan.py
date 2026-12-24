"""release.yml 이 릴리스를 낼지 정하는 부분. GITHUB_OUTPUT 에 version, build, publish 를 적어요

- main 에 버전이 바뀐 커밋이 들어옴: 아직 없는 태그면 빌드하고 릴리스 (태그는 릴리스가 만들어질 때 같이 생겨요)
- v* 태그를 직접 올림: 그 태그로 릴리스
- 손으로 돌림(Run workflow): zip만. "릴리스도 내기"를 켜면 main 에서만 릴리스
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read_version() -> str:
    """세 곳의 버전이 어긋나면 멈춤 (파이 자동 배포가 같은 버전을 끝없이 다시 설치하지 않게)"""
    v = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", v):
        sys.exit(f"버전은 1.2.3 형식이어야 해요: {v}")
    init = (ROOT / "comfy_remote" / "__init__.py").read_text(encoding="utf-8")
    if f'__version__ = "{v}"' not in init:
        sys.exit(f"comfy_remote/__init__.py 의 버전이 pyproject.toml({v})과 달라요")
    if f"ComfyRemote-{v}-win64.zip" not in (ROOT / "docs" / "release-notes.md").read_text(encoding="utf-8"):
        sys.exit(f"docs/release-notes.md 가 {v} 용으로 고쳐지지 않았어요")
    return v


def remote_tag_exists(tag: str) -> bool:
    out = subprocess.run(["git", "ls-remote", "--tags", "origin", f"refs/tags/{tag}"], cwd=ROOT,
                         check=True, capture_output=True, text=True).stdout
    return bool(out.strip())


def plan(event: str, ref: str, want_release: bool, version: str, tag_exists) -> tuple[bool, bool]:
    """(zip을 만들지, 릴리스를 낼지)"""
    tag = f"v{version}"
    if ref.startswith("refs/tags/"):
        if ref != f"refs/tags/{tag}":
            sys.exit(f"pyproject 버전 {tag} 와 태그 {ref.removeprefix('refs/tags/')} 가 달라요")
        return True, True
    if event == "workflow_dispatch" and not want_release:
        return True, False
    if ref != "refs/heads/main":
        sys.exit("릴리스는 main 에서만 낼 수 있어요")
    if tag_exists(tag):
        if event == "workflow_dispatch":
            sys.exit(f"{tag} 태그가 이미 있어요. 버전을 올려 주세요")
        print(f"{tag} 는 이미 나갔어요. 할 일이 없어요")
        return False, False
    return True, True


def main():
    version = read_version()
    build, publish = plan(os.environ["GITHUB_EVENT_NAME"], os.environ["GITHUB_REF"],
                          os.environ.get("WANT_RELEASE") == "true", version, remote_tag_exists)
    lines = f"version={version}\nbuild={str(build).lower()}\npublish={str(publish).lower()}\n"
    print(lines)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.write(lines)


if __name__ == "__main__":
    main()
