#!/usr/bin/env python
"""Auto-select best scene ControlNet candidate and write the manual-selection file (no LLM)."""
import json, glob, os
from pathlib import Path

STATE = Path("F:/dsh-tmp/pipeline/scene-ground-controlnet")
SEL = Path("F:/dsh-tmp/pipeline/selection/scene-ground-controlnet.json")
OUT = STATE / "selection.json"

def find_metrics():
    rows = []
    for p in glob.glob(str(STATE / "**" / "*.json"), recursive=True):
        try:
            d = json.loads(Path(p).read_text(encoding="utf-8"))
        except Exception:
            continue
        def walk(o, path=""):
            if isinstance(o, dict):
                score = None
                for k in ("ncc", "ncc_edge", "layout_ncc", "facility_ncc"):
                    if isinstance(o.get(k), (int, float)):
                        score = float(o[k]); break
                if score is not None and ("image" in o or "whole" in o or "path" in o):
                    rows.append((score, o.get("whole") or o.get("image") or o.get("path"), p))
                for k, v in o.items():
                    walk(v, path + "/" + str(k))
            elif isinstance(o, list):
                for i, v in enumerate(o):
                    walk(v, path + "/" + str(i))
        walk(d)
    return rows

rows = find_metrics()
rows.sort(reverse=True)
whole = rows[0][1] if rows else None
cand = None
for p in glob.glob(str(STATE / "gen" / "*" / "candidate-*.png")):
    if whole and Path(p).resolve() == Path(whole).resolve():
        cand = p
if cand is None and rows:
    cand = rows[0][1]
doc = {
    "whole": str(cand) if cand else None,
    "chosen": Path(cand).parent.name if cand else None,
    "why": "auto-selected by highest layout NCC from state metrics",
    "reviewer": "auto_select_scene.py (mechanical)",
    "metrics": rows[0][2] if rows else None,
    "auto": True,
}
SEL.parent.mkdir(parents=True, exist_ok=True)
SEL.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(doc, ensure_ascii=False))
