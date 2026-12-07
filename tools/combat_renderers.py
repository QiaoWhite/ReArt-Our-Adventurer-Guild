"""Map hashed animation node paths to concrete renderers and sprites on combat prefabs."""
import csv,collections,zlib
from combat_bindings import load_metadata, DATA, ROOT

def main():
    out=ROOT/'Handoff/combat-renderers.csv'
    with out.with_suffix('.tmp').open('w',newline='',encoding='utf-8-sig') as dst:
        w=csv.writer(dst);w.writerow(['bundle','controller','clip','prefab_object','path','binding_class','attribute','renderer_id','sprite_file_id','sprite_id','sprite','texture','source'])
        for pattern in ['defaultlocalgroup_assets_all*.bundle','dlc_package_assets_all*.bundle']:
            path=next(DATA.rglob(pattern));cab,env=load_metadata(path);objects={o.path_id:o for o in env.objects}
            atlas_textures={}
            for reader in objects.values():
                if reader.type.name!='SpriteAtlas':continue
                atlas=reader.read()
                for key,rd in atlas.m_RenderDataMap:
                    tp=rd.texture
                    if tp.m_PathID and not tp.m_FileID:
                        atlas_textures[(atlas.m_Name,key)]=tp.deref().peek_name() or ''
            seen=set()
            for o in objects.values():
                if o.type.name!='Animator':continue
                anim=o.read();ptr=anim.m_Controller
                if ptr.m_FileID or ptr.m_PathID not in objects or objects[ptr.m_PathID].type.name!='AnimatorController':continue
                ctrl=objects[ptr.m_PathID].read()
                go=anim.m_GameObject.deref_parse_as_object()
                token=(ctrl.m_Name,go.m_Name,go.object_reader.path_id)
                if token in seen:continue
                seen.add(token)
                trans=next((c.component.deref_parse_as_object() for c in go.m_Component if c.component.deref().type.name in ('Transform','RectTransform')),None)
                if not trans:continue
                hierarchy={}
                def walk(transform,node):
                    owner=transform.m_GameObject.deref_parse_as_object()
                    renderers=[]
                    for c in owner.m_Component:
                        if c.component.deref().type.name=='SpriteRenderer':
                            sp=c.component.deref_parse_as_object().m_Sprite
                            name='';tex=''
                            if sp.m_PathID and not sp.m_FileID:
                                sprite=sp.deref_parse_as_object();name=sprite.m_Name
                                tp=sprite.m_RD.texture
                                if tp.m_PathID and not tp.m_FileID:tex=tp.deref().peek_name()
                                tags=list(sprite.m_AtlasTags or [])
                                if sprite.m_SpriteAtlas and not sprite.m_SpriteAtlas.m_FileID:
                                    tags.insert(0,sprite.m_SpriteAtlas.deref().peek_name())
                                for tag in tags:
                                    found=atlas_textures.get((tag,sprite.m_RenderDataKey))
                                    if found:tex=found;break
                            renderers.append((c.component.m_PathID,sp.m_FileID,sp.m_PathID,name,tex))
                    hierarchy[node]=renderers
                    for child in transform.m_Children:
                        tr=child.deref_parse_as_object();n=tr.m_GameObject.deref().peek_name()
                        walk(tr,(node+'/' if node else '')+n)
                walk(trans,'')
                hashed=collections.defaultdict(list)
                for node in hierarchy:hashed[zlib.crc32(node.encode())].append(node)
                for link in ctrl.m_AnimationClips:
                    if link.m_FileID or not link.m_PathID:continue
                    clip=link.deref_parse_as_object()
                    for binding in clip.m_ClipBindingConstant.genericBindings:
                        for node in hashed.get(binding.path,[]):
                            for sub,renderers in hierarchy.items():
                                if sub!=node and not (sub.startswith(node+'/') or not node):continue
                                for renderer in renderers:
                                    w.writerow([path.name,ctrl.m_Name,clip.m_Name,go.m_Name,sub,binding.typeID,binding.attribute,*renderer,'direct' if sub==node else 'child'])
    out.with_suffix('.tmp').replace(out)
if __name__=='__main__':main()
