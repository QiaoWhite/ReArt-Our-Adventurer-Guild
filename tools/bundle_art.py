"""Build reversible UnityFS block replacements for verified duplicate artwork."""
import hashlib
import io
import json
import struct
import zlib
from pathlib import Path
import UnityPy
from UnityPy.helpers.CompressionHelper import compress_lz4
from index_bundles import cstring, unpack
from UnityPy.helpers.MeshHelper import MeshHandler

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT.parent/'Our Adventuring Guild_Data'
PKG=ROOT/'tools/payload'
sha=lambda b:hashlib.sha256(b).hexdigest()

def layout(src):
    assert cstring(src)=='UnityFS'
    assert struct.unpack('>I',src.read(4))[0]==8
    cstring(src);cstring(src)
    header_end=src.tell()
    size,packed,raw,flags=struct.unpack('>QIII',src.read(20))
    assert flags==579
    src.seek(-src.tell()%16,1)
    table_start=src.tell()
    info=io.BytesIO(unpack(src.read(packed),raw,flags))
    src.seek(-src.tell()%16,1)
    data_start=src.tell()
    assert info.read(16)==bytes(16)
    count,=struct.unpack('>I',info.read(4))
    entries=[struct.unpack('>IIH',info.read(10)) for _ in range(count)]
    tail=info.read()
    nodeinfo=io.BytesIO(tail)
    count,=struct.unpack('>I',nodeinfo.read(4))
    nodes={}
    for i in range(count):
        offset,length,mode=struct.unpack('>QQI',nodeinfo.read(20))
        nodes[cstring(nodeinfo)]=(offset,length)
    blocks=[];logical=0;physical=data_start
    for raw,packed,kind in entries:
        blocks.append((logical,physical,raw,packed,kind))
        logical+=raw;physical+=packed
    assert physical==size==src.seek(0,2)
    return blocks,nodes,tail,header_end,table_start,data_start

def slices(src,blocks,begin,end):
    for index,(logical,pos,raw,packed,flags) in enumerate(blocks):
        if logical>=end:break
        if logical+raw<=begin:continue
        src.seek(pos);blob=src.read(packed)
        yield index,unpack(blob,raw,flags),max(0,begin-logical),min(end-logical,raw)

def main():
    manifest=json.loads((PKG/'manifest.json').read_text())
    names={}
    for row in manifest:
        names.setdefault(row[0],[]).append(row)
    bundle=next(DATA.rglob('defaultlocalgroup_assets_all*.bundle'))
    with bundle.open('rb') as src:
        blocks,nodes,tail,header_pos,table_pos,start=layout(src)
        cab=next(k for k in nodes if '.' not in k)
        offset,size=nodes[cab]
        metadata=io.BytesIO()
        for _,block,lo,hi in slices(src,blocks,offset,offset+size):
            metadata.write(block[lo:hi])
        metadata.seek(0)
        env=UnityPy.load(metadata)
        touched={};matched=[]
        for obj in env.objects:
            if obj.type.name!='Texture2D':continue
            name=obj.peek_name()
            if name not in names:continue
            tex=obj.read();stream=tex.m_StreamData
            if not stream or not stream.path:continue
            node=stream.path.rsplit('/',1)[-1]
            if node not in nodes:continue
            candidates=[r for r in names[name] if r[3]==stream.size and r[1].endswith('resS')]
            if not candidates:continue
            pos=nodes[node][0]+stream.offset
            parts=list(slices(src,blocks,pos,pos+stream.size))
            blob=b''.join(b[lo:hi] for _,b,lo,hi in parts)
            valid=[r for r in candidates if r[4]==sha(blob)]
            if len({r[5] for r in valid})!=1:continue
            row=valid[0]
            delta=zlib.decompress((PKG/'patches'/row[6]).read_bytes())
            replacement=(int.from_bytes(blob,'little')^int.from_bytes(delta,'little')).to_bytes(len(blob),'little')
            assert sha(replacement)==row[5]
            consumed=0
            for i,b,lo,hi in parts:
                if i not in touched:touched[i]=bytearray(b)
                touched[i][lo:hi]=replacement[consumed:consumed+hi-lo];consumed+=hi-lo
            matched.append([name,obj.path_id,row[5],pos,stream.size])
        dialogue=[o for o in env.objects if o.type.name=='Sprite' and (o.peek_name() or '').startswith('Alissa_')]
        assert len(dialogue)==12
        for obj in dialogue:
            sprite=obj.read()
            assert not sprite.m_Bones
            mesh=MeshHandler(sprite.m_RD,obj.version);mesh.process()
            v=mesh.m_Vertices
            xs=[p[0] for p in v];ys=[p[1] for p in v]
            corners=[(min(xs),min(ys)),(min(xs),max(ys)),(max(xs),max(ys)),(max(xs),min(ys))]
            quad=b''.join(struct.pack('<fff',x,y,0) for x,y in corners)
            raw=obj.get_raw_data();vd=sprite.m_RD.m_VertexData.m_DataSize;idx=bytes(sprite.m_RD.m_IndexBuffer)
            assert raw.count(vd)==raw.count(idx)==1
            replacement=raw.replace(vd,quad+vd[len(quad):]).replace(idx,struct.pack('<6H',0,1,2,0,2,3)+bytes(len(idx)-12))
            pos=nodes[cab][0]+obj.byte_start
            consumed=0
            for i,b,lo,hi in slices(src,blocks,pos,pos+len(raw)):
                assert b[lo:hi]==raw[consumed:consumed+hi-lo]
                if i not in touched:touched[i]=bytearray(b)
                touched[i][lo:hi]=replacement[consumed:consumed+hi-lo];consumed+=hi-lo
            matched.append([sprite.m_Name,obj.path_id,sha(replacement),pos,len(raw)])
        publish(src,bundle,blocks,tail,header_pos,table_pos,start,touched,matched,'block-',PKG/'bundle.json')

def publish(src,bundle,blocks,tail,header_pos,table_pos,start,touched,matched,prefix,destination):
    assert touched
    entries=[];records=[];shift=0
    def record(pos,old,new):
        width=max(len(old),len(new))
        delta=(int.from_bytes(old,'little')^int.from_bytes(new,'little')).to_bytes(width,'little')
        key=prefix+str(pos)+'.z'
        (PKG/'patches'/key).write_bytes(zlib.compress(delta,3))
        records.append([pos,len(old),len(new),sha(old),sha(new),key])
    for i,(logical,pos,raw,packed,flags) in enumerate(blocks):
        if i in touched:
            new=compress_lz4(bytes(touched.pop(i)))
            if len(new)>=raw:
                src_flags=flags&~63
                # Decode once here so the published stream is verified.
                new=unpack(new,raw,3)
            else:src_flags=(flags&~63)|3
            src.seek(pos);old=src.read(packed)
            record(pos,old,new);shift+=len(new)-packed
            packed=len(new);flags=src_flags
        entries.append(struct.pack('>IIH',raw,packed,flags))
    info=bytes(16)+struct.pack('>I',len(entries))+b''.join(entries)+tail
    packedinfo=compress_lz4(info)
    src.seek(0);oldheader=src.read(start)
    newstart=(table_pos+len(packedinfo)+15)//16*16
    newsize=bundle.stat().st_size+newstart-start+shift
    header=bytearray(oldheader[:table_pos])
    struct.pack_into('>QIII',header,header_pos,newsize,len(packedinfo),len(info),579)
    newheader=(header+packedinfo).ljust(newstart,b'\0')
    record(0,oldheader,newheader)
    with bundle.open('rb') as fp:original=hashlib.file_digest(fp,'sha256').hexdigest()
    result={'file':bundle.relative_to(DATA).as_posix(),'old':original,'regions':sorted(records),'assets':matched}
    destination.write_text(json.dumps(result))
    print(len(matched),'textures and',len(records),'segments',flush=True)
if __name__=='__main__':main()
