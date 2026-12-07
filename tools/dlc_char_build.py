"""Build an independently reversible DLC dialogue stage on a disposable copy."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import char_art
import char_build
import guild_assets as ga
from bundle_install import rebuild_bundle

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace',type=Path,required=True)
    p.add_argument('--game',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--frame-plan',type=Path,required=True)
    p.add_argument('--characters',required=True)
    p.add_argument('--batch',required=True)
    args=p.parse_args()
    data=args.game.resolve()/char_build.DATA
    workspace=args.workspace.resolve()
    if data==char_build.REPO.parent/char_build.DATA or workspace==char_build.REPO/'tools':
        p.error('Use disposable game and payload copies')
    if not args.batch.replace('-','').isalnum():
        p.error('Batch must consist of letters, digits and hyphens')
    bundle=ga.dlc_bundle(data)
    stages=workspace/'stages.json';payload=workspace/'payload'
    document=json.loads(stages.read_text(encoding='utf-8-sig'))
    stage_name=f'bundle-dlc-{args.batch}.json';stage=payload/stage_name
    if stage.exists():
        p.error('Use a new stage name')
    relative=bundle.relative_to(data).as_posix()
    additional=document.setdefault('additional_chains',[])
    chain=next((ch for ch in additional if json.loads((payload/ch[0]).read_text())['file']==relative),None)
    if chain is None:
        clean=ga.dlc_bundle(args.baseline/char_build.DATA)
        expected=char_build.file_hash(clean)
        chain=[]
        additional.append(chain)
    else:
        expected=json.loads((payload/chain[-1]).read_text())['new']
    if char_build.file_hash(bundle)!=expected:
        raise ValueError('DLC build copy differs from the registered stage')
    plans=char_build.load_frames(args.frame_plan,args.characters.split(','))
    frames={}
    for _,group in plans.values():
        if frames.keys() & group.keys():
            raise ValueError('The selected characters share frame names')
        frames.update(group)
    with tempfile.TemporaryDirectory(dir=bundle.parent) as tmp:
        tmp=Path(tmp);updated=tmp/'updated.bundle';restored=tmp/'restored.bundle'
        spec=char_art.build_bundle_stage(bundle,frames,stage,'dlc-'+args.batch+'-block-',
                                         atlas_names={atlas for atlas,_ in plans.values()},
                                         patches_dir=payload/'patches',old_hash=expected)
        rebuild_bundle(bundle,updated,spec,payload/'patches',False)
        spec['new']=char_build.file_hash(updated)
        archive=ga.Archive(updated)
        for name,path_id,digest,offset,length in spec['assets']:
            if char_art.sha(archive.read(offset,offset+length))!=digest:
                raise ValueError(f'DLC readback mismatch: {name}/{path_id}')
        rebuild_bundle(updated,restored,spec,payload/'patches',True)
        if char_build.file_hash(restored)!=expected:
            raise ValueError('DLC failed byte-for-byte reversal')
        os.replace(updated,bundle)
        stage.write_text(json.dumps(spec))
        chain.append(stage_name)
        stages.write_text(json.dumps(document,indent=1))
    print(json.dumps({'frames':len(frames),'regions':len(spec['regions']),
                      'old':expected,'new':spec['new']}))

if __name__=='__main__':main()
