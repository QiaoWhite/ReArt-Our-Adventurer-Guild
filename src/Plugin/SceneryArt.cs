using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using BepInEx.Logging;
using HarmonyLib;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.UI;
using UnityEngine.U2D;
using UnityEngine.Rendering;
using Unity.Collections;
using Object=UnityEngine.Object;

namespace ReArt {
    // Track the displayed sprite by identity. A prefab clone inherits the art, not
    // its registration. Native sprites can disappear when their source scene unloads.
    sealed class WorldBindings {
        struct Binding {
            public Sprite native,art;
        }
        readonly Dictionary<SpriteRenderer,Binding> bound=new Dictionary<SpriteRenderer,Binding>();
        readonly Dictionary<Sprite,Sprite> sources=new Dictionary<Sprite,Sprite>();

        public bool Adopt(SpriteRenderer r,Sprite art) {
            Sprite source;
            if(!sources.TryGetValue(art,out source)) return false;
            Binding previous;
            if(!bound.TryGetValue(r,out previous) || previous.art!=art)
                bound[r]=new Binding {native=source,art=art};
            return true;
        }
        public void Paint(SpriteRenderer r,Sprite native,Sprite art) {
            bound[r]=new Binding {native=native,art=art};
            sources[art]=native;
            r.sprite=art;
        }
        public void Prune(HashSet<Sprite> used) {
            var dead=new List<SpriteRenderer>();
            foreach(var pair in bound) {
                if(!pair.Key || pair.Key.sprite!=pair.Value.art) dead.Add(pair.Key);
                else if(used!=null) used.Add(pair.Value.art);
            }
            foreach(var key in dead) bound.Remove(key);
            if(used!=null)
                foreach(var art in new List<Sprite>(sources.Keys))
                    if(!used.Contains(art)) sources.Remove(art);
        }
        public void Restore() {
            foreach(var pair in bound)
                if(pair.Key && pair.Value.native && pair.Key.sprite==pair.Value.art)
                    pair.Key.sprite=pair.Value.native;
            bound.Clear();
            sources.Clear();
        }
    }

    // Geometry comes from the original Sprite, not the exported texture rectangle.
    public sealed partial class SceneryArt : IDisposable {
        static int WallCapRows(string file) {
            // Count downward from the top of each delivered PNG. The second
            // CastleWallLeft/RightConnect variants belong to different sheets.
            switch(file) {
                case "B05/CastleWallBase.png":
                case "B05/CastleWallLeftConnect.png":
                case "B05/CastleWallRightConnect.png": return 152;
                case "B05/CastleWallTopConnect.png": return 78;
                case "B05/CastleWallBottom.png": return 475;
                default: return 0;
            }
        }
        static void MatchWallCap(Color32[] pixels,int width,int rows) {
            // The ceiling alternates these slices with native solid filler.
            // Use the filler's measured (30,29,27) ambient level, retaining
            // low-contrast stone grain from the delivered (49,48,46) surface.
            // Unity stores the bottom row first. Keep alpha and lit faces intact.
            for(int i=pixels.Length-width*rows;i<pixels.Length;i++) {
                var p=pixels[i];
                if(p.a==0) continue;
                int d=Mathf.Clamp((p.r+p.g+p.b-143)/8,-2,2);
                pixels[i]=new Color32((byte)(30+d),(byte)(29+d),(byte)(27+d),p.a);
            }
        }
        internal sealed class Row {
            public string file,name,page;
            public int w,h,tw,th,x,y;
            public Vector2 pivot;
            public float ppu;
            public Vector4 border;
            public Sprite art;
            public bool failed;
            public bool panel,customOnly;
            public long last;
            public Row(Sprite original,string key) {
                name=original.name;
                file=key;
                w=tw=(int)original.rect.width;
                h=th=(int)original.rect.height;
                pivot=new Vector2(original.pivot.x/w,original.pivot.y/h);
                ppu=original.pixelsPerUnit;
                customOnly=true;
            }
            public Row(string line) {
                var v=line.Split('\t');
                file=v[0]; name=v[1];
                if(file.StartsWith("M",StringComparison.Ordinal)) {
                    if(v.Length!=13 || v[11].Length==0 || (v[12]!="1" && v[12]!="0"))
                        throw new InvalidDataException("Missing page in scenery layer "+file);
                    page=v[11];
                    customOnly=v[12]=="0";
                }
                panel=Panel(file);
                if(name=="MarketStallShelf") border=new Vector4(6,0,6,0);
                w=int.Parse(v[2]); h=int.Parse(v[3]); tw=int.Parse(v[4]); th=int.Parse(v[5]);
                x=int.Parse(v[6]); y=int.Parse(v[7]);
                var inv=CultureInfo.InvariantCulture;
                pivot=new Vector2(float.Parse(v[8],inv),float.Parse(v[9],inv));
                ppu=float.Parse(v[10],inv);
            }
            public bool Fits(Sprite s) {
                return s.rect.width==w && s.rect.height==h && s.border==border &&
                    Mathf.Abs(s.pixelsPerUnit-ppu)<.002f &&
                    (s.pivot-Vector2.Scale(pivot,new Vector2(w,h))).sqrMagnitude<.0001f &&
                    (page==null || (s.texture && s.texture.name==page));
            }
            // Sprite.Create drops rigging. Preserve the title grass vertex order,
            // weights, tangents and bind poses so SpriteSkin can keep animating it.
            // Never dispose a borrowed native buffer or change the source sprite.
            internal static void CopyChannel<T>(Sprite src,Sprite dest,VertexAttribute attribute) where T:struct {
                var values=src.GetVertexAttribute<T>(attribute);
                var tmp=new NativeArray<T>(values.Length,Allocator.Temp);
                try {
                    for(int i=0;i<values.Length;i++) tmp[i]=values[i];
                    dest.SetVertexAttribute<T>(attribute,tmp);
                    var result=dest.GetVertexAttribute<T>(attribute);
                    if(result.Length!=tmp.Length) throw new InvalidDataException("Vertex channel length "+attribute);
                    for(int i=0;i<result.Length;i++) if(!tmp[i].Equals(result[i]))
                        throw new InvalidDataException("Vertex channel "+attribute);
                } finally { tmp.Dispose(); }
            }
            internal static void CopySkin(Sprite src,Sprite dest) {
                var bones=src.GetBones();
                var poses=src.GetBindPoses();
                // Imported Unity sprites can carry weight0 = 1 and no skeleton.
                // Requiring bones for that placeholder discards valid static art.
                if(bones.Length==0 && poses.Length==0)return;
                if(bones.Length==0 || poses.Length!=bones.Length ||
                    !src.HasVertexAttribute(VertexAttribute.BlendWeight) || dest.GetVertexCount()!=src.GetVertexCount())
                    throw new InvalidDataException("Invalid sprite rig");
                dest.SetBones(bones);
                dest.SetBindPoses(poses);
                if(src.HasVertexAttribute(VertexAttribute.Tangent))
                    CopyChannel<Vector4>(src,dest,VertexAttribute.Tangent);
                CopyChannel<BoneWeight>(src,dest,VertexAttribute.BlendWeight);
                var copied=dest.GetBones();
                var bind=dest.GetBindPoses();
                if(copied.Length!=bones.Length || bind.Length!=poses.Length)
                    throw new InvalidDataException("Sprite rig length");
                for(int i=0;i<copied.Length;i++) {
                    if(copied[i].name!=bones[i].name || copied[i].guid!=bones[i].guid ||
                       copied[i].parentId!=bones[i].parentId || !bind[i].Equals(poses[i]))
                        throw new InvalidDataException("Sprite rig mismatch");
                }
            }
            public Sprite Load(string path,Sprite source,bool bundled) {
                Texture2D tex=null;
                Sprite sprite=null;
                try {
                    int cap=WallCapRows(file);
                    if(cap>0 && (cap>h || tw!=w || th!=h)) throw new InvalidDataException("Unexpected wall dimensions");
                    if(w==tw && h==th) {
                        if(new FileInfo(path).Length>33554432) throw new InvalidDataException("PNG size");
                        byte[] data=File.ReadAllBytes(path);
                        if(data.Length<33 || BitConverter.ToUInt32(data,0)!=0x474e5089 ||
                           data[16]!=0 || data[17]!=0 || data[18]*256+data[19]!=w ||
                           data[20]!=0 || data[21]!=0 || data[22]*256+data[23]!=h)
                            throw new InvalidDataException("PNG geometry");
                        tex=new Texture2D(2,2,TextureFormat.RGBA32,false);
                        bool match=bundled && cap>0;
                        if(!tex.LoadImage(data,!match) || tex.width!=w || tex.height!=h)
                            throw new InvalidDataException("PNG decode");
                        if(match) {
                            var pixels=tex.GetPixels32();
                            MatchWallCap(pixels,w,cap);
                            tex.SetPixels32(pixels);
                            tex.Apply(false,true);
                        }
                    } else {
                        var data=Portrait.Read(Path.GetDirectoryName(path),Path.GetFileName(path),tw,th);
                        tex=new Texture2D(w,h,TextureFormat.RGBA32,false);
                        tex.SetPixels32(new Color32[w*h]);
                        tex.SetPixels32(x,y,tw,th,data);
                        tex.Apply(false,true);
                    }
                    tex.wrapMode=TextureWrapMode.Clamp;
                    tex.filterMode=FilterMode.Bilinear;
                    // Unity silently rejects OverrideGeometry on a FullRect sprite.
                    // The brown cavern and grey ruin walls have separate WallTiles
                    // sheets. Both can contain pixels outside the source mesh.
                    bool preserveMesh=cap>0 || page!=null || source.GetBones().Length>0 || source.GetBindPoses().Length>0;
                    sprite=Sprite.Create(tex,new Rect(0,0,w,h),pivot,ppu,0,
                        preserveMesh ? SpriteMeshType.Tight : SpriteMeshType.FullRect,border);
                    // The original WallTiles sheet has neighbouring colour data
                    // *inside* the nominal rectangle. Respect its mesh, including
                    // the 392 px base whose visible face is only about 249 px.
                    // Freestanding props and full-canvas redraws keep their own alpha.
                    if(preserveMesh) {
                        var vertices=source.vertices;
                        var offset=source.pivot;
                        for(int i=0;i<vertices.Length;i++) {
                            Vector2 p=vertices[i]*source.pixelsPerUnit+offset;
                            vertices[i]=new Vector2(Mathf.Clamp(p.x,0,w),Mathf.Clamp(p.y,0,h));
                        }
                        var indices=source.triangles;
                        sprite.OverrideGeometry(vertices,indices);
                        // The native player can log a refusal without throwing.
                        // Keep the original sprite if the imported mesh did not survive.
                        var actual=sprite.vertices;
                        var triangles=sprite.triangles;
                        if(actual.Length!=vertices.Length || triangles.Length!=indices.Length)
                            throw new InvalidDataException("Sprite mesh size "+file);
                        for(int i=0;i<actual.Length;i++)
                            if((actual[i]*ppu+sprite.pivot-vertices[i]).sqrMagnitude>.0001f)
                                throw new InvalidDataException("Sprite vertex "+file);
                        for(int i=0;i<indices.Length;i++)
                            if(triangles[i]!=indices[i]) throw new InvalidDataException("Sprite triangle "+file);
                        CopySkin(source,sprite);
                    }
                    sprite.name="ReArt.Scenery."+(page==null?name:Path.GetFileNameWithoutExtension(file));
                    return sprite;
                } catch { if(sprite) Object.Destroy(sprite); if(tex) Object.Destroy(tex); throw; }
            }
            public void Release() {
                if(art) { Object.Destroy(art.texture); Object.Destroy(art); }
                art=null;
            }
        }

        // A cave and a castle can have the same Sprite name. The exported __2
        // suffix only distinguishes files on disk. It is never a runtime name.
        sealed class Index {
            readonly Dictionary<string,List<Row>> byName=new Dictionary<string,List<Row>>(StringComparer.Ordinal);
            public readonly List<Row> All=new List<Row>();
            public void Add(string line) {
                var row=new Row(line);
                List<Row> group;
                if(!byName.TryGetValue(row.name,out group)) byName.Add(row.name,group=new List<Row>());
                foreach(var other in group)
                    if(row.page==other.page && row.w==other.w && row.h==other.h && row.border==other.border &&
                       Mathf.Abs(row.ppu-other.ppu)<.004f &&
                       Vector2.Scale(row.pivot-other.pivot,new Vector2(row.w,row.h)).sqrMagnitude<.0004f)
                        throw new InvalidDataException("Ambiguous scenery: "+other.file+" and "+row.file);
                group.Add(row);
                All.Add(row);
            }
            public bool Has(string name) { return name!=null && byName.ContainsKey(Lookup(name)); }
            public Row Match(Sprite sprite) {
                List<Row> group;
                if(sprite && byName.TryGetValue(Lookup(sprite.name),out group))
                    foreach(var row in group) if(row.Fits(sprite)) return row;
                return null;
            }
        }
        readonly Index slots=new Index();
        // The same generic layer name can also occur on a character or in UI.
        // Keep these entries outside the Image lookup and loose-name reservations.
        readonly Index layers=new Index();
        readonly WorldBindings world=new WorldBindings();
        readonly HashSet<string> reserved=new HashSet<string>(StringComparer.OrdinalIgnoreCase){"MapV2"};
        readonly Dictionary<string,Row> loose=new Dictionary<string,Row>(StringComparer.OrdinalIgnoreCase);
        readonly HashSet<string> observed=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        readonly HashSet<string> overrides=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        readonly string player;
        readonly bool discover;
        readonly Dictionary<Image,Sprite> ui=new Dictionary<Image,Sprite>();
        readonly Harmony hooks=new Harmony("reart.guild.scenery");
        readonly string folder,custom;
        readonly ManualLogSource log;
        static SceneryArt active;
        readonly bool deferCity,classicTitle;
        readonly List<Row> panels=new List<Row>();
        long clock;
        const long PanelBudget=24L*1024*1024;

        static bool Panel(string key) {
            return key.StartsWith("L02/",StringComparison.Ordinal) || key.StartsWith("L03/",StringComparison.Ordinal) ||
                key.StartsWith("L04/",StringComparison.Ordinal);
        }
        static bool Enabled(string key,bool scenes,bool eventsEnabled,bool cards,bool npc) {
            if(!Panel(key)) return scenes;
            return key[2]=='2' ? eventsEnabled : key[2]=='3' ? cards : npc;
        }
        public SceneryArt(string dir,string user,bool panorama,ManualLogSource logger,
                          bool scenes,bool eventsEnabled,bool cards,bool npc,bool inspect,bool titleParty=true,bool classic=false) {
            folder=Path.Combine(dir,"Scenery");
            custom=Path.Combine(user,"Scenery");
            player=user;
            discover=scenes && inspect;
            log=logger;
            deferCity=panorama;
            classicTitle=classic;
            foreach(var table in new[]{"Scenery","OptionalScenery"})
            using(var reader=new StreamReader(typeof(SceneryArt).Assembly.GetManifestResourceStream(table))) {
                string line;
                while((line=reader.ReadLine())!=null) {
                    reserved.Add(line.Split('\t')[1]);
                    if(!Enabled(line,scenes,eventsEnabled,cards,npc)) continue;
                    bool optional=table=="OptionalScenery";
                    if(optional && !File.Exists(Path.Combine(custom,line.Substring(0,line.IndexOf('\t'))))) continue;
                    slots.Add(line);
                    var row=slots.All[slots.All.Count-1];
                    row.customOnly=optional;
                    if(row.panel) panels.Add(row);
                }
            }
            if(scenes) using(var reader=new StreamReader(typeof(SceneryArt).Assembly.GetManifestResourceStream("SceneryLayers"))) {
                string line;
                while((line=reader.ReadLine())!=null) layers.Add(line);
            }
            active=this;
            SceneManager.sceneUnloaded+=Prune;
            if(!scenes) return;
            if(titleParty) {
                try { PrepareTitle(dir,user); }
                catch(Exception e) { log.LogWarning("Keeping original title actors: "+e.Message); }
            }
            try { IndexWorld(); }
            catch(Exception e) { log.LogWarning("Skipping player scene folder: "+e.Message); }
            SceneManager.sceneLoaded+=Scan;
            Hook(typeof(TileV2),"StaticInit","Init","ChangeTilesType");
            Hook(typeof(InteractableTile),"InitInteractableTile");
            Hook(typeof(BattleMapTileInteractable),"Init");
            // ChestTile assigns its tier sprite on creation/load, then assigns
            // UnlockedSprite again on success. Keep the source fields native.
            Hook(typeof(ChestTile),"InitChest","HandleResult");
            Hook(typeof(TOWKCenterTile),"InitChest","OnInteract");
            // Both the fresh map and the saved-map overload may run after Init.
            Patch(typeof(TileV2),"AfterDraw","DrawTile");
        }
        void Hook(Type type,params string[] names) { Patch(type,"AfterInit",names); }
        void Patch(Type type,string callback,params string[] names) {
            foreach(var method in AccessTools.GetDeclaredMethods(type)) {
                if(method.IsStatic || method.IsAbstract || Array.IndexOf(names,method.Name)<0) continue;
                try { hooks.Patch(method,postfix:new HarmonyMethod(typeof(SceneryArt),callback)); }
                catch(Exception e) { log.LogWarning("Scenery hook "+method.Name+": "+e.Message); }
            }
        }
        static void AfterInit(Component __instance) {
            if(active==null || !__instance) return;
            var chest=__instance as ChestTile;
            if(chest) { active.Bind(chest.SpriteRenderer); return; }
            var tower=__instance as TOWKCenterTile;
            if(tower) active.Bind(tower.ChestSpriteRenderer);
            BindTree(__instance.gameObject);
        }
        static void AfterDraw(TileV2 __instance) {
            if(active!=null && __instance && __instance.Object) BindTree(__instance.Object);
        }
        static void BindTree(GameObject root) {
            foreach(var r in root.GetComponentsInChildren<SpriteRenderer>(true)) TerrainArt.BindRenderer(r);
        }
        void Scan(Scene scene,LoadSceneMode mode) {
            if(!scene.isLoaded) return;
            var roots=scene.GetRootGameObjects();
            if(scene.buildIndex==1 && titleGroups!=null) {
                try { ApplyTitle(roots); }
                catch(Exception e) { log.LogWarning("Keeping original title actors: "+e.Message); }
            }
            foreach(var root in roots) BindTree(root);
        }
        // V2 and V3 use identical source pixels and geometry. Keep one override and GPU texture.
        static string Lookup(string name) {
            return name=="UndeadVillageBattleTileV3" ? "UndeadVillageBattleTileV2" : name;
        }
        public bool Has(string name) { return slots.Has(name); }
        // Only the courtyard can request deferred layers. Never materialize them
        // for the normal panoramic path or on unrelated same-name NPCs.
        internal bool Owns(Image target) {
            Sprite current;
            return ui.TryGetValue(target,out current) && current && current==target.overrideSprite;
        }
        internal void ResetCity(Image target) {
            Sprite current;
            if(!ui.TryGetValue(target,out current)) return;
            var row=slots.Match(target.sprite);
            if(row!=null && row.file[0]=='D')
                Reset(target);
        }
        internal void CityFallback(Image target) {
            if(!target || !target.isActiveAndEnabled || !target.sprite || target.useSpriteMesh ||
               target.type!=Image.Type.Simple || target.overrideSprite!=target.sprite) return;
            var art=Resolve(target.sprite,true);
            if(!art) return;
            ui[target]=art;
            target.overrideSprite=art;
        }
        Sprite Resolve(Sprite s,bool cityOnly=false) {
            return ResolveRow(slots.Match(s),s,cityOnly);
        }
        Sprite ResolveRow(Row row,Sprite source,bool cityOnly=false) {
            if(row==null || row.failed) return null;
            if(cityOnly ? row.file[0]!='D' : deferCity && row.file[0]=='D') return null;
            if(row.art) return row.art;
            try {
                var file=Path.Combine(custom,row.file);
                if(File.Exists(file)) {
                    try { row.art=row.Load(file,source,false); }
                    catch(Exception ex) { log.LogWarning("Invalid scenery override "+row.file+" "+ex.Message); }
                }
                if(!row.art && row.customOnly) { row.failed=true; return null; }
                if(!row.art) row.art=row.Load(Path.Combine(folder,row.file),source,true);
                log.LogInfo("ReArt applied Scenery "+row.file);
                return row.art;
            } catch(Exception ex) {
                row.failed=true;
                log.LogWarning("Keeping original "+row.name+" "+ex.Message);
                return null;
            }
        }
        public static void BindRenderer(SpriteRenderer r) { if(active!=null) active.Bind(r); }
        static bool Link(string path) {
            return (File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0;
        }
        void IndexWorld() {
            var root=Path.Combine(player,"World");
            if(!Directory.Exists(root) || Link(Path.GetDirectoryName(player)) || Link(player) || Link(root)) return;
            foreach(var directory in Directory.GetDirectories(root)) {
                if(Link(directory)) continue;
                foreach(var path in Directory.GetFiles(directory,"*.png")) {
                    int w,h;
                    var key="World/"+Path.GetFileName(directory)+"/"+Path.GetFileName(path);
                    if(GuildRepaint.DiscoveredSlots.Parse(key,out w,out h) && !Link(path)) overrides.Add(key);
                }
            }
        }
        // Static props only. Never intercept a global SpriteRenderer setter,
        // override an animated character or create a second path for a known prop.
        void BindLoose(SpriteRenderer r,Sprite original,bool known=false) {
            if((known || !discover) && overrides.Count==0) return;
            string name=original.name;
            if(String.IsNullOrEmpty(name) || reserved.Contains(Lookup(name)) ||
               name.StartsWith("ReArt.",StringComparison.OrdinalIgnoreCase) || original.border!=Vector4.zero ||
               original.pixelsPerUnit<=0 || r.maskInteraction!=SpriteMaskInteraction.None) return;
            int w=(int)original.rect.width,h=(int)original.rect.height;
            if(w<1 || h<1 || w>4096 || h>4096 || w!=original.rect.width || h!=original.rect.height) return;
            var pivot=original.pivot;
            if(pivot.x<0 || pivot.y<0 || pivot.x>w || pivot.y>h) return;
            var geometry=w+"x"+h+"-"+Mathf.RoundToInt(original.pixelsPerUnit*100);
            if((pivot-new Vector2(w*.5f,h*.5f)).sqrMagnitude>.000025f)
                geometry+="-p"+Mathf.RoundToInt(pivot.x*100)+"_"+Mathf.RoundToInt(pivot.y*100)+"-b0_0_0_0";
            var key="World/"+geometry+"/"+name+".png";
            bool paint=overrides.Contains(key);
            if(!paint && (known || !discover || observed.Count>=2048 || observed.Contains(key))) return;
            int width,height;
            if(!GuildRepaint.DiscoveredSlots.Parse(key,out width,out height)) return;
            for(var t=r.transform;t;t=t.parent)
                if(t.GetComponent<Animator>() || t.GetComponent<Animation>() || t.GetComponent<AppearanceManager>()) return;
            if(!known && discover && observed.Count<2048 && observed.Add(key)) ArtSession.Remember(key);
            if(!paint) return;
            Row item;
            if(!loose.TryGetValue(key,out item)) loose.Add(key,item=new Row(original,key));
            if(item.failed || !item.Fits(original)) return;
            if(!item.art) {
                try {
                    var path=Path.Combine(player,key);
                    if(Link(path) || Link(Path.GetDirectoryName(path))) return;
                    item.art=item.Load(path,original,false);
                    log.LogInfo("ReArt applied "+key);
                } catch(Exception ex) {
                    item.failed=true;
                    log.LogWarning("Keeping original "+key+" "+ex.Message);
                    return;
                }
            }
            world.Paint(r,original,item.art);
        }
        void Bind(SpriteRenderer r) {
            if(!r || r.drawMode!=SpriteDrawMode.Simple) return;
            var original=r.sprite;
            if(!original || world.Adopt(r,original)) return;
            var row=slots.Match(original);
            if(row==null) {
                row=layers.Match(original);
                if(row==null) { BindLoose(r,original); return; }
                // Keep pre-existing, discovered World overrides working. A new
                // explicit per-sheet override can distinguish the two stone caps.
                if(overrides.Count!=0 && !File.Exists(Path.Combine(custom,row.file))) {
                    BindLoose(r,original,true);
                    if(r.sprite!=original) return;
                }
            }
            if(row.panel) return;
            // Preserve the native animated blades on the title screen as well
            // as the static UI foreground. Explicit replacement PNGs still win.
            if(classicTitle && row.file=="M02/TitleGrass.png" && !File.Exists(Path.Combine(custom,row.file))) {
                for(var node=r.transform;node;node=node.parent)if(node.name=="MainMenuGrass")return;
            }
            var art=ResolveRow(row,original);
            if(art) world.Paint(r,original,art);
        }
        public void Reset(Image target) {
            Sprite prev;
            if(!ui.TryGetValue(target,out prev)) return;
            if(target.overrideSprite==prev) target.overrideSprite=null;
            ui.Remove(target);
        }
        public void Apply(Image target) {
            if(target.type!=Image.Type.Simple && !(target.type==Image.Type.Sliced &&
                target.sprite && target.sprite.name=="MarketStallShelf")) return;
            var row=slots.Match(target.sprite);
            // Hidden skill tree prefabs can include all mentors at once. Image.OnEnable
            // retries with the actual visible slot without preloading the entire collection.
            if(row==null || (row.panel && !target.isActiveAndEnabled)) return;
            bool fresh=row.panel && !row.art;
            var art=ResolveRow(row,target.sprite);
            if(!art) return;
            ui[target]=art;
            target.overrideSprite=art;
            if(row.panel) row.last=++clock;
            if(fresh) TrimPanels();
        }
        // These UI-only rows cannot be shared with world renderers. Never evict
        // visible sprites even if showing several full-screen panels exceeds budget.
        void TrimPanels() {
            long bytes=0;
            var cached=new HashSet<Sprite>();
            foreach(var row in panels) if(row.art) {
                bytes+=4L*row.w*row.h;
                cached.Add(row.art);
            }
            if(bytes<=PanelBudget) return;
            var stale=new List<Image>();
            var pinned=new HashSet<Sprite>();
            foreach(var pair in ui) {
                if(!cached.Contains(pair.Value)) continue;
                if(!pair.Key || pair.Key.overrideSprite!=pair.Value || !pair.Key.isActiveAndEnabled)
                    stale.Add(pair.Key);
                else pinned.Add(pair.Value);
            }
            foreach(var image in stale) {
                if(image) Reset(image);
                else ui.Remove(image);
            }
            while(bytes>PanelBudget) {
                Row oldest=null;
                foreach(var row in panels)
                    if(row.art && !pinned.Contains(row.art) && (oldest==null || row.last<oldest.last))
                        oldest=row;
                if(oldest==null) break;
                bytes-=4L*oldest.w*oldest.h;
                oldest.Release();
            }
        }
        void Prune(Scene scene) {
            var used=new HashSet<Sprite>();
            world.Prune(used);
            var stale=new List<Image>();
            foreach(var pair in ui)
                if(!pair.Key || pair.Key.overrideSprite!=pair.Value) stale.Add(pair.Key);
                else used.Add(pair.Value);
            foreach(var key in stale) ui.Remove(key);
            foreach(var row in slots.All) if(row.art && !used.Contains(row.art)) row.Release();
            foreach(var row in layers.All) if(row.art && !used.Contains(row.art)) row.Release();
            foreach(var row in loose.Values) if(row.art && !used.Contains(row.art)) row.Release();
            PruneTitle(used);
        }
        public void Dispose() {
            active=null;
            SceneManager.sceneLoaded-=Scan;
            SceneManager.sceneUnloaded-=Prune;
            hooks.UnpatchSelf();
            world.Restore();
            PruneTitle(null);
            foreach(var pair in ui)
                if(pair.Key && pair.Key.overrideSprite==pair.Value) pair.Key.overrideSprite=null;
            foreach(var row in slots.All) row.Release();
            foreach(var row in layers.All) row.Release();
            foreach(var row in loose.Values) row.Release();
            ui.Clear();
        }
    }
}
