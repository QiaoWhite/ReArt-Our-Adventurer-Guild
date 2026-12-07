"""Download a ModelScope repository file tree with resume support."""
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

MODEL = sys.argv[1]
TARGET = Path(sys.argv[2])
BASE = "https://www.modelscope.cn/models/%s/resolve/master/" % MODEL
API = "https://www.modelscope.cn/api/v1/models/%s/repo/files?Revision=master&Recursive=True" % MODEL

with urllib.request.urlopen(API, timeout=60) as response:
    files = json.load(response)["Data"]["Files"]
blobs = [(f["Path"], f["Size"]) for f in files if f["Type"] == "blob"]
blobs.sort(key=lambda item: item[1])
TARGET.mkdir(parents=True, exist_ok=True)
for path, size in blobs:
    out = TARGET / path
    if out.exists() and out.stat().st_size == size:
        continue
    out.parent.mkdir(parents=True, exist_ok=True)
    url = BASE + urllib.request.quote(path)
    command = ["curl", "-sL", "--retry", "8", "--retry-delay", "3", "-C", "-", "-o", str(out), url]
    for attempt in range(3):
        result = subprocess.run(command, capture_output=True)
        if out.exists() and out.stat().st_size == size:
            break
        print("retry", path, attempt, result.stderr.decode(errors="replace")[:200], flush=True)
    print(size, path, "done" if out.exists() and out.stat().st_size == size else "FAILED", flush=True)
print("ALL FILES DONE", len(blobs))
