"""config.toml 읽기 (코어 설정만)

확장 기능은 자기 섹션을 `Config.raw` 에서 직접 읽어요. 코어는 모르는 섹션을 그냥 두고 넘어가요.
"""
from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
STATIC_DIR = PACKAGE_DIR / "static"


def default_home() -> Path:
    """설정·DB·캐시·워크플로가 놓이는 폴더. COMFY_REMOTE_HOME 이 있으면 그곳, 없으면 지금 폴더"""
    env = os.environ.get("COMFY_REMOTE_HOME", "").strip()
    return Path(env).resolve() if env else Path.cwd().resolve()


def resolve_path(value: str | Path, default: Path, home: Path) -> Path:
    if not value:
        return default
    p = Path(value)
    return p if p.is_absolute() else home / p


_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def safe_folder(name: str) -> str:
    """폴더 이름 한 칸을 Windows에서 안전하게 (금지 문자 제거, '..' 차단, 예약어 차단). 못 쓰면 빈 문자열"""
    name = _BAD_CHARS.sub("", name).strip().strip(". ")
    if not name or set(name) <= {"."} or name.upper().split(".")[0] in _RESERVED:
        return ""
    return name[:60]


def safe_subpath(path: str) -> str:
    """'discord' 나 'bots/discord' 같은 하위 경로를 칸마다 정리"""
    parts = [safe_folder(x) for x in re.split(r"[\\/]+", path)]
    return "/".join(x for x in parts if x)


@dataclass
class Config:
    home: Path = field(default_factory=default_home)
    raw: dict = field(default_factory=dict)  # config.toml 전체 (확장 기능이 자기 섹션을 읽음)

    host: str = "127.0.0.1"
    port: int = 8190

    comfy_url: str = "http://127.0.0.1:8188"
    output_dir: str = ""
    launch_cmd: list[str] = field(default_factory=list)
    launch_cwd: str = ""
    idle_unload_minutes: int = 20
    wol_mac: str = ""                    # ComfyUI PC의 MAC. 적으면 꺼져 있을 때 매직 패킷으로 깨움
    wol_broadcast: str = "255.255.255.255"
    wake_timeout: int = 180              # 깨운 뒤 ComfyUI 응답을 기다리는 최대 시간(초)

    favorites_dir: str = ""
    store_dir: Path | None = None   # 원본 사본 보관 폴더 (백엔드를 다른 기기에서 돌릴 때). None 이면 안 함
    store_warn_gb: float = 10       # 남은 공간이 이만큼 아래로 떨어지면 경고
    cache_dir: Path | None = None
    db_path: Path | None = None
    workflows_dir: Path | None = None
    log_dir: Path | None = None

    def __post_init__(self):
        self.cache_dir = self.cache_dir or self.home / "cache"
        self.db_path = self.db_path or self.home / "data" / "remote.db"
        self.workflows_dir = self.workflows_dir or self.home / "workflows"
        self.log_dir = self.log_dir or self.home / "logs"

    @property
    def data_dir(self) -> Path:
        return self.db_path.parent

    def section(self, name: str) -> dict:
        v = self.raw.get(name, {})
        return v if isinstance(v, dict) else {}


def load_config(path: str | Path | None = None, home: str | Path | None = None) -> Config:
    home = Path(home).resolve() if home else default_home()
    path = Path(path) if path else home / "config.toml"
    if not path.exists():
        return Config(home=home)
    d = tomllib.loads(path.read_text(encoding="utf-8"))
    cfg = Config(home=home, raw=d)
    s, c, p = (d.get(k, {}) for k in ("server", "comfy", "paths"))

    cfg.host = s.get("host", cfg.host)
    cfg.port = int(s.get("port", cfg.port))

    cfg.comfy_url = c.get("url", cfg.comfy_url)
    cfg.output_dir = c.get("output_dir", "")
    cfg.launch_cmd = list(c.get("launch_cmd", []))
    cfg.launch_cwd = c.get("launch_cwd", "")
    cfg.idle_unload_minutes = int(c.get("idle_unload_minutes", cfg.idle_unload_minutes))
    mac = str(c.get("wol_mac", "")).strip()
    if mac:
        hexs = re.sub(r"[^0-9A-Fa-f]", "", mac)
        if len(hexs) != 12:
            raise SystemExit(f"config.toml [comfy] wol_mac 형식이 이상해요: {mac} (예: AA:BB:CC:DD:EE:FF)")
        cfg.wol_mac = hexs.upper()
    cfg.wol_broadcast = str(c.get("wol_broadcast", cfg.wol_broadcast)).strip() or "255.255.255.255"
    cfg.wake_timeout = int(c.get("wake_timeout", cfg.wake_timeout))

    cfg.favorites_dir = p.get("favorites_dir", "")
    store = str(p.get("store_dir", "")).strip()
    cfg.store_dir = resolve_path(store, home / "originals", home) if store else None
    cfg.store_warn_gb = float(p.get("store_warn_gb", cfg.store_warn_gb))
    cfg.cache_dir = resolve_path(p.get("cache_dir", ""), cfg.cache_dir, home)
    cfg.db_path = resolve_path(p.get("db", ""), cfg.db_path, home)
    cfg.workflows_dir = resolve_path(p.get("workflows_dir", ""), cfg.workflows_dir, home)
    cfg.log_dir = resolve_path(p.get("log_dir", ""), cfg.log_dir, home)
    return cfg
