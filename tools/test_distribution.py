"""Exercise the shipped EXE on a private copy of the installed build."""
from pathlib import Path
import argparse,hashlib,json,shutil,subprocess,tempfile
root=Path(__file__).resolve().parents[1]
payload=root/'tools/payload'
rows=json.loads((payload/'manifest.json').read_text())
spec=json.loads((payload/'bundle.json').read_text())
game=root.parent
data=Path('Our Adventuring Guild_Data')
exe='Our Adventuring Guild.exe'
parser=argparse.ArgumentParser()
parser.add_argument('--installer',type=Path,default=root/'Release/GuildRepaint-Setup.exe')
installer=parser.parse_args().installer
final_bundle=json.loads((payload/'bundle-wolf-rig.json').read_text())
files={r[1] for r in rows}|{spec['file']}
def digest(path):
    with path.open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
with tempfile.TemporaryDirectory() as temp:
    stage=Path(temp)
    shutil.copy2(game/exe,stage/exe)
    for name in files:
        p=stage/data/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(game/data/name,p)
    def run(*args):subprocess.run([str(installer),'--game',str(stage),*args],check=True)
    run('--restore')
    clean={n:digest(stage/data/n) for n in files}
    assert clean[spec['file']]==spec['old']
    for name,f,pos,size,old,new,key in rows:
        with (stage/data/f).open('rb') as fp:fp.seek(pos);assert hashlib.sha256(fp.read(size)).hexdigest()==old,name
    run();installed={n:digest(stage/data/n) for n in files}
    assert installed[spec['file']]==final_bundle['new']
    for name,f,pos,size,old,new,key in rows:
        with (stage/data/f).open('rb') as fp:fp.seek(pos);assert hashlib.sha256(fp.read(size)).hexdigest()==new,name
    run();assert installed=={n:digest(stage/data/n) for n in files}
    portrait=stage/data/'CustomPortraits/Female/GuildRepaint_Aster.png'
    assert digest(portrait)==digest(payload/'portrait.png')
    run('--restore');assert not portrait.exists()
    assert clean=={n:digest(stage/data/n) for n in files}
    print('PASS:',len(rows),'ranges,',len(spec['assets']),'bundle objects,',len(files),'complete file hashes')
