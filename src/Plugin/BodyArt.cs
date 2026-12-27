// Runtime clothing. Each class keeps the game's own poses, activation, dye
// planes, skinning, hand sockets, weapons and sorting. Never edit an atlas.
using System;
using System.Collections.Generic;
using System.IO;
using BepInEx.Logging;
using HarmonyLib;
using Unity.Collections;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;
using UnityEngine.U2D;
using Object=UnityEngine.Object;

namespace ReArt {
    internal sealed class BodyArt : IDisposable {
        internal sealed class Cut {
            internal readonly string pose,part,page;
            internal readonly int x,y,w,h,left,bottom,side,bones;
            internal string Key { get { return pose+"\t"+part; } }
            internal Cut(string[] r) {
                pose=r[2];part=r[3];page=r[4];
                x=int.Parse(r[5]);y=int.Parse(r[6]);w=int.Parse(r[7]);h=int.Parse(r[8]);
                left=int.Parse(r[9]);side=int.Parse(r[11]);bottom=side-h-int.Parse(r[10]);bones=int.Parse(r[12]);
                if(w<=0 || h<=0 || x<0 || y<0 || x+w>2048 || y+h>2048 || left<0 || bottom<0 ||
                   left+w>side || bottom+h>side || bones<0)throw new InvalidDataException("Invalid clothing cut "+Key);
            }
            internal bool Source(Sprite source) {
                if(!source || source.name!=part || !source.texture ||
                    source.texture.name!=page || source.texture.width!=2048 || source.texture.height!=2048 ||
                    source.GetBones().Length!=bones || !(source.pixelsPerUnit>0))return false;
                // The packed rect is not necessarily the untrimmed source rect.
                var uv=source.uv;
                if(uv.Length<3 || uv.Length!=source.GetVertexCount())return false;
                foreach(var p in uv)if(!(p.x*2048>=x-2 && p.x*2048<=x+w+2 &&
                                      p.y*2048>=y-2 && p.y*2048<=y+h+2))return false;
                return true;
            }

            internal Sprite Project(Sprite src,Texture2D tex,string label) {
                if(!Source(src) || !tex || tex.width!=side || tex.height!=side)
                    throw new InvalidDataException("Clothing source mismatch "+Key);
                Sprite dst=null;
                try {
                    var pivot=new Vector2(src.pivot.x/w,src.pivot.y/h);
                    dst=Sprite.Create(tex,new Rect(left,bottom,w,h),pivot,src.pixelsPerUnit,0,SpriteMeshType.Tight);
                    if(!dst)throw new InvalidDataException("Sprite creation "+Key);
                    var vertices=src.vertices;
                    var triangles=src.triangles;
                    var inside=new Vector2[vertices.Length];
                    for(int i=0;i<vertices.Length;i++) {
                        var point=vertices[i]*src.pixelsPerUnit+src.pivot;
                        inside[i]=new Vector2(Mathf.Clamp(point.x,0,w),Mathf.Clamp(point.y,0,h));
                    }
                    dst.OverrideGeometry(inside,triangles);
                    if(dst.GetVertexCount()!=vertices.Length)throw new InvalidDataException("Clothing vertices "+Key);
                    var indices=dst.triangles;
                    if(indices.Length!=triangles.Length)throw new InvalidDataException("Clothing triangle count "+Key);
                    for(int i=0;i<indices.Length;i++) if(indices[i]!=triangles[i])
                        throw new InvalidDataException("Clothing topology "+Key);
                    SceneryArt.Row.CopyChannel<Vector3>(src,dst,VertexAttribute.Position);
                    var uv=src.uv;
                    var buffer=new NativeArray<Vector2>(uv.Length,Allocator.Temp);
                    try {
                        for(int i=0;i<uv.Length;i++)
                            buffer[i]=new Vector2((uv[i].x*2048-x+left)/side,(uv[i].y*2048-y+bottom)/side);
                        dst.SetVertexAttribute<Vector2>(VertexAttribute.TexCoord0,buffer);
                        var actual=dst.uv;
                        if(actual.Length!=uv.Length)throw new InvalidDataException("Clothing UV count "+Key);
                        for(int i=0;i<uv.Length;i++) if((actual[i]-buffer[i]).sqrMagnitude>1e-10f)
                            throw new InvalidDataException("Clothing UV coordinates "+Key);
                    } finally { buffer.Dispose(); }
                    SceneryArt.Row.CopySkin(src,dst);
                    if(dst.GetBones().Length!=bones)throw new InvalidDataException("Clothing bones "+Key);
                    dst.name="ReArt.Body."+label+"."+part;
                    return dst;
                } catch {
                    if(dst)Object.Destroy(dst);
                    throw;
                }
            }
        }

        internal sealed class Costume {
            internal readonly string file,alpha,digest;
            internal readonly int side;
            internal readonly Dictionary<string,Cut> parts=new Dictionary<string,Cut>(StringComparer.Ordinal);
            internal readonly HashSet<string> poses=new HashSet<string>(StringComparer.Ordinal);
            internal string rig;
            internal Texture2D texture;
            internal bool blocked;
            internal readonly Dictionary<Sprite,Sprite> sprites=new Dictionary<Sprite,Sprite>();
            internal Costume(string[] info) {
                file=info[0];side=int.Parse(info[1]);alpha=info[2];digest=info[3];
                if(file!=Path.GetFileName(file) || !file.EndsWith(".png") ||
                   side<512 || side>2048 || alpha.Length!=64 || digest!="-" && digest.Length!=64)
                    throw new InvalidDataException("Bad clothing manifest");
            }

            internal Texture2D Load(byte[] bytes,bool bundled) {
                if(bytes.Length<33 || bytes.Length>33554432 || BitConverter.ToUInt64(bytes,0)!=0x0a1a0a0d474e5089UL ||
                   BitConverter.ToUInt32(bytes,8)!=0x0d000000 || BitConverter.ToUInt32(bytes,12)!=0x52444849 ||
                   bytes[16]!=0 || bytes[17]!=0 || bytes[20]!=0 || bytes[21]!=0 || bytes[24]!=8 || bytes[25]!=6 ||
                   bytes[18]*256+bytes[19]!=side || bytes[22]*256+bytes[23]!=side)
                    throw new InvalidDataException("Expected "+side+" RGBA PNG");
                if(bundled && VisualRegistry.AlphaHash(bytes)!=digest)throw new InvalidDataException("Costume integrity");
                Texture2D t=new Texture2D(2,2,TextureFormat.RGBA32,false);
                try {
                    if(!t.LoadImage(bytes,false) || t.width!=side || t.height!=side)
                        throw new InvalidDataException("Costume decode");
                    var pixels=t.GetPixels32();
                    var plane=new byte[pixels.Length];
                    for(int y=0;y<side;y++)for(int x=0;x<side;x++)plane[y*side+x]=pixels[(side-1-y)*side+x].a;
                    if(VisualRegistry.AlphaHash(plane)!=alpha)throw new InvalidDataException("Costume silhouette");
                    t.wrapMode=TextureWrapMode.Clamp;
                    t.filterMode=FilterMode.Bilinear;
                    t.name="ReArt.Body."+(bundled?"Pack.":"User.")+file;
                    return t;
                } catch {Object.Destroy(t);throw;}
            }
            internal Texture2D Read(string dir,bool bundled) {
                string path=Path.Combine(dir,file);
                var info=new FileInfo(path);
                if(!info.Exists || info.Length>33554432 || (info.Attributes&FileAttributes.ReparsePoint)!=0)
                    throw new InvalidDataException("Missing or invalid clothing file");
                return Load(File.ReadAllBytes(path),bundled);
            }
            internal void Release() {
                foreach(var s in sprites.Values) if(s)Object.Destroy(s);
                sprites.Clear();
                if(texture)Object.Destroy(texture);
                texture=null;
            }
        }

        internal sealed class Binding {
            internal Costume outfit;
            internal SpriteRenderer[] targets;
            internal Sprite[] originals,replacements;
            internal void Apply() {
                // Preflight also on rebind. Never replace art owned by another mod.
                for(int i=0;i<targets.Length;i++)
                    if(!targets[i] || !replacements[i] ||
                      (targets[i].sprite!=originals[i] && targets[i].sprite!=replacements[i]))
                        throw new InvalidOperationException("Clothing renderer changed");
                try {
                    for(int i=0;i<targets.Length;i++)
                        if(targets[i].sprite!=replacements[i])targets[i].sprite=replacements[i];
                } catch {Restore();throw;}
            }
            internal void Restore() {
                for(int i=0;i<targets.Length;i++)
                    if(targets[i] && targets[i].sprite==replacements[i])targets[i].sprite=originals[i];
            }
        }

        internal readonly Dictionary<string,Costume> rigs=new Dictionary<string,Costume>(StringComparer.Ordinal);
        readonly Dictionary<AppearanceManager,Binding> bound=new Dictionary<AppearanceManager,Binding>();
        readonly HashSet<string> warnings=new HashSet<string>();
        readonly ManualLogSource log;
        readonly string builtin,user;
        readonly Harmony hooks=new Harmony("reart.guild.bodies");
        internal static BodyArt active;

        static IEnumerable<string[]> Rows(string key,int width) {
            using(var reader=new StreamReader(typeof(BodyArt).Assembly.GetManifestResourceStream(key))) {
                string line;
                while((line=reader.ReadLine())!=null) {
                    var row=line.Split('\t');
                    if(row.Length!=width)throw new InvalidDataException(key);
                    yield return row;
                }
            }
        }
        internal BodyArt(string directory,ManualLogSource logger) {
            log=logger;
            builtin=Path.Combine(directory,"Bodies");
            user=Path.Combine(RosterImage.UserRoot(directory),"Bodies");
            var files=new Dictionary<string,Costume>(StringComparer.Ordinal);
            foreach(var r in Rows("BodySheets",4))files.Add(r[0],new Costume(r));
            int count=0;
            foreach(var r in Rows("BodyParts",13)) {
                var set=files[r[0]];
                if(set.rig==null) {
                    set.rig=r[1];rigs.Add(set.rig,set);
                }
                var cut=new Cut(r);
                if(set.rig!=r[1] || cut.side!=set.side)throw new InvalidDataException("Clothing layout "+r[0]);
                set.poses.Add(cut.pose);
                set.parts.Add(cut.Key,cut);
                count++;
            }
            if(rigs.Count!=54 || files.Count!=54 || count!=1645)throw new InvalidDataException("Incomplete class index");
            try {
                active=this;
                SceneManager.sceneUnloaded+=OnSceneUnloaded;
                foreach(string method in new[]{"ChangeFace","ChangeHair","ChangeSkinColor"})
                    hooks.Patch(AccessTools.Method(typeof(AppearanceManager),method),
                        postfix:new HarmonyMethod(typeof(BodyArt),"Refresh"));
                log.LogInfo("Class clothing active: "+rigs.Count+" costumes, "+count+" renderers");
            } catch {Dispose();throw;}
        }

        void Warn(string message) {
            if(warnings.Add(message))log.LogWarning(message);
        }

        static void Refresh(AppearanceManager __instance) {
            if(active==null || !__instance)return;
            try { active.Bind(__instance); }
            catch(Exception ex) { active.Warn("Keeping native clothing: "+ex.Message); }
        }

        static bool HasPoses(Transform whole,Costume costume) {
            foreach(string pose in costume.poses)if(!whole.Find(pose))return false;
            return true;
        }
        internal Costume Identify(Transform whole) {
            if(!whole || !whole.parent || whole.name!="WholeBody")return null;
            Costume set;
            string name=whole.parent.name;
            if(name.EndsWith("(Clone)",StringComparison.Ordinal))name=name.Substring(0,name.Length-7);
            if(rigs.TryGetValue(name,out set) && HasPoses(whole,set))return set;
            // Some instances are renamed by the game. Require an unambiguous pose
            // set and then check every renderer, atlas, region, UV and bone count.
            Costume candidate=null;
            foreach(var r in rigs.Values) {
                if(!HasPoses(whole,r))continue;
                if(candidate!=null)return null;
                candidate=r;
            }
            return candidate;
        }

        internal bool Prepare(Costume set) {
            if(set.texture)return true;
            if(set.blocked)return false;
            if(File.Exists(Path.Combine(user,set.file))) {
                try {set.texture=set.Read(user,false);}
                catch(Exception ex) { Warn("Ignored custom costume "+set.file+": "+ex.Message); }
            }
            if(!set.texture && set.digest!="-") {
                try {set.texture=set.Read(builtin,true);}
                catch(Exception ex) {Warn("Skipped costume "+set.file+": "+ex.Message);}
            }
            set.blocked=!set.texture;
            return !set.blocked;
        }

        internal Binding Plan(AppearanceManager actor,Transform whole,Costume set) {
            var found=new Dictionary<string,SpriteRenderer>(StringComparer.Ordinal);
            foreach(string pose in set.poses) {
                var branch=whole.Find(pose);
                if(!branch)throw new InvalidDataException(set.rig+" missing "+pose);
                foreach(var target in branch.GetComponentsInChildren<SpriteRenderer>(true)) {
                    string key=pose+"\t"+target.name;
                    if(!set.parts.ContainsKey(key))continue;
                    if((actor.SkinColorBaseRenderers!=null && actor.SkinColorBaseRenderers.Contains(target)) ||
                       (actor.SkinColorShadeRenderers!=null && actor.SkinColorShadeRenderers.Contains(target)))
                        throw new InvalidDataException("Skin mask "+key);
                    found.Add(key,target);
                }
            }
            int n=set.parts.Count;
            if(found.Count!=n)throw new InvalidDataException(set.rig+" expected "+n+", found "+found.Count);
            var binding=new Binding{outfit=set,targets=new SpriteRenderer[n],originals=new Sprite[n],replacements=new Sprite[n]};
            int index=0;
            foreach(var pair in found) {
                var target=pair.Value;
                var src=target.sprite;
                var cut=set.parts[pair.Key];
                if(target.drawMode!=SpriteDrawMode.Simple || !cut.Source(src))
                    throw new InvalidDataException(set.rig+" unexpected "+pair.Key+" "+(src?src.name:"empty")+
                        (src && src.texture?" "+src.texture.name:""));
                binding.targets[index]=target;
                binding.originals[index++]=src;
            }
            if(!Prepare(set))return null;
            for(int i=0;i<n;i++) {
                Sprite dst;
                var src=binding.originals[i];
                if(!set.sprites.TryGetValue(src,out dst) || !dst) {
                    var pose=binding.targets[i].transform;
                    while(pose.parent!=whole)pose=pose.parent;
                    var cut=set.parts[pose.name+"\t"+binding.targets[i].name];
                    dst=cut.Project(src,set.texture,Path.GetFileNameWithoutExtension(set.file));
                    set.sprites[src]=dst;
                }
                binding.replacements[i]=dst;
            }
            if(set.texture.isReadable)set.texture.Apply(false,true);
            return binding;
        }

        internal void Bind(AppearanceManager actor) {
            Binding current;
            if(bound.TryGetValue(actor,out current)) {
                try { current.Apply();return; }
                catch { current.Restore();bound.Remove(actor);throw; }
            }
            var whole=actor.transform.Find("WholeBody");
            var set=Identify(whole);
            if(set==null || set.blocked)return;
            var next=Plan(actor,whole,set);
            if(next==null)return;
            next.Apply();
            bound.Add(actor,next);
            if(bound.Count>32)Trim(false);
        }

        void OnSceneUnloaded(Scene scene) { Trim(true); }
        void Trim(bool unload) {
            var live=new HashSet<Costume>();
            var dead=new List<AppearanceManager>();
            foreach(var entry in bound) {
                if(!entry.Key)dead.Add(entry.Key);
                else live.Add(entry.Value.outfit);
            }
            foreach(var id in dead)bound.Remove(id);
            if(unload || dead.Count>0)
                foreach(var set in rigs.Values)if(set.texture && !live.Contains(set))set.Release();
        }

        public void Dispose() {
            SceneManager.sceneUnloaded-=OnSceneUnloaded;
            if(active==this)active=null;
            hooks.UnpatchSelf();
            foreach(var b in bound.Values)b.Restore();
            bound.Clear();
            foreach(var set in rigs.Values)set.Release();
            rigs.Clear();
        }
    }
}
