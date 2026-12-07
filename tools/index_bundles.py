"""Index UnityFS archive members without buffering the decompressed archive."""
import csv
import io
import os
import struct
import sys
import tempfile
from pathlib import Path
import UnityPy
from UnityPy.helpers.CompressionHelper import decompress_lz4

def cstring(s):
    value = bytearray()
    while True:
        char = s.read(1)
        if char == b"\0": return value.decode()
        if not char: raise EOFError()
        value.extend(char)

def unpack(data, size, flags):
    mode = flags & 63
    if mode == 0: result = data
    elif mode in (2, 3): result = decompress_lz4(data, size)
    else: raise ValueError(mode)
    if len(result) != size: raise IOError("Wrong block size")
    return result

def index(path, writer, directory):
    with path.open("rb") as src:
        assert cstring(src) == "UnityFS"
        version, = struct.unpack(">I",src.read(4))
        cstring(src); cstring(src)
        total, packed, size, flags = struct.unpack(">QIII",src.read(20))
        assert total == path.stat().st_size
        if version >= 7: src.seek(-src.tell()%16,1)
        start = src.tell()
        if flags & 128: src.seek(-packed,2)
        info = io.BytesIO(unpack(src.read(packed),size,flags))
        if flags & 128: src.seek(start)
        if flags & 512: src.seek(-src.tell()%16,1)
        info.seek(16)
        count, = struct.unpack(">I",info.read(4))
        blocks=[struct.unpack(">IIH",info.read(10)) for _ in range(count)]
        count, = struct.unpack(">I",info.read(4))
        members=[]
        for _ in range(count):
            pos, length, mode=struct.unpack(">QQI",info.read(20))
            name=cstring(info)
            if mode & 4: members.append((pos,pos+length,name))
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            offset=0
            for size,packed,flags in blocks:
                hits=[m for m in members if m[0]<offset+size and m[1]>offset]
                if hits:
                    block=unpack(src.read(packed),size,flags)
                    for begin,end,name in hits:
                        with (Path(tmp)/Path(name).name).open("ab") as out:
                            out.write(block[max(0,begin-offset):min(size,end-offset)])
                else: src.seek(packed,1)
                offset+=size
            for begin,end,name in members:
                node=Path(tmp)/Path(name).name
                assert node.stat().st_size==end-begin
                env=UnityPy.load(node.read_bytes())
                for o in env.objects:
                    if o.type.name in ("Texture2D","Sprite","SpriteAtlas","AnimationClip","AnimatorController"):
                        writer.writerow((path.name,name,o.path_id,o.type.name,o.peek_name() or ""))
if __name__=="__main__":
    project=Path(__file__).resolve().parents[1]
    output=project/'Handoff'/'bundle-assets.csv'
    with output.with_suffix(".tmp").open("w",newline="",encoding="utf-8-sig") as fp:
        writer=csv.writer(fp);writer.writerow(("bundle","node","path_id","type","name"))
        for bundle in sorted((project.parent/'Our Adventuring Guild_Data/StreamingAssets/aa/StandaloneWindows64').glob("*.bundle")):
            index(bundle,writer,project)
    os.replace(output.with_suffix(".tmp"),output)

