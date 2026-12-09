#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""GuildRepaint 流水线报告 + done flag（pipeline/report.py）.

输入
  * batch JSON（任务图声明）
  * state_dir/status.json（runner 写）
  * 0..N 个 QA metrics.json / exceptions.json / contact_sheet.png
  * 可选 --require-pass（默认 true）：只有流水线与机械验收都 PASS 才写 done.flag

输出
  report.md          固定模板的 Markdown 汇总
  done.flag          JSON，含 report/status/metrics/exceptions/contact sheet 的 sha256
  blocked.flag       非 PASS 时写的 JSON（含原因），并移除旧 done.flag

退出码：0 = PASS（可写 done flag）；2 = BLOCKED/FAIL；1 = 运行错误。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = Path(__file__).resolve().parent
VERSION = "1.0.0"


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def sha256_file(path, limit_mb=512):
    p = Path(path)
    st = p.stat()
    rec = {"path": str(p), "bytes": st.st_size}
    if st.st_size > limit_mb * 1024 * 1024:
        rec["sha256"] = None
        rec["hash_skipped"] = "size>%dMB" % limit_mb
        return rec
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    rec["sha256"] = h.hexdigest()
    return rec


def esc(text) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def fmt_seconds(s) -> str:
    if s is None:
        return "-"
    try:
        s = float(s)
    except Exception:
        return "-"
    if s < 90:
        return "%.1fs" % s
    m, sec = divmod(int(round(s)), 60)
    h, m = divmod(m, 60)
    return ("%dh%02dm%02ds" % (h, m, sec)) if h else ("%dm%02ds" % (m, sec))


def md_link(path, label=None) -> str:
    if not path:
        return "-"
    p = str(path).replace("\\", "/")
    return "[%s](%s)" % (label or Path(p).name, p)


def load_metrics(paths, state_dir):
    found = []
    for p in paths:
        if p and Path(p).is_file():
            found.append(p)
    qa_dir = Path(state_dir) / "qa"
    if qa_dir.is_dir():
        for p in sorted(qa_dir.glob("*/metrics.json")):
            if str(p) not in found:
                found.append(str(p))
    recs = []
    for p in found:
        try:
            rec = read_json(p)
            rec["_path"] = str(p)
            recs.append(rec)
        except Exception:
            continue
    return recs


def load_exceptions(paths, state_dir, metrics_recs):
    found = []
    for p in paths:
        if p and Path(p).is_file():
            found.append(p)
    qa_dir = Path(state_dir) / "qa"
    if qa_dir.is_dir():
        for p in sorted(qa_dir.glob("*/exceptions.json")):
            if str(p) not in found:
                found.append(str(p))
    recs = []
    for p in found:
        try:
            recs.append({"file": p, "data": read_json(p)})
        except Exception:
            continue
    if not recs:
        for m in metrics_recs:
            if m.get("failures") or m.get("warnings"):
                recs.append({"file": None, "data": {"stage": m.get("stage"),
                                                    "failures": m.get("failures", []),
                                                    "warnings": m.get("warnings", [])}})
    return recs


def verdict_of(status):
    summary = status.get("summary") or {}
    return summary.get("verdict") or "UNKNOWN"


def build_report(batch, status, metrics_recs, exc_recs, sheets, title, flag_path=None):
    L = []
    A = L.append
    summary = status.get("summary") or {}
    verdict = verdict_of(status)
    ts = now_iso()
    batch_info = status.get("batch") or {}
    tasks = status.get("tasks") or {}
    counts = summary.get("counts") or {}
    total_fail = sum(len((e.get("data") or {}).get("failures") or []) for e in exc_recs)
    total_warn = sum(len((e.get("data") or {}).get("warnings") or []) for e in exc_recs)
    gate_qa = [m for m in metrics_recs if (m.get("fail_mode") or "gate") != "screen"]
    screen_qa = [m for m in metrics_recs if (m.get("fail_mode") or "gate") == "screen"]
    blocking_fail = sum((m.get("counts") or {}).get("failures", 0) for m in gate_qa)
    screen_advisory = sum((m.get("counts") or {}).get("failures", 0) for m in screen_qa)
    qa_verdicts = [m.get("verdict") for m in gate_qa if m.get("verdict")]
    all_pass = verdict in ("PASS", "WARN") and all(v in ("PASS", "WARN") for v in qa_verdicts) \
        and blocking_fail == 0
    icon = "PASS" if all_pass else "BLOCKED"

    A("# %s · GuildRepaint 流水线报告" % (title or batch.get("id") or "batch"))
    A("")
    A("> 机器生成于 %s · runner %s · QA 版本 %s · **结论：%s**" % (
        ts, status.get("runner_version", "?"),
        ", ".join(sorted({str(m.get("qa_version")) for m in metrics_recs if m.get("qa_version")})) or "-",
        icon))
    A("")
    A("## 0. 结论")
    A("")
    A("| 项 | 值 |")
    A("|---|---|")
    A("| 流水线判定 | **%s**（exit_code=%s） |" % (verdict, summary.get("exit_code")))
    A("| 机械验收 | %d 个 QA stage（gate %d / screen %d），失败项 %d（其中 screen 仅提示 %d），警告 %d |" % (
        len(metrics_recs), len(gate_qa), len(screen_qa), total_fail, screen_advisory, total_warn))
    A("| 任务状态 | %s |" % (", ".join("%s=%s" % (k, v) for k, v in sorted(counts.items())) or "-"))
    A("| 人工里程碑 | %s |" % ("待办：" + ", ".join(summary.get("manual_blocked") or []) if summary.get("manual_blocked") else "无"))
    A("| 交付门 | %s |" % ("仅机械门通过；**不等于艺术验收**" if all_pass else "未通过，禁止进入下一环节"))
    if flag_path:
        A("| done flag | %s |" % md_link(flag_path))
    A("")
    A("**判定口径**：PASS = 任务图完成，且所有 gate 模式 QA 阈值通过（含仅警告）；"
      "screen 模式 QA 的失败只作为 advisory 记录（用于 A/B 筛选与 ranking），不阻断 done flag。"
      "BLOCKED_GATE / BLOCKED_MANUAL / FAIL 都必须人工处理后再续跑；"
      "机械 QA 只筛构图/配准/可读性/像素一致性，艺术质量仍需人眼或 LLM 看 contact sheet。")
    A("")

    A("## 1. 批次与运行")
    A("")
    A("| 项 | 值 |")
    A("|---|---|")
    A("| batch | %s |" % batch.get("id"))
    A("| batch 文件 | %s |" % md_link(batch.get("_file") or batch_info.get("file")))
    A("| batch sha256 | %s |" % (batch.get("_sha256") or batch_info.get("sha256")))
    A("| state dir | %s |" % status.get("state_dir"))
    A("| 模式 | %s%s |" % (status.get("mode"), "（resume）" if status.get("resume") else ""))
    A("| 起始 / 结束 | %s → %s |" % (status.get("started_at"), status.get("finished_at")))
    A("| max_hours | %s |" % ("-" if not status.get("max_hours") else "%.2f" % status["max_hours"]))
    A("| 退出码 | %s |" % summary.get("exit_code"))
    A("")

    A("## 2. 任务图执行")
    A("")
    A("| # | task | type | status | deps | 尝试 | 耗时 | gate |")
    A("|---|---|---|---|---|---|---|---|")
    for i, tid in enumerate(tasks.keys(), 1):
        t = tasks[tid] or {}
        deps = ",".join(t.get("deps") or []) or "-"
        gate = t.get("gate") or {}
        if not t.get("gate_flag"):
            gate_s = "-"
        elif gate.get("ok"):
            gate_s = "ok"
        else:
            gate_s = "missing:" + ",".join(Path(x).name for x in gate.get("missing", []))
        A("| %d | %s | %s | **%s** | %s | %s | %s | %s |" % (
            i, tid, t.get("type"), t.get("status"), deps,
            len(t.get("attempts") or []) or "-", fmt_seconds(t.get("seconds")), gate_s))
    A("")
    blocked = [(t.get("id"), t.get("status"), t.get("error")) for t in tasks.values()
               if t.get("status") not in ("ok", "cached")]
    if blocked:
        A("**未完成/被阻断的任务**：")
        A("")
        for tid, st, err in blocked:
            A("- %s → **%s**：%s" % (tid, st, esc(err or "")))
        A("")

    gen_rows = []
    for tid, t in tasks.items():
        g = t.get("generate") or {}
        if g:
            gen_rows.append((tid, g))
    if gen_rows:
        A("### 2.1 生成阶段（type=generate，providers 层）")
        A("")
        A("| task | mode | route | prompts | images | PASS/RETRY/QA_FAIL | WATERMARK | DEWATERMARKED | FINAL_READY | real CNY | mock CNY | run_id |")
        A("|---|---|---|---|---|---|---|---|---|---|---|---|")
        total_real = 0.0
        total_mock = 0.0
        for tid, g in gen_rows:
            counts = g.get("counts") or {}
            cost = g.get("cost") or {}
            total_real += float(cost.get("real_cny") or 0)
            total_mock += float(cost.get("mock_cny") or 0)
            watermark = int(counts.get("WATERMARK") or 0)
            dewatermarked = int(counts.get("DEWATERMARKED") or 0)
            final_ready = int(counts.get("FINAL_READY") or 0)
            run_id = str(g.get("run_id") or "")
            if watermark:
                run_id += " ⚠"
            A("| %s | %s | %s | %s | %s | %s/%s/%s | %s | %s | %s | %.4f | %.4f | %s |" % (
                tid, g.get("mode"), g.get("route"), counts.get("prompts"), counts.get("images"),
                counts.get("PASS"), counts.get("RETRY"), counts.get("QA_FAIL"),
                watermark, dewatermarked, final_ready,
                float(cost.get("real_cny") or 0), float(cost.get("mock_cny") or 0), run_id))
        A("")
        A("成本合计：real CNY %.4f / mock CNY %.4f（mock 不计费；免费档 billing=real-free 的 cost 仍记 0；real=0 表示全程未发生付费调用）。" % (
            total_real, total_mock))
        if any(int((g.get("counts") or {}).get("WATERMARK") or 0) for _tid, g in gen_rows):
            A("")
            A("⚠ = counts.WATERMARK > 0：该任务含带 AI 生成水印的条目，不能直接进 final（见该任务 manifest 的水印检测）。")
        if any(int((g.get("counts") or {}).get("DEWATERMARKED") or 0) for _tid, g in gen_rows):
            A("")
            A("DEWATERMARKED>0 表示该任务有图执行了去水印（用户 2026-12-10 授权），provenance 见该任务 qa/dewatermark.json；"
              "DEWATERMARKED=1 且 WATERMARK=0 是清理干净的好状态，不是告警。")
        A("")
        for tid, g in gen_rows:
            A("- %s manifest：%s" % (tid, md_link(g.get("manifest"))))
        A("")

    A("## 3. 机械验收 (QA)")
    A("")
    if not metrics_recs:
        A("> 本批次没有 QA stage。")
        A("")
    for idx, m in enumerate(metrics_recs, 1):
        stage = m.get("stage")
        mc = m.get("counts") or {}
        A("### 3.%d %s — %s" % (idx, stage, m.get("verdict")))
        A("")
        A("| 项 | 值 |")
        A("|---|---|")
        A("| verdict | **%s**（fail_mode=%s） |" % (m.get("verdict"), m.get("fail_mode")))
        A("| pairs / 失败 / 警告 | %s / %s / %s |" % (mc.get("pairs", "-"), mc.get("failures", "-"),
                                                     mc.get("warnings", "-")))
        A("| thresholds | %s sha256=%s |" % (m.get("thresholds", {}).get("file"),
                                             (m.get("thresholds", {}).get("sha256") or "")[:16]))
        mpath = m.get("_path") or (Path(status.get("state_dir", "")) / "qa" / str(stage) / "metrics.json")
        epath = Path(str(mpath)).with_name("exceptions.json")
        A("| metrics / exceptions | %s / %s |" % (md_link(mpath, "metrics.json"),
                                                  md_link(epath if Path(epath).is_file() else None, "exceptions.json")))
        A("")
        pairs = m.get("pairs") or []
        if pairs:
            A("| pair | reg_px | peak | ncc_edge | MAD | alpha IoU | edge× | r64 NCC |")
            A("|---|---|---|---|---|---|---|---|")
            for p in pairs[:24]:
                A("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
                    esc(p.get("name")), p.get("registration_px"), p.get("registration_peak"),
                    p.get("ncc_edge"), p.get("mad"), p.get("alpha_iou"),
                    p.get("edge_energy_ratio"), p.get("readable64_ncc")))
            if len(pairs) > 24:
                A("| … | | | | | | | |")
            A("")
        agg = m.get("aggregates") or {}
        if agg:
            A("聚合：" + "；".join("%s mean=%s n=%s" % (k, v.get("mean"), v.get("n")) for k, v in agg.items()))
            A("")
    for sheet in sheets:
        A("![contact sheet](%s)" % str(sheet).replace("\\", "/"))
        A("")
        A("contact sheet：%s" % md_link(sheet))
        A("")

    A("## 4. 异常清单")
    A("")
    if total_fail == 0 and total_warn == 0:
        A("无失败、无警告。")
        A("")
    for e in exc_recs:
        data = e.get("data") or {}
        fails = data.get("failures") or []
        warns = data.get("warnings") or []
        A("### %s（失败 %d / 警告 %d）" % (data.get("stage") or Path(str(e.get("file"))).parent.name,
                                          len(fails), len(warns)))
        A("")
        if fails:
            A("| kind | metric | pair/file | value | threshold | detail |")
            A("|---|---|---|---|---|---|")
            for f in fails[:80]:
                thr = json.dumps(f.get("threshold"), ensure_ascii=False) if f.get("threshold") else "-"
                A("| %s | %s | %s | %s | %s | %s |" % (
                    f.get("kind"), esc(f.get("metric")), esc(f.get("pair") or f.get("file") or "-"),
                    f.get("value"), esc(thr)[:80], esc(f.get("detail"))))
            A("")
        if warns:
            A("<details><summary>警告 %d 条</summary>" % len(warns))
            A("")
            for w in warns[:40]:
                A("- %s: %s" % (w.get("metric") or w.get("kind"), esc(w.get("detail"))))
            A("")
            A("</details>")
            A("")
        if e.get("file") and (fails or warns):
            A("原始文件：%s" % md_link(e["file"]))
            A("")

    A("## 5. 产物与哈希")
    A("")
    A("| task | path | bytes | sha256 |")
    A("|---|---|---|---|")
    rows = 0
    for tid, t in tasks.items():
        for o in (t.get("outputs") or []):
            if not isinstance(o, dict):
                o = {"path": str(o)}
            rows += 1
            if rows > 120:
                continue
            A("| %s | %s | %s | %s |" % (tid, o.get("path"), o.get("bytes"),
                                         (o.get("sha256") or "—")[:16]))
    if rows == 0:
        A("| - | - | - | - |")
    if rows > 120:
        A("")
        A("（仅显示前 120 个产物；完整列表见 status.json）")
    A("")

    A("## 6. 复现")
    A("")
    A("```bash")
    A("# 干跑计划（不执行任何子进程）")
    A("python pipeline/runner.py --dry-run --batch \"%s\"" % (batch.get("_file") or ""))
    A("")
    A("# 首次运行 / 断点续跑")
    A("python pipeline/runner.py --batch \"%s\"%s" % (
        batch.get("_file") or "",
        (" --max-hours %.2f" % status["max_hours"]) if status.get("max_hours") else ""))
    A("python pipeline/runner.py --batch \"%s\" --resume" % (batch.get("_file") or ""))
    A("")
    A("# 单独重跑某个 QA stage（示例）")
    A("python pipeline/qa.py --stage <stage> --out <dir> --images <dir> --ref <dir>")
    A("```")
    A("")
    A("环境：python %s；输出目录 %s；日志 %s。" % (sys.version.split()[0], status.get("state_dir"),
                                                  Path(status.get("state_dir", "")) / "logs"))
    A("")
    A("## 7. 限制与未验收项")
    A("")
    limits = []
    report_cfg = batch.get("report") or {}
    limits += report_cfg.get("limits") or []
    limits += batch.get("limits") or []
    if not limits:
        limits = ["机械 QA 通过不等于艺术验收；contact sheet 仍需人眼/LLM 审查一次。"]
    for x in limits:
        A("- " + str(x))
    A("")
    return "\n".join(L) + "\n", all_pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="GuildRepaint pipeline report + done flag")
    ap.add_argument("--batch", required=True)
    ap.add_argument("--state-dir", required=True)
    ap.add_argument("--metrics", action="append", default=[])
    ap.add_argument("--exceptions", action="append", default=[])
    ap.add_argument("--contact-sheet", action="append", default=[])
    ap.add_argument("--out", default=None)
    ap.add_argument("--flag", default=None)
    ap.add_argument("--blocked-flag", default=None)
    ap.add_argument("--title", default="")
    ap.add_argument("--require-pass", action="store_true", default=True)
    ap.add_argument("--no-require-pass", dest="require_pass", action="store_false")
    args = ap.parse_args(argv)

    batch = read_json(args.batch)
    batch["_file"] = str(Path(args.batch).resolve())
    batch["_sha256"] = sha256_file(args.batch).get("sha256")
    state_dir = Path(args.state_dir)
    status_file = state_dir / "status.json"
    if not status_file.is_file():
        print("FATAL: status.json not found: %s" % status_file)
        return 1
    status = read_json(status_file)
    status_sha = sha256_file(status_file)
    metrics_recs = load_metrics(args.metrics, state_dir)
    exc_recs = load_exceptions(args.exceptions, state_dir, metrics_recs)
    sheets = []
    for p in list(args.contact_sheet) + [str(x) for x in (state_dir / "qa").glob("*/contact_sheet*.png")]:
        if p and Path(p).is_file() and p not in sheets:
            sheets.append(p)
    out_md = Path(args.out) if args.out else state_dir / "report.md"
    flag = Path(args.flag) if args.flag else state_dir / "done.flag"
    blocked_flag = Path(args.blocked_flag) if args.blocked_flag else state_dir / "blocked.flag"
    title = args.title or batch.get("title") or batch.get("id")

    md, all_pass = build_report(batch, status, metrics_recs, exc_recs, sheets, title, flag_path=None)
    if all_pass:
        md, _ = build_report(batch, status, metrics_recs, exc_recs, sheets, title, flag_path=flag)
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(md, encoding="utf-8")
    report_hash = sha256_file(out_md)

    thresholds = []
    for m in metrics_recs:
        t = (m.get("thresholds") or {})
        if t.get("file") and all(t.get("file") != x["file"] for x in thresholds):
            thresholds.append({"file": t.get("file"), "sha256": t.get("sha256")})
    qa_versions = sorted({str(m.get("qa_version")) for m in metrics_recs if m.get("qa_version")})
    metric_files = []
    for m in metrics_recs:
        p = m.get("_path")
        if p and Path(p).is_file() and str(p) not in metric_files:
            metric_files.append(str(p))
    base = {
        "schema": "guildrepaint.pipeline.flag/1",
        "verdict": "PASS" if all_pass else "BLOCKED",
        "batch": {"id": batch.get("id"), "file": args.batch,
                  "sha256": batch.get("_sha256") or status.get("batch", {}).get("sha256")},
        "state_dir": str(state_dir),
        "generated_at": now_iso(),
        "runner_version": status.get("runner_version"),
        "qa_versions": qa_versions,
        "report": report_hash,
        "status": {"path": str(status_file), "sha256": status_sha.get("sha256"),
                   "note": "snapshot at report time; runner appends report metadata afterwards"},
        "metrics": [sha256_file(p) for p in metric_files],
        "exceptions": [{"path": str(e.get("file")), **sha256_file(e.get("file"))}
                       for e in exc_recs if e.get("file") and Path(str(e.get("file"))).is_file()],
        "contact_sheets": [sha256_file(s) for s in sheets],
        "thresholds": thresholds,
        "summary": status.get("summary"),
        "limits": (batch.get("report") or {}).get("limits") or batch.get("limits") or [],
    }
    if all_pass:
        write_json(flag, base)
        if blocked_flag.is_file():
            blocked_flag.unlink()
        print(json.dumps({"verdict": "PASS", "report": str(out_md), "flag": str(flag),
                          "report_sha256": report_hash.get("sha256")}, ensure_ascii=False))
        return 0
    reasons = {"verdict": verdict_of(status),
               "summary": status.get("summary"),
               "qa_failures": [{"stage": m.get("stage"),
                                "failures": (m.get("counts") or {}).get("failures"),
                                "verdict": m.get("verdict")} for m in metrics_recs
                               if m.get("verdict") not in ("PASS", "WARN")],
               "exceptions": [str(e.get("file")) for e in exc_recs if e.get("file")]}
    base["blocked_reasons"] = reasons
    write_json(blocked_flag, base)
    if flag.is_file():
        flag.unlink()
    print(json.dumps({"verdict": "BLOCKED", "report": str(out_md), "blocked_flag": str(blocked_flag),
                      "reasons": reasons}, ensure_ascii=False, default=str)[:2500])
    return 2 if args.require_pass else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(1)