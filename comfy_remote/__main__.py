"""python -m comfy_remote  (설정은 지금 폴더의 config.toml, 또는 COMFY_REMOTE_HOME)"""
import sys

import uvicorn

from .app import create_app, setup_logging
from .config import Config, load_config


def run(cfg: Config, app) -> None:
    """확장 기능을 붙인 앱도 이걸로 띄우면 돼요"""
    if sys.stdout is None or sys.stderr is None:  # pythonw(창 없이 실행)일 때는 로그를 파일로
        cfg.log_dir.mkdir(parents=True, exist_ok=True)
        f = open(cfg.log_dir / "app.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = f
    uvicorn.run(app, host=cfg.host, port=cfg.port, log_level="info", access_log=False)


def main() -> None:
    setup_logging()
    cfg = load_config()
    run(cfg, create_app(cfg))


if __name__ == "__main__":
    main()
