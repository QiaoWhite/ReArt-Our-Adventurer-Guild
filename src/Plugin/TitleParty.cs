using System;
using System.Collections.Generic;
using System.IO;
using Unity.Collections;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.U2D;
using Object=UnityEngine.Object;
using Part=ReArt.VisualRegistry.Part;

namespace ReArt {
    public sealed partial class SceneryArt {
        Dictionary<string,List<Part>> titleGroups;
        readonly List<Sprite> titleSprites=new List<Sprite>();
        string titleRoot,titleUser;

        void PrepareTitle(string dir,string user) {
            titleRoot=Path.Combine(dir,"Packs","Doubao");
            titleUser=user;
            // No scan, writes or extra texture allocations while waiting for artwork.
            if(!Directory.Exists(Path.Combine(titleRoot,"Title")) && !Directory.Exists(Path.Combine(titleRoot,"TitleCast"))
                && !Directory.Exists(Path.Combine(user,"Title")) && !Directory.Exists(Path.Combine(user,"TitleArt"))) return;
            titleGroups=VisualRegistry.Actors();
        }

        void ApplyTitle(GameObject[] roots) {
            // Four sheets all have layers called "Layer 1" etc. Resolve within
            // one authored sibling set, never across prefabs or other scenes.
            var parents=new HashSet<Transform>();
            foreach(var root in roots) foreach(var r in root.GetComponentsInChildren<SpriteRenderer>(true)) {
                if(!r || !r.transform.parent || !titleGroups.ContainsKey(r.transform.parent.name)) continue;
                var parent=r.transform.parent;
                if(!parent.parent || parent.parent.name!="AdventurerParty" || !parents.Add(parent)) continue;
                var parts=titleGroups[parent.name];
                string file=Path.Combine(titleUser,"TitleArt",parts[0].file.Split('/')[1]+".png");
                if(File.Exists(file)) {
                    try { ApplyMaster(parent,parts,file); continue; }
                    catch(Exception e) { log.LogWarning("Ignoring player title portrait for "+parent.name+": "+e.Message); }
                }
                try { if(TryLayers(parent,parts)) continue; }
                catch(Exception e) { log.LogWarning("Ignoring invalid title layers for "+parent.name+": "+e.Message); }
                // Classic title keeps the original 22 sprite renderers and Animator.
                // An explicit per-character override above remains authoritative.
                if(classicTitle) continue;
                try { ApplyMaster(parent,parts); }
                catch(Exception e) { log.LogWarning("Keeping native "+parent.name+": "+e.Message); }
            }
        }

        bool TryLayers(Transform owner,List<Part> parts) {
            bool customArt;
            var paths=VisualRegistry.Resolve(parts,titleUser,titleRoot,true,out customArt);
            if(paths==null) {
                if(customArt) log.LogWarning("Ignoring incomplete title layers for "+owner.name);
                return false;
            }
            var targets=new SpriteRenderer[parts.Count];
            var sources=new Sprite[parts.Count];
            for(int i=0;i<parts.Count;i++) {
                var p=parts[i];
                var child=owner.Find(p.name);
                var r=child ? child.GetComponent<SpriteRenderer>() : null;
                if(!r || r.drawMode!=SpriteDrawMode.Simple || !r.sprite)
                    throw new InvalidDataException("Missing title renderer "+p.name);
                var s=r.sprite;
                if(s.name!=p.name || !s.texture || s.texture.name!=p.page || s.texture.width!=p.pw ||
                    s.texture.height!=p.ph || Mathf.Abs(s.rect.width-p.w)>.001f || Mathf.Abs(s.rect.height-p.h)>.001f ||
                    Mathf.Abs(s.rect.x-p.x)>.501f || Mathf.Abs(s.rect.y-p.y)>.501f ||
                    Mathf.Abs(s.pixelsPerUnit-p.ppu)>.001f || s.border!=Vector4.zero ||
                    (s.pivot-new Vector2(p.w*.5f,p.h*.5f)).sqrMagnitude>.0001f ||
                    s.GetVertexCount()!=p.vertices || s.GetBones().Length!=p.bones ||
                    !s.HasVertexAttribute(VertexAttribute.BlendWeight))
                    throw new InvalidDataException("Unexpected title sprite "+p.file);
                targets[i]=r;
                sources[i]=s;
            }
            Sprite[] loaded;
            try { loaded=PrepareActor(parts,paths,sources); }
            catch(Exception ex) {
                if(!customArt) throw;
                bool ignored;
                var safe=VisualRegistry.Resolve(parts,titleUser,titleRoot,false,out ignored);
                if(safe==null) throw;
                log.LogWarning("Ignoring player title layers for "+owner.name+": "+ex.Message);
                loaded=PrepareActor(parts,safe,sources);
            }
            // Only assign after the last layer has decoded and all rigs match.
            try {
                for(int i=0;i<parts.Count;i++) world.Paint(targets[i],sources[i],loaded[i]);
                titleSprites.AddRange(loaded);
            } catch {
                for(int i=0;i<parts.Count;i++) {
                    if(targets[i] && targets[i].sprite==loaded[i]) targets[i].sprite=sources[i];
                    DropTitle(loaded[i]);
                }
                throw;
            }
            log.LogInfo("ReArt applied title "+owner.name+" ("+parts.Count+" animated layers)");
            return true;
        }
        static Sprite[] PrepareActor(List<Part> parts,string[] paths,Sprite[] sources) {
            var ready=new Sprite[parts.Count];
            try {
                for(int i=0;i<parts.Count;i++) ready[i]=ReadPart(parts[i],paths[i],sources[i]);
                return ready;
            } catch {
                foreach(var art in ready) DropTitle(art);
                throw;
            }
        }
        static void DropTitle(Sprite s) {
            if(s) { Object.Destroy(s.texture); Object.Destroy(s); }
        }
        void PruneTitle(HashSet<Sprite> used) {
            PruneMasters(used==null);
            for(int i=titleSprites.Count-1;i>=0;i--) {
                var s=titleSprites[i];
                if(used!=null && s && used.Contains(s)) continue;
                DropTitle(s);
                titleSprites.RemoveAt(i);
            }
        }

        static Sprite ReadPart(Part p,string path,Sprite src) {
            Texture2D tex=null;
            Sprite dst=null;
            try {
                if(new FileInfo(path).Length>8388608) throw new InvalidDataException("Title PNG too large");
                var raw=File.ReadAllBytes(path);
                if(raw.Length<33 || BitConverter.ToUInt64(raw,0)!=0x0a1a0a0d474e5089UL ||
                    raw[16]!=0 || raw[17]!=0 || raw[18]*256+raw[19]!=p.tw ||
                    raw[20]!=0 || raw[21]!=0 || raw[22]*256+raw[23]!=p.th || raw[24]!=8 || raw[25]!=6)
                    throw new InvalidDataException("Title RGBA size "+p.file);
                tex=new Texture2D(2,2,TextureFormat.RGBA32,false);
                if(!tex.LoadImage(raw,false) || tex.width!=p.tw || tex.height!=p.th)
                    throw new InvalidDataException("Title decode "+p.file);
                var pixels=tex.GetPixels32();
                var alpha=new byte[p.tw*p.th];
                for(int y=0;y<p.th;y++) for(int x=0;x<p.tw;x++)
                    alpha[y*p.tw+x]=pixels[(p.th-1-y)*p.tw+x].a;
                if(VisualRegistry.AlphaHash(alpha)!=p.alpha)
                    throw new InvalidDataException("Title silhouette changed "+p.file);
                tex.wrapMode=TextureWrapMode.Clamp;
                tex.filterMode=FilterMode.Bilinear;
                dst=Sprite.Create(tex,new Rect(0,0,p.tw,p.th),new Vector2(.5f,.5f),p.ppu,0,SpriteMeshType.Tight);
                var points=src.vertices;
                for(int i=0;i<points.Length;i++) {
                    var v=points[i]*p.ppu+dst.pivot;
                    points[i]=new Vector2(Mathf.Clamp(v.x,0,p.tw),Mathf.Clamp(v.y,0,p.th));
                }
                var triangles=src.triangles;
                dst.OverrideGeometry(points,triangles);
                var copied=dst.triangles;
                if(copied.Length!=triangles.Length || dst.GetVertexCount()!=p.vertices)
                    throw new InvalidDataException("Title mesh "+p.file);
                for(int i=0;i<copied.Length;i++) if(copied[i]!=triangles[i])
                    throw new InvalidDataException("Title topology "+p.file);
                // Some logical sprite bounds are half-pixels and some vertices
                // extend one pixel beyond them. Keep their original *local*
                // positions and project the original atlas UVs to the PNG cut.
                Row.CopyChannel<Vector3>(src,dst,VertexAttribute.Position);
                CopyPartUV(p,src,dst);
                Row.CopySkin(src,dst);
                tex.Apply(false,true);
                dst.name="ReArt.Title."+Path.GetFileNameWithoutExtension(p.file);
                return dst;
            } catch {
                if(dst) Object.Destroy(dst);
                if(tex) Object.Destroy(tex);
                throw;
            }
        }

        static void CopyPartUV(Part p,Sprite src,Sprite dst) {
            var uv=src.uv;
            if(uv.Length!=p.vertices) throw new InvalidDataException("Title UV count");
            var local=new NativeArray<Vector2>(uv.Length,Allocator.Temp);
            try {
                for(int i=0;i<uv.Length;i++) {
                    float x=uv[i].x*p.pw-p.x,y=uv[i].y*p.ph-p.y;
                    if(!(x>=-2 && x<=p.tw+2 && y>=-2 && y<=p.th+2))
                        throw new InvalidDataException("Title UVs outside crop "+p.file);
                    local[i]=new Vector2(x/p.tw,y/p.th);
                }
                dst.SetVertexAttribute<Vector2>(VertexAttribute.TexCoord0,local);
                var check=dst.uv;
                if(check.Length!=uv.Length) throw new InvalidDataException("Title UV size");
                for(int i=0;i<check.Length;i++)
                    if((local[i]-check[i]).sqrMagnitude>1e-10f) throw new InvalidDataException("Title UV mismatch");
            } finally { local.Dispose(); }
        }
    }
}
