"""Generate candidate artwork through the pollinations image endpoint.

Every call writes the image plus a JSON sidecar (prompt, size, seed, model,
timestamp) so a batch can be reproduced and audited.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

CACHE = Path("F:/dsh-tmp/guildwork/gen")
ENDPOINT = "https://image.pollinations.ai/prompt/"


def generate(prompt, width, height, seed=None, model="flux", out=None, timeout=240, retries=3):
    params = {"width": width, "height": height, "nologo": "true", "model": model}
    if seed is not None:
        params["seed"] = seed
    url = ENDPOINT + urllib.parse.quote(prompt) + "?" + urllib.parse.urlencode(params)
    last = None
    for attempt in range(retries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            data = urllib.request.urlopen(request, timeout=timeout).read()
            if len(data) < 1000:
                raise IOError("short response %d bytes" % len(data))
            if out is None:
                CACHE.mkdir(parents=True, exist_ok=True)
                digest = hashlib.sha256((prompt + str(params)).encode()).hexdigest()[:16]
                out = CACHE / ("%s_%s.jpg" % (time.strftime("%Y%m%d-%H%M%S"), digest))
            out = Path(out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
            out.with_suffix(".json").write_text(
                json.dumps(
                    {
                        "prompt": prompt,
                        "width": width,
                        "height": height,
                        "seed": seed,
                        "model": model,
                        "bytes": len(data),
                        "file": str(out),
                        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                    },
                    ensure_ascii=False,
                    indent=1,
                )
            )
            return out
        except Exception as error:  # noqa: BLE001 - endpoint is flaky, retry
            last = error
            time.sleep(2 + attempt * 3)
    raise RuntimeError("generation failed: %s" % last)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("prompt")
    parser.add_argument("--width", type=int, default=1024)
    parser.add_argument("--height", type=int, default=1024)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--model", default="flux")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    print(generate(args.prompt, args.width, args.height, args.seed, args.model, args.out))
