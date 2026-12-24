"""켜질 때 기본 상태(생성 준비 / 게임 모드)를 기억하는 작은 파일 (data/start-mode.json)

config.toml 이 아니라 데이터 폴더에 둬요. 폰에서도 바꿀 수 있어야 하고, 직접 쓴 config.toml 의 주석을 건드리지 않으려고요.
"""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

log = logging.getLogger("startmode")

READY, GAME = "ready", "game"
RESUME_SECONDS = 15 * 60  # 업데이트·설정 저장으로 다시 켜질 때, 이 안에 켜지면 끄기 전 상태를 이어 가요


class StartMode:
    def __init__(self, path: Path):
        self.path = path
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            d = {}
        except (OSError, ValueError) as e:
            log.warning("%s 를 읽지 못해서 기본값(생성 준비)으로 켜요: %s", path, e)
            d = {}
        d = d if isinstance(d, dict) else {}
        self.mode = GAME if d.get("mode") == GAME else READY
        self._resume = d.get("resume") if isinstance(d.get("resume"), dict) else None

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps({"mode": self.mode, "resume": self._resume}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def set(self, mode: str):
        old, self.mode = self.mode, mode
        try:
            self._save()
        except OSError:
            self.mode = old
            raise

    def keep_for_restart(self, game_mode: bool):
        """스스로 다시 켜기 직전에 지금 상태를 적어 둠"""
        self._resume = {"game_mode": bool(game_mode), "at": time.time()}
        try:
            self._save()
        except OSError as e:
            log.warning("다시 켠 뒤 이어 갈 상태를 저장하지 못했어요: %s", e)

    def take_resume(self) -> bool | None:
        """이어 갈 게임 모드 상태. 스스로 다시 켜진 게 아니면 None (한 번 읽으면 지워짐)"""
        r, self._resume = self._resume, None
        if r is None:
            return None
        try:
            self._save()
        except OSError as e:
            log.warning("이어 갈 상태를 지우지 못했어요: %s", e)
        at = r.get("at")
        fresh = isinstance(at, (int, float)) and 0 <= time.time() - at <= RESUME_SECONDS
        return bool(r.get("game_mode")) if fresh else None
