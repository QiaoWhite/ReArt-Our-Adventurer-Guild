"""Measure the real lip anchor on a mother artwork (CPU only).

背景: tools/anime_mouth_frames.py 把嘴画在裁切画布的固定比例上 (0.50 w / 0.135 h),
Tavi 实测真实口型差分中心在 0.50 w / 0.178 h —— 固定比例把嘴画到了头饰上
(Handoff/NPC抠图修复-第一轮.md 第 7.2 节). 本模块改成:

  脸 = 母版上部 45% 内、水平中段的最大肤色连通块 (alpha>128)
  眼线 = 脸框内 [0.25,0.65] 高度带里深色像素最多的行
  下巴 = 脸框下沿
  唇心 y = 眼线 + 0.62 x (下巴 - 眼线)   (动漫常用比例, 逐角色复核)
  唇宽 = 脸宽 x 0.18

输出 anchor 记录 (母版坐标): {cx, cy, half_w, half_h, face_box, eye_y, chin_y,
confidence, method, pending_human}. confidence=failed 时给出回退点并标 pending_human,
由人工在 overlay 图上确认后再跑帧生成; 不假装自动检测成功.

    python tools/mouth_anchor.py --art F:/dsh-tmp/anime-fix-art --output anchors.json \
        --overlay F:/dsh-tmp/npc-rebuild/audit/anchors.jpg
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

SKIN_RULE = dict(r_min=150, g_min=90, b_min=60, r_over_g=10, g_minus_b=-15)
DEFAULT_FALLBACK = (0.50, 0.135)


def skin_mask(rgb, alpha, top_frac=0.32):
    """肤色候选. 只取画幅上部的 32%: 全身对话立绘的头在 10-20% 高度,
    手/胸/腿的肤色块都在下面. 第一版取 45% 时 Barret 的手被当成脸
    (face_box 落在 y505-711 的胸腹部), 这是必须限制搜索域的原因."""
    rgb_i = rgb.astype(np.int16)
    r, g, b = rgb_i[:, :, 0], rgb_i[:, :, 1], rgb_i[:, :, 2]
    skin = ((r > SKIN_RULE["r_min"]) & (g > SKIN_RULE["g_min"]) & (b > SKIN_RULE["b_min"]) &
            (r > g + SKIN_RULE["r_over_g"]) & (g > b + SKIN_RULE["g_minus_b"]) & (alpha > 128))
    top = int(rgb.shape[0] * top_frac)
    skin[top:] = False
    return skin


def pick_face(skin):
    """多连通块里挑"最像头"的一块: 面积、长宽比、靠中轴."""
    lab, n = ndimage.label(skin, np.ones((3, 3), bool))
    if not n:
        return None
    h, w = skin.shape
    best = None
    for i in range(1, n + 1):
        ys, xs = np.nonzero(lab == i)
        area = len(ys)
        if area < 0.0012 * h * w:
            continue
        bw = xs.max() - xs.min() + 1
        bh = ys.max() - ys.min() + 1
        aspect = bw / max(1, bh)
        if not (0.42 <= aspect <= 2.4):
            continue
        centre = abs(((xs.min() + xs.max()) / 2.0) / w - 0.5)
        if centre > 0.30:
            continue
        score = area * (1.0 - 1.4 * centre) * (1.0 if 0.55 <= aspect <= 1.8 else 0.6)
        if best is None or score > best[0]:
            best = (score, i, [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1])
    if best is None:
        return None
    _score, index, box = best
    return index, box


def chin_from_width(mask, box, keep=0.55):
    """用逐行宽度剖面把脖子从脸的下沿切掉 (脖子比下颌窄)."""
    y0, y1 = box[1], box[3]
    x0, x1 = box[0], box[2]
    widths = mask[y0:y1, x0:x1].sum(axis=1).astype(np.float32)
    if widths.size < 8:
        return y1
    peak = int(np.argmax(widths))
    maxw = float(widths[peak])
    # 从上往下找下颌: 从最宽行往下, 宽度跌破 keep*maxw 的第一行就是脖子起点
    limit = peak + max(3, int((y1 - y0) * 0.09))
    chin = y1
    for row in range(peak, widths.size):
        if row <= limit:
            continue
        if widths[row] < keep * maxw:
            chin = y0 + row
            break
    return int(chin)


def luma(rgb):
    rgb_f = rgb.astype(np.float32)
    return 0.299 * rgb_f[:, :, 0] + 0.587 * rgb_f[:, :, 1] + 0.114 * rgb_f[:, :, 2]


def face_box(rgb, alpha):
    skin = skin_mask(rgb, alpha)
    picked = pick_face(skin)
    if picked is None:
        return None, skin, None
    index, box = picked
    return box, skin, index


LIP_RATIO = 0.55


def mouth_pixels(rgb, eye_y, chin_y, cx, face_w, expand=0.45):
    """在下巴以上、眼睛以下找"嘴"的像素: 暗色唇线或偏红的唇内.

    返回 (cy, cx, count) 或 None. 只在比例估计的附近搜, 防止把鼻子阴影/
    胡须/衣领当嘴; 找点与比例估计相差超过 0.18*(chin-eye) 时判定失败.
    """
    h, w = rgb.shape[:2]
    span = max(6.0, chin_y - eye_y)
    x0 = int(max(0, cx - face_w * expand))
    x1 = int(min(w, cx + face_w * expand))
    y0 = int(max(0, eye_y + 0.40 * span))
    y1 = int(min(h, chin_y + 1))
    if x1 - x0 < 6 or y1 - y0 < 6:
        return None
    sub = rgb[y0:y1, x0:x1].astype(np.int16)
    lum = 0.299 * sub[:, :, 0] + 0.587 * sub[:, :, 1] + 0.114 * sub[:, :, 2]
    dark = lum < 105
    red = (sub[:, :, 0] > sub[:, :, 1] + 45) & (sub[:, :, 0] > sub[:, :, 2] + 35) & (sub[:, :, 0] > 110)
    cand = dark | red
    if cand.sum() < 6:
        return None
    rows = cand.sum(axis=1)
    peak = int(np.argmax(rows))
    ys, xs = np.nonzero(cand)
    # 只保留峰值行 ±35% 带内的像素, 重心作为唇心
    band = np.abs(ys - peak) <= max(2, int(0.35 * cand.shape[0]))
    ys, xs = ys[band], xs[band]
    if len(ys) < 6:
        return None
    cy = int(round(y0 + ys.mean()))
    cxx = int(round(x0 + xs.mean()))
    return cy, cxx, int(len(ys))


def measure(art, pose, character, lip_ratio=LIP_RATIO):
    rgb = np.array(art.convert("RGB"))
    alpha = np.array(art.getchannel("A"))
    h, w = alpha.shape
    box, skin, index = face_box(rgb, alpha)
    notes = []   # 全部说明 (信息 + 降级)
    warn = []    # 只有这些会降置信度
    if box is None or index is None:
        cx = int(round(w * DEFAULT_FALLBACK[0]))
        cy = int(round(h * DEFAULT_FALLBACK[1]))
        return {"character": character, "pose": pose, "cx": cx, "cy": cy,
                "half_w": max(6, int(round(w * 0.018))), "half_h": max(3, int(round(w * 0.008))),
                "face_box": None, "eye_y": None, "chin_y": None,
                "confidence": "failed", "method": "fallback-canvas-fraction",
                "pending_human": True,
                "notes": ["画幅上部 32%% 内没有可信肤色块; 回退到固定比例 (%.2f w, %.3f h),"
                          " 待人工在 overlay 上确认实际唇位后再生成帧" % DEFAULT_FALLBACK]}
    lab, _n = ndimage.label(skin, np.ones((3, 3), bool))
    mask = lab == index
    # 与脸并在一起的手/肩: 取最宽行的那一段连续 run 作为脸的水平范围,
    # 用它把 bbox 裁到脸本身 (否则 cx 会被手拉偏, 唇宽也会变大)
    row_widths = mask[box[1]:box[3], box[0]:box[2]].sum(axis=1)
    peak_row = int(np.argmax(row_widths))
    run = mask[box[1] + peak_row, box[0]:box[2]]
    runs = []
    idx = np.flatnonzero(np.diff(np.concatenate([[0], run.view(np.int8), [0]])))
    for a, b in zip(idx[0::2], idx[1::2]):
        runs.append((a, b))
    if runs:
        # 眼睛/鼻影会在同一行把肤色切成几段: 间隔小于 15% 脸宽的段合起来,
        # 间隔大的 (贴着手/肩) 不合并
        gap = max(6, int(0.15 * (box[2] - box[0])))
        groups = [list(runs[0])]
        for a, b in runs[1:]:
            if a - groups[-1][1] <= gap:
                groups[-1][1] = b
            else:
                groups.append([a, b])
        a, b = max(groups, key=lambda r: r[1] - r[0])
        face_x0, face_x1 = box[0] + a, box[0] + b
        if (face_x1 - face_x0) >= 0.5 * (box[2] - box[0]):
            box = [int(face_x0), box[1], int(face_x1), box[3]]
    fw = box[2] - box[0]
    fh = box[3] - box[1]
    aspect = fw / max(1, fh)
    if aspect < 0.45 or aspect > 2.4:
        warn.append("脸框长宽比 %.2f 异常" % aspect)
    chin_y = chin_from_width(mask, box)
    if chin_y - box[1] < 0.35 * fh:
        msg = "宽度剖面切脖失败 (下巴 %d 太靠上), 退回脸框下沿" % chin_y
        notes.append(msg); warn.append(msg)
        chin_y = box[3]
    # 眼线: 只在下巴以上、脸框上沿以下找暗像素, 用重心而不是最强行
    sub = luma(rgb)[box[1]:chin_y, box[0]:box[2]]
    dark = (sub < 110).astype(np.float32)
    lo = int((chin_y - box[1]) * 0.18)
    hi = max(lo + 1, int((chin_y - box[1]) * 0.62))
    rows = dark[lo:hi].sum(axis=1)
    if rows.size and rows.max() > 0:
        ys, _xs = np.nonzero(dark[lo:hi])
        eye_y = int(round(box[1] + lo + (ys.mean() if len(ys) >= 30 else np.argmax(rows))))
    else:
        eye_y = box[1] + int(0.42 * (chin_y - box[1]))
        msg = "眼线没有暗像素, 用脸框 42% 高度代替"
        notes.append(msg); warn.append(msg)
    if chin_y - eye_y < 0.10 * fh:
        msg = "眼线与下巴距离过小"
        notes.append(msg); warn.append(msg)
    lip_y = int(round(eye_y + lip_ratio * (chin_y - eye_y)))
    lip_y = int(min(max(lip_y, eye_y + 0.18 * (chin_y - eye_y)), chin_y - 2))
    # 唇宽按眼线处的脸宽 (不含被并进来的手/肩)
    eye_row = min(max(eye_y - box[1], 0), mask.shape[0] - box[1] - 1)
    row_width = int(mask[box[1] + eye_row, box[0]:box[2]].sum())
    face_w = row_width if row_width > 0.55 * fw else fw
    xs_row = np.nonzero(mask[box[1] + eye_row, box[0]:box[2]])[0]
    cx = int(round(box[0] + (xs_row.min() + xs_row.max()) / 2.0)) if len(xs_row) else int(round((box[0] + box[2]) / 2.0))
    half_w = max(5, int(round(face_w * 0.18 / 2.0)))
    half_h = max(3, int(round(face_w * 0.07 / 2.0)))
    # 真实唇位: 在比例估计附近找嘴唇像素; 找不到就保留比例值并标 low
    method = "proportional(eye%.2f) " % lip_ratio
    found = mouth_pixels(rgb, eye_y, chin_y, cx, face_w)
    if found:
        mcy, mcx, count = found
        span = max(1, chin_y - eye_y)
        if abs(mcy - lip_y) <= 0.30 * span and abs(mcx - cx) <= 0.35 * face_w:
            lip_y = mcy
            cx = mcx
            method = "mouth-pixels+proportional "
        else:
            notes.append("检测到唇点 (y%d,x%d,%dpx) 但离比例估计太远, 采信比例值" % (mcy, mcx, count))
    else:
        notes.append("没有可靠的唇像素 (胡须/闭口/低对比), 用比例值 %.2f" % lip_ratio)
    confidence = "high"
    if fh < 0.05 * h:
        warn.append("脸框高度只有画幅的 %.1f%%, 可能把脖子/手当成脸" % (100.0 * fh / h))
    if not (0.05 * w <= face_w <= 0.35 * w):
        warn.append("眼线处脸宽 %d 占画幅 %.1f%%, 超出 5-35%% 的经验范围"
                    % (face_w, 100.0 * face_w / w))
    if fh > 0.30 * h:
        warn.append("脸框高度超过画幅 30%, 可能并进了手/肩")
    notes.extend(warn)
    confidence = "high" if not warn else "low"
    return {"character": character, "pose": pose, "cx": cx, "cy": lip_y,
            "half_w": half_w, "half_h": half_h, "face_box": box,
            "eye_y": int(eye_y), "chin_y": int(chin_y), "face_w": int(face_w),
            "lip_ratio": lip_ratio,
            "confidence": confidence,
            "method": "skin-component(top32%%) + width-profile chin + " + method,
            "pending_human": confidence != "high", "notes": notes}


def draw_overlay(art, anchor, scale=1.0):
    image = art.convert("RGB").copy()
    draw = ImageDraw.Draw(image)
    if anchor.get("face_box"):
        x0, y0, x1, y1 = anchor["face_box"]
        draw.rectangle([x0, y0, x1, y1], outline=(255, 210, 0), width=2)
        if anchor.get("eye_y") is not None:
            draw.line([x0, anchor["eye_y"], x1, anchor["eye_y"]], fill=(80, 200, 255), width=2)
        draw.line([x0, anchor["chin_y"], x1, anchor["chin_y"]], fill=(255, 120, 120), width=2)
    cx, cy = anchor["cx"], anchor["cy"]
    hw, hh = anchor["half_w"], anchor["half_h"]
    colour = {"high": (60, 240, 120), "low": (255, 200, 60), "failed": (255, 70, 90)}[anchor["confidence"]]
    draw.rectangle([cx - hw, cy - hh, cx + hw, cy + hh], outline=colour, width=2)
    draw.line([cx - hw * 2, cy, cx + hw * 2, cy], fill=colour, width=1)
    draw.line([cx, cy - hh * 2, cx, cy + hh * 2], fill=colour, width=1)
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--art", required=True, help="母版目录 <art>/<role>/<pose>.png")
    parser.add_argument("--output", required=True)
    parser.add_argument("--overlay", default=None)
    parser.add_argument("--characters", default="")
    parser.add_argument("--panel", type=int, default=260)
    parser.add_argument("--lip-ratio", type=float, default=LIP_RATIO,
                        help="唇心在眼线-下巴区间的位置 (动漫 0.5-0.62, 默认 0.55)")
    args = parser.parse_args()
    art_root = Path(args.art)
    wanted = [c.strip() for c in args.characters.split(",") if c.strip()]
    records = {}
    panels = []
    for role_dir in sorted(art_root.iterdir()):
        if not role_dir.is_dir():
            continue
        role = role_dir.name
        if wanted and role not in wanted:
            continue
        for path in sorted(role_dir.glob("*.png")):
            art = Image.open(path).convert("RGBA")
            anchor = measure(art, path.stem, role, args.lip_ratio)
            records[role + "/" + path.stem] = anchor
            if args.overlay and anchor["confidence"] != "high":
                panels.append((role + "/" + path.stem, art, anchor))
            print("%-26s %-6s cx %4d cy %4d face %s %s" % (
                role + "/" + path.stem, anchor["confidence"], anchor["cx"], anchor["cy"],
                anchor["face_box"], "; ".join(anchor["notes"])), flush=True)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.overlay:
        all_panels = []
        for role_dir in sorted(art_root.iterdir()):
            if not role_dir.is_dir() or (wanted and role_dir.name not in wanted):
                continue
            for path in sorted(role_dir.glob("*.png")):
                key = role_dir.name + "/" + path.stem
                art = Image.open(path).convert("RGBA")
                all_panels.append((key, draw_overlay(art, records[key])))
        if all_panels:
            ph = args.panel
            scale = ph / all_panels[0][1].height
            pw = round(all_panels[0][1].width * scale)
            cols = min(6, len(all_panels))
            rows = (len(all_panels) + cols - 1) // cols
            board = Image.new("RGB", (cols * (pw + 6) + 6, rows * (ph + 26) + 6), (18, 18, 24))
            draw = ImageDraw.Draw(board)
            for i, (key, img) in enumerate(all_panels):
                x = 6 + (i % cols) * (pw + 6)
                y = 6 + (i // cols) * (ph + 26)
                board.paste(img.resize((pw, ph), Image.Resampling.LANCZOS), (x, y))
                anchor = records[key]
                draw.text((x + 2, y + ph + 2), "%s %s" % (key, anchor["confidence"]),
                          fill={"high": (150, 240, 170), "low": (255, 220, 130),
                                "failed": (255, 120, 130)}[anchor["confidence"]])
            Path(args.overlay).parent.mkdir(parents=True, exist_ok=True)
            board.save(args.overlay, quality=90)
            print("overlay ->", args.overlay)
    print("anchors", len(records), "->", args.output)


if __name__ == "__main__":
    main()
