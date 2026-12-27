using System;
using System.IO;
using UnityEngine;
using Object=UnityEngine.Object;

namespace ReArt {
    // A small set of precomposed portraits beside the recolourable Talia renderer.
    // Match only known appearances. Neither names nor save IDs are required.
    public sealed class Starter : Recipe {
        public string id,hairRGB,eyeRGB;
        public bool battle;
        internal bool custom;
        Sprite cached;
        bool unavailable;
        public bool Supports(Character c) {
            return SupportsHead(c) && c.CharacterClass.ID==classId;
        }
        internal bool SupportsHead(Character c) {
            if(!MatchesHead(c) || ColorUtility.ToHtmlStringRGB(c.HairColor)!=hairRGB) return false;
            if(eyeRGB!=null && ColorUtility.ToHtmlStringRGB(c.EyeColor)!=eyeRGB) return false;
            var extras=c.GetFaceExtras();
            if(extras.Count==0) return true;
            // These two paintings have a fixed eye region. Never suppress unrelated equipment.
            if(id=="Ronan-M-F08-H14-B09" && extras.Count==1 && extras[0])
                return extras[0].ID=="75329c33-dd25-4739-a75a-5255623ca79f";
            return id=="Yovan" && extras.Count==1 && extras[0] &&
                extras[0].ID=="c9fcad01-faa9-4831-9ca5-06b0de14ef3e";
        }
        public Sprite Resolve(string dir,Character c,BepInEx.Logging.ManualLogSource log) {
            if(unavailable || (!Supports(c) && !(id=="Elan" && ArtSession.ElanSource(c)))) return null;
            if(cached) return cached;
            try {
                cached=RosterImage.Load(dir,"Starters",id,768,13f,new Vector2(.5f,.5f),log,out custom);
                cached.name="ReArt.Starter."+id;
                log.LogInfo("ReArt applied Portrait "+id);
                return cached;
            } catch(Exception ex) {
                unavailable=true;
                log.LogWarning("Using original for "+id+" "+ex.Message);
                return null;
            }
        }
        public void Release() {
            if(cached) { Object.Destroy(cached.texture); Object.Destroy(cached); }
        }
    }

    static class RosterImage {
        public static Sprite Load(string dir,string folder,string id,int side,float span,Vector2 pivot,
                                  BepInEx.Logging.ManualLogSource log) {
            bool ignored;
            return Load(dir,folder,id,side,span,pivot,log,out ignored);
        }
        internal static Sprite Load(string dir,string folder,string id,int side,float span,Vector2 pivot,
                                    BepInEx.Logging.ManualLogSource log,out bool fromUser) {
            fromUser=false;
            if(String.IsNullOrEmpty(id) || id!=Path.GetFileName(id)) throw new InvalidDataException("Portrait id");
            var path=Path.Combine(UserRoot(dir),folder,id+".png");
            if(File.Exists(path)) {
                try { var s=Read(path,side,span,pivot); fromUser=true; return s; }
                catch(Exception ex) { log.LogWarning("Ignoring custom "+folder+"/"+id+": "+ex.Message); }
            }
            return Read(Path.Combine(dir,folder,id+".png"),side,span,pivot);
        }
        internal static string UserRoot(string dir) {
            string user=Path.Combine(dir,"Packs","User");
            if(Application.isBatchMode && Array.IndexOf(Environment.GetCommandLineArgs(),"-reart-lab")>=0)
                user=Path.Combine(Environment.GetEnvironmentVariable("REART_LAB_FIXTURES"),"User");
            return user;
        }
        internal static Sprite Read(string path,int side,float span,Vector2 pivot,Action<Color32[]> inspect=null) {
            if(new FileInfo(path).Length>8388608) throw new InvalidDataException("Portrait size");
            var bytes=File.ReadAllBytes(path);
            if(bytes.Length<33 || BitConverter.ToUInt64(bytes,0)!=0x0a1a0a0d474e5089UL ||
               bytes[16]!=0 || bytes[17]!=0 || bytes[20]!=0 || bytes[21]!=0 ||
               bytes[18]*256+bytes[19]!=side || bytes[22]*256+bytes[23]!=side)
                throw new InvalidDataException("Expected "+side+" square PNG");
            var texture=new Texture2D(side,side,TextureFormat.RGBA32,true);
            try {
                if(!texture.LoadImage(bytes,inspect==null) || texture.width!=side || texture.height!=side)
                    throw new InvalidDataException("Portrait dimensions");
                if(inspect!=null) {
                    inspect(texture.GetPixels32());
                    texture.Apply(true,true);
                }
                texture.wrapMode=TextureWrapMode.Clamp;
                texture.filterMode=FilterMode.Trilinear;
                return Sprite.Create(texture,new Rect(0,0,side,side),pivot,side/span,0,SpriteMeshType.FullRect);
            } catch { Object.Destroy(texture); throw; }
        }
    }
}
