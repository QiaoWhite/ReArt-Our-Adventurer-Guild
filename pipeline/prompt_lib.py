#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""GuildRepaint 提示词库渲染器（pipeline/prompts/）.

卡片 JSON 结构（guildrepaint.prompts.set/1）
  shared       固定风格块/负向块
  tables       枚举字典（units/pose_tags/times/...）
  cards.<id>   template + vars（可引用 {tables[key]}）+ defaults + required + negative

变量替换规则
  {name}          先查调用方 --var，再查 card.defaults / card.vars / shared / tables
  {table[key]}    查 tables[table][key]；key 本身可再含 {变量}
  最多递归 8 层；渲染后仍有未知占位符则报错（不静默放行）。

用法
  python pipeline/prompt_lib.py --list
  python pipeline/prompt_lib.py --render --set monster --card monster.unit --var unit=Zombie --var pose=idle
  python pipeline/prompt_lib.py --emit --set monster --card monster.unit \
      --matrix unit=Wolf,Zombie --matrix pose=idle,attack --out F:/dsh-tmp/pipeline/prompts/monster.json
  python pipeline/prompt_lib.py --check

退出码：0 成功；1 错误（缺失变量/未知表格/未解析占位符）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = Path(__file__).resolve().parent
PROMPT_DIR = HERE / "prompts"
SCHEMA = "guildrepaint.prompts.render/1"

PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)(?:\[([^\]]*)\])?\}")


class PromptError(Exception):
    pass


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_set(name_or_path: str) -> dict:
    p = Path(name_or_path)
    if not p.is_file():
        p = PROMPT_DIR / (str(name_or_path) + ".json")
    if not p.is_file():
        raise PromptError("prompt set not found: %s" % name_or_path)
    doc = read_json(p)
    if doc.get("schema") != "guildrepaint.prompts.set/1":
        raise PromptError("unsupported prompt set schema: %s" % doc.get("schema"))
    doc["_file"] = str(p)
    doc["_sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
    return doc


def list_sets() -> list[str]:
    return sorted(p.stem for p in PROMPT_DIR.glob("*.json") if p.name != "catalog.json")


def resolve_text(text, ctx, tables=None, depth=0):
    if not isinstance(text, str):
        return text
    if depth > 8:
        raise PromptError("variable recursion too deep near %r" % text[:80])
    tables = tables or {}

    def repl(m):
        name, key = m.group(1), m.group(2)
        if key is not None:
            table = tables.get(name)
            if not isinstance(table, dict):
                raise PromptError("unknown table {%s}" % name)
            raw_key = key
            if raw_key in ctx and isinstance(ctx[raw_key], (str, int, float, bool)):
                key = str(ctx[raw_key])
            else:
                key = resolve_text(raw_key, ctx, tables, depth + 1)
            if key not in table:
                raise PromptError("unknown key %s[%s] (available: %s)" % (
                    name, key, ", ".join(sorted(table)[:12])))
            val = table[key]
            if isinstance(val, str):
                return resolve_text(val, ctx, tables, depth + 1)
            return str(val)
        if name not in ctx:
            raise PromptError("unknown variable {%s}" % name)
        val = ctx[name]
        if isinstance(val, str):
            return resolve_text(val, ctx, tables, depth + 1)
        if isinstance(val, (int, float, bool)):
            return str(val)
        raise PromptError("variable {%s} is not a scalar (got %s)" % (name, type(val).__name__))

    return PLACEHOLDER.sub(repl, text)


def render_card(doc: dict, card_id: str, user_vars: dict) -> dict:
    cards = doc.get("cards") or {}
    if card_id not in cards:
        raise PromptError("card %r not in set %r (available: %s)" % (
            card_id, doc.get("set"), ", ".join(sorted(cards))))
    card = cards[card_id]
    tables = doc.get("tables") or {}
    ctx = {}
    for k, v in (doc.get("shared") or {}).items():
        ctx[k] = v
    for k, v in (card.get("vars") or {}).items():
        ctx[k] = v
    ctx.update(user_vars)
    for k, v in (card.get("defaults") or {}).items():
        ctx.setdefault(k, v)
    missing = [k for k in (card.get("required") or []) if k not in ctx or ctx.get(k) in (None, "")]
    if missing:
        raise PromptError("card %s missing required vars: %s" % (card_id, ", ".join(missing)))
    positive = resolve_text(card["template"], ctx, tables)
    negative_tpl = card.get("negative") or doc.get("negative_template") or (doc.get("shared") or {}).get("negative")
    negative = resolve_text(negative_tpl, ctx, tables) if negative_tpl else ""
    # sanity: no placeholders left
    left = PLACEHOLDER.findall(positive)
    if left:
        raise PromptError("unresolved placeholders in prompt: %r" % (left,))
    used = {k: ctx[k] for k in user_vars if k in ctx}
    return {
        "id": "%s/%s%s" % (doc.get("set"), card_id, ("." + ",".join("%s=%s" % (k, v) for k, v in sorted(user_vars.items()))) if user_vars else ""),
        "set": doc.get("set"), "card": card_id,
        "vars": user_vars, "defaults": card.get("defaults") or {},
        "positive": positive, "negative": negative,
        "sha256": sha256_text(positive + "\n---\n" + negative),
    }


def parse_var(s: str) -> tuple[str, str]:
    if "=" not in s:
        raise PromptError("--var needs key=value, got %r" % s)
    k, v = s.split("=", 1)
    return k.strip(), v.strip()


def parse_matrix(s: str) -> tuple[str, list[str]]:
    if "=" not in s:
        raise PromptError("--matrix needs key=v1,v2, got %r" % s)
    k, v = s.split("=", 1)
    return k.strip(), [x.strip() for x in v.split(",") if x.strip()]


def cross_product(matrix: dict) -> list[dict]:
    keys = sorted(matrix)
    out = [{}]
    for k in keys:
        out = [dict(base, **{k: v}) for base in out for v in matrix[k]]
    return out


def emit_inventory(doc, out_path=None) -> dict:
    """Emit the legacy monster-v2 inventory schema so a generator can consume the library."""
    shared = doc.get("shared") or {}
    tables = doc.get("tables") or {}
    payload = {
        "schema": "guildrepaint.prompts.inventory/1",
        "generated_at": now_iso(),
        "set": doc.get("set"),
        "source": {"file": doc.get("_file"), "sha256": doc.get("_sha256")},
        "note": "rendered from pipeline/prompts/%s.json by pipeline/prompt_lib.py; do not hand-edit" % doc.get("set"),
        "style": shared.get("style"),
        "background": shared.get("background"),
        "negative": shared.get("negative"),
        "pose_tags": tables.get("pose_tags") or {},
        "units": tables.get("units") or {},
    }
    missing = [k for k in ("style", "background", "negative") if not payload.get(k)]
    if missing:
        raise PromptError("set %s cannot emit inventory: missing shared fields %s" % (
            doc.get("set"), ", ".join(missing)))
    if out_path:
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return payload


def emit(doc, card_id, base_vars, matrix, out_path=None) -> dict:
    combos = cross_product(matrix) if matrix else [{}]
    prompts = []
    for combo in combos:
        vars_ = dict(base_vars)
        vars_.update(combo)
        prompts.append(render_card(doc, card_id, vars_))
    payload = {
        "schema": SCHEMA,
        "generated_at": now_iso(),
        "set": doc.get("set"),
        "card": card_id,
        "source": {"file": doc.get("_file"), "sha256": doc.get("_sha256")},
        "count": len(prompts),
        "prompts": prompts,
    }
    if out_path:
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return payload


def cmd_list():
    rows = []
    for name in list_sets():
        doc = load_set(name)
        rows.append({
            "set": doc.get("set"),
            "file": doc.get("_file"),
            "purpose": doc.get("purpose"),
            "cards": {cid: (c.get("description") or "") for cid, c in (doc.get("cards") or {}).items()},
            "tables": sorted((doc.get("tables") or {}).keys()),
            "source": doc.get("source"),
        })
    print(json.dumps({"schema": "guildrepaint.prompts.catalog/1", "sets": rows},
                     ensure_ascii=False, indent=1))


def cmd_check() -> int:
    errors = []
    checked = 0
    for name in list_sets():
        try:
            doc = load_set(name)
        except Exception as exc:
            errors.append({"set": name, "error": str(exc)})
            continue
        for cid, card in (doc.get("cards") or {}).items():
            examples = card.get("examples") or [{}]
            for ex in examples:
                checked += 1
                try:
                    render_card(doc, cid, dict(ex))
                except Exception as exc:
                    errors.append({"set": name, "card": cid, "vars": ex, "error": str(exc)})
    if errors:
        print(json.dumps({"ok": False, "checked": checked, "errors": errors}, ensure_ascii=False, indent=1))
        return 1
    print(json.dumps({"ok": True, "checked": checked, "sets": list_sets()}, ensure_ascii=False, indent=1))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="GuildRepaint prompt library")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--list", action="store_true")
    g.add_argument("--check", action="store_true")
    g.add_argument("--get", action="store_true", help="print one raw card")
    g.add_argument("--render", action="store_true")
    g.add_argument("--emit", action="store_true")
    ap.add_argument("--set", dest="set_name")
    ap.add_argument("--card")
    ap.add_argument("--var", action="append", default=[])
    ap.add_argument("--matrix", action="append", default=[])
    ap.add_argument("--vars", default=None, help="JSON object of vars")
    ap.add_argument("--format", default="cards", choices=("cards", "inventory"),
                    help="emit format: cards=resolved card list, inventory=legacy monster-v2 schema")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    try:
        if args.list:
            cmd_list()
            return 0
        if args.check:
            return cmd_check()
        if not args.set_name:
            raise PromptError("--set is required for --get/--render/--emit")
        if args.emit and args.format == "inventory":
            doc = load_set(args.set_name)
            payload = emit_inventory(doc, args.out)
            print(json.dumps({"ok": True, "set": payload["set"], "format": "inventory",
                              "units": len(payload.get("units") or {}),
                              "pose_tags": len(payload.get("pose_tags") or {}),
                              "out": args.out}, ensure_ascii=False, indent=1))
            return 0
        if not args.card:
            raise PromptError("--card is required for --get/--render/--emit (cards format)")
        doc = load_set(args.set_name)
        if args.get:
            print(json.dumps((doc.get("cards") or {}).get(args.card), ensure_ascii=False, indent=1))
            return 0
        base_vars = {}
        if args.vars:
            base_vars.update(json.loads(args.vars))
        for v in args.var:
            k, val = parse_var(v)
            base_vars[k] = val
        matrix = {}
        for m in args.matrix:
            k, vals = parse_matrix(m)
            matrix[k] = vals
        if args.emit:
            payload = emit(doc, args.card, base_vars, matrix, args.out)
            print(json.dumps({"ok": True, "count": payload["count"], "set": payload["set"],
                              "card": payload["card"], "out": args.out,
                              "sample": payload["prompts"][0]["positive"][:200] if payload["prompts"] else None},
                             ensure_ascii=False, indent=1))
            return 0
        rec = render_card(doc, args.card, base_vars)
        rec["source"] = {"file": doc.get("_file"), "sha256": doc.get("_sha256")}
        print(json.dumps(rec, ensure_ascii=False, indent=1))
        return 0
    except PromptError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())