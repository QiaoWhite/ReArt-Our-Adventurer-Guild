"""Transfer only the face of each generated expression onto one canonical body.

All Doubao outputs share the reference aspect ratio, so a proportional face
ellipse lines up across images.  Pasting just that oval keeps the body, outfit
and silhouette pixel-identical for every emotion - the consistency problem of
independent generations disappears.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

RAW = Path("F:/dsh-tmp/doubao/npc")
OUT = Path("F:/dsh-tmp/guildwork/emotions-fiola2")
BASE = RAW / "Fiola__Normal.png"
MAPPING = {
    "Normal": "Fiola__Normal.png",
    "Smiling": "Fiola__Smiling.png",
    "Happy": "Fiola__Happy.png",
    "Sad": "Fiola__Sad.png",
    "SadSmile": "Fiola__SadSmile.png",
    "Serious": "Fiola__Serious.png",
    "Angry": "Fiola__Angry.png",
    "Worried": "Fiola__Sad.png",
    "Custom": "Fiola__Custom01.png",
}


def face_mask(size, feather=14):
    width, height = size
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse((int(width * 0.330), int(height * 0.050),
                  int(width * 0.670), int(height * 0.200)), fill=255)
    return mask.filter(ImageFilter.GaussianBlur(feather))


def main():
    base = Image.open(BASE).convert("RGB")
    width, height = base.size
    mask = face_mask(base.size)
    OUT.mkdir(parents=True, exist_ok=True)
    for emotion, name in MAPPING.items():
        source = Image.open(RAW / name).convert("RGB")
        if source.size != base.size:
            source = source.resize(base.size, Image.Resampling.LANCZOS)
        composed = base.copy()
        composed.paste(source, (0, 0), mask)
        composed.save(OUT / ("%s-00-face.png" % emotion))
        print("composed", emotion, name)


if __name__ == "__main__":
    main()
