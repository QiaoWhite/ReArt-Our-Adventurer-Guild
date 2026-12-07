"""Compare Unity animation object bytes in the installed bundle and reconstructed retail file."""
from pathlib import Path
import csv,hashlib,json,tempfile,gc
from bundle_art import DATA,ROOT,PKG
from bundle_install import rebuild_bundle
from combat_bindings import load_metadata

def signatures(file):
    cab,env=load_metadata(file)
    result={}
    for o in env.objects:
        if o.type.name in ('AnimationClip','AnimatorController','AnimatorOverrideController','Animator','Avatar'):
            result[o.path_id]=(o.type.name,o.peek_name() or '',hashlib.sha256(o.get_raw_data()).hexdigest())
    return result
def main():
    bundles=[json.loads((PKG/n).read_text()) for n in ('bundle.json','bundle-combat.json','bundle-wolf.json','bundle-wolf-rig.json')]
    installed=DATA/bundles[0]['file']
    with installed.open('rb') as fp:assert hashlib.file_digest(fp,'sha256').hexdigest()==bundles[-1]['new']
    with tempfile.TemporaryDirectory() as folder:
        source=installed
        for index,spec in enumerate(reversed(bundles)):
            retail=Path(folder)/f'step-{index}.bundle'
            rebuild_bundle(source,retail,spec,PKG/'patches',True)
            if source!=installed:source.unlink()
            source=retail
        with retail.open('rb') as fp:assert hashlib.file_digest(fp,'sha256').hexdigest()==bundles[0]['old']
        original=signatures(retail);gc.collect()
        modified=signatures(installed)
        assert original==modified
        with (ROOT/'Handoff/verified-animation-objects.csv').open('w',newline='',encoding='utf-8-sig') as fp:
            w=csv.writer(fp);w.writerow(['path_id','type','name','retail_and_installed_sha256'])
            for k,v in sorted(original.items()):w.writerow((k,*v))
        from collections import Counter
        print(Counter(v[0] for v in original.values()))
if __name__=='__main__':main()
