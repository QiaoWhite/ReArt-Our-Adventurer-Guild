"""Resume the diffusers-format Animagine download, skipping the duplicate single-file weights."""
import json, subprocess, urllib.request
from pathlib import Path
MODEL = 'AI-ModelScope/animagine-xl-3.1'
TARGET = Path('F:/dsh-tmp/models/animagine-xl-3.1')
BASE = 'https://www.modelscope.cn/models/%s/resolve/master/' % MODEL
API = 'https://www.modelscope.cn/api/v1/models/%s/repo/files?Revision=master&Recursive=True' % MODEL
with urllib.request.urlopen(API, timeout=60) as response:
    files = json.load(response)['Data']['Files']
blobs = [(f['Path'], f['Size']) for f in files if f['Type'] == 'blob' and not f['Path'].endswith('.safetensors') or
         (f['Type'] == 'blob' and 'diffusion_pytorch_model' in f['Path'] or f['Path'].endswith(('model.safetensors',)))]
for path, size in blobs:
    if path == 'animagine-xl-3.1.safetensors':
        continue
    out = TARGET / path
    if out.exists() and out.stat().st_size == size:
        print('have', path, flush=True)
        continue
    out.parent.mkdir(parents=True, exist_ok=True)
    url = BASE + urllib.request.quote(path)
    subprocess.run(['curl', '-sL', '--retry', '8', '--retry-delay', '3', '-C', '-', '-o', str(out), url])
    ok = out.exists() and out.stat().st_size == size
    print(size, path, 'done' if ok else 'FAILED', flush=True)
print('FINISHED')
