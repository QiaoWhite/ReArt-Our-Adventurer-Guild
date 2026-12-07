"""Procedural cel-shading restyle for flat vector artwork (fallback / bulk pass).

Keeps the original silhouette and colour identity, but rebuilds the light ramp
with a tinted three-band cel curve, adds a warm rim light and a soft ambient
gradient, and reinforces the ink outline.  Works on any RGBA tile.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter


def _alpha_edge(alpha, radius=2):
    eroded = np.asarray(
        Image.fromarray((alpha * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(2 * radius + 1)),
        dtype=np.float32) / 255.0
    return np.clip(alpha - eroded, 0, 1)


def restyle(image, shadow_tint=(0.16, 0.20, 0.38), rim=(1.0, 0.86, 0.62),
            contrast=1.08, saturation=1.10, rim_strength=0.16, outline=0.30):
    rgba = np.asarray(image.convert("RGBA"), dtype=np.float32) / 255.0
    rgb = rgba[:, :, :3]
    alpha = rgba[:, :, 3]
    luma = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    # colour identity without luminance
    chroma = rgb - luma[:, :, None]
    sat = rgb.max(axis=2) - rgb.min(axis=2)
    # three-band cel ramp, darker bands tinted toward the shadow tint
    band = np.digitize(luma, [0.18, 0.38, 0.62, 0.85])
    scale = np.array([0.42, 0.62, 0.82, 1.02, 1.16], dtype=np.float32)
    value = luma * scale[band]
    out = value[:, :, None] + chroma * (0.55 + 0.45 * sat[:, :, None]) * saturation
    # tint the darkest band with the palette shadow colour
    dark = np.clip((0.34 - luma) / 0.34, 0, 1)[:, :, None]
    out = out * (1 - dark) + (out * 0.65 + np.array(shadow_tint) * 0.35) * dark
    # warm rim on the figure edge
    edge = _alpha_edge(alpha)
    rim_weight = edge * np.clip(luma * 1.4, 0, 1)
    out = out + rim_weight[:, :, None] * np.array(rim, dtype=np.float32) * rim_strength
    # ambient vertical gradient (slightly brighter at the top)
    height = rgba.shape[0]
    gradient = (np.linspace(0.045, -0.03, height, dtype=np.float32)[:, None, None])
    out = out + gradient * alpha[:, :, None]
    # darken ink outline
    inner_edge = (edge > 0.4)[:, :, None]
    out = np.where(inner_edge, out * (1 - outline) + np.array([0.09, 0.07, 0.12]) * outline, out)
    out = np.clip((out - 0.5) * contrast + 0.5, 0, 1)
    return Image.fromarray(np.dstack([(out * 255).astype(np.uint8), (alpha * 255).astype(np.uint8)]), "RGBA")
