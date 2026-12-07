"""Catalog object classes in the five Unity scenes, shared files and UnityFS CABs."""
from pathlib import Path
import csv,collections,io,struct,tempfile
import UnityPy
from index_bundles import cstring,unpack
root=Path(__file__).resolve().parents[1]
data=root.parent/'Our Adventuring Guild_Data'
def record(w,container,node,env):
    counts=collections.Counter(o.type.name for o in env.objects)
    for name,n in sorted(counts.items()):w.writerow((container,node,name,n))
def scan(w,path):
    with path.open('rb') as src:
        assert cstring(src)=='UnityFS'
        v,=struct.unpack('>I',src.read(4));cstring(src);cstring(src)
        total,packed,size,flags=struct.unpack('>QIII',src.read(20))
        if v>=7:src.seek(-src.tell()%16,1)
        start=src.tell()
        if flags&128:src.seek(-packed,2)
        info=io.BytesIO(unpack(src.read(packed),size,flags))
        if flags&128:src.seek(start)
        if flags&512:src.seek(-src.tell()%16,1)
        info.seek(16);n,=struct.unpack('>I',info.read(4))
        blocks=[struct.unpack('>IIH',info.read(10)) for _ in range(n)]
        n,=struct.unpack('>I',info.read(4));members={}
        for _ in range(n):
            pos,length,mode=struct.unpack('>QQI',info.read(20));name=cstring(info)
            if mode&4:members[name]=(pos,pos+length)
        with tempfile.TemporaryDirectory(dir=root) as folder:
            offset=0
            for raw,size,flags in blocks:
                hits=[(name,a,b) for name,(a,b) in members.items() if a<offset+raw and b>offset]
                if hits:
                    block=unpack(src.read(size),raw,flags)
                    for name,a,b in hits:
                        with (Path(folder)/Path(name).name).open('ab') as out:out.write(block[max(0,a-offset):min(b-offset,raw)])
                else:src.seek(size,1)
                offset+=raw
            for name in members:
                file=Path(folder)/Path(name).name
                record(w,path.name,name,UnityPy.load(file.read_bytes()))
if __name__=='__main__':
    file=root/'Handoff/object-classes.csv';tmp=file.with_suffix('.tmp')
    with tmp.open('w',newline='',encoding='utf-8-sig') as fp:
        w=csv.writer(fp);w.writerow(('container','node','class','objects'))
        for p in [*sorted(data.glob('*.assets')),*sorted(data.glob('level[0-9]*')),data/'globalgamemanagers',*sorted((data/'Resources').iterdir())]:
            record(w,p.relative_to(data).as_posix(),'',UnityPy.load(str(p)))
        for p in sorted(data.rglob('*.bundle')):scan(w,p)
    tmp.replace(file)

