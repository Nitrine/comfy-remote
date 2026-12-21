"""API 워크플로 JSON을 분석해서 노드 목록을 보여주고 map.json 초안을 만든다.

사용법:
    python -m comfy_remote.inspect workflows/wai.json            # 노드 목록 + wai.map.json 초안 생성(없을 때만)
    python -m comfy_remote.inspect workflows/wai.json --force    # 기존 map.json 덮어쓰기
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from .workflows import load_graph


def is_link(v) -> bool:
    return isinstance(v, list) and len(v) == 2 and isinstance(v[0], str)


def follow(g: dict, nid: str, field: str, depth: int = 0) -> dict | None:
    """링크를 따라가서 실제 문자열 값이 들어있는 (node, field)를 찾는다"""
    v = g[nid]["inputs"].get(field)
    if not is_link(v):
        return {"node": nid, "field": field}
    if depth > 6:
        return None
    src = g.get(v[0], {})
    ins = src.get("inputs", {})
    for cand in ("value", "text", "string", "prompt"):
        if cand in ins:
            return follow(g, v[0], cand, depth + 1)
    return None


def resolve_text(g: dict, nid: str) -> dict:
    """컨디셔닝 노드에서 거슬러 올라가 텍스트 입력 위치를 찾는다"""
    for _ in range(6):
        n = g.get(nid)
        if n is None:
            return {}
        ins = n["inputs"]
        if "text" in ins:
            break
        nxt = next((v[0] for v in ins.values() if is_link(v)), None)
        if nxt is None:
            return {}
        nid = nxt
    else:
        return {}
    v = g[nid]["inputs"]["text"]
    if is_link(v):
        src = g.get(v[0], {})
        si = src.get("inputs", {})
        if "string_a" in si and "string_b" in si:  # 문자열 연결(고정 태그 + 입력)
            out = {}
            a = follow(g, v[0], "string_a")
            b = follow(g, v[0], "string_b")
            if a:
                out["fixed"] = a
            if b:
                out["prompt"] = b
            return out
    t = follow(g, nid, "text")
    return {"prompt": t} if t else {}


def value_at(g: dict, t: dict | None):
    if not t:
        return None
    return g[t["node"]]["inputs"].get(t["field"])


def suggest(g: dict, key: str, wf_file: str) -> dict:
    inputs: dict = {}
    samplers = [k for k, n in g.items() if "positive" in n.get("inputs", {}) and "negative" in n["inputs"]]
    if samplers:
        s = g[samplers[0]]["inputs"]
        if is_link(s["positive"]):
            inputs.update(resolve_text(g, s["positive"][0]))
        if is_link(s["negative"]):
            neg = resolve_text(g, s["negative"][0])
            # 편집 모델은 부정을 긍정에서 0으로 만들어 쓰기 때문에 같은 텍스트로 거슬러 올라감 → 매핑하지 않음
            if "prompt" in neg and neg["prompt"] != inputs.get("prompt"):
                inputs["negative"] = neg["prompt"]

    seeds = [{"node": k, "field": f} for k, n in g.items() for f in ("seed", "noise_seed")
             if isinstance(n.get("inputs", {}).get(f), int)]
    if seeds:
        inputs["seed"] = seeds

    latents = [k for k, n in g.items() if n.get("class_type", "").startswith("Empty")
               and isinstance(n["inputs"].get("width"), int)]
    if latents:
        k = latents[0]
        inputs["width"] = {"node": k, "field": "width"}
        inputs["height"] = {"node": k, "field": "height"}
        if "batch_size" in g[k]["inputs"]:
            inputs["batch"] = {"node": k, "field": "batch_size"}

    saves = [{"node": k, "field": "filename_prefix"} for k, n in g.items()
             if "filename_prefix" in n.get("inputs", {}) and n.get("class_type", "").startswith("Save")]
    if saves:
        inputs["prefix"] = saves if len(saves) > 1 else saves[0]

    loads = [k for k, n in g.items() if n.get("class_type") == "LoadImage"]
    if loads:
        inputs["image"] = {"node": loads[0], "field": "image"}

    fixed_text = value_at(g, inputs.get("fixed")) or ""
    neg_text = value_at(g, inputs.get("negative")) or ""
    prefix_t = inputs.get("prefix")
    prefix = value_at(g, prefix_t if isinstance(prefix_t, dict) else (prefix_t or [None])[0]) or ""

    return {
        "name": key,
        "workflow": wf_file,
        "kind": "edit" if loads else "txt2img",
        "order": 10,
        "upscale": 1,
        "inputs": inputs,
        "defaults": {
            "negative": neg_text if isinstance(neg_text, str) else "",
            "prefix": f"remote/{key}/%date:yyyy-MM-dd%/img" if not prefix else prefix,
        },
        "default_preset": "basic",
        "presets": {
            "basic": {"label": "기본", "fixed": fixed_text if isinstance(fixed_text, str) else ""},
        },
    }


def add_workflow_file(directory: Path, filename: str, data: bytes) -> tuple[str, dict]:
    """올린 API 워크플로 JSON을 workflows 폴더에 저장하고 map.json 초안까지 만들어요. (키, 매핑) 을 돌려줘요.
    형식이 이상하면 ValueError"""
    try:
        g = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("JSON 파일이 아니에요")
    if isinstance(g, dict) and isinstance(g.get("prompt"), dict):
        g = g["prompt"]
    if not isinstance(g, dict) or not g:
        raise ValueError("비어 있는 워크플로예요")
    if "nodes" in g and "links" in g:
        raise ValueError("일반 저장 형식이에요. ComfyUI에서 워크플로 → 내보내기(API)로 다시 저장해 주세요")
    if not all(isinstance(n, dict) and "class_type" in n for n in g.values()):
        raise ValueError("ComfyUI API 워크플로 형식이 아니에요")
    stem = Path(filename or "workflow").stem
    base = re.sub(r"[^\w-]", "_", stem).strip("_").lower()[:40] or "workflow"
    key, n = base, 2
    while (directory / f"{key}.map.json").exists() or (directory / f"{key}.json").exists():
        key, n = f"{base}_{n}", n + 1
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{key}.json").write_text(json.dumps(g, ensure_ascii=False, indent=2), encoding="utf-8")
    m = suggest(g, key, f"{key}.json")
    m["name"] = stem[:30]
    (directory / f"{key}.map.json").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
    return key, m


def main(argv: list[str]):
    if not argv:
        print(__doc__)
        return 1
    path = Path(argv[0])
    force = "--force" in argv
    g = load_graph(path)

    print(f"\n{path.name}: 노드 {len(g)}개\n")
    print(f"{'ID':>5}  {'종류':<32} {'제목':<28} 값 입력")
    print("-" * 100)
    for k in sorted(g, key=lambda x: int(x) if x.isdigit() else 10**9):
        n = g[k]
        title = n.get("_meta", {}).get("title", "")
        vals = []
        for f, v in n.get("inputs", {}).items():
            if is_link(v):
                continue
            s = str(v).replace("\n", " ")
            vals.append(f"{f}={s[:40] + '…' if len(s) > 40 else s}")
        print(f"{k:>5}  {n.get('class_type', ''):<32} {title[:28]:<28} {', '.join(vals)}")

    key = path.stem
    out = path.with_name(f"{key}.map.json")
    m = suggest(g, key, path.name)
    print("\n자동으로 찾은 매핑:")
    for name, t in m["inputs"].items():
        print(f"  {name:<9} → {t}")
    if out.exists() and not force:
        print(f"\n{out.name} 이 이미 있어서 덮어쓰지 않았어요 (--force 로 덮어쓰기)")
    else:
        out.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n{out.name} 초안을 저장했어요. name, upscale, presets 를 손봐 주세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
