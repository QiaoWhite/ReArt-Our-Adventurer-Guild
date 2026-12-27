using System;
using System.Collections.Generic;
using System.IO;
using BepInEx.Logging;
using HarmonyLib;
using UnityEngine;
using Object=UnityEngine.Object;

namespace ReArt {
    // Reuse the existing, untinted outline renderer so masks, sorting, animator
    // movement and BattleCharacter's renderer list still belong to the game.
    sealed class HeadBinding : MonoBehaviour {
        SpriteRenderer line;
        Sprite original,applied,idle;
        string actor;
        Parts.Match layers;
        public Sprite Applied { get { return applied; } }
        public Sprite Idle { get { return idle; } }
        // A preview colour may be applied separately from the character sheet.
        // Keep the native preview until every channel agrees again.
        public int pending;
        // Build 22403730 plays a casting animation, then requests ATTACK for
        // every main skill. Only choose a different repaint. Leave the original
        // face objects, gameplay state and Animator entirely under game control.
        BattleCharacter unit;
        Animator animator;
        FaceMonoB currentFace;
        BattleHeads source;
        bool casting;
        int motionSet=-1,friendly,hostile,channel;

        void LateUpdate() {
            if(!line || !idle || !currentFace || source==null)return;
            bool ready=unit && animator && animator.isActiveAndEnabled &&
                animator.runtimeAnimatorController && animator.isInitialized && animator.layerCount>0;
            if(!ready && !casting)return;
            ObserveMotion(ready ? animator.GetCurrentAnimatorStateInfo(0).shortNameHash : 0,
                          ready ? unit.GetCurrentAnimationSet() : 0);
        }

        void ObserveMotion(int stateHash,int set) {
            set=Math.Max(0,set);
            if(motionSet!=set) {
                string suffix=set==0 ? "" : set.ToString(System.Globalization.CultureInfo.InvariantCulture);
                friendly=Animator.StringToHash("FriendlyCasting"+suffix);
                hostile=Animator.StringToHash("HostileCasting"+suffix);
                channel=Animator.StringToHash("Channeling"+suffix);
                motionSet=set;
            }
            bool next=stateHash==friendly || stateHash==hostile || stateHash==channel;
            if(next==casting)return;
            casting=next;
            if(currentFace && source!=null)Paint(currentFace,source);
        }

        // Some stock FaceMonoB prefabs point Attack and Chanting at the same
        // GameObject. Remember the actual request only for that ambiguous
        // branch. A hair refresh keeps the face, a new face must not inherit it.
        FaceMonoB sharedChant;
        public void Sync(FaceMonoB face,BattleHeads library,UtilityClass.FaceStates? request=null) {
            if(!face || face!=sharedChant) sharedChant=null;
            // CASTING_2 is a no-op in FaceMonoB.changeFaceState on build 22403730.
            if(request.HasValue && request.Value!=UtilityClass.FaceStates.CASTING_2)
                sharedChant=face && request.Value==UtilityClass.FaceStates.CASTING_1 &&
                    face.Attack && face.Attack==face.Chanting ? face : null;
            if(!line || !idle || (actor==null && layers==null)) return;
            currentFace=face;
            source=library;
            Paint(face,library);
        }
        void Paint(FaceMonoB face,BattleHeads library) {
            // A native animation can reset the outline or unmute the old face.
            // Reassert only our own binding; leave an unrelated replacement alone.
            if(line.sprite!=applied && line.sprite!=original) return;
            foreach(var renderer in muted)
                if(renderer && !renderer.forceRenderingOff) renderer.forceRenderingOff=true;
            string state=null;
            // Trust the final state of the game's own controller. While the
            // prefab is being initialised several branches may still be active.
            if(face && face.Idle) {
                if(!face.Idle.activeSelf && face.Hit && face.Hit.activeSelf) state="Hit";
                else if(casting) state="Chanting";
                else if(!face.Idle.activeSelf && face.Attack && face.Attack.activeSelf)
                    state=sharedChant==face && face.Attack==face.Chanting ? "Chanting" : "Attack";
                else if(!face.Idle.activeSelf && face.Chanting && face.Chanting.activeSelf) state="Chanting";
            }
            Sprite target=state==null ? idle : library.Frame(actor,state,idle,layers);
            if(line.sprite!=target) line.sprite=target;
            applied=target;
        }
        readonly List<SpriteRenderer> muted=new List<SpriteRenderer>();
        bool reapplying;
        // A keyframe can write the original outline after ChangeFaceState has
        // already returned. Listen only to the one renderer owned by this rig.
        void OnOutlineChanged(SpriteRenderer current) {
            if(reapplying || !current || current!=line || !original || !applied ||
               current.sprite!=original || applied==original) return;
            reapplying=true;
            try {
                current.sprite=applied;
                foreach(var piece in muted)
                    if(piece && !piece.forceRenderingOff) piece.forceRenderingOff=true;
            } finally { reapplying=false; }
        }
        public void Restore() {
            if(line) line.UnregisterSpriteChangeCallback(OnOutlineChanged);
            if(line && line.sprite==applied) line.sprite=original;
            foreach(var r in muted) if(r) r.forceRenderingOff=false;
            muted.Clear();
            unit=null;
            animator=null;
            currentFace=null;
            source=null;
            casting=false;
            line=null;
            original=applied=idle=null;
            actor=null;
            layers=null;
        }
        void OnDestroy() { Restore(); }
        public void Apply(SpriteRenderer outline,Sprite sprite,Transform template,AppearanceManager rig,string id,Parts.Match match=null) {
            line=outline;
            unit=rig.GetComponent<BattleCharacter>();
            animator=unit ? rig.GetComponent<Animator>() : null;
            original=line.sprite;
            applied=idle=sprite;
            actor=id;
            layers=match;
            try {
                foreach(var branch in new[]{template,rig.Face.transform,rig.Hair.transform})
                    foreach(var r in branch.GetComponentsInChildren<SpriteRenderer>(true))
                        if(r!=line && !r.forceRenderingOff) {
                            muted.Add(r);
                            r.forceRenderingOff=true;
                        }
                line.sprite=sprite;
                line.RegisterSpriteChangeCallback(OnOutlineChanged);
            } catch { Restore(); throw; }
        }
    }

    sealed class BattleHeads : IDisposable {
        readonly string dir;
        readonly ManualLogSource log;
        readonly Starter[] rows;
        readonly CustomLooks looks;
        readonly Parts parts;
        readonly Recipe talia;
        readonly Harmony hooks=new Harmony("reart.guild.heads");
        readonly string tacticalRoot;
        sealed class Fit {
            public int x {get;set;}
        }
        readonly Dictionary<string,Fit> fitted=new Dictionary<string,Fit>();
        // Sample the neutral silhouette and hair once. Facial expressions can
        // move freely but never borrow an unrelated actor's head by filename.
        sealed class Identity {
            public bool packaged;
            readonly Color32[] samples=new Color32[64*64];
            public void Capture(Color32[] pixels) {
                int n=0;
                for(int y=4;y<512;y+=8) for(int x=4;x<512;x+=8)
                    samples[n++]=pixels[y*512+x];
            }
            public void Verify(Color32[] pixels) {
                int n=0,overlap=0,area=0,error=0,count=0;
                for(int y=4;y<512;y+=8) for(int x=4;x<512;x+=8) {
                    Color32 a=samples[n++],b=pixels[y*512+x];
                    if(a.a>128 || b.a>128) area++;
                    if(a.a<=128 || b.a<=128) continue;
                    overlap++;
                    // GetPixels32 rows run from bottom to top.
                    if(y<342) continue;
                    count++;
                    error+=Math.Abs(a.r-b.r)+Math.Abs(a.g-b.g)+Math.Abs(a.b-b.b);
                }
                if(overlap*100<95*area || count<20 || error>count*54)
                    throw new InvalidDataException("Tactical expression does not match head");
            }
        }
        readonly Dictionary<string,Identity> tactical=new Dictionary<string,Identity>();
        readonly Dictionary<string,string> stamps=new Dictionary<string,string>();
        static bool Matches(string file,string hash) {
            var info=new FileInfo(file);
            if(!info.Exists || info.Length>33554432 || (info.Attributes&FileAttributes.ReparsePoint)!=0) return false;
            using(var sha=System.Security.Cryptography.SHA256.Create())
            using(var stream=File.OpenRead(file))
                return String.Equals(BitConverter.ToString(sha.ComputeHash(stream)).Replace("-",""),hash,
                                     StringComparison.OrdinalIgnoreCase);
        }
        bool FullSet(string id,string path) {
            string hash;
            if(!stamps.TryGetValue(id,out hash)) return false;
            try {
                if(!Matches(path,hash)) return false;
                foreach(var suffix in new[]{"-Attack","-Hit","-Chanting"})
                    if(!stamps.TryGetValue(id+suffix,out hash) || !Matches(Path.Combine(dir,"Tactics",id+suffix+".png"),hash))
                        throw new InvalidDataException("Incomplete set for "+id);
                return true;
            } catch(Exception e) {log.LogWarning("Keeping tactical neutral: "+e.Message);return false;}
        }
        bool portraitHeads;
        readonly HashSet<string> stock=new HashSet<string>();
        readonly Dictionary<string,Sprite> sprites=new Dictionary<string,Sprite>();
        static BattleHeads active;
        public BattleHeads(string directory,CustomLooks custom,Parts modular,Starter[] starters,Recipe priest,ManualLogSource logger,bool legacy) {
            portraitHeads=legacy;
            tacticalRoot=Path.Combine(RosterImage.UserRoot(directory),"Tactics");
            try {
                var map=Newtonsoft.Json.JsonConvert.DeserializeObject<Dictionary<string,Fit>>(
                    File.ReadAllText(Path.Combine(directory,"tactics.json")));
                foreach(var pair in map)
                    if(pair.Value!=null && pair.Value.x>=195 && pair.Value.x<=260)
                        fitted.Add(pair.Key,pair.Value);
            } catch(Exception e) { logger.LogWarning("Tactical index: "+e.Message); }
            using(var reader=new StreamReader(typeof(BattleHeads).Assembly.GetManifestResourceStream("Tactical16"))) {
                string line;
                while((line=reader.ReadLine())!=null) {
                    var fields=line.Split('\t');
                    string id=fields[0].Substring(0,fields[0].LastIndexOf('-'));
                    if(!fitted.ContainsKey(id)) throw new InvalidDataException("Unknown tactical actor "+id);
                    stamps.Add(fields[0],fields[1]);
                    stamps[id]=fields[2];
                }
            }
            logger.LogInfo("Battle heads: "+fitted.Count+" tactical fits, portrait mode "+legacy);
            dir=directory; looks=custom; parts=modular; rows=starters; talia=priest; log=logger;
            active=this;
            try {
                foreach(string method in new[]{"ChangeFace","ChangeHair","changeHairColor","changeEyeColor","ChangeSkinColor"})
                    hooks.Patch(AccessTools.Method(typeof(AppearanceManager),method),
                        postfix:new HarmonyMethod(typeof(BattleHeads),"Refresh"));
                hooks.Patch(AccessTools.Method(typeof(AppearanceManager),"ChangeFaceState"),
                    postfix:new HarmonyMethod(typeof(BattleHeads),"FaceStateChanged"));
            } catch { Dispose(); throw; }
        }

        static void FaceStateChanged(AppearanceManager __instance,FaceMonoB ___FaceMonoB,UtilityClass.FaceStates __0) {
            if(active==null || !__instance) return;
            try {
                var binding=__instance.GetComponent<HeadBinding>();
                if(binding) binding.Sync(___FaceMonoB,active,__0);
            } catch(Exception ex) { active.log.LogWarning("Battle expression: "+ex.Message); }
        }

        // Each missing or corrupt frame falls back independently to this actor's
        // neutral head. Reuse the exact pivot and scale, including Yovan's offset.
        public Sprite Frame(string actor,string state,Sprite idle,Parts.Match match) {
            if(match!=null) {
                try { return parts.Battle(match,state) ?? idle; }
                catch(Exception ex) {
                    log.LogWarning("Keeping neutral "+match.face+" "+state+": "+ex.Message);
                    return idle;
                }
            }
            string key=actor+"-"+state;
            Sprite frame;
            if(sprites.TryGetValue(key,out frame)) return frame ? frame : idle;
            sprites.Add(key,null);
            try {
                // A dedicated rig must never pick up a portrait or a legacy expression.
                Identity identity;
                string path=tactical.TryGetValue(actor,out identity) ? Path.Combine(tacticalRoot,key+".png")
                    : Path.Combine(RosterImage.UserRoot(dir),"Expressions",key+".png");
                if(identity!=null) {
                    if(File.Exists(path)) {
                        try { frame=RosterImage.Read(path,512,512f/idle.pixelsPerUnit,idle.pivot/512f,identity.Verify); }
                        catch(Exception e) { log.LogWarning("Ignoring tactical frame "+key+": "+e.Message); }
                    }
                    if(!frame) {
                        if(!identity.packaged) return idle;
                        path=Path.Combine(dir,"Tactics",key+".png");
                        frame=RosterImage.Read(path,512,512f/idle.pixelsPerUnit,idle.pivot/512f,identity.Verify);
                    }
                } else {
                    if(!File.Exists(path)) {
                        if(!stock.Contains(actor)) return idle;
                        path=Path.Combine(dir,"Expressions",key+".png");
                        if(!File.Exists(path)) return idle;
                    }
                    frame=RosterImage.Read(path,512,512f/idle.pixelsPerUnit,idle.pivot/512f);
                }
                frame.name="ReArt.Expression."+key;
                sprites[key]=frame;
                log.LogInfo("ReArt applied Expression "+key);
                return frame;
            } catch(Exception ex) {
                log.LogWarning("Keeping idle head for "+key+": "+ex.Message);
                return idle;
            }
        }

        static void Refresh(AppearanceManager __instance,FaceMonoB ___FaceMonoB,HairMonoB ___HairMonoB,
                            bool ___HideHair,object[] __args,System.Reflection.MethodBase __originalMethod) {
            if(active==null || !__instance) return;
            try {
                var old=__instance.GetComponent<HeadBinding>();
                if(old) old.Restore();
                var c=__instance.Character;
                if(!c || !___FaceMonoB || !___HairMonoB || ___HideHair || c.UserPortrait ||
                    !__instance.Hair || !__instance.Face || !__instance.Hair.activeSelf) return;
                int bit;
                bool same;
                switch(__originalMethod.Name) {
                    case "ChangeHair":
                        bit=1;
                        same=(Hair)__args[0]==c.Hair && (Beard)__args[1]==c.Beard;
                        break;
                    case "ChangeFace":
                        bit=2;
                        same=(Face)__args[0]==c.GetFace() && SameExtras((List<FaceExtra>)__args[1],c.GetFaceExtras());
                        break;
                    case "changeHairColor":
                        bit=4; same=SameColor((Color)__args[0],c.HairColor); break;
                    case "changeEyeColor":
                        bit=8; same=SameColor((Color)__args[0],c.EyeColor); break;
                    default:
                        bit=16; same=SameColor(((Character.SkinColorStruct)__args[0]).ColorBase,c.SkinColor.ColorBase); break;
                }
                if(!same) {
                    if(!old) old=__instance.gameObject.AddComponent<HeadBinding>();
                    old.pending|=bit;
                    return;
                }
                if(old) {
                    old.pending&=~bit;
                    if(old.pending!=0) return;
                }
                active.Bind(__instance,c,old);
                var bound=__instance.GetComponent<HeadBinding>();
                if(bound) bound.Sync(___FaceMonoB,active);
            } catch(Exception ex) { active.log.LogWarning("Keeping battle rig: "+ex.Message); }
        }
        static bool SameColor(Color a,Color b) {
            Color32 x=a,y=b;
            return x.r==y.r && x.g==y.g && x.b==y.b;
        }
        static bool SameExtras(List<FaceExtra> a,List<FaceExtra> b) {
            if(a==null || a.Count!=b.Count) return false;
            for(int i=0;i<a.Count;i++) if(a[i]!=b[i]) return false;
            return true;
        }
        Sprite Tactical(string id,string path,Vector2 pivot,float span=1.20f,bool packaged=false) {
            var stamp=new Identity{packaged=packaged && FullSet(id,path)};
            var sprite=RosterImage.Read(path,512,span,pivot,stamp.Capture);
            tactical.Add(id,stamp);
            return sprite;
        }
        Sprite LoadHead(string id) {
            string path=Path.Combine(tacticalRoot,id+".png");
            if(File.Exists(path)) {
                // The public 0.10 template has a single pivot for all user art.
                try { return Tactical(id,path,new Vector2(.44f,.45f)); }
                catch(Exception e) { log.LogWarning("Ignoring tactical override "+id+": "+e.Message); }
            }
            float span=id=="Yovan"?1.50f:1.26f;
            float px=id=="Danika"?.48f:id=="Vivan"?.45f:.43f;
            if(portraitHeads) {
                bool user;
                var sprite=RosterImage.Load(dir,"Heads",id,512,span,new Vector2(px,.45f),log,out user);
                if(!user) stock.Add(id);
                return sprite;
            }
            // Respect existing shared head overrides before the packaged tactics.
            path=Path.Combine(RosterImage.UserRoot(dir),"Heads",id+".png");
            if(File.Exists(path)) {
                try { return RosterImage.Read(path,512,span,new Vector2(px,.45f)); }
                catch(Exception e) { log.LogWarning("Ignoring shared head "+id+": "+e.Message); }
            }
            Fit fit;
            if(!fitted.TryGetValue(id,out fit)) return null;
            path=Path.Combine(dir,"Tactics",id+".png");
            if(!File.Exists(path)) return null;
            // Batch 8 has a common top-down Y, but its asymmetric hair moves
            // the neck horizontally. Unity counts sprite pivot Y from below.
            // Reduce the canvas span about the neck (row 445), not the head centre.
            return Tactical(id,path,new Vector2(fit.x/512f,(512-240)/512f),1.02f,true);
        }
        void Bind(AppearanceManager rig,Character c,HeadBinding binding) {
            var head=rig.Face.transform.parent;
            if(!head || head.name!="Head" || rig.Hair.transform.parent!=head) return;
            var template=head.Find("Head_Template");
            if(!template || template.childCount!=3 || !template.Find("Base") || !template.Find("Shade")) return;
            var child=template.Find("Line");
            var line=child ? child.GetComponent<SpriteRenderer>() : null;
            if(!line || !line.sprite || line.sprite.name!="Brows Kopie" || line.sprite.rect.width!=72 ||
               line.sprite.rect.height!=79 || line.sprite.pixelsPerUnit!=100 || line.sortingOrder!=102 ||
               (child.localPosition-new Vector3(-.04f,1.075f,0)).sqrMagnitude>.0001f) return;
            bool scripted=ArtSession.HasScriptedPortrait(c);
            if(scripted && !ArtSession.ElanSource(c)) return;
            var custom=looks==null ? null : looks.Resolve(c,true);
            if(custom) {
                if(!binding) binding=rig.gameObject.AddComponent<HeadBinding>();
                binding.Apply(line,custom,template,rig,CustomLooks.Key(c));
                return;
            }
            string id=null;
            foreach(var r in rows) if(scripted ? r.id=="Elan" : r.SupportsHead(c)) {
                if(!r.battle && !File.Exists(Path.Combine(tacticalRoot,r.id+".png")) &&
                    !File.Exists(Path.Combine(RosterImage.UserRoot(dir),"Heads",r.id+".png"))) return;
                id=r.id;
                break;
            }
            if(scripted && id==null) return;
            if(id==null && talia!=null && talia.MatchesHead(c) && c.GetFaceExtras().Count==0 && ColorUtility.ToHtmlStringRGB(c.HairColor)=="5E5E5E"
                && ColorUtility.ToHtmlStringRGB(c.EyeColor)=="00B9AC") id="Talia";
            if(id==null) {
                if(!portraitHeads && (parts==null || !parts.Tactical)) return;
                var match=parts==null ? null : parts.Find(c);
                var mixed=match==null ? null : parts.Battle(match);
                if(mixed) {
                    if(!binding) binding=rig.gameObject.AddComponent<HeadBinding>();
                    binding.Apply(line,mixed,template,rig,null,match);
                }
                return;
            }
            Sprite sprite;
            bool initial=!sprites.TryGetValue(id,out sprite);
            if(initial) {
                sprites.Add(id,null);
                sprite=LoadHead(id);
                if(!sprite) return;
                sprite.name="ReArt.Head."+id;
                sprites[id]=sprite;
            }
            if(!sprite) return;
            if(!binding) binding=rig.gameObject.AddComponent<HeadBinding>();
            binding.Apply(line,sprite,template,rig,id);
            if(initial) log.LogInfo("ReArt applied BattleHead "+id);
        }
        public void Dispose() {
            active=null;
            hooks.UnpatchSelf();
            foreach(var binding in Resources.FindObjectsOfTypeAll<HeadBinding>()) if(binding) binding.Restore();
            foreach(var s in sprites.Values) if(s) { Object.Destroy(s.texture); Object.Destroy(s); }
            sprites.Clear();
        }
    }
}
