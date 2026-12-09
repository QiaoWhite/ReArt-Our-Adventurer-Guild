#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""成本台账（pipeline/providers/cost_ledger.py）.

文件：pipeline/providers/cost_ledger.jsonl（append-only，一行一次调用）
字段：schema/ts/run_id/batch/task/prompt_id/provider/model/size/n/images/cost_cny/
      estimate_cny/latency_s/ok/error_kind/error/mock/billing/asset_class/tier/
      route/route_index/seed/attempt/pid

约定
  * 失败调用也记账（cost_cny=0，ok=false，带 error_kind），便于统计失败率与重试成本。
  * mock 调用的 cost 是【标称价】，同时写 mock=true / billing=mock；
    BudgetGuard 默认不计 mock 支出（routing.budget.include_mock=false）。
  * 账本是 append-only 的，删记录等于篡改历史；要重算就新建 run_id。

用法
  python pipeline/providers/cost_ledger.py summary --by provider,model
  python pipeline/providers/cost_ledger.py summary --by batch --real-only --budget 60
  python pipeline/providers/cost_ledger.py tail -n 5
  python pipeline/providers/cost_ledger.py verify
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
from datetime import datetime
from pathlib import Path

if __package__ in (None, ""):  # 允许 python pipeline/providers/cost_ledger.py 直接运行
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from providers.base import (BudgetExceeded, HERE, PriceQuote, now_iso, read_json,
                                write_json_atomic)
else:
    from .base import (BudgetExceeded, HERE, PriceQuote, now_iso, read_json,
                       write_json_atomic)

SCHEMA = "guildrepaint.providers.cost/1"
DEFAULT_LEDGER = HERE / "cost_ledger.jsonl"
GROUP_KEYS = ("provider", "model", "size", "asset_class", "tier", "batch", "task",
              "day", "route", "run_id", "ok", "billing")
_WRITE_LOCK = threading.Lock()


def ledger_path(override=None, routing_doc: dict | None = None) -> Path:
    """优先 --ledger / env，其次 routing.budget.ledger（相对仓库根），最后默认路径。"""
    if override:
        return Path(override)
    env = os.environ.get("GUILDREPAINT_LEDGER")
    if env:
        return Path(env)
    if routing_doc:
        rel = (routing_doc.get("budget") or {}).get("ledger")
        if rel:
            p = Path(rel)
            if p.is_absolute() or p.exists():
                return p
            return HERE.parents[1] / rel
    return DEFAULT_LEDGER


class CostLedger:
    def __init__(self, path=None, *, routing_doc: dict | None = None):
        self.path = ledger_path(path, routing_doc)

    def append(self, record: dict) -> dict:
        rec = {"schema": SCHEMA, "ts": now_iso(), "pid": os.getpid()}
        rec.update({k: v for k, v in (record or {}).items() if k not in ("schema", "ts", "pid")})
        if "day" not in rec:
            rec["day"] = rec["ts"][:10]
        line = json.dumps(rec, ensure_ascii=False, separators=(",", ":"))
        with _WRITE_LOCK:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(line + "\n")
        return rec

    def records(self) -> list:
        if not self.path.is_file():
            return []
        out = []
        with self.path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except Exception:
                    out.append({"schema": SCHEMA, "corrupt_line": line[:200]})
        return out

    def spent_cny(self, *, include_mock: bool = False, batch: str | None = None,
                  run_id: str | None = None) -> float:
        total = 0.0
        for rec in self.records():
            if not rec.get("ok"):
                continue
            if rec.get("mock") and not include_mock:
                continue
            if batch is not None and rec.get("batch") != batch:
                continue
            if run_id is not None and rec.get("run_id") != run_id:
                continue
            try:
                total += float(rec.get("cost_cny") or 0.0)
            except (TypeError, ValueError):
                pass
        return round(total, 6)

    def summary(self, group_by=("provider",), include_mock: bool = True) -> dict:
        return summarize(self.records(), group_by=group_by, include_mock=include_mock)


def summarize(records, group_by=("provider",), include_mock: bool = True) -> dict:
    keys = [group_by] if isinstance(group_by, str) else list(group_by)
    keys = [k for k in keys if k in GROUP_KEYS] or ["provider"]
    rows = {}
    totals = {"calls": 0, "ok": 0, "failed": 0, "images": 0, "cost_cny": 0.0,
              "real_cost_cny": 0.0, "mock_cost_cny": 0.0}
    for rec in records:
        if rec.get("corrupt_line"):
            continue
        if rec.get("mock") and not include_mock:
            continue
        group = tuple(str(rec.get(k, "")) if rec.get(k) is not None else "" for k in keys)
        row = rows.setdefault(group, {"group": dict(zip(keys, group)), "calls": 0, "ok": 0,
                                      "failed": 0, "images": 0, "cost_cny": 0.0,
                                      "real_cost_cny": 0.0, "mock_cost_cny": 0.0,
                                      "latency_s": 0.0, "latency_n": 0,
                                      "first_ts": None, "last_ts": None})
        cost = float(rec.get("cost_cny") or 0.0)
        ok = bool(rec.get("ok"))
        row["calls"] += 1
        row["ok"] += 1 if ok else 0
        row["failed"] += 0 if ok else 1
        row["images"] += int(rec.get("images") or 0)
        totals["calls"] += 1
        totals["ok"] += 1 if ok else 0
        totals["failed"] += 0 if ok else 1
        totals["images"] += int(rec.get("images") or 0)
        if ok:
            row["cost_cny"] += cost
            totals["cost_cny"] += cost
            if rec.get("mock"):
                row["mock_cost_cny"] += cost
                totals["mock_cost_cny"] += cost
            else:
                row["real_cost_cny"] += cost
                totals["real_cost_cny"] += cost
        try:
            row["latency_s"] += float(rec.get("latency_s") or 0.0)
            row["latency_n"] += 1
        except (TypeError, ValueError):
            pass
        ts = str(rec.get("ts") or "")
        if ts:
            row["first_ts"] = min(row["first_ts"] or ts, ts)
            row["last_ts"] = max(row["last_ts"] or ts, ts)
    out_rows = []
    for row in rows.values():
        n_img = row["images"] or 0
        row["cost_per_image"] = round(row["cost_cny"] / n_img, 6) if n_img else None
        row["avg_latency_s"] = round(row["latency_s"] / row["latency_n"], 3) if row["latency_n"] else None
        row.pop("latency_s", None)
        row.pop("latency_n", None)
        for key in ("cost_cny", "real_cost_cny", "mock_cost_cny"):
            row[key] = round(row[key], 6)
        out_rows.append(row)
    out_rows.sort(key=lambda r: (-r["cost_cny"], -r["images"], str(r["group"])))
    totals["cost_per_image"] = round(totals["cost_cny"] / totals["images"], 6) if totals["images"] else None
    for key in ("cost_cny", "real_cost_cny", "mock_cost_cny"):
        totals[key] = round(totals[key], 6)
    return {"schema": "guildrepaint.providers.cost.summary/1", "generated_at": now_iso(),
            "group_by": keys, "include_mock": include_mock, "totals": totals, "rows": out_rows}


class BudgetGuard:
    """调用前闸门：超出 budget_cny 或 per_call_max_cny 就抛 BudgetExceeded。"""

    def __init__(self, ledger: CostLedger, budget_cny: float | None, *,
                 include_mock: bool = False, per_call_max_cny: float | None = None,
                 require_known_price: bool = True, batch: str | None = None):
        self.ledger = ledger
        self.budget_cny = None if budget_cny is None else float(budget_cny)
        self.include_mock = bool(include_mock)
        self.per_call_max_cny = None if per_call_max_cny is None else float(per_call_max_cny)
        self.require_known_price = bool(require_known_price)
        self.batch = batch
        self._extra_spent = 0.0

    def spent(self) -> float:
        return round(self.ledger.spent_cny(include_mock=self.include_mock, batch=self.batch)
                     + self._extra_spent, 6)

    def estimate(self, quote: PriceQuote) -> float:
        if not quote.known and self.require_known_price and quote.cost_cny > 0:
            raise BudgetExceeded("cannot price %s %s at %s (unknown price, require_known_price=true)" % (
                quote.provider, quote.model, "%dx%d" % (1, 1)), budget_cny=self.budget_cny)
        return float(quote.cost_cny)

    def check(self, quote: PriceQuote, *, context: str = "") -> float:
        cost = float(quote.cost_cny)
        if not quote.known and self.require_known_price and cost == 0.0:
            # 未知价格 == 0 时只警告意义不大；真正危险的是"按 0 记但实际要钱"，
            # 所以只要 unknown 就直接拦，除非调用方放宽 require_known_price。
            raise BudgetExceeded("unknown price for %s %s (%s)" % (
                quote.provider, quote.model, context or "no context"), budget_cny=self.budget_cny)
        if self.per_call_max_cny is not None and cost > self.per_call_max_cny:
            raise BudgetExceeded("single call estimate %.4f CNY > per_call_max_cny %.4f (%s %s %s)" % (
                cost, self.per_call_max_cny, quote.provider, quote.model, context),
                spent_cny=self.spent(), estimate_cny=cost, budget_cny=self.budget_cny)
        if self.budget_cny is not None:
            spent = self.spent()
            if spent + cost > self.budget_cny + 1e-9:
                raise BudgetExceeded("budget exceeded: spent %.4f + estimate %.4f > budget %.4f (%s)" % (
                    spent, cost, self.budget_cny, context),
                    spent_cny=spent, estimate_cny=cost, budget_cny=self.budget_cny)
        return cost


# --------------------------------------------------------------------------- cli

def _fmt_table(rows, keys) -> str:
    if not rows:
        return "(empty)"
    headers = list(keys) + ["calls", "ok", "failed", "images", "cost_cny", "real_cost_cny",
                            "mock_cost_cny", "cost_per_image"]
    lines = ["  ".join(h[:18].ljust(18) for h in headers)]
    for row in rows:
        cells = []
        for key in keys:
            cells.append(str(row["group"].get(key, ""))[:18].ljust(18))
        cells += [str(row["calls"]).ljust(18), str(row["ok"]).ljust(18),
                  str(row["failed"]).ljust(18), str(row["images"]).ljust(18),
                  "%.4f" % row["cost_cny"], "%.4f" % row["real_cost_cny"],
                  "%.4f" % row["mock_cost_cny"],
                  ("%.4f" % row["cost_per_image"]) if row["cost_per_image"] is not None else "-"]
        lines.append("  ".join(c.ljust(18) for c in cells))
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="GuildRepaint provider cost ledger")
    ap.add_argument("command", nargs="?", default="summary",
                    choices=("summary", "tail", "verify"))
    ap.add_argument("--ledger", default=None)
    ap.add_argument("--by", default="provider,model")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--include-mock", action="store_true", default=True)
    ap.add_argument("--real-only", action="store_true")
    ap.add_argument("--budget", type=float, default=None)
    ap.add_argument("--routing", default=None)
    ap.add_argument("-n", "--limit", type=int, default=10)
    args = ap.parse_args(argv)

    routing_doc = None
    if args.routing:
        routing_doc = read_json(args.routing)
    ledger = CostLedger(args.ledger, routing_doc=routing_doc)
    include_mock = not args.real_only

    if args.command == "verify":
        records = ledger.records()
        bad = [r for r in records if r.get("corrupt_line")]
        print(json.dumps({"ledger": str(ledger.path), "records": len(records),
                          "corrupt": len(bad), "spent_cny": ledger.spent_cny(include_mock=include_mock)},
                         ensure_ascii=False, indent=1))
        return 0 if not bad else 1

    if args.command == "tail":
        records = ledger.records()[-max(1, args.limit):]
        for rec in records:
            print(json.dumps(rec, ensure_ascii=False))
        return 0

    keys = [k.strip() for k in str(args.by).split(",") if k.strip()]
    doc = ledger.summary(group_by=keys, include_mock=include_mock)
    if args.budget is not None:
        doc["budget_cny"] = float(args.budget)
        doc["remaining_cny"] = round(float(args.budget) - doc["totals"]["real_cost_cny"], 6)
    if args.json:
        print(json.dumps(doc, ensure_ascii=False, indent=1))
        return 0
    print("ledger : %s" % ledger.path)
    print("records: %d  (include_mock=%s)" % (len(ledger.records()), include_mock))
    print("group  : %s" % ",".join(doc["group_by"]))
    print(_fmt_table(doc["rows"], doc["group_by"]))
    t = doc["totals"]
    print("-" * 60)
    print("TOTAL calls=%d ok=%d failed=%d images=%d cost=%.4f real=%.4f mock=%.4f per_image=%s" % (
        t["calls"], t["ok"], t["failed"], t["images"], t["cost_cny"], t["real_cost_cny"],
        t["mock_cost_cny"], t["cost_per_image"]))
    if "remaining_cny" in doc:
        print("budget=%.2f remaining(real)=%.4f" % (doc["budget_cny"], doc["remaining_cny"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
