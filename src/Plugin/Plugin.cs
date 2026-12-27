using System;
using System.Collections.Generic;
using System.IO;
using BepInEx;
using BepInEx.Configuration;
using BepInEx.Logging;
using HarmonyLib;
using UnityEngine;

namespace ReArt {
    [BepInPlugin("reart.guild.portraits","ReArt Portraits","0.25.1")]
    public sealed class Plugin : BaseUnityPlugin {
        // Unity discards the very early BepInEx host before LightweightFirstscene.
        // Keep no live references to that GameObject. Hook ownership lasts until quit.
        public static int BakedLoads { get { return ArtSession.BakedLoads; } }
        public static int Applied { get { return ArtSession.Applied; } }
        void Awake() {
            ArtSession.Start(Path.GetDirectoryName(Info.Location),Config,Logger);
        }
    }

    internal sealed class ArtSession {
        static ArtSession instance;
        readonly ManualLogSource Logger;
        ArtSession(ManualLogSource logger) { Logger=logger; }
        internal static void Start(string dir,ConfigFile config,ManualLogSource logger) {
            if(instance!=null) return;
            instance=new ArtSession(logger);
            Application.quitting+=instance.Stop;
            instance.Install(dir,config);
        }
        readonly Dictionary<string,Sprite> cache=new Dictionary<string,Sprite>();
        Harmony hooks;
        SpritePack images;
        Battle battle;
        BattleHeads heads;
        BodyArt bodies;
        Wardrobe wardrobe;
        Parts parts,tactics;
        CustomLooks looks;
        GuildRepaint.DiscoveredSlots discovered;
        Portrait portrait;
        Starter[] starters=new Starter[0];
        string directory;
        int expression;
        bool failed;
        public static int BakedLoads { get; private set; }
        public static int Applied { get; private set; }

        internal static void Remember(string key) {
            if(instance!=null && instance.discovered!=null) instance.discovered.Add(key);
        }

        void Install(string dir,ConfigFile config) {
            try {
                bool discover=config.Bind("User","Discover",false,"Log compatible images and appearances").Value;
                try {
                    string user=RosterImage.UserRoot(dir);
                    if(discover || File.Exists(Path.Combine(user,"Discover.enabled"))) {
                        var book=new GuildRepaint.DiscoveredSlots(user);
                        if(discover || book.Enabled) { discover=true; discovered=book; }
                    }
                } catch(Exception ex) { Logger.LogWarning("Skipping discovery index: "+ex.Message); }
                try { looks=new CustomLooks(dir,discover,Logger); }
                catch(Exception err) { Logger.LogWarning(err.Message); }
                try {
                    images=new SpritePack(dir,Logger,
                        config.Bind("Modules","Loading",true,"Loading screens").Value,
                        config.Bind("Modules","Events",true,"Event and report panels").Value,
                        config.Bind("Modules","Scenes",true,"Location backgrounds and banners").Value,
                        config.Bind("Modules","Cards",true,"Event and assignment illustrations").Value,
                        config.Bind("Modules","Interface",true,"UI frames, controls and speech bubbles").Value,
                        config.Bind("Modules","Icons",false,"Allow player PNGs for skills and statuses. No bundled overrides.").Value,
                        config.Bind("Modules","Items",false,"Item art, consumables and rarity frames").Value,
                        config.Bind("Modules","City",true,"Panoramic guild courtyard when every facility is visible").Value,
                        config.Bind("Modules","NPC",true,"Dialogue and speech frames").Value,
                        config.Bind("Modules","Classes",true,"Shared class illustrations, large and small").Value,
                        config.Bind("Modules","TitleParty",true,"Allow title portraits and custom layers. Requires Scenes.").Value,
                        discover,
                        config.Bind("Modules","ClassicTitle",true,"Golden clouds, original party and grass. Set false for the previous painted title. Requires Scenes.").Value);
                } catch(Exception err) { Logger.LogError(err); }
                directory=dir;
                if(config.Bind("Modules","Bodies",true,"Class clothing on original animated tactical rigs").Value) {
                    try { bodies=new BodyArt(dir,Logger); }
                    catch(Exception ex) { Logger.LogError(ex); }
                }
                if(config.Bind("Modules","Starters",true,"Additional starter portraits").Value) {
                    try {
                        var rows=Newtonsoft.Json.JsonConvert.DeserializeObject<Starter[]>(
                            File.ReadAllText(Path.Combine(dir,"starters.json")));
                        if(rows!=null && Array.TrueForAll(rows,r=>r!=null)) starters=rows;
                    } catch(Exception ex) { Logger.LogWarning(ex.Message); }
                }
                if(config.Bind("Modules","Talia",true,"Portrait and battle hair sample").Value) {
                    try {
                        portrait=new Portrait(dir);
                        expression=config.Bind("Talia","Expression",0,"0 normal, 1 smiling, 2 serious, 3 angry, 4 sad, 5 happy").Value;
                        if (expression<0 || expression>=portrait.Spec.expressions.Length)
                            throw new InvalidDataException("Expression outside recipe");
                    } catch(Exception ex) { portrait=null; Logger.LogWarning(ex.Message); }
                }
                if(config.Bind("Modules","Parts",true,"Combine compatible modular face, hair and beard layers").Value) {
                    try { parts=new Parts(dir,Logger); }
                    catch(Exception ex) { Logger.LogWarning(ex.Message); }
                }
                if(portrait==null && starters.Length==0 && (looks==null || !looks.Enabled) &&
                    (parts==null || !parts.Enabled)) return;
                if(config.Bind("Modules","Wardrobe",true,"Keep matching heads on class change").Value) {
                    try { wardrobe=new Wardrobe(dir,Logger); }
                    catch(Exception ex) { Logger.LogWarning(ex.Message); }
                }
                hooks=new Harmony("reart.guild.portraits");
                hooks.Patch(AccessTools.Method(typeof(PortraitUI),"setCharacter",new Type[]{typeof(Character)}),
                    postfix:new HarmonyMethod(typeof(ArtSession),"AfterPortrait"));
                Logger.LogInfo("Portrait hook active, starters "+starters.Length+", Talia "+(portrait!=null));
                bool legacy=config.Bind("Modules","PortraitHeads",false,"Prefer legacy portrait-style heads over bundled tactical art").Value;
                bool battleEnabled=config.Bind("Modules","BattleHeads",true,"Enable dedicated tactical head overrides").Value;
                if(battleEnabled) {
                    bool random=config.Bind("Modules","TacticalParts",true,"Layered tactical art for matched random adventurers").Value;
                    if(!legacy && random && parts!=null) {
                        try { tactics=new Parts(dir,Logger,false,true); }
                        catch(Exception e) { Logger.LogWarning("Keeping native random units: "+e.Message); }
                    }
                    try { heads=new BattleHeads(dir,looks,legacy?parts:tactics,starters,portrait!=null ? portrait.Spec : null,Logger,legacy); }
                    catch(Exception ex) { Logger.LogError(ex); }
                }
                if(portrait==null || !battleEnabled) return;

                if ((legacy && portrait.Spec.fringe!=null && portrait.Spec.fringe.battle) || Directory.Exists(Path.Combine(dir,"Battle")) || (Application.isBatchMode && Array.IndexOf(Environment.GetCommandLineArgs(),"-reart-lab")>=0)) {
                    try { battle=new Battle(dir,portrait.Spec,Logger); }
                    catch (Exception e) { Logger.LogError(e); }
                }
            } catch (Exception ex) { failed=true; Logger.LogError(ex); }
        }
        static void AfterPortrait(PortraitUI __instance, Character __0) {
            if (instance==null || instance.failed) return;
            try { instance.TryApply(__instance,__0); }
            catch (Exception ex) { instance.failed=true; instance.Logger.LogError(ex); }
        }

        void TryApply(PortraitUI ui,Character c) {
            // The original method has resolved any custom portrait before this runs.
            if (!c || c.UserPortrait || !ui.PortraitFace || !ui.AllImages.Contains(ui.PortraitFace)) return;
            // Elan's built-in portrait bypasses the normal clothing branch.
            // Only replace the exact sprite that the game has just assigned.
            if(HasScriptedPortrait(c)) {
                var native=ElanSource(c);
                if(!native || ui.PortraitFace.sprite!=native || ui.PortraitFace.overrideSprite!=native) return;
                foreach(var row in starters) if(row.id=="Elan") {
                    var candidate=row.Resolve(directory,c,Logger);
                    if(candidate) Show(ui,candidate,row.custom?null:row.id);
                    break;
                }
                return;
            }
            if(!ui.PortraitOutfit || !ui.PortraitOutfit.sprite) return;
            if(looks!=null) {
                var custom=looks.Resolve(c,false);
                if(custom) { Show(ui,custom); return; }
            }
            foreach(var row in starters) {
                var candidate=row.Resolve(directory,c,Logger);
                if(candidate) { Show(ui,candidate,row.custom?null:row.id); return; }
            }
            if(wardrobe!=null) {
                var changed=wardrobe.Resolve(c,starters,portrait==null ? null : portrait.Spec,parts);
                if(changed) { Show(ui,changed,null,wardrobe.Focus(changed)); return; }
            }
            if(portrait==null || !portrait.Spec.Matches(c)) return;
            string key=ColorUtility.ToHtmlStringRGB(c.HairColor)+ColorUtility.ToHtmlStringRGB(c.EyeColor);
            Sprite sprite;
            if (!cache.TryGetValue(key,out sprite)) {
                // Never evict a sprite still referenced by an on-screen portrait.
                if (cache.Count>=4 && !ReleaseUnused()) return;
                bool baked;
                var tex=portrait.Load(expression,c.HairColor,c.EyeColor,out baked);
                if (baked) BakedLoads++;
                try {
                    sprite=Sprite.Create(tex,new Rect(0,0,tex.width,tex.height),new Vector2(.5f,.5f),
                        tex.width/13f,0,SpriteMeshType.FullRect);
                    if (!sprite) throw new InvalidDataException("Sprite creation failed");
                    sprite.name="ReArt.Talia."+key;
                    if (!baked) tex.Apply(false,true);
                    cache.Add(key,sprite);
                } catch { UnityEngine.Object.Destroy(tex); throw; }
            }
            Show(ui,sprite,"Talia");
            if(Applied++==0) Logger.LogInfo("ReArt applied Portrait Talia");
        }
        static void Show(PortraitUI ui,Sprite sprite,string actor=null,Vector2 focus=default(Vector2)) {
            // Reuse the game's own full-canvas face slot. AllImages gets reset on every bind.
            foreach (var img in ui.AllImages)
                if (img && img!=ui.PortraitFace && img!=ui.PortraitBackground) {
                    img.sprite=null;
                    img.gameObject.SetActive(false);
                }
            ui.PortraitFace.sprite=sprite;
            ui.PortraitFace.color=Color.white;
            ui.PortraitFace.gameObject.SetActive(true);
            FaceFraming.Portrait(ui.PortraitFace,sprite,actor,focus);
        }
        bool ReleaseUnused() {
            var visible=new HashSet<Sprite>();
            foreach (var view in Resources.FindObjectsOfTypeAll<PortraitUI>())
                if (view && view.PortraitFace && view.PortraitFace.sprite)
                    visible.Add(view.PortraitFace.sprite);
            string victim=null;
            foreach (var pair in cache)
                if (!visible.Contains(pair.Value)) { victim=pair.Key; break; }
            if (victim==null) return false;
            var sprite=cache[victim];
            cache.Remove(victim);
            if (sprite) { UnityEngine.Object.Destroy(sprite.texture); UnityEngine.Object.Destroy(sprite); }
            return true;
        }
        internal static bool HasScriptedPortrait(Character c) {
            return (UnityEngine.Object)AccessTools.Field(typeof(Character),"CustomPortrait").GetValue(c);
        }
        internal static Sprite ElanSource(Character c) {
            if(!c || c.UserPortrait || !c.CharacterClass || c.Gender!=Character.Genders.MALE ||
               c.GetFaceExtras().Count!=0) return null;
            var asset=(SpriteScriptableObject)AccessTools.Field(typeof(Character),"CustomPortrait").GetValue(c);
            if(!asset) return null;
            var s=(Sprite)AccessTools.Field(typeof(SpriteScriptableObject),"Sprite").GetValue(asset);
            return s && s.name=="ElanPortrait" && s.rect.size==new Vector2(1024,1024) &&
                s.pivot==new Vector2(512,512) && s.pixelsPerUnit==100 ? s:null;
        }
        void Stop() {
            Application.quitting-=Stop;
            if(discovered!=null) {
                try { discovered.Save(); }
                catch(Exception ex) { Logger.LogWarning("Could not save discovery index: "+ex.Message); }
            }
            if (hooks!=null) hooks.UnpatchSelf();
            if(wardrobe!=null) wardrobe.Dispose();
            if(heads!=null) heads.Dispose();
            if(bodies!=null) bodies.Dispose();
            if(parts!=null) parts.Dispose();
            if(tactics!=null) tactics.Dispose();
            if(looks!=null) looks.Dispose();
            if (battle!=null) battle.Dispose();
            if (images!=null) images.Dispose();
            foreach (var sprite in cache.Values) if (sprite) { UnityEngine.Object.Destroy(sprite.texture); UnityEngine.Object.Destroy(sprite); }
            cache.Clear();
            foreach(var row in starters) row.Release();
            instance=null;
        }
    }
}
