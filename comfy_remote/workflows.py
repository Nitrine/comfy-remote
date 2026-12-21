"""워크플로 등록부: workflows/<key>.json (Export API) + workflows/<key>.map.json (노드 매핑)"""
from __future__ import annotations

import copy
import json
import logging
import re
import shutil
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .characters import merge_prompt

log = logging.getLogger("workflows")

# map.json의 inputs에 쓸 수 있는 이름
KNOWN_INPUTS = {
    "prompt", "fixed", "negative", "seed", "width", "height", "batch",
    "prefix", "image", "denoise", "steps", "cfg",
}


_DATE_RE = re.compile(r"%date:([^%]+)%")
_DATE_TOKEN = re.compile(r"yyyy|yy|MM|M|dd|d|hh|h|mm|m|ss|s")


def expand_date(text: str, now: datetime | None = None) -> str:
    """ComfyUI 웹 화면이 해주던 %date:yyyy-MM-dd% 치환을 백엔드에서 직접 한다"""
    now = now or datetime.now()
    vals = {
        "yyyy": f"{now.year:04d}", "yy": f"{now.year % 100:02d}",
        "MM": f"{now.month:02d}", "M": str(now.month),
        "dd": f"{now.day:02d}", "d": str(now.day),
        "hh": f"{now.hour:02d}", "h": str(now.hour),
        "mm": f"{now.minute:02d}", "m": str(now.minute),
        "ss": f"{now.second:02d}", "s": str(now.second),
    }
    return _DATE_RE.sub(lambda m: _DATE_TOKEN.sub(lambda t: vals[t.group(0)], m.group(1)), text)


@dataclass
class Target:
    node: str
    field: str


def load_graph(path: Path) -> dict:
    g = json.loads(path.read_text(encoding="utf-8"))
    # 혹시 {"prompt": {...}} 형태로 감싸져 있으면 벗긴다
    if isinstance(g.get("prompt"), dict) and all(isinstance(v, dict) for v in g["prompt"].values()):
        g = g["prompt"]
    if "nodes" in g and "links" in g:
        raise ValueError("일반 저장 형식이에요. ComfyUI에서 'Export (API)'로 다시 저장해 주세요")
    return g


class Workflow:
    def __init__(self, key: str, meta: dict, graph: dict):
        self.key = key
        self.name = meta.get("name", key)
        self.kind = meta.get("kind", "txt2img")  # txt2img | edit
        self.graph = graph
        self.defaults = meta.get("defaults", {})
        self.base_presets: dict[str, dict] = meta.get("presets", {})
        self.presets: dict[str, dict] = dict(self.base_presets)
        self.upscale = meta.get("upscale", 1)
        self.order = meta.get("order", 100)
        self.hidden = bool(meta.get("hidden", False))  # 관리 탭에서 숨긴 워크플로 (버튼 줄에서만 빠져요)
        # 프롬프트 도우미 방식: tags(태그만) | anima(태그+문장) | edit(편집 지시문) | none(버튼 숨김)
        self.assist = meta.get("assist") or (
            "edit" if self.kind == "edit" else "anima" if "anima" in key.lower() else "tags")
        self.inputs: dict[str, list[Target]] = {}
        for name, v in meta.get("inputs", {}).items():
            lst = v if isinstance(v, list) else [v]
            self.inputs[name] = [Target(str(t["node"]), t["field"]) for t in lst]
        self.problems = self._validate()
        self._dp = meta.get("default_preset")
        self._pick_default()

    def _pick_default(self):
        safe = [k for k, p in self.presets.items() if not p.get("nsfw")]
        self.default_preset = self._dp if self._dp in self.presets else (safe[0] if safe else None)

    def apply_overrides(self, ov: dict):
        """프론트에서 고친 고정 프롬프트를 map.json 위에 덮어씀 (map.json 자체는 안 건드림)"""
        merged = {}
        for k, p in self.base_presets.items():
            o = ov.get(k)
            if o and not o.get("custom"):
                p = {**p, **{f: o[f] for f in ("label", "fixed", "negative_extra") if f in o}, "_edited": True}
            merged[k] = p
        for k, o in ov.items():
            if o.get("custom") and k not in self.base_presets:
                merged[k] = {"label": o.get("label") or k, "fixed": o.get("fixed", ""),
                             "negative_extra": o.get("negative_extra", ""),
                             "nsfw": bool(o.get("nsfw")), "_custom": True}
        self.presets = merged
        self._pick_default()

    def _validate(self) -> list[str]:
        out = []
        for name, targets in self.inputs.items():
            if name not in KNOWN_INPUTS:
                out.append(f"알 수 없는 입력 이름 '{name}'")
            for t in targets:
                node = self.graph.get(t.node)
                if node is None:
                    out.append(f"{name}: 노드 {t.node} 없음")
                elif t.field not in node.get("inputs", {}):
                    out.append(f"{name}: 노드 {t.node}({node.get('class_type')})에 '{t.field}' 입력 없음")
        if "prompt" not in self.inputs:
            out.append("prompt 매핑이 없어요")
        for p in out:
            log.warning("[%s] %s", self.key, p)
        return out

    def build(self, p: dict) -> dict:
        g = copy.deepcopy(self.graph)

        def put(name: str, value):
            for t in self.inputs.get(name, []):
                if t.node in g:
                    g[t.node]["inputs"][t.field] = value

        preset = self.presets.get(p.get("preset") or "", {})
        fixed = preset.get("fixed", "")
        prompt = (p.get("prompt") or "").strip()
        if p.get("character_tags"):
            prompt = merge_prompt(p["character_tags"], prompt)
        if "fixed" in self.inputs:
            put("fixed", fixed)
            put("prompt", prompt)
        else:
            put("prompt", ", ".join(x for x in (fixed, prompt) if x))

        neg = p.get("negative")
        if neg is None:
            neg = self.defaults.get("negative", "")
        extra = preset.get("negative_extra", "")
        if extra:
            neg = f"{neg}, {extra}" if neg else extra
        put("negative", neg)

        put("seed", int(p["seed"]))
        if p.get("width") and p.get("height"):
            put("width", int(p["width"]))
            put("height", int(p["height"]))
        put("batch", 1)
        prefix = p.get("prefix") or self.defaults.get("prefix")
        if prefix:
            put("prefix", expand_date(prefix))
        if p.get("image"):
            put("image", p["image"])
        for k in ("denoise", "steps", "cfg"):
            if p.get(k) is not None:
                put(k, p[k])
        return g

    def node_title(self, node_id) -> str:
        n = self.graph.get(str(node_id))
        if not n:
            return str(node_id)
        return n.get("_meta", {}).get("title") or n.get("class_type", str(node_id))

    def public(self) -> dict:
        return {
            "key": self.key,
            "name": self.name,
            "kind": self.kind,
            "assist": self.assist,
            "upscale": self.upscale,
            "default_preset": self.default_preset,
            "defaults": {"negative": self.defaults.get("negative", "")},
            "presets": [
                {"key": k, "label": v.get("label", k), "fixed": v.get("fixed", ""), "nsfw": bool(v.get("nsfw")),
                 "negative_extra": v.get("negative_extra", ""),
                 "custom": bool(v.get("_custom")), "edited": bool(v.get("_edited"))}
                for k, v in self.presets.items()
            ],
            "problems": self.problems,
            "hidden": self.hidden,
        }


class PresetError(ValueError):
    pass


class Registry:
    def __init__(self, directory: Path, overrides_path: Path | None = None):
        self.dir = directory
        self.ov_path = overrides_path
        self.overrides: dict[str, dict[str, dict]] = {}
        self.items: dict[str, Workflow] = {}
        self._sig: tuple = ()
        self._load_overrides()
        self.reload()

    # ---------- 프리셋 덮어쓰기 (data/presets.json) ----------
    def _load_overrides(self):
        if self.ov_path and self.ov_path.exists():
            try:
                self.overrides = json.loads(self.ov_path.read_text(encoding="utf-8"))
            except Exception as e:
                log.error("presets.json 읽기 실패 (무시하고 기본값 사용): %s", e)
                self.overrides = {}

    def _save_overrides(self):
        if not self.ov_path:
            raise PresetError("프리셋 저장 위치가 설정되지 않았어요")
        self.ov_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.ov_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.overrides, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.ov_path)

    def save_preset(self, wf_key: str, key: str | None, label: str, fixed: str, nsfw: bool = False,
                    negative_extra: str = "") -> str:
        wf = self.get(wf_key)
        if not wf:
            raise KeyError("워크플로 없음")
        label = (label or "").strip()
        fixed = re.sub(r"\s*\n\s*", " ", (fixed or "")).strip()
        if not label or len(label) > 20:
            raise PresetError("이름은 1~20자로 써주세요")
        negative_extra = re.sub(r"\s*\n\s*", " ", (negative_extra or "")).strip(" ,")
        if len(fixed) > 2000 or len(negative_extra) > 2000:
            raise PresetError("너무 길어요 (2000자 이하)")
        ov = self.overrides.setdefault(wf_key, {})
        if key is None:  # 새 프리셋
            key = "u" + uuid.uuid4().hex[:6]
            ov[key] = {"custom": True, "label": label, "fixed": fixed, "negative_extra": negative_extra, "nsfw": bool(nsfw)}
        elif key in wf.base_presets:  # 기본 프리셋 수정: NSFW 여부는 map.json 값을 유지
            ov[key] = {"label": label, "fixed": fixed, "negative_extra": negative_extra}
        elif key in ov and ov[key].get("custom"):
            ov[key] = {"custom": True, "label": label, "fixed": fixed, "negative_extra": negative_extra, "nsfw": bool(nsfw)}
        else:
            raise KeyError("프리셋 없음")
        self._save_overrides()
        wf.apply_overrides(ov)
        return key

    def reset_preset(self, wf_key: str, key: str):
        """기본 프리셋은 map.json 값으로 되돌리고, 직접 만든 프리셋은 삭제"""
        wf = self.get(wf_key)
        ov = self.overrides.get(wf_key, {})
        if not wf or key not in ov:
            raise KeyError("되돌릴 내용이 없어요")
        del ov[key]
        if not ov:
            self.overrides.pop(wf_key, None)
        self._save_overrides()
        wf.apply_overrides(ov)

    def _signature(self) -> tuple:
        try:
            return tuple(sorted((p.name, p.stat().st_mtime_ns) for p in self.dir.glob("*.json")))
        except OSError:
            return ()

    def refresh_if_changed(self) -> bool:
        """workflows 폴더가 바뀌었으면 다시 읽기 (파일을 넣기만 해도 화면에 나타나게)"""
        if self._signature() != self._sig:
            self.reload()
            return True
        return False

    def _auto_map(self):
        """map.json 없이 넣은 API 워크플로 JSON에 매핑 초안을 만들어 줌"""
        from .inspect import suggest  # inspect 가 이 모듈을 가져다 써서 여기서 늦게 가져와요
        used = set()
        for mp in self.dir.glob("*.map.json"):
            try:
                used.add(json.loads(mp.read_text(encoding="utf-8")).get("workflow", mp.name[:-len(".map.json")] + ".json"))
            except Exception:
                used.add(mp.name[:-len(".map.json")] + ".json")
        for p in sorted(self.dir.glob("*.json")):
            if p.name.endswith(".map.json") or p.name in used:
                continue
            try:
                g = load_graph(p)
                if not g or not all(isinstance(n, dict) and "class_type" in n for n in g.values()):
                    continue
            except Exception as e:
                log.warning("[%s] 워크플로로 읽지 못했어요: %s", p.name, e)
                continue
            m = suggest(g, p.stem, p.name)
            m["name"] = p.stem
            p.with_name(f"{p.stem}.map.json").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
            log.info("[%s] 매핑이 없어서 초안을 만들었어요 (%s.map.json)", p.name, p.stem)

    def reload(self):
        self._load_overrides()
        items = {}
        self.dir.mkdir(parents=True, exist_ok=True)
        try:
            self._auto_map()
        except Exception:
            log.exception("매핑 초안 만들기 실패")
        for mp in sorted(self.dir.glob("*.map.json")):
            key = mp.name[: -len(".map.json")]
            try:
                meta = json.loads(mp.read_text(encoding="utf-8"))
                wf_path = self.dir / meta.get("workflow", f"{key}.json")
                if not wf_path.exists():
                    log.warning("[%s] 워크플로 파일 없음: %s", key, wf_path.name)
                    continue
                wf = Workflow(key, meta, load_graph(wf_path))
                wf.apply_overrides(self.overrides.get(key, {}))
                items[key] = wf
            except Exception as e:
                log.error("[%s] 불러오기 실패: %s", key, e)
        self.items = dict(sorted(items.items(), key=lambda kv: (kv[1].order, kv[0])))
        self._sig = self._signature()
        log.info("워크플로 %d개: %s", len(self.items), ", ".join(self.items) or "-")

    def get(self, key: str | None) -> Workflow | None:
        return self.items.get(key or "")

    def _map_path(self, key: str) -> Path:
        p = self.dir / f"{key}.map.json"
        if not p.exists() or p.parent.resolve() != self.dir.resolve():
            raise KeyError(key)
        return p

    def update_meta(self, key: str, **changes) -> None:
        """map.json 의 name·hidden·order 같은 값만 바꾸고 다시 읽기"""
        p = self._map_path(key)
        meta = json.loads(p.read_text(encoding="utf-8"))
        for k, v in changes.items():
            if v is None:
                continue
            if k == "hidden" and not v:
                meta.pop("hidden", None)
            else:
                meta[k] = v
        p.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        self.reload()

    def remove(self, key: str) -> Path:
        """워크플로를 workflows/.trash 로 옮겨요 (바로 지우지 않아서 되살릴 수 있어요)"""
        p = self._map_path(key)
        meta = json.loads(p.read_text(encoding="utf-8"))
        trash = self.dir / ".trash" / time.strftime("%Y%m%d-%H%M%S")
        trash.mkdir(parents=True, exist_ok=True)
        wf = self.dir / meta.get("workflow", f"{key}.json")
        others = [m for m in self.dir.glob("*.map.json") if m != p]
        shared = any(json.loads(m.read_text(encoding="utf-8")).get("workflow", m.name[:-9] + ".json") == wf.name
                     for m in others if m.exists())
        shutil.move(str(p), trash / p.name)
        if wf.exists() and not shared and wf.parent.resolve() == self.dir.resolve():
            shutil.move(str(wf), trash / wf.name)
        self.reload()
        return trash

    def default_txt2img(self) -> Workflow | None:
        return next((w for w in self.items.values() if w.kind == "txt2img"), None)
