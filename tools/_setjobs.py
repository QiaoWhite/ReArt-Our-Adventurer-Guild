import json
from pathlib import Path
cfg = json.loads(Path('F:/dsh-tmp/guildwork/spec/gen_jobs.json').read_text())
cfg['steps'] = 20
Path('F:/dsh-tmp/guildwork/spec/gen_jobs.json').write_text(json.dumps(cfg, indent=1))
print(cfg)
