"""Handle length-changing UnityFS segments with bounded memory."""
import hashlib
import zlib

def copy_range(source, destination, count):
    while count:
        chunk=source.read(min(count,1024*1024))
        if not chunk:raise ValueError("Unexpected end of UnityFS file")
        destination.write(chunk)
        count-=len(chunk)

def rebuild_bundle(source_path, destination_path, spec, patches, restore):
    shift=0
    with source_path.open("rb") as source, destination_path.open("xb") as destination:
        for pos,old_size,new_size,old_hash,new_hash,key in spec["regions"]:
            target=pos+shift if restore else pos
            count=target-source.tell()
            if count<0:raise ValueError("Overlapping UnityFS segments")
            copy_range(source,destination,count)
            size,out_size=(new_size,old_size) if restore else (old_size,new_size)
            blob=source.read(size)
            expected,after=(new_hash,old_hash) if restore else (old_hash,new_hash)
            if hashlib.sha256(blob).hexdigest()!=expected:raise ValueError("UnityFS source mismatch: "+key)
            delta=zlib.decompress((patches/key).read_bytes())
            if len(delta)!=max(size,out_size):raise ValueError("UnityFS delta length mismatch")
            number=int.from_bytes(blob,"little")^int.from_bytes(delta,"little")
            result=number.to_bytes(out_size,"little")
            if hashlib.sha256(result).hexdigest()!=after:raise ValueError("UnityFS output mismatch: "+key)
            destination.write(result)
            shift+=new_size-old_size
        while chunk:=source.read(1024*1024):
            destination.write(chunk)
