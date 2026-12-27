using System;
using System.IO;
using System.Collections.Generic;
using BepInEx.Logging;
using HarmonyLib;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.SceneManagement;
using Object=UnityEngine.Object;

namespace ReArt {
    // Keep Image.sprite and the game's references intact. Only override the rendered sprite.
    public sealed class SpritePack : IDisposable {
        [Serializable] public class Entry {
            public string name, group, file, basis, sha256, view;
            public int w,h,width,height;
            public float ppu;
            public bool ability,native;
            public bool IsSkill {
                get { return group=="Icons" && (ability || (w==128 && h==128)); }
            }
            public bool IsItem {
                get { return group=="Icons" ? !IsSkill : group=="Interface" && name.StartsWith("ItemFrame",StringComparison.Ordinal); }
            }
            public float[] layout;
            public string geometry;
            public void InitLayout() {
                if(group!="Interface") return;
                if(layout==null || layout.Length!=6 || String.IsNullOrEmpty(geometry) ||
                   Array.Exists(layout,t=>float.IsNaN(t) || float.IsInfinity(t) || t<0) ||
                   layout[0]>1 || layout[1]>1 || layout[2]+layout[4]>w || layout[3]+layout[5]>h)
                    throw new InvalidDataException("Invalid UI frame "+name);
                pivot=new Vector2(layout[0],layout[1]);
                border=new Vector4(layout[2],layout[3],layout[4],layout[5]);
            }
            [NonSerialized] public Vector2 pivot=new Vector2(.5f,.5f);
            [NonSerialized] public Vector4 border;
            [NonSerialized] public string master,legacy;
        }
        [Serializable] public class Manifest { public int version; public Entry[] entries; }
        class Resident {
            public Sprite sprite;
            public bool bundled;
            public string shared;
            public long bytes;
            public int last;
        }
        readonly Dictionary<string,Entry> index=new Dictionary<string,Entry>(StringComparer.Ordinal);
        readonly Dictionary<string,Resident> cache=new Dictionary<string,Resident>();
        sealed class SharedClass { public Texture2D texture; public int uses; }
        readonly Dictionary<string,SharedClass> classTextures=new Dictionary<string,SharedClass>(StringComparer.OrdinalIgnoreCase);
        readonly Dictionary<Image,Sprite> bound=new Dictionary<Image,Sprite>();
        readonly HashSet<string> broken=new HashSet<string>();
        readonly Harmony hooks=new Harmony("reart.guild.images");
        readonly ManualLogSource logger;
        readonly string root,user;
        readonly Dictionary<string,string> extra=new Dictionary<string,string>(StringComparer.Ordinal);
        readonly HashSet<string> blockedOverrides=new HashSet<string>(StringComparer.Ordinal);
        readonly HashSet<string> seen=new HashSet<string>();
        readonly HashSet<string> announced=new HashSet<string>();
        readonly bool inspect;
        static readonly char[] Invalid=Path.GetInvalidFileNameChars();
        readonly Dictionary<SpriteRenderer,Sprite> maps=new Dictionary<SpriteRenderer,Sprite>();
        string worldFile,worldDefault;
        TerrainArt terrain;
        SceneryArt scenery;
        readonly Dictionary<string,string> landscapes=new Dictionary<string,string>();
        Resident world;
        void ScanMaps(Scene scene,LoadSceneMode mode) {
            if(worldFile==null || !scene.isLoaded || (scene.buildIndex!=2 && !labMode)) return;
            try {
                foreach(var rootObject in scene.GetRootGameObjects())
                foreach(var target in rootObject.GetComponentsInChildren<SpriteRenderer>(true)) {
                    if(!target || target.name!="MapV2") continue;
                    var s=target.sprite;
                    if(!s || s.name!="MapV2" || s.rect.width!=2048 || s.rect.height!=1298 ||
                       Mathf.Abs(s.pixelsPerUnit-48.796993f)>.002f || s.border!=Vector4.zero ||
                       (s.pivot-new Vector2(1024,649)).sqrMagnitude>.0001f) continue;
                    if(world==null || !world.sprite) {
                        var entry=new Entry{name="MapV2",w=2048,h=1298,ppu=s.pixelsPerUnit};
                        try { world=Load(entry,worldFile); }
                        catch(Exception err) {
                            if(worldFile==worldDefault) throw;
                            logger.LogWarning("Ignoring world map override: "+err.Message);
                            world=Load(entry,worldDefault);
                        }
                    }
                    maps[target]=s;
                    target.sprite=world.sprite;
                    logger.LogInfo("ReArt applied Scenes MapV2");
                }
            } catch(Exception err) { logger.LogWarning("Keeping existing map: "+err.Message); }
        }
        void ForgetMaps(Scene scene) {
            if(!pendingIntro || pendingIntro.gameObject.scene==scene) pendingIntro=null;
            var dead=new List<SpriteRenderer>();
            foreach(var p in maps) if(!p.Key || p.Key.gameObject.scene==scene) dead.Add(p.Key);
            foreach(var r in dead) maps.Remove(r);
            if(maps.Count==0 && world!=null) { Release(world); world=null; }
        }
        readonly bool labMode=Application.isBatchMode && Array.IndexOf(Environment.GetCommandLineArgs(),"-reart-lab")>=0;
        Entry citySlot;
        Resident cityArt;
        readonly List<CityView> cities=new List<CityView>();
        Sprite AcquireCity() {
            if(cityArt!=null && cityArt.sprite) return cityArt.sprite;
            var custom=Path.Combine(user,"Scenes","CityPanorama.png");
            if(File.Exists(custom)) {
                try { cityArt=Load(citySlot,custom); }
                catch(Exception ex) { logger.LogWarning("Ignoring custom panorama: "+ex.Message); }
            }
            if(cityArt==null || !cityArt.sprite) {
                try { cityArt=Load(citySlot,Path.Combine(root,citySlot.file)); }
                catch(Exception ex) { logger.LogWarning("Keeping original city: "+ex.Message); return null; }
            }
            logger.LogInfo("ReArt applied Scenes CityPanorama");
            return cityArt.sprite;
        }
        string lastBase;
        byte[] lastBytes;
        static SpritePack active;
        MainMenu pendingIntro;
        // When returning from the city the intro animation can end before
        // InitSceneManager has assigned the input manager. The unguarded
        // ControllerInputWindow.StartControllerInput then loses the event.
        // Keep one pending notification for this exact menu. Never create an
        // input manager, dispatch input, or advance the loading screen here.
        static bool IntroReady(MainMenu menu) {
            return menu && menu.GlobalSceneManager && menu.ControllerInputWindow &&
                   menu.ControllerInputWindow.ControllerInputManager;
        }
        static bool BeforeIntroDone(MainMenu __instance) {
            if(active==null || !__instance || !__instance.ControllerInputWindow) return true;
            if(IntroReady(__instance)) {
                if(active.pendingIntro==__instance) active.pendingIntro=null;
                return true;
            }
            if(active.pendingIntro!=__instance) {
                active.pendingIntro=__instance;
                active.logger.LogInfo("Main menu intro waiting for scene input initialization");
            }
            return false;
        }
        static bool TakeIntro(MainMenu menu) {
            if(active==null || !ReferenceEquals(active.pendingIntro,menu) || !IntroReady(menu)) return false;
            active.pendingIntro=null;
            return true;
        }
        static void AfterMenuUpdate(MainMenu __instance) {
            if(!TakeIntro(__instance)) return;
            active.logger.LogInfo("Main menu input initialized, resuming intro");
            __instance.OnMainMenuIntroDone();
        }
        int clock;
        long bytes;
        const long Limit=96L*1024*1024;

        public SpritePack(string dir, ManualLogSource log, bool loading, bool eventsEnabled, bool scenes, bool cards, bool controls, bool icons, bool items, bool city, bool dialogue,bool classes,bool titleParty,bool discover,bool classicTitle) {
            root=Path.Combine(dir,"Packs","Doubao");
            logger=log;
            inspect=discover;
            user=Path.Combine(dir,"Packs","User");
            if(Application.isBatchMode && Array.IndexOf(Environment.GetCommandLineArgs(),"-reart-lab")>=0)
                user=Path.Combine(Environment.GetEnvironmentVariable("REART_LAB_FIXTURES"),"User");
            string loose=Path.Combine(user,"Images");
            if(Directory.Exists(loose)) {
                foreach(string folder in Directory.GetDirectories(loose))
                    foreach(string png in Directory.GetFiles(folder,"*.png"))
                        extra[Path.GetFileName(folder)+"/"+Path.GetFileNameWithoutExtension(png)]=png;
            }
            var pack=Newtonsoft.Json.JsonConvert.DeserializeObject<Manifest>(
                File.ReadAllText(Path.Combine(root,"pack.json")));
            if(pack.version!=1 || pack.entries==null) throw new InvalidDataException("Unknown pack format");
            bool newSky=false;
            if(scenes) using(var reader=new StreamReader(typeof(SpritePack).Assembly.GetManifestResourceStream("TitleEnvironment"))) {
                newSky=reader.ReadToEnd()=="1" && File.Exists(Path.Combine(root,"Title","MainMenuV3.png"))
                    && File.Exists(Path.Combine(root,"Title","MainMenuV3Grass.png"));
            }
            foreach(var e in pack.entries) {
                if(e.IsSkill) {
                    // Old copies may have Icons=true or still contain the old artwork.
                    // Only an explicitly supplied player PNG may override these slots.
                    string old=e.w+"x"+e.h+"-"+Mathf.RoundToInt(e.ppu*100)+"/"+e.name;
                    if(!icons) { blockedOverrides.Add(old); continue; }
                    if(!extra.ContainsKey(old) && !File.Exists(Path.Combine(user,"Icons",e.name+".png"))) continue;
                    e.native=true;
                    e.file=null;
                }
                if(!(e.IsItem ? items : e.group=="Loading"? loading : e.group=="Scenes" ? scenes :
                     e.group=="Interface" ? controls : e.group=="Icons" ? icons : e.group=="Cards" ? cards : (e.group=="Events" || e.group=="Story") ? eventsEnabled : dialogue)) continue;
                if(e.name!=Path.GetFileName(e.name) || e.group!=Path.GetFileName(e.group)
                    || e.group==".." || e.group=="." || String.IsNullOrEmpty(e.group) || String.IsNullOrEmpty(e.name)
                    || (e.native ? !e.IsSkill : e.file!=e.group+"/"+e.name+".bc3" && e.file!=e.group+"/"+e.name+".png"
                        && !(e.file==e.group+"/"+e.name+".rfd" && !String.IsNullOrEmpty(e.basis)
                           && e.basis==e.group+"/"+Path.GetFileName(e.basis)
                           && e.basis.EndsWith(".bc3",StringComparison.Ordinal)))
                    || e.width<=0 || e.height<=0 || e.width>4096 || e.height>4096 || e.w<=0 || e.h<=0)
                    throw new InvalidDataException("Invalid pack slot "+e.name);
                e.InitLayout();
                if(classicTitle && e.group=="Scenes" && e.name=="MainMenuV3") {
                    e.file="Title/GoldenSky.png";
                    e.sha256="a7ed95e156a88ef7b9a05894a2171869cb5128cbc7c51e075413ed99686bb04c";
                    e.width=e.w; e.height=e.h;
                } else if(classicTitle && e.group=="Scenes" && e.name=="MainMenuV3Grass") {
                    // Preserve the authored foreground and still permit a player's own PNG.
                    e.native=true;
                    e.file=null;
                } else if(newSky && e.group=="Scenes" && (e.name=="MainMenuV3" || e.name=="MainMenuV3Grass")) {
                    e.file="Title/"+e.name+".png";
                    e.width=e.w; e.height=e.h;
                }
                if(e.name=="CityPanorama") {
                    if(city && e.group=="Scenes") citySlot=e;
                    continue;
                }
                index.Add(e.name,e);
            }
            foreach(var art in VisualRegistry.Classes()) {
                if(!classes) { blockedOverrides.Add(art.Legacy); continue; }
                if(!art.bundled && !File.Exists(Path.Combine(user,art.master)) && !extra.ContainsKey(art.Legacy)) continue;
                index.Add(art.name,new Entry{name=art.name,group="Classes",w=art.w,h=art.h,ppu=art.ppu,
                    master=art.master,legacy=art.Legacy,file=art.bundled?art.master:null,native=!art.bundled});
            }
            // Dialogue frames that were absent from the original atlas set.
            // Reuse the approved actor until a player supplies this exact pose.
            if(dialogue)
            using(var reader=new StreamReader(typeof(SpritePack).Assembly.GetManifestResourceStream("NpcFallback"))) {
                string line;
                while((line=reader.ReadLine())!=null) {
                    var f=line.Split('\t');
                    Entry neutral;
                    if(!index.ContainsKey(f[0]) && index.TryGetValue(f[1],out neutral) && neutral.group==f[2])
                        index.Add(f[0],neutral);
                }
            }
            if(dialogue) SpeechFrames.Attach(root,user,index,logger);
            active=this;
            try {
                var file=Path.Combine(user,"Scenes","MapV2.png");
                if(scenes || eventsEnabled || cards || dialogue) {
                    try { scenery=new SceneryArt(dir,user,city,logger,scenes,eventsEnabled,cards,dialogue,inspect,titleParty,classicTitle); }
                    catch(Exception ex) { logger.LogWarning("Keeping native scenery: "+ex.Message); }
                }
                if(scenes) {
                    try { terrain=new TerrainArt(dir,user,logger); }
                    catch(Exception ex) { logger.LogWarning("Keeping native terrain: "+ex.Message); }
                    foreach(var key in new[]{
                        "2048x915-5512-p102400_45750-b4576_3583_5237_4740/MapBackground",
                        "2048x2048-10000/TableBackground","1739x1163-10000/TestBackground"})
                        landscapes.Add(key,Path.Combine(dir,"Images",key+".png"));
                    worldDefault=Path.Combine(dir,"Scenes","MapV2.png");
                    worldFile=File.Exists(file)?file:worldDefault;
                    SceneManager.sceneLoaded+=ScanMaps;
                    SceneManager.sceneUnloaded+=ForgetMaps;
                }
                var patch=new HarmonyMethod(typeof(SpritePack),"Refresh");
                hooks.Patch(AccessTools.PropertySetter(typeof(Image),"sprite"),postfix:patch);
                hooks.Patch(AccessTools.Method(typeof(Image),"OnEnable"),postfix:patch);
                hooks.Patch(AccessTools.PropertySetter(typeof(Image),"type"),postfix:patch);
                hooks.Patch(AccessTools.PropertySetter(typeof(Image),"useSpriteMesh"),postfix:patch);
                if(scenes || loading) {
                    hooks.Patch(AccessTools.Method(typeof(MainMenu),"OnMainMenuIntroDone"),
                        prefix:new HarmonyMethod(typeof(SpritePack),"BeforeIntroDone"));
                    hooks.Patch(AccessTools.Method(typeof(MainMenu),"Update"),
                        postfix:new HarmonyMethod(typeof(SpritePack),"AfterMenuUpdate"));
                }
                logger.LogInfo("Registered "+(index.Count+(citySlot==null?0:1))+" UI sprites");
            } catch { Dispose(); throw; }
        }
        static void Refresh(Image __instance) {
            if (active==null || !__instance) return;
            try { active.Bind(__instance); }
            catch (Exception ex) { active.logger.LogWarning(ex.Message); }
        }
        static bool IsBackdrop(string name) {
            return name=="MapBackground" || name=="TableBackground" || name=="TestBackground";
        }
        void Bind(Image image) {
            if(scenery!=null) scenery.Reset(image);
            Sprite previous;
            var source=image.sprite;
            if(bound.TryGetValue(image,out previous)) {
                if(image.overrideSprite==previous) image.overrideSprite=null;
                bound.Remove(image);
            }
            if(!source || image.overrideSprite!=source || image.useSpriteMesh) return;
            Entry e;
            string key=source.name;
            string loose=null;
            if(String.IsNullOrEmpty(key)) return;
            if(citySlot!=null && key=="HubBase1" && image.name=="CityBaseMap" && !image.GetComponent<CityView>()) {
                var view=image.gameObject.AddComponent<CityView>();
                view.Init(image,AcquireCity,scenery);
                cities.RemoveAll(c=>!c);
                cities.Add(view);
            }
            var rect=source.rect;
            var border=source.border;
            var pivot=source.pivot;
            // The UI theme additionally pins normalized pivot and all four borders.
            // Distinct nine-slice geometry must never share a texture entry.
            bool centered=Mathf.Abs(pivot.x-rect.width*.5f)<.005f &&
                          Mathf.Abs(pivot.y-rect.height*.5f)<.005f;
            if(!index.TryGetValue(key,out e) || (e.master==null ? rect.width!=e.w || rect.height!=e.h :
               Mathf.Abs(rect.width-e.w)>.001f || Mathf.Abs(rect.height-e.h)>.001f) ||
               Mathf.Abs(source.pixelsPerUnit-e.ppu)>.02f ||
               (e.group=="Interface" ? (border!=e.border ||
                  Mathf.Abs(pivot.x-e.w*e.pivot.x)>.005f || Mathf.Abs(pivot.y-e.h*e.pivot.y)>.005f)
                  : (image.type!=Image.Type.Simple || !centered || border!=Vector4.zero))) {
                if((!inspect && extra.Count==0 && !IsBackdrop(key) && (scenery==null || !scenery.Has(key))) || String.IsNullOrEmpty(key) || key.StartsWith("ReArt.") ||
                    key.IndexOfAny(Invalid)>=0 || source.pixelsPerUnit<=0) return;
                int w=Mathf.RoundToInt(rect.width),h=Mathf.RoundToInt(rect.height);
                if(w<1 || h<1 || Mathf.Abs(w-rect.width)>.001f || Mathf.Abs(h-rect.height)>.001f ||
                   pivot.x<0 || pivot.x>w || pivot.y<0 || pivot.y>h ||
                   border.x+border.z>w || border.y+border.w>h) return;
                string geometry=w+"x"+h+"-"+Mathf.RoundToInt(source.pixelsPerUnit*100);
                if(!centered || border!=Vector4.zero)
                    geometry+="-p"+Mathf.RoundToInt(pivot.x*100)+"_"+Mathf.RoundToInt(pivot.y*100)+
                        "-b"+Mathf.RoundToInt(border.x*100)+"_"+Mathf.RoundToInt(border.y*100)+"_"+
                        Mathf.RoundToInt(border.z*100)+"_"+Mathf.RoundToInt(border.w*100);
                key=geometry+"/"+key;
                if(blockedOverrides.Contains(key)) return;
                if(inspect && seen.Count<8192 && seen.Add(key)) {
                    logger.LogInfo("PNG slot: Packs/User/Images/"+key+".png");
                    if(scenery==null || !scenery.Has(source.name)) ArtSession.Remember("Images/"+key+".png");
                }
                if(!extra.TryGetValue(key,out loose) && !landscapes.TryGetValue(key,out loose)) {
                    if(scenery!=null) scenery.Apply(image);
                    return;
                }
                e=new Entry{name=source.name,w=w,h=h,ppu=source.pixelsPerUnit,
                    pivot=new Vector2(pivot.x/w,pivot.y/h),border=border};
            }
            if(e.group!=null && key!=e.name) {
                // Match geometry above before resolving an alias. A per-frame
                // PNG has its own cache key. All other frames share the same
                // primary texture and respect the player's custom base image.
                string frame=e.w+"x"+e.h+"-"+Mathf.RoundToInt(e.ppu*100)+"/"+key;
                if(!extra.TryGetValue(frame,out loose)) key=e.name;
            }
            // Preserve loose PNG overrides made before the icon catalog existed.
            if((e.group=="Icons" || e.group=="Interface" || e.group=="Scenes") && extra.Count!=0 && !File.Exists(Path.Combine(user,e.group,e.name+".png"))) {
                string legacy=(e.geometry ?? e.w+"x"+e.h+"-"+Mathf.RoundToInt(e.ppu*100))+"/"+key;
                extra.TryGetValue(legacy,out loose);
            }
            if(e.legacy!=null) extra.TryGetValue(e.legacy,out loose);
            if(broken.Contains(key)) {
                if(e.group==null && scenery!=null) scenery.Apply(image);
                return;
            }
            Resident item;
            if(!cache.TryGetValue(key,out item) || !item.sprite) {
                try {
                    if(item!=null) { bytes-=item.bytes; cache.Remove(key); }
                    string replacement=loose ?? (e.master!=null ? Path.Combine(user,e.master) : Path.Combine(user,e.group,e.name+".png"));
                    if(e.master!=null && loose!=null && File.Exists(Path.Combine(user,e.master))) {
                        // A size-specific override takes precedence. A damaged one must
                        // not hide a valid master for the same class.
                        try { item=Load(e,loose); }
                        catch(Exception err) {
                            logger.LogWarning("Ignoring class override "+key+": "+err.Message);
                            replacement=Path.Combine(user,e.master);
                        }
                    }
                    if(item==null || !item.sprite) {
                    if(File.Exists(replacement)) {
                        try { item=Load(e,replacement); }
                        catch(Exception err) {
                            string fallback;
                            if(e.native) throw;
                            if(e.group!=null) fallback=Path.Combine(root,e.file);
                            else if(!landscapes.TryGetValue(key,out fallback) || fallback==replacement) throw;
                            logger.LogWarning("Ignoring custom PNG "+key+": "+err.Message);
                            item=Load(e,fallback);
                        }
                    } else if(e.native) return;
                    else if(loose!=null) throw new FileNotFoundException(loose);
                    else item=Load(e,Path.Combine(root,e.file));
                    }
                    cache.Add(key,item);
                    bytes+=item.bytes;
                } catch(Exception ex) {
                    broken.Add(key);
                    logger.LogWarning("Using existing art for "+key+": "+ex.Message);
                    if(e.group==null && scenery!=null) scenery.Apply(image);
                    return;
                }
            }
            item.last=++clock;
            image.overrideSprite=item.sprite;
            bound[image]=item.sprite;
            if(item.bundled) FaceFraming.Marker(image,item.sprite,key,e.group,e.view);
            // First successful binding per character or illustration. Never log player data.
            string bucket=e.group==null || e.group=="Loading" || e.group=="Events" ? key : e.group;
            if(e.view!=null && e.group!="Icons") bucket=e.view+"/"+key;
            if(announced.Add(bucket)) logger.LogInfo("ReArt applied "+(e.group ?? (landscapes.ContainsKey(key) && loose==landscapes[key]?"Scenes":"User"))+" "+e.name);
            if(bytes>Limit || bound.Count>128) Trim();
        }
        void Trim() {
            var used=new HashSet<Sprite>();
            var dead=new List<Image>();
            foreach(var pair in bound) {
                if(!pair.Key || pair.Key.overrideSprite!=pair.Value) dead.Add(pair.Key);
                else if(!pair.Key.isActiveAndEnabled) {
                    pair.Key.overrideSprite=null;
                    dead.Add(pair.Key);
                } else used.Add(pair.Value);
            }
            foreach(var i in dead) bound.Remove(i);
            while(bytes>Limit) {
                string key=null;
                foreach(var p in cache)
                    if(!used.Contains(p.Value.sprite) && (key==null || p.Value.last<cache[key].last)) key=p.Key;
                if(key==null) break;
                var evicted=cache[key];
                Release(evicted);
                bytes-=evicted.bytes;
                cache.Remove(key);
            }
        }
        byte[] Decode(Entry e,byte[] delta) {
            int size=checked(e.width*e.height);
            if(lastBase!=e.basis) {
                string path=Path.Combine(root,e.basis);
                if(new FileInfo(path).Length!=size) throw new InvalidDataException("Frame basis");
                lastBytes=File.ReadAllBytes(path);
                lastBase=e.basis;
            }
            if(lastBytes.Length!=size) throw new InvalidDataException("Frame geometry");
            return FrameDelta.Apply(lastBytes,delta);
        }
        Resident ClassSprite(Entry e,string path,SharedClass shared) {
            var t=shared.texture;
            var sprite=Sprite.Create(t,new Rect(0,0,t.width,t.height),e.pivot,
                e.ppu*t.width/e.w,0,SpriteMeshType.FullRect);
            sprite.name="ReArt."+e.name;
            shared.uses++;
            // Conservative cache pressure counts a live sprite even when two
            // display sizes share the same physical texture.
            return new Resident{sprite=sprite,shared=path,bytes=4L*t.width*t.height};
        }
        Resident Load(Entry e,string path) {
            if(e.file=="Title/MainMenuV3Grass.png" && path==Path.Combine(root,e.file)) {
                // The Unity sprite is a full 2048 x 1152 canvas but its stock
                // backing texture only stores the rightmost 1853 x 442 crop.
                var grass=Portrait.Read(Path.GetDirectoryName(path),Path.GetFileName(path),1853,442);
                var canvas=new Texture2D(2048,1152,TextureFormat.RGBA32,false);
                try {
                    canvas.SetPixels32(new Color32[2048*1152]);
                    canvas.SetPixels32(195,0,1853,442,grass);
                    canvas.wrapMode=TextureWrapMode.Clamp;
                    canvas.filterMode=FilterMode.Bilinear;
                    canvas.Apply(false,true);
                    var layer=Sprite.Create(canvas,new Rect(0,0,2048,1152),e.pivot,e.ppu,0,SpriteMeshType.FullRect);
                    layer.name="ReArt."+e.name;
                    return new Resident{sprite=layer,bytes=4L*2048*1152};
                } catch { Object.Destroy(canvas); throw; }
            }
            SharedClass shared;
            if(e.master!=null && classTextures.TryGetValue(path,out shared) && shared.texture)
                return ClassSprite(e,path,shared);
            bool delta=path.EndsWith(".rfd",StringComparison.Ordinal);
            bool bc=delta || path.EndsWith(".bc3",StringComparison.Ordinal);
            if(new FileInfo(path).Length>33554432) throw new InvalidDataException("size");
            byte[] raw=File.ReadAllBytes(path);
            int w=e.width,h=e.height;
            if(e.file=="Title/GoldenSky.png" && path==Path.Combine(root,e.file) &&
               VisualRegistry.AlphaHash(raw)!=e.sha256)throw new InvalidDataException("Classic sky integrity");
            if(bc) {
                if(delta) raw=Decode(e,raw);
                if((e.file!=null && e.file.StartsWith("Speech16/",StringComparison.Ordinal)) ||
                   (Application.isBatchMode && Array.IndexOf(Environment.GetCommandLineArgs(),"-reart-lab")>=0))
                    using(var sha=System.Security.Cryptography.SHA256.Create())
                        if(!String.Equals(BitConverter.ToString(sha.ComputeHash(raw)).Replace("-",""),e.sha256,StringComparison.OrdinalIgnoreCase))
                            throw new InvalidDataException("Decoded frame differs from compiler input");
                if(w%4!=0 || h%4!=0 || raw.Length!=w*h) throw new InvalidDataException("BC3 payload");
            } else {
                if(raw.Length<24 || BitConverter.ToUInt32(raw,0)!=0x474E5089 || raw[16]!=0 || raw[17]!=0 ||
                   raw[20]!=0 || raw[21]!=0) throw new InvalidDataException("PNG header");
                w=raw[18]*256+raw[19]; h=raw[22]*256+raw[23];
                if(w<1 || h<1 || w>4096 || h>4096 || Math.Abs(w*e.h/(double)(h*e.w)-1)>.002)
                    throw new InvalidDataException("PNG proportions");
            }
            var tex=new Texture2D(bc?w:2,bc?h:2,bc?TextureFormat.DXT5:TextureFormat.RGBA32,false);
            try {
                if(bc) { tex.LoadRawTextureData(raw); tex.Apply(false,true); }
                else if(!tex.LoadImage(raw,e.master==null) || tex.width!=w || tex.height!=h)
                    throw new InvalidDataException("PNG decoding");
                tex.wrapMode=TextureWrapMode.Clamp;
                tex.filterMode=FilterMode.Bilinear;
                if(e.master!=null) {
                    if(tex.format!=TextureFormat.RGB24) foreach(var pixel in tex.GetPixels32())
                        if(pixel.a!=255) throw new InvalidDataException("Class illustration must be opaque");
                    tex.Apply(false,true);
                    shared=new SharedClass{texture=tex};
                    var result=ClassSprite(e,path,shared);
                    classTextures[path]=shared;
                    return result;
                }
                float sx=w/(float)e.w, sy=h/(float)e.h;
                var scaled=Vector4.Scale(e.border,new Vector4(sx,sy,sx,sy));
                var sprite=Sprite.Create(tex,new Rect(0,0,w,h),e.pivot,
                    e.ppu*sx,0,SpriteMeshType.FullRect,scaled);
                sprite.name="ReArt."+e.name;
                return new Resident{sprite=sprite,bundled=bc,bytes=bc?w*h:4L*w*h};
            } catch {Object.Destroy(tex);throw;}
        }
        void Release(Resident r) {
            SharedClass shared;
            if(r.shared!=null && classTextures.TryGetValue(r.shared,out shared)) {
                if(--shared.uses==0) {
                    if(shared.texture) Object.Destroy(shared.texture);
                    classTextures.Remove(r.shared);
                }
            } else if(r.sprite) Object.Destroy(r.sprite.texture);
            if(r.sprite) Object.Destroy(r.sprite);
        }
        public void Dispose() {
            pendingIntro=null;
            active=null;
            hooks.UnpatchSelf();
            if(terrain!=null) terrain.Dispose();
            SceneManager.sceneLoaded-=ScanMaps;
            SceneManager.sceneUnloaded-=ForgetMaps;
            if(world!=null) {
                foreach(var p in maps) if(p.Key && p.Key.sprite==world.sprite) p.Key.sprite=p.Value;
                maps.Clear();
                Release(world);
            }
            foreach(var view in cities) if(view) { view.enabled=false; Object.Destroy(view); }
            cities.Clear();
            if(scenery!=null) scenery.Dispose();
            if(cityArt!=null) { Release(cityArt); cityArt=null; }
            foreach(var p in bound)
                if(p.Key && p.Key.overrideSprite==p.Value) p.Key.overrideSprite=null;
            bound.Clear();
            foreach(var item in cache.Values) Release(item);
            cache.Clear();
        }
    }
}
