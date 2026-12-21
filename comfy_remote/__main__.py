"""python -m comfy_remote  (설정은 지금 폴더의 config.toml, 또는 COMFY_REMOTE_HOME)

config.toml 이 없으면 처음 설정 화면을 브라우저로 열어요. --no-browser 로 끌 수 있어요.
--port 8199 처럼 주면 config.toml 의 포트 대신 그 포트로 띄워요.
"""
import sys
import threading
import webbrowser

import uvicorn

from .app import create_app, setup_logging
from .config import Config, load_config


def run(cfg: Config, app) -> bool:
    """확장 기능을 붙인 앱도 이걸로 띄우면 돼요. 설정 저장으로 다시 켜야 하면 True 를 돌려줘요"""
    if sys.stdout is None or sys.stderr is None:  # pythonw(창 없이 실행)일 때는 로그를 파일로
        cfg.log_dir.mkdir(parents=True, exist_ok=True)
        f = open(cfg.log_dir / "app.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = f
    server = uvicorn.Server(uvicorn.Config(app, host=cfg.host, port=cfg.port, log_level="info", access_log=False))
    app.state.server = server
    server.run()
    code = getattr(app.state, "exit_code", 0)
    if code:  # 앱 안 업데이트: 시작 bat 이 이 코드를 보고 새 버전으로 바꿔 끼워요
        sys.exit(code)
    return bool(getattr(app.state, "restart", False))


def open_later(url: str, delay: float = 1.5):
    t = threading.Timer(delay, lambda: webbrowser.open(url))
    t.daemon = True
    t.start()


def main() -> None:
    setup_logging()
    first = True
    while True:
        cfg = load_config()
        if "--port" in sys.argv:
            cfg.port = int(sys.argv[sys.argv.index("--port") + 1])
        if first and "--no-browser" not in sys.argv and (not cfg.exists or cfg.open_browser):
            open_later(f"http://127.0.0.1:{cfg.port}/" + ("" if cfg.exists else "setup.html"))
        first = False
        if not run(cfg, create_app(cfg)):
            break


if __name__ == "__main__":
    main()
