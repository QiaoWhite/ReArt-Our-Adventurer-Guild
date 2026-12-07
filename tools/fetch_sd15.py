"""Fetch a diffusers SD1.5 anime checkpoint from ModelScope (safetensors only)."""
import json, subprocess, urllib.request
from pathlib import Path
MODEL = 'AI-ModelScope/Counterfeit-V2.5'
TARGET = Path('F:/dsh-tmp/models/counterfeit-v2.5')
BASE = 'https://www.modelscope.cn/models/%s/resolve/master/' % MODEL
API = 'https://www.modelscope.cn/api/v1/models/%s/repo/files?Revision=master&Recursive=True' % MODEL
with urllib.request.urlopen(API, timeout=60) as response:
    files = json.load(response)['Data']['Files']
skip_dirs = ('V2.5_sample',)
blobs = [(f['Path'], f['Size']) for f in files
         if f['Type'] == 'blob' and not f['Path'].startswith(skip_dirs)
         and not f['Path'].endswith(('.bin', '.pt', '.ckpt'))
         and f['Path'] not in ('Counterfeit-V2.5.safetensors', 'Counterfeit-V2.1.safetensors',
                               'Counterfeit-V2.2.safetensors', 'Counterfeit-V2.5_pruned.safetensors')]
for path, size in blobs:
    out = TARGET / path
    if out.exists() and out.stat().st_size == size:
        print('have', path, flush=True)
        continue
    out.parent.mkdir(parents=True, exist_ok=True)
    url = BASE + urllib.request.quote(path)
    subprocess.run(['curl', '-sL', '--retry', '8', '--retry-delay', '3', '-C', '-', '-o', str(out), url])
    print(size, path, 'done' if out.exists() and out.stat().st_size == size else 'FAILED', flush=True)
print('FINISHED')
