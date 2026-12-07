"""Verify UnityFS byte ranges and the reverse transform before publishing."""
import hashlib
import json
import tempfile
from pathlib import Path
from bundle_art import DATA, PKG, ROOT, layout, slices, sha
from bundle_install import rebuild_bundle

def verify(spec):
    original=DATA/spec['file']
    with tempfile.TemporaryDirectory() as tmp:
        copy=Path(tmp)/'modified.bundle'
        recovered=Path(tmp)/'restored.bundle'
        rebuild_bundle(original,copy,spec,PKG/'patches',False)
        with copy.open('rb') as fp:
            spec['new']=hashlib.file_digest(fp,'sha256').hexdigest()
            fp.seek(0)
            blocks,*_=layout(fp)
            for name,identifier,expected,pos,size in spec['assets']:
                blob=b''.join(block[lo:hi] for _,block,lo,hi in slices(fp,blocks,pos,pos+size))
                assert sha(blob)==expected,name
        rebuild_bundle(copy,recovered,spec,PKG/'patches',True)
        with recovered.open('rb') as fp:
            assert hashlib.file_digest(fp,'sha256').hexdigest()==spec['old']
    return spec
if __name__=='__main__':
    path=PKG/'bundle.json'
    spec=verify(json.loads(path.read_text()))
    path.write_text(json.dumps(spec))
    print('PASS',len(spec['assets']),'UnityFS objects + full reversal',spec['new'])
