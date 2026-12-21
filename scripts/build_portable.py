"""Windows 포터블 zip 만들기: 임베디드 파이썬 + 패키지 + 시작 파일

    python scripts/build_portable.py            # dist/ComfyRemote-<버전>-win64.zip
    python scripts/build_portable.py --py 3.13.17

GitHub Actions(release.yml)도 이걸 그대로 써요. 리눅스·맥에서도 만들 수는 있어요 (pip 이 win_amd64 휠을 받아요).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tomllib
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORTABLE = ROOT / "portable"   # zip 안에 그대로 들어갈 시작 파일·사용법


def run(*cmd):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], check=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--py", default="3.13.17", help="임베디드 파이썬 버전 (python.org 에 embed-amd64.zip 이 있는 것)")
    ap.add_argument("--out", default=str(ROOT / "dist"))
    ap.add_argument("--cache", default=str(ROOT / "build" / "cache"))
    a = ap.parse_args()

    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    name = f"ComfyRemote-{version}-win64"
    out, cache = Path(a.out), Path(a.cache)
    stage = ROOT / "build" / name
    shutil.rmtree(stage, ignore_errors=True)
    (stage / "python").mkdir(parents=True)
    cache.mkdir(parents=True, exist_ok=True)

    # 1) 임베디드 파이썬
    emb = cache / f"python-{a.py}-embed-amd64.zip"
    if not emb.exists():
        url = f"https://www.python.org/ftp/python/{a.py}/python-{a.py}-embed-amd64.zip"
        print("download", url, flush=True)
        urllib.request.urlretrieve(url, emb)
    with zipfile.ZipFile(emb) as z:
        z.extractall(stage / "python")
    pth = next((stage / "python").glob("python*._pth"))
    tag = pth.stem  # python313
    pth.write_text(f"{tag}.zip\n.\nLib\\site-packages\nimport site\n", encoding="ascii")

    # 2) 패키지 (이 레포 + 의존성) → python/Lib/site-packages
    wheels = ROOT / "build" / "wheel"
    for d in (wheels, ROOT / "build" / "lib", *(ROOT / "build").glob("bdist.*")):  # 예전 빌드 찌꺼기가 섞이지 않게
        shutil.rmtree(d, ignore_errors=True)
    run(sys.executable, "-m", "pip", "wheel", ROOT, "--no-deps", "-w", wheels, "-q")
    whl = next(wheels.glob("comfy_remote-*.whl"))
    major_minor = ".".join(a.py.split(".")[:2])
    run(sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check",
        "--target", stage / "python" / "Lib" / "site-packages",
        "--python-version", major_minor, "--platform", "win_amd64", "--implementation", "cp",
        "--only-binary=:all:", whl)

    # 3) 시작 파일·사용법·라이선스
    for f in PORTABLE.iterdir():
        if f.is_file():
            shutil.copy2(f, stage / f.name)
    for f in ("LICENSE", "config.example.toml"):
        if (ROOT / f).exists():
            shutil.copy2(ROOT / f, stage / f)
    (stage / "workflows").mkdir(exist_ok=True)
    shutil.copy2(ROOT / "workflows" / "README.txt", stage / "workflows" / "README.txt")

    # 4) zip (이름의 한글이 깨지지 않게 파이썬 zipfile 로)
    out.mkdir(parents=True, exist_ok=True)
    dest = out / f"{name}.zip"
    dest.unlink(missing_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(stage.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                z.write(p, Path(name) / p.relative_to(stage))
    print(f"\n{dest}  ({dest.stat().st_size / 1024 / 1024:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
