"""Resolve controllers to clips and object-reference bindings inside both gameplay CABs."""
from pathlib import Path
import csv,io,collections
import UnityPy
from bundle_art import DATA,ROOT,layout,slices

def load_metadata(path):
    with path.open('rb') as src:
        blocks,nodes,*_=layout(src)
        cab=next(k for k in nodes if '.' not in k)
        pos,size=nodes[cab]
        buf=io.BytesIO()
        for _,b,lo,hi in slices(src,blocks,pos,pos+size):buf.write(b[lo:hi])
        buf.seek(0)
        return cab,UnityPy.load(buf)

def main():
    out=ROOT/'Handoff/combat-animation-bindings.csv'
    with out.with_suffix('.tmp').open('w',newline='',encoding='utf-8-sig') as dst:
        w=csv.writer(dst);w.writerow(['bundle','cab','controller_id','controller','clip_file_id','clip_id','clip','sample_rate','duration','curve_classes','pptr_targets','events'])
        for pattern in ['defaultlocalgroup_assets_all*.bundle','dlc_package_assets_all*.bundle']:
            path=next(DATA.rglob(pattern));cab,env=load_metadata(path)
            lookup={o.path_id:o for o in env.objects}
            for obj in lookup.values():
                if obj.type.name!='AnimatorController':continue
                ctrl=obj.read()
                for ptr in ctrl.m_AnimationClips:
                    head=[path.name,cab,obj.path_id,ctrl.m_Name,ptr.m_FileID,ptr.m_PathID]
                    if ptr.m_FileID or ptr.m_PathID not in lookup:
                        w.writerow(head+['unresolved']+['']*5);continue
                    clip=lookup[ptr.m_PathID].read()
                    bindings=clip.m_ClipBindingConstant
                    targets=[]
                    for ref in bindings.pptrCurveMapping:
                        target=lookup.get(ref.m_PathID) if not ref.m_FileID else None
                        targets.append(f'{ref.m_FileID}:{ref.m_PathID}:'+(target.peek_name() or '') if target else f'{ref.m_FileID}:{ref.m_PathID}')
                    classes=collections.Counter((b.typeID,b.attribute) for b in bindings.genericBindings)
                    duration=clip.m_MuscleClip.m_StopTime-clip.m_MuscleClip.m_StartTime
                    w.writerow(head+[clip.m_Name,clip.m_SampleRate,round(duration,3),'|'.join(f'{c}/{attr}x{n}' for (c,attr),n in classes.items()),'|'.join(targets),'|'.join(e.functionName for e in clip.m_Events)])
    out.with_suffix('.tmp').replace(out)
if __name__=='__main__':main()
