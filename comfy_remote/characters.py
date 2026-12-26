"""캐릭터 저장 칸 (data/characters.json)

캐릭터 태그를 이름 붙여 저장해 두고, 생성할 때 프롬프트 앞에 붙여요.
모든 생성 워크플로(WAI, Anima …)에서 같이 써요.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from pathlib import Path

log = logging.getLogger("characters")


class CharacterError(ValueError):
    pass


def split_tags(text: str) -> list[str]:
    return [t.strip() for t in (text or "").split(",") if t.strip()]


def merge_prompt(character_tags: str, prompt: str) -> str:
    """캐릭터 태그 + 장면 프롬프트. 장면 쪽에 같은 태그(1girl 등)가 또 있으면 뺌"""
    ct = split_tags(character_tags)
    if not ct:
        return prompt
    have = {t.lower() for t in ct}
    rest = [t for t in (prompt or "").split(",") if t.strip().lower() not in have]
    scene = ",".join(rest).strip(" ,")
    return ", ".join(ct) + (", " + scene if scene else "")


class CharacterStore:
    def __init__(self, path: Path):
        self.path = path
        self.items: dict[str, dict] = {}
        self.load()

    def load(self):
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                self.items = {c["key"]: c for c in data if c.get("key")}
            except Exception as e:
                log.error("characters.json 읽기 실패: %s", e)

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(list(self.items.values()), ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    def list(self) -> list[dict]:
        return list(self.items.values())

    def get(self, key: str | None) -> dict | None:
        return self.items.get(key or "")

    def save(self, key: str | None, name: str, tags: str) -> dict:
        name = (name or "").strip()
        tags = re.sub(r"\s*\n\s*", ", ", (tags or "")).strip(" ,")
        tags = ", ".join(split_tags(tags))
        if not name or len(name) > 20:
            raise CharacterError("이름은 1~20자로 써주세요")
        if not tags:
            raise CharacterError("캐릭터 태그를 적어주세요")
        if len(tags) > 1000:
            raise CharacterError("태그가 너무 길어요 (1000자 이하)")
        if key is None:
            key = "c" + uuid.uuid4().hex[:6]
        elif key not in self.items:
            raise KeyError("캐릭터 없음")
        self.items[key] = {**self.items.get(key, {}), "key": key, "name": name, "tags": tags}
        self._save()
        return self.items[key]

    def set_favorite(self, key: str, on: bool) -> dict:
        if key not in self.items:
            raise KeyError("캐릭터 없음")
        self.items[key]["fav"] = on
        self._save()
        return self.items[key]

    def delete(self, key: str):
        if key not in self.items:
            raise KeyError("캐릭터 없음")
        del self.items[key]
        self._save()
