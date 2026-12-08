"""matte_v2 -- NPC 遮罩第二版管线 (CPU only), 不改变旧流程.

目标 (Handoff/NPC抠图修复-第一轮.md 第 1.2 节的两个真凶 + 交付口径):
  1. 白色衣物感知: 不再用 near_white 判据删像素; 人物轮廓内部的高亮低饱和
     区域 (白袍/白甲/白靴) 显式登记为 protected_white, 一律 alpha=255 且
     RGB 原样保留; 同时禁止色键证据在这些像素上投否决票.
  2. 边缘去染只为混合带服务: despill 只作用在 0<alpha<255 且位于轮廓带
     (band) 内的像素, 并且只按两色混合模型反解的 F 写回; alpha==255 的
     RGB 与源图逐字节相同 (脚本自检并写进 stats).
  3. 连通域 / 直线框: 背景证据只认与画布边缘连通的同色相区域; 白框用
     "白色 + 细 + 长 + 轴对齐" 的直线段连通域检测, 并按人物保护区截断,
     作为额外的背景强证据, 而不是靠"删所有白色".
  4. 可选第二证据: rembg[cpu] isnet-anime (隔离 venv), 只用于给轮廓;
     两份证据只在 rim 带内合成, 带外直接采信分割 + 拓扑.

明确不做: 全图色键删像素 / near_white / 最大连通块 / 按亮度或饱和度删像素 /
自动补画. 封闭透明孔只报出交人工复核.

用法:
    python tools/matte_v2.py --input F:/dsh-tmp/npc-art/anime-new \
        --output F:/dsh-tmp/npc-rebuild/matte \
        --report F:/dsh-tmp/npc-rebuild/matte-report.json

    # 已缓存概率图时跳过 rembg (快 3-10 倍, 结果等价):
    python tools/matte_v2.py --input ... --output ... --prob-dir F:/dsh-tmp/npc-rebuild/prob

    # 单文件
    python tools/matte_v2.py --input F:/dsh-tmp/npc-art/anime-new/Eden/Worried.png --output out
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

DEFAULTS = dict(
    band=6,               # 轮廓混合带宽度 (px)
    p_fg=128,             # 分割概率 >= 该值算人物
    p_hi=200,             # 高置信人物 (用于保护白布与拒绝否决)
    chroma_tol=0.075,     # log 色比的通道标准差上限 (= 同色相)
    luma_floor=-0.85,     # 允许背景软阴影变暗的下限
    luma_ceil=0.85,       # 允许背景高光变亮的上限
    residual_max=55.0,    # 两色混合模型残差上限, 超过则退回分割结论
    despill_floor=0.15,   # alpha 低于该值不做反解 (数值不稳定)
    white_min=215,        # 白衣判据: 最小通道
    white_spread=34,      # 白衣判据: 通道极差
    frame_min_frac=0.30,  # 白框: 直线段至少占画幅的该比例
    frame_max_thick=6,    # 白框: 线宽上限
    hole_min=40,          # 封闭孔上报的最小面积
    key_bin=16,           # 背景色众数直方图分箱
    key_peak_min=0.18,    # 众数占边框比例下限, 低于则 key_uncertain
)


# ------------------------------------------------------------------ 背景估计
def border_pixels(rgb, ring=4):
    h, w = rgb.shape[:2]
    return np.concatenate([rgb[:ring].reshape(-1, 3), rgb[-ring:].reshape(-1, 3),
                           rgb[:, :ring].reshape(-1, 3), rgb[:, -ring:].reshape(-1, 3)])


def estimate_key(rgb, ring=4, bin_size=16, peak_min=0.18):
    """边框环的颜色众数 + 该众数邻域的中位色.

    比"边框环中位色"稳: 当画面边缘有光环/头冠/渐变时 (Saintess dev 最大 193),
    中位色会被拉偏, 众数仍然指向真正的键色. 众数占比过低时返回 uncertain,
    后续关闭色键否决, 只用分割.
    """
    border = border_pixels(rgb, ring).astype(np.int32)
    nbin = max(2, 256 // int(bin_size))
    q = np.clip(border // int(bin_size), 0, nbin - 1)
    keys = (q[:, 0] * nbin + q[:, 1]) * nbin + q[:, 2]
    counts = np.bincount(keys, minlength=nbin ** 3)
    peak = int(np.argmax(counts))
    share = float(counts[peak] / max(1, keys.size))
    pz, py, px = peak // (nbin * nbin), (peak // nbin) % nbin, peak % nbin
    near = ((np.abs(q[:, 0] - pz) <= 1) & (np.abs(q[:, 1] - py) <= 1) & (np.abs(q[:, 2] - px) <= 1))
    if near.sum() < 8:
        key = np.median(border, axis=0)
    else:
        key = np.median(border[near], axis=0)
    inside = np.abs(border - key).max(axis=1)
    mad = float(np.median(inside))
    return key.astype(np.float32), mad, share, bool(share >= peak_min)


def key_profile(key):
    key = np.asarray(key, np.float32)
    return {"key": [round(float(v), 1) for v in key],
            "light": bool(key.min() > 200),
            "spread": float(key.max() - key.min())}


def colour_distance(rgb, key):
    return np.linalg.norm(rgb.astype(np.float32) - np.asarray(key, np.float32)[None, None, :], axis=2)


def log_chroma(rgb, key):
    k = np.asarray(key, np.float32)[None, None, :]
    ratio = np.log((rgb.astype(np.float32) + 1.0) / (k + 1.0))
    return ratio.mean(axis=2), ratio.std(axis=2)


def background_evidence(rgb, key, chroma_tol=0.075, luma_floor=-0.85, luma_ceil=0.85):
    """与键色同色相 (允许阴影变暗/高光变亮) 且与画布边缘连通 = 画面背景.

    只做"这里是背景"的证据, 不直接删像素: 它在 build_matte 里只否决轮廓.
    """
    luma, chroma = log_chroma(rgb, key)
    like = (chroma <= chroma_tol) & (luma >= luma_floor) & (luma <= luma_ceil)
    lab, n = ndimage.label(like)
    if not n:
        return like, np.zeros(like.shape, bool), luma, chroma
    edge = np.concatenate([lab[0, :], lab[-1, :], lab[:, 0], lab[:, -1]])
    labels = {int(v) for v in edge if v}
    bg = np.isin(lab, list(labels)) if labels else np.zeros(like.shape, bool)
    return like, bg, luma, chroma


# ------------------------------------------------------------------ 白衣 / 白框
def white_garment_mask(rgb, silhouette, band=6, white_min=215, white_spread=34):
    """高亮低饱和且在人物轮廓内部的像素 = 白衣/白甲/白靴的保护集.

    旧管线的 near_white 把这类像素判成背景 (Eden 多删 85,336 px). 这里反过来:
    轮廓内部的白像素只做保护与标记, 永不因颜色被删.
    """
    rgbf = rgb.astype(np.float32)
    white = (rgbf.min(axis=2) >= white_min) & ((rgbf.max(axis=2) - rgbf.min(axis=2)) <= white_spread)
    inner = ndimage.binary_erosion(silhouette, ndimage.generate_binary_structure(2, 1),
                                   iterations=max(1, band // 2))
    core = white & inner
    near = white & silhouette
    return white, core, near


def detect_frame_lines(rgb, person, band=6, min_frac=0.30, max_thick=6):
    """检测"白色 + 细 + 长 + 轴对齐"的直线段 (Luana 的矩形白框).

    不按"删除所有白色"处理白甲白靴, 只认几何: 行/列上连续白色 >= min_frac 画幅,
    并且该带厚度 <= max_thick. 结果再按人物保护区截断 (protect = dilate(person)).
    """
    rgb_i = rgb.astype(np.int16)
    white = (rgb_i.min(axis=2) >= 200) & ((rgb_i.max(axis=2) - rgb_i.min(axis=2)) <= 30)
    # 笔画宽度: 到最近非白的距离. 白甲/白靴/白袍内部厚度远超 max_thick,
    # 只有细线 (<= max_thick) 才可能是框线; 逐像素判定, 不用连通域 bbox
    # (矩形框连成一体时 bbox 会退化成整个画幅, 这是第一版的 bug).
    thick = ndimage.distance_transform_edt(white)
    thin = white & (thick <= max_thick / 2.0 + 0.5)
    h, w = white.shape
    mask = np.zeros((h, w), bool)
    info = {"hruns": 0, "vruns": 0, "thin_px": int(thin.sum())}
    min_len = max(8, int(round(min_frac * w)))
    for y in range(h):
        row = thin[y]
        if not row.any():
            continue
        idx = np.flatnonzero(np.diff(np.concatenate([[0], row.view(np.int8), [0]])))
        for a, b in zip(idx[0::2], idx[1::2]):
            if b - a >= min_len:
                mask[y, a:b] = True
                info["hruns"] += 1
    min_len_v = max(8, int(round(min_frac * h)))
    for x in range(w):
        col = thin[:, x]
        if not col.any():
            continue
        idx = np.flatnonzero(np.diff(np.concatenate([[0], col.view(np.int8), [0]])))
        for a, b in zip(idx[0::2], idx[1::2]):
            if b - a >= min_len_v:
                mask[a:b, x] = True
                info["vruns"] += 1
    lab, n = ndimage.label(mask)
    keep = np.zeros_like(mask)
    for i in range(1, n + 1):
        comp = lab == i
        ys, xs = np.nonzero(comp)
        if not len(ys):
            continue
        bw = xs.max() - xs.min() + 1
        bh = ys.max() - ys.min() + 1
        if max(bw, bh) >= min_len:
            keep |= comp
    protect = ndimage.binary_dilation(person, iterations=3)
    kill = keep & ~protect
    info.update({"frame_px": int(keep.sum()), "killed_px": int(kill.sum()),
                 "protected_px": int((keep & protect).sum())})
    return kill, keep, info


# ------------------------------------------------------------------ 分割证据
def rembg_probability(image, session=None):
    """rembg[cpu] isnet-anime 的单通道人物概率 (0..255). 需在隔离 venv 里运行."""
    from rembg import new_session, remove
    if session is None:
        session = new_session("isnet-anime")
    mask = remove(image, session=session, only_mask=True, post_process_mask=False)
    if mask.mode not in ("L", "I"):
        mask = mask.convert("L")
    return np.array(mask, np.uint8)


def fallback_probability(rgb, key):
    """无分割模型时的退化轮廓: 与键色的距离做软阈值 (只用于冒烟测试)."""
    d = colour_distance(rgb, key)
    lo, hi = 40.0, 110.0
    p = np.clip((d - lo) / (hi - lo), 0.0, 1.0)
    return (p * 255).astype(np.uint8)


# ------------------------------------------------------------------ 主流程
def build_matte(rgb_u8, prob, key=None, extra_bg=None, **kw):
    cfg = dict(DEFAULTS)
    cfg.update(kw)
    band = int(cfg["band"])
    rgb = np.asarray(rgb_u8)
    H, W = rgb.shape[:2]
    rgb_f = rgb.astype(np.float32)
    if key is None:
        key, _mad, _share, _ok = estimate_key(rgb)
    key = np.asarray(key, np.float32)
    key_ok = bool(kw.get("key_ok", True))
    P = np.asarray(prob, np.int16)

    like, bg_topology, luma, chroma = background_evidence(
        rgb, key, cfg["chroma_tol"], cfg["luma_floor"], cfg["luma_ceil"])
    # 键色不可信 (边框环不是单色, 例如底部有阴影/地面) 时, 色键证据只能用在
    # 轮廓外; 轮廓内一律以分割为准, 否则会像 Emily/Sad 那样被"否决"掉 10 万像素.
    veto_enabled = key_ok
    if not veto_enabled:
        bg_topology = np.zeros_like(bg_topology)
    extra_px = 0
    if extra_bg is not None and np.any(extra_bg):
        extra_px = int(np.asarray(extra_bg, bool).sum())
        bg_topology = bg_topology | np.asarray(extra_bg, bool)

    # --- 轮廓 / 混合带 ---
    S = P >= int(cfg["p_fg"])
    S = ndimage.binary_closing(S, np.ones((3, 3), bool))
    S = ndimage.binary_fill_holes(S) if False else S   # 不填洞: 封闭发缝必须能透
    dist_in = ndimage.distance_transform_edt(S)
    dist_out = ndimage.distance_transform_edt(~S)
    rim = (S & (dist_in <= band)) | (~S & (dist_out <= band))

    # --- 白衣保护 ---
    white, white_core, white_near = white_garment_mask(
        rgb, S, band, cfg["white_min"], cfg["white_spread"])

    # --- 白框 (可选外部传入, 默认内部检测) ---
    frame_mask = extra_bg if extra_bg is not None else None
    frame_info = {"frame_px": 0, "killed_px": 0, "protected_px": 0}
    if frame_mask is None and cfg.get("frame_lines", True):
        frame_mask, _keep, frame_info = detect_frame_lines(
            rgb, S, band, cfg["frame_min_frac"], cfg["frame_max_thick"])

    fg_hard = (S & ~rim & ~bg_topology) | (white_core & ~bg_topology & ~frame_mask)
    # 白衣在混合带里也保: 只用分割结果 (概率高就是前景)
    hard_white_fg = white_near & (P >= int(cfg["p_hi"])) & ~frame_mask
    fg_hard |= hard_white_fg
    veto = S & bg_topology & ~white_core          # 色键拓扑一票否决 (白衣除外)
    bg_hard = (~S & ~rim) | veto | (frame_mask & ~ndimage.binary_dilation(fg_hard, iterations=1))
    unknown = rim & ~fg_hard & ~bg_hard & ~frame_mask

    alpha = np.zeros((H, W), np.float32)
    alpha[fg_hard] = 1.0
    rejected = 0
    if unknown.any() and fg_hard.any() and veto_enabled:
        idx = ndimage.distance_transform_edt(~fg_hard, return_distances=False,
                                             return_indices=True)
        F = rgb_f[idx[0], idx[1]]
        B = key[None, None, :]
        V = F - B
        vv = np.sum(V * V, axis=2)
        usable = unknown & (vv > 900.0)
        num = np.sum((rgb_f - B) * V, axis=2)
        a = np.zeros((H, W), np.float32)
        a[usable] = np.clip(num[usable] / vv[usable], 0.0, 1.0)
        rec = a[:, :, None] * V + B
        resid = np.linalg.norm(rgb_f - rec, axis=2)
        bad = usable & (resid > cfg["residual_max"])
        a[bad] = (P[bad] >= int(cfg["p_fg"])).astype(np.float32)
        rest = unknown & ~usable
        a[rest] = (P[rest] >= int(cfg["p_fg"])).astype(np.float32)
        alpha[unknown] = a[unknown]
        rejected = int(bad.sum())

    if unknown.any() and not veto_enabled:
        # 键色不可信: 混合带直接用分割概率过渡, 不做两色反解
        alpha[unknown] = (P[unknown].astype(np.float32) / 255.0)
        rejected = -1
    alpha = np.clip(alpha, 0.0, 1.0)
    alpha_u8 = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    alpha_u8[alpha >= 0.999] = 255
    alpha_u8[bg_hard & ~fg_hard] = 0

    # --- 去染: 只在混合带内 0<alpha<255 的像素, 按混合模型反解 F ---
    out = rgb.copy()
    edge = (alpha_u8 > 0) & (alpha_u8 < 255) & rim
    m = edge & (alpha > cfg["despill_floor"])
    if m.any():
        aa = alpha[m][:, None]
        Bc = key[None, :]
        Fc = (rgb_f[m] - (1.0 - aa) * Bc) / np.maximum(aa, 1e-3)
        out[m] = np.clip(Fc, 0, 255).astype(np.uint8)

    tri = np.full((H, W), 128, np.uint8)
    tri[fg_hard] = 255
    tri[bg_hard] = 0

    changed = (out != rgb).any(axis=2)
    stats = {
        "size": [W, H],
        "key_colour": [round(float(v), 1) for v in key],
        "key_ok": key_ok,
        "fg_pct": round(float((alpha_u8 == 255).mean() * 100), 3),
        "visible_pct": round(float((alpha_u8 > 0).mean() * 100), 3),
        "rim_px": int(unknown.sum()),
        "bg_topology_px": int(bg_topology.sum()),
        "extra_bg_px": extra_px,
        "frame": frame_info,
        "contour_veto_px": int(veto.sum()),
        "white_px": int(white.sum()),
        "white_core_px": int(white_core.sum()),
        "white_kept_px": int((white_near & (alpha_u8 == 255)).sum()),
        "white_dropped_px": int((white_near & (alpha_u8 == 0)).sum()),
        "alpha_unique": int(np.unique(alpha_u8).size),
        "soft_px": int(((alpha_u8 > 0) & (alpha_u8 < 255)).sum()),
        "unmix_model_rejected_px": rejected,
        "changed_rgb_px": int(changed.sum()),
        "changed_rgb_px_with_alpha255": int((changed & (alpha_u8 == 255)).sum()),
        "residual_key_in_visible": int(((alpha_u8 >= 200) & (colour_distance(out, key) < 60)).sum()),
    }
    return {"alpha": alpha_u8, "rgb": out, "tri": tri, "stats": stats,
            "bg_topology": bg_topology, "fg_hard": fg_hard, "unknown": unknown,
            "silhouette": S, "rim": rim, "white": white, "frame_mask": frame_mask}


# ------------------------------------------------------------------ 审计
def hole_audit(alpha, min_size=40):
    fg = alpha > 127
    holes = ndimage.binary_fill_holes(fg) & ~fg
    lab, n = ndimage.label(holes)
    out = []
    if not n:
        return out
    sizes = ndimage.sum(holes, lab, range(1, n + 1))
    h, w = alpha.shape
    for i in range(n):
        if sizes[i] < min_size:
            continue
        ys, xs = np.nonzero(lab == i + 1)
        out.append({"size": int(sizes[i]),
                    "bbox": [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1],
                    "touches_edge": bool(xs.min() == 0 or ys.min() == 0 or
                                         xs.max() == w - 1 or ys.max() == h - 1)})
    out.sort(key=lambda r: -r["size"])
    return out


def crop_to_alpha(alpha, margin=0):
    ys, xs = np.nonzero(alpha > 0)
    if not len(ys):
        raise ValueError("alpha is empty")
    h, w = alpha.shape
    return (max(0, int(xs.min()) - margin), max(0, int(ys.min()) - margin),
            min(w, int(xs.max()) + 1 + margin), min(h, int(ys.max()) + 1 + margin))


def to_rgba(rgb, alpha):
    return np.dstack([rgb, alpha])


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


# ------------------------------------------------------------------ 批处理
def iter_inputs(root):
    root = Path(root)
    if root.is_file():
        yield root
        return
    for path in sorted(root.rglob("*.png")):
        if path.stem.endswith("_2k") or path.name.endswith("-matted.png"):
            continue
        yield path


def load_prob(path, prob_dir, session_ref, use_rembg, cfg):
    """概率图: 命中缓存就读, 否则 rembg 推理并落盘 (记录耗时)."""
    if prob_dir:
        cache = Path(prob_dir) / (path.parent.name + "__" + path.stem + ".png")
        if cache.is_file():
            return np.array(Image.open(cache).convert("L"), np.uint8), 0.0, "cache"
    if not use_rembg:
        return None, 0.0, "none"
    image = Image.open(path).convert("RGB")
    started = time.time()
    prob = rembg_probability(image, session_ref["session"]) if session_ref.get("session") else \
        rembg_probability(image)
    elapsed = time.time() - started
    if prob_dir:
        cache = Path(prob_dir) / (path.parent.name + "__" + path.stem + ".png")
        cache.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(prob, "L").save(cache)
    return prob, elapsed, "rembg"


def process_one(path, out_root, prob_dir, session_ref, use_rembg, cfg, keep_full=False):
    path = Path(path)
    image = Image.open(path).convert("RGB")
    rgb = np.array(image)
    key, mad, share, share_ok = estimate_key(rgb)
    # 键色可信度: 众数占比够高 且 边框环足够单色 (mad 大说明底部有阴影/地面/渐变)
    key_ok = bool(share_ok and mad <= 60.0)
    started = time.time()
    prob, seg_seconds, seg_src = load_prob(path, prob_dir, session_ref, use_rembg, cfg)
    if prob is None:
        prob = fallback_probability(rgb, key)
        seg_src = "fallback"
    cfg2 = dict(cfg)
    cfg2["key_ok"] = key_ok
    result = build_matte(rgb, prob, key=key, **cfg2)
    stats = dict(result["stats"])
    stats.update({
        "source": str(path).replace("\\", "/"),
        "sha256_source": sha256_bytes(path.read_bytes()),
        "key_mad": round(mad, 2),
        "key_border_share": round(share, 4),
        "veto_enabled": key_ok,
        "seg": seg_src,
        "seg_seconds": round(seg_seconds, 3),
        "total_seconds": round(time.time() - started, 3),
    })
    holes = hole_audit(result["alpha"], cfg["hole_min"])
    stats["holes"] = {"count": len(holes), "largest_px": holes[0]["size"] if holes else 0,
                      "total_px": int(sum(h["size"] for h in holes)),
                      "top": holes[:5]}
    # 原像素保留自证
    opaque = result["alpha"] == 255
    stats["opaque_px"] = int(opaque.sum())
    stats["opaque_rgb_identical"] = int((opaque & ~(result["rgb"] != rgb).any(axis=2)).sum())
    stats["opaque_rgb_changed"] = stats["opaque_px"] - stats["opaque_rgb_identical"]

    rel = path.relative_to(Path(cfg["input_root"])) if cfg.get("input_root") else Path(path.name)
    target = Path(out_root) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    rgba = to_rgba(result["rgb"], result["alpha"])
    Image.fromarray(rgba, "RGBA").save(target)
    if keep_full:
        tri_path = Path(out_root) / rel.parent / (rel.stem + "-trimap.png")
        Image.fromarray(result["tri"], "L").save(tri_path)
    stats["output"] = str(target).replace("\\", "/")
    stats["sha256_output"] = sha256_bytes(target.read_bytes())
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--report", default=None)
    parser.add_argument("--prob-dir", default=None, help="概率图缓存目录 (可复用, 跳过 rembg)")
    parser.add_argument("--seg", choices=["rembg", "none"], default="rembg")
    parser.add_argument("--frame-lines", choices=["auto", "off"], default="auto")
    parser.add_argument("--band", type=int, default=DEFAULTS["band"])
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--trimap", action="store_true", help="同时写三分图")
    args = parser.parse_args()
    cfg = dict(DEFAULTS)
    cfg["band"] = args.band
    cfg["frame_lines"] = args.frame_lines == "auto"
    cfg["input_root"] = args.input if Path(args.input).is_dir() else str(Path(args.input).parent)
    out_root = Path(args.output)
    out_root.mkdir(parents=True, exist_ok=True)
    session_ref = {}
    if args.seg == "rembg":
        try:
            from rembg import new_session
            started = time.time()
            session_ref["session"] = new_session("isnet-anime")
            print("rembg session ready in %.2fs" % (time.time() - started), flush=True)
        except Exception as err:  # 无隔离 venv 时退化, 但明确记录
            print("rembg unavailable (%s); falling back to colour silhouette" % err, flush=True)
    files = list(iter_inputs(args.input))
    if args.limit:
        files = files[:args.limit]
    records = []
    started = time.time()
    for index, path in enumerate(files, 1):
        try:
            stats = process_one(path, out_root, args.prob_dir, session_ref,
                                args.seg == "rembg", cfg, keep_full=args.trimap)
        except Exception as err:
            print("FAIL", path, err, flush=True)
            records.append({"source": str(path), "error": str(err)})
            continue
        records.append(stats)
        print("[%3d/%3d] %-34s fg %5.2f%% soft %6d holes %3d %s" % (
            index, len(files), Path(stats["source"]).relative_to(cfg["input_root"]).as_posix()
            if cfg["input_root"] else Path(stats["source"]).name,
            stats["fg_pct"], stats["soft_px"], stats["holes"]["count"], stats["seg"]), flush=True)
    summary = {
        "input": str(Path(args.input)).replace("\\", "/"),
        "output": str(out_root).replace("\\", "/"),
        "count": len(files),
        "seconds": round(time.time() - started, 1),
        "defaults": {k: v for k, v in DEFAULTS.items()},
        "band": args.band,
        "frame_lines": cfg["frame_lines"],
        "seg": args.seg,
        "records": records,
    }
    report = Path(args.report) if args.report else (out_root / "matte-v2-report.json")
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = [r for r in records if "error" not in r]
    print("done %d/%d in %.1fs -> %s" % (len(ok), len(files), summary["seconds"], report))


if __name__ == "__main__":
    main()
