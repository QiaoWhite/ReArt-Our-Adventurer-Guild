using System;
using System.Collections.Generic;
using System.IO;
using BepInEx.Logging;
using HarmonyLib;
using UnityEngine;
using Object = UnityEngine.Object;

namespace ReArt {
    [Serializable]
    public class BattleMap {
        [Serializable]
        public class Slot {
            public string path,name;
            public int sprite,order;
            public int[] size;
            public float ppu;
            public float[] pivot,center;
        }
        public string container;
        public Slot[] slots;
    }

    // Per-instance state, because the face can be rebound without recreating the hair.
    sealed class FringeOwner : MonoBehaviour {
        public SpriteRenderer highlight;
        public Color previous;
        public void SetVisible(HairMonoB hair,SpriteRenderer basis,bool active) {
            if (highlight) {
                if (active) {
                    if (!hair.SpriteRenderers.Contains(highlight)) hair.SpriteRenderers.Add(highlight);
                    highlight.color=basis.color;
                } else {
                    hair.SpriteRenderers.Remove(highlight);
                    highlight.color=previous;
                }
            }
            gameObject.SetActive(active);
        }
    }

    // Only replace individual unskinned sprites within the mapped face or hair prefab.
    // The game's hierarchy, active state, sorting, tint and controller stay intact.
    sealed class Battle : IDisposable {
        static Battle current;
        readonly Dictionary<string,Sprite> cache=new Dictionary<string,Sprite>();
        readonly HashSet<string> rejected=new HashSet<string>();
        readonly BattleMap map;
        readonly string folder;
        readonly ManualLogSource log;
        readonly Recipe spec;
        readonly Harmony hooks=new Harmony("reart.guild.battle");
        public Battle(string dir,Recipe recipe,ManualLogSource logger) {
            spec=recipe;
            packRoot=dir;
            log=logger;
            folder=Application.isBatchMode && Array.IndexOf(Environment.GetCommandLineArgs(),"-reart-lab")>=0
                ? Environment.GetEnvironmentVariable("REART_LAB_FIXTURES") : Path.Combine(dir,"Battle");
            map=Newtonsoft.Json.JsonConvert.DeserializeObject<BattleMap>(
                File.ReadAllText(Path.Combine(dir,"talia-battle.json")));
            if (map.container!="sharedassets2.assets" || map.slots==null || map.slots.Length!=17)
                throw new InvalidDataException("Unexpected battle map");
            current=this;
            try {
                hooks.Patch(AccessTools.Method(typeof(AppearanceManager),"ChangeFace"),
                    postfix:new HarmonyMethod(typeof(Battle),"FaceReady"));
                hooks.Patch(AccessTools.Method(typeof(AppearanceManager),"ChangeHair"),
                    postfix:new HarmonyMethod(typeof(Battle),"HairReady"));
            } catch { Dispose(); throw; }
        }
        static void FaceReady(AppearanceManager __instance,Face __0,FaceMonoB ___FaceMonoB,HairMonoB ___HairMonoB) {
            if(current!=null && __0 && __0.ID==current.spec.face && ___FaceMonoB)
                current.Replace(___FaceMonoB.transform,"/Face09/");
            if (current!=null && ___HairMonoB) current.Attach(___HairMonoB,__instance.Character);
        }
        Sprite front;
        readonly string packRoot;
        bool frontFailed;
        bool announced;

        // Keep the original animation, skin shadow, helmet handling and back hair.
        // The new renderer follows the front strand transform and uses the game's own tint list.
        void Attach(HairMonoB hair,Character wearer) {
            if (frontFailed || spec.fringe==null || !spec.fringe.battle) return;
            try {
                if (hair.SpriteRenderers==null) return;
                var parent=hair.transform.Find("Ebene 28 Kopie");
                if (!parent) return;
                var basis=parent.GetComponent<SpriteRenderer>();
                if (!basis || !basis.sprite || !hair.SpriteRenderers.Contains(basis) ||
                    basis.sprite.name!="Ebene 28 Kopie" || basis.sprite.rect.width!=102 ||
                    basis.sprite.rect.height!=97 || basis.sortingOrder!=131 ||
                    basis.sprite.pixelsPerUnit!=100) return;
                bool active=spec.Matches(wearer);
                var existing=parent.Find("ReArt.Fringe");
                if (existing) {
                    var owner=existing.GetComponent<FringeOwner>();
                    if (owner) owner.SetVisible(hair,basis,active);
                    return;
                }
                if (!active) return;
                if (!front) front=spec.fringe.BattleSprite(packRoot);
                var layer=new GameObject("ReArt.Fringe");
                try {
                    layer.transform.SetParent(parent,false);
                    layer.transform.localPosition=new Vector3(spec.fringe.offsetX,spec.fringe.offsetY,0);
                    layer.transform.localScale=new Vector3(spec.fringe.scaleX,spec.fringe.scaleY,1);
                    layer.layer=parent.gameObject.layer;
                    var r=layer.AddComponent<SpriteRenderer>();
                    r.sprite=front;
                    r.sharedMaterial=basis.sharedMaterial;
                    r.color=basis.color;
                    r.sortingLayerID=basis.sortingLayerID;
                    r.sortingOrder=basis.sortingOrder+2;
                    r.maskInteraction=basis.maskInteraction;
                    r.flipX=basis.flipX;
                    r.flipY=basis.flipY;
                    var binding=layer.AddComponent<FringeOwner>();
                    // The old highlight is bright white. Match it to the new colour only
                    // for this one instance, leaving skin/shadow bindings unchanged.
                    var rim=hair.transform.Find("Ebene 32");
                    var light=rim ? rim.GetComponent<SpriteRenderer>() : null;
                    if(light && light.sprite && light.sprite.name=="Ebene 32" && light.sortingOrder==132 &&
                       light!=hair.SkinColorShade && light!=hair.SkinColorBase && !hair.SpriteRenderers.Contains(light)) {
                        binding.previous=light.color;
                        binding.highlight=light;
                    }
                    hair.SpriteRenderers.Add(r);
                    binding.SetVisible(hair,basis,true);
                    if(!announced) { log.LogInfo("ReArt applied Battle Talia"); announced=true; }
                } catch { Object.Destroy(layer); throw; }
            } catch (Exception e) {
                frontFailed=true;
                log.LogWarning("Fringe disabled: "+e.Message);
            }
        }
        static void HairReady(AppearanceManager __instance,Hair __0,HairMonoB ___HairMonoB) {
            if(current!=null && __0 && __0.ID==current.spec.hair && ___HairMonoB) {
                current.Replace(___HairMonoB.transform,"/Hair_07/");
                current.Attach(___HairMonoB,__instance.Character);
            }
        }
        void Replace(Transform root,string prefix) {
            foreach(var slot in map.slots) {
                if(slot==null || slot.path==null || !slot.path.StartsWith(prefix,StringComparison.Ordinal)
                    || rejected.Contains(slot.path)) continue;
                try {
                    var child=root.Find(slot.path.Substring(prefix.Length));
                    if(!child) continue;
                    var r=child.GetComponent<SpriteRenderer>();
                    if(!r || !r.sprite || r.sprite.name!=slot.name) continue;
                    var s=r.sprite;
                    if(s.rect.width!=slot.size[0] || s.rect.height!=slot.size[1] ||
                       s.pixelsPerUnit!=slot.ppu || r.sortingOrder!=slot.order ||
                       Math.Abs(s.pivot.x-slot.pivot[0]*s.rect.width)>.01f ||
                       Math.Abs(s.pivot.y-slot.pivot[1]*s.rect.height)>.01f) continue;
                    Sprite replacement;
                    if(!cache.TryGetValue(slot.path,out replacement)) {
                        string file=Path.Combine(folder,slot.sprite+".png");
                        if(!File.Exists(file)) continue;
                        replacement=Read(file,slot);
                        cache.Add(slot.path,replacement);
                    }
                    r.sprite=replacement;
                } catch(Exception ex) {
                    rejected.Add(slot.path);
                    log.LogWarning("Keeping original "+slot.path+" "+ex.Message);
                }
            }
        }
        static Sprite Read(string file,BattleMap.Slot slot) {
            if(new FileInfo(file).Length>4000000) throw new InvalidDataException(file);
            byte[] b=File.ReadAllBytes(file);
            if(b.Length<24 || BitConverter.ToUInt32(b,0)!=0x474E5089 || b[16]!=0 || b[17]!=0 ||
               b[20]!=0 || b[21]!=0) throw new InvalidDataException(file);
            int w=b[18]*256+b[19], h=b[22]*256+b[23];
            int scale=w/slot.size[0];
            if(scale<1 || scale>8 || scale*slot.size[0]!=w || scale*slot.size[1]!=h ||
               w>1024 || h>1024) throw new InvalidDataException("Invalid proportional scale");
            var t=new Texture2D(2,2,TextureFormat.RGBA32,true);
            try {
                if(!t.LoadImage(b,true) || t.width!=w || t.height!=h) throw new InvalidDataException(file);
                t.wrapMode=TextureWrapMode.Clamp;
                var s=Sprite.Create(t,new Rect(0,0,w,h),new Vector2(slot.pivot[0],slot.pivot[1]),
                    scale*slot.ppu,0,SpriteMeshType.FullRect);
                s.name="ReArt."+slot.sprite;
                return s;
            } catch { Object.Destroy(t); throw; }
        }
        public void Dispose() {
            current=null;
            hooks.UnpatchSelf();
            foreach(var s in cache.Values) if(s) { Object.Destroy(s.texture); Object.Destroy(s); }
            if(front) { Object.Destroy(front.texture); Object.Destroy(front); }
            cache.Clear();
        }
    }
}
