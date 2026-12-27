using System;
using System.IO;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.SceneManagement;
using HarmonyLib;
using BepInEx.Logging;
using Object=UnityEngine.Object;

namespace ReArt {
    // Addressable ForestSpriteAtlas and CaveSpriteAtlas use trimmed, bottom-up
    // texture coordinates. Restore their original canvases before binding.
    public sealed class TerrainArt : IDisposable {
        static TerrainArt current;
        readonly Harmony hooks=new Harmony("reart.guild.terrain");
        readonly ManualLogSource log;
        readonly string folder,custom;
        readonly Dictionary<string,Sprite> cache=new Dictionary<string,Sprite>();
        readonly WorldBindings world=new WorldBindings();
        readonly HashSet<string> broken=new HashSet<string>();

        public TerrainArt(string dir,string user,ManualLogSource logger) {
            folder=Path.Combine(dir,"Terrain");
            custom=Path.Combine(user,"Terrain");
            log=logger;
            current=this;
            SceneManager.sceneUnloaded+=Prune;
            try {
                Patch(typeof(BattleMapTile),"Init","Tile");
                Patch(typeof(BattleMapSimpleObstacle),"Init","Obstacle");
                Patch(typeof(global::BattleMap),"StaticInit","Map");
                Patch(typeof(global::BattleMap),"CreateARandomMap","Map");
            } catch { Dispose(); throw; }
        }
        void Patch(Type t,string name,string callback) {
            foreach(var m in AccessTools.GetDeclaredMethods(t))
                if(m.Name==name && !m.IsStatic)
                    hooks.Patch(m,postfix:new HarmonyMethod(typeof(TerrainArt),callback));
        }
        static void Tile(BattleMapTile __instance) {
            if(current!=null && __instance) current.Bind(__instance.SpriteRenderer);
        }
        static void Obstacle(BattleMapSimpleObstacle __instance) {
            if(current==null || !__instance) return;
            foreach(var r in __instance.GetComponentsInChildren<SpriteRenderer>(true)) current.Bind(r);
        }
        static void Map(global::BattleMap __instance) {
            if(current==null || !__instance) return;
            foreach(var r in __instance.GetComponentsInChildren<SpriteRenderer>(true)) current.Bind(r);
            current.world.Prune(null);
        }
        void Prune(Scene scene) {
            var used=new HashSet<Sprite>();
            world.Prune(used);
            foreach(var key in new List<string>(cache.Keys)) {
                var art=cache[key];
                if(used.Contains(art)) continue;
                cache.Remove(key);
                if(art) { Object.Destroy(art.texture); Object.Destroy(art); }
            }
        }
        static bool Geometry(string name,out int w,out int h,out int x,out int y) {
            x=0;
            switch(name) {
                case "BattleForestTileV1": case "BattleForestTileV2":
                    w=511; h=388; y=59; return true;
                case "BattleForestTileV3":
                    w=511; h=389; y=59; return true;
                case "BattleDirtTileV1": case "BattleDirtTileV2": case "BattleDirtTileV3":
                    w=511; h=385; y=64; return true;
                case "CaveBattleMapTileV1": case "CaveBattleMapTileV2": case "CaveBattleMapTileV3":
                    w=512; h=390; y=61; return true;
                case "BattleForestTreeV1":
                    w=754; h=970; x=89; y=13; return true;
                default: w=h=y=0; return false;
            }
        }
        static Color32[] Read(string dir,string name,int w,int h) {
            var p=Portrait.Read(dir,name,w,h);
            if(!Array.Exists(p,c=>c.a==0) || !Array.Exists(p,c=>c.a==255))
                throw new InvalidDataException("Missing terrain transparency");
            return p;
        }
        Sprite Build(Sprite source,int w,int h,int x,int y,int size) {
            var file=source.name+".png";
            Color32[] pixels=null;
            if(File.Exists(Path.Combine(custom,file))) {
                try { pixels=Read(custom,file,w,h); }
                catch(Exception e) { log.LogWarning("Invalid terrain override "+file+" "+e.Message); }
            }
            if(pixels==null) pixels=Read(folder,file,w,h);
            var canvas=new Color32[size*size];
            for(int row=0;row<h;row++) Array.Copy(pixels,row*w,canvas,(row+y)*size+x,w);
            var tex=new Texture2D(size,size,TextureFormat.RGBA32,true);
            try {
                tex.wrapMode=TextureWrapMode.Clamp;
                tex.filterMode=FilterMode.Trilinear;
                tex.SetPixels32(canvas);
                tex.Apply(true,true);
                var sprite=Sprite.Create(tex,new Rect(0,0,size,size),source.pivot/size,source.pixelsPerUnit,0,SpriteMeshType.FullRect);
                sprite.name="ReArt.Terrain."+source.name;
                return sprite;
            } catch { Object.Destroy(tex); throw; }
        }
        public static void BindRenderer(SpriteRenderer r) {
            if(current!=null) current.Bind(r);
            else SceneryArt.BindRenderer(r);
        }
        void Bind(SpriteRenderer r) {
            if(!r || !r.sprite || r.drawMode!=SpriteDrawMode.Simple) return;
            var s=r.sprite;
            if(world.Adopt(r,s)) return;
            var key=s.name;
            int w,h,x,y;
            if(!Geometry(key,out w,out h,out x,out y)) {
                SceneryArt.BindRenderer(r);
                return;
            }
            if(broken.Contains(key)) return;
            int size=x==89?1024:512;
            var pivot=new Vector2(.5f,x==89?.12f:.63f)*size;
            if(s.rect.width!=size || s.rect.height!=size || Mathf.Abs(s.pixelsPerUnit-100)>.001f ||
                (s.pivot-pivot).sqrMagnitude>.0001f || s.border!=Vector4.zero) return;
            try {
                Sprite art;
                if(!cache.TryGetValue(key,out art) || !art) {
                    cache[key]=art=Build(s,w,h,x,y,size);
                    log.LogInfo("ReArt applied Terrain "+key);
                }
                world.Paint(r,s,art);
            } catch(Exception ex) {
                broken.Add(key);
                log.LogWarning("Keeping original terrain "+key+" "+ex.Message);
            }
        }
        public void Dispose() {
            current=null;
            SceneManager.sceneUnloaded-=Prune;
            hooks.UnpatchSelf();
            world.Restore();
            foreach(var s in cache.Values) if(s) { Object.Destroy(s.texture); Object.Destroy(s); }
            cache.Clear();
        }
    }
}