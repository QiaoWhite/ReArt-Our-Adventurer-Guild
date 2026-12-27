using System;
using System.IO;
using System.Collections.Generic;
using BepInEx.Logging;
using UnityEngine;
using Object=UnityEngine.Object;

namespace ReArt {
    // Independent layers must already share a canvas and have an alpha channel.
    // Raw drawings from an order are never searched or displayed by the plugin.
    public sealed class Parts : IDisposable {
        sealed class Part {
            public string code {get;set;}
            public string id {get;set;}
            public string gender {get;set;}
        }
        public sealed class Match {
            public string face,hair,beard,key;
            public Color skin,dye,eyes;
        }
        readonly HashSet<string> stock=new HashSet<string>();
        readonly Dictionary<string,string> bundled=new Dictionary<string,string>();
        readonly Dictionary<string,Part> ids=new Dictionary<string,Part>();
        readonly Dictionary<string,string> paths=new Dictionary<string,string>();
        // Bound the decoded input cache to twelve 1 MiB RGBA layers.
        readonly Dictionary<string,Color32[]> decoded=new Dictionary<string,Color32[]>();
        readonly List<string> inputs=new List<string>();
        readonly Dictionary<string,Sprite> heads=new Dictionary<string,Sprite>();
        readonly ManualLogSource log;
        readonly List<string> recent=new List<string>();
        public bool Enabled { get { return paths.Count>0; } }

        public readonly bool Tactical;
        public Parts(string dir,ManualLogSource logger,bool stockOnly=false,bool tactical=false) {
            Tactical=tactical;
            log=logger;
            var installed=Path.Combine(dir,tactical?"TacticalParts":"Parts");
            var user=Path.Combine(RosterImage.UserRoot(dir),tactical?"TacticalParts":"Parts");
            if(!Directory.Exists(installed) && !Directory.Exists(user)) return;
            var rows=Newtonsoft.Json.JsonConvert.DeserializeObject<Part[]>(
                File.ReadAllText(Path.Combine(dir,"parts.json")));
            foreach(var row in rows) {
                Guid guid;
                if(row.code.Length!=3 || "FHB".IndexOf(row.code[0])<0 ||
                    !Char.IsDigit(row.code[1]) || !Char.IsDigit(row.code[2]) ||
                    !Guid.TryParseExact(row.id,"D",out guid)) throw new InvalidDataException("Part identifier");
                ids.Add(row.id,row);
                if(row.code=="B00" || row.code=="H40") continue;
                string folder=row.code[0]=='F'?"Face":row.code[0]=='B'?"Beard":"Hair";
                foreach(char sex in "MF") {
                    if(!row.gender.Contains(sex.ToString())) continue;
                    string stem=sex+"-"+row.code;
                    foreach(var root in new[]{installed,user}) {
                        if(stockOnly && root==user) continue;
                        var path=Path.Combine(root,folder,stem+".png");
                        if(File.Exists(path)) {
                            if(root==installed) bundled.Add(stem,path);
                            paths[stem]=path;
                            if(root==installed) stock.Add(stem); else stock.Remove(stem);
                        }
                        if(folder!="Face") continue;
                        foreach(string state in new[]{"Attack","Hit","Chanting"}) {
                            string key=stem+"-"+state;
                            string file=Path.Combine(root,"Expressions",key+".png");
                            // A custom face never inherits another artist's movement frames.
                            if(root==user && File.Exists(path)) paths.Remove(key);
                            if(File.Exists(file)) {
                                if(root==installed) bundled.Add(key,file);
                                paths[key]=file;
                                if(root==installed) stock.Add(key); else stock.Remove(key);
                            }
                        }
                    }
                }
            }
            log.LogInfo("ReArt indexed "+paths.Count+(Tactical?" tactical layers":" modular assets"));
        }

        public Match Find(Character c) {
            if(!Enabled || !c || !c.CharacterClass || !c.Hair || !c.Beard || !c.GetFace() ||
               c.UserPortrait || c.GetFaceExtras().Count!=0 || ArtSession.HasScriptedPortrait(c)) return null;
            string sex=c.Gender.ToString();
            if(sex!="MALE" && sex!="FEMALE") return null;
            string prefix=sex.Substring(0,1)+"-";
            Part f,h,b;
            if(!ids.TryGetValue(c.GetFace().ID??"",out f) || f.code[0]!='F' ||
               !ids.TryGetValue(c.Hair.ID??"",out h) || h.code[0]!='H' ||
               !ids.TryGetValue(c.Beard.ID??"",out b) || b.code[0]!='B') return null;
            // Only the explicit bald and clean-shaven IDs can omit layers.
            var m=new Match { face=prefix+f.code, hair=h.code=="H40"?null:prefix+h.code,
                beard=b.code=="B00"?null:prefix+b.code, skin=c.SkinColor.ColorBase,
                dye=c.HairColor,eyes=c.EyeColor };
            if(!paths.ContainsKey(m.face) || (m.hair!=null && !paths.ContainsKey(m.hair)) ||
               (m.beard!=null && !paths.ContainsKey(m.beard))) return null;
            m.key="Parts-"+m.face+"-"+h.code+"-"+b.code+"-"+ColorUtility.ToHtmlStringRGB(m.skin)+
                "-"+ColorUtility.ToHtmlStringRGB(m.dye)+"-"+ColorUtility.ToHtmlStringRGB(m.eyes);
            return m;
        }

        Color32[] Load(string stem) {
            Color32[] cached;
            if(decoded.TryGetValue(stem,out cached)) {
                inputs.Remove(stem);
                inputs.Add(stem);
                return cached;
            }
            string path=paths[stem];
            try {
                var pixels=Portrait.Read(Path.GetDirectoryName(path),Path.GetFileName(path),512,512);
                int count=0;
                foreach(var p in pixels) if(p.a>=64) count++;
                if(count<40 || count>512*512*9/10) throw new InvalidDataException("Missing transparency or empty layer");
                if(!Tactical && stock.Contains(stem) && stem[2]=='H') {
                    FreeBrows(pixels,stem[0]=='F');
                    if(stem=="F-H41") FitTails(pixels);
                }
                if(inputs.Count>=12) {
                    decoded.Remove(inputs[0]);
                    inputs.RemoveAt(0);
                }
                decoded.Add(stem,pixels);
                inputs.Add(stem);
                return pixels;
            } catch(Exception ex) {
                paths.Remove(stem);
                string backup;
                // A failed user layer must not disable every adventurer sharing it.
                // An expression is optional. Never mix a custom face with stock motions.
                if(stem.Length!=5 || stock.Contains(stem) || !bundled.TryGetValue(stem,out backup)) throw;
                paths[stem]=backup;
                stock.Add(stem);
                if(stem[2]=='F') {
                    foreach(string state in new[]{"Attack","Hit","Chanting"}) {
                        string key=stem+"-"+state;
                        paths.Remove(key);
                        decoded.Remove(key);
                        inputs.Remove(key);
                        if(bundled.TryGetValue(key,out backup)) {
                            stock.Add(key);
                            paths[key]=backup;
                        }
                    }
                }
                log.LogWarning("Using bundled layer "+stem+": "+ex.Message);
                return Load(stem);
            }
        }

        // The blue hair masters also contain a dyeable copy of the neutral
        // eyebrows. Suppress isolated brow spans without cutting through bangs.
        // Each triple is x, upper y and lower y on the reviewed head canvas.
        static readonly int[][] brows={
            new[]{172,240,242,188,227,236,206,222,235,223,224,237,240,228,240,258,232,245,278,240,252,294,248,260,309,263,266},
            new[]{344,260,262,356,240,251,366,230,243,376,223,235,387,219,230,398,218,228},
            new[]{193,260,262,208,249,254,225,242,248,240,240,247,259,240,249,278,244,253,292,253,256},
            new[]{328,248,251,336,234,244,346,226,236,356,219,228,366,215,221,374,216,221,383,220,224}
        };
        static void FreeBrows(Color32[] hair,bool female) {
            for(int n=0;n<2;n++) {
                int[] map=brows[n+(female?2:0)];
                for(int i=3;i<map.Length;i+=3) for(int x=map[i-3];x<map[i];x++) {
                    float t=(x-map[i-3])/(float)(map[i]-map[i-3]);
                    int lo=Mathf.RoundToInt(Mathf.Lerp(map[i-2],map[i+1],t));
                    int hi=Mathf.RoundToInt(Mathf.Lerp(map[i-1],map[i+2],t));
                    int start=lo,end=hi;
                    while(start>lo-4 && hair[(512-start)*512+x].a>32) start--;
                    while(end<hi+4 && hair[(511-end)*512+x].a>32) end++;
                    // A fringe continuing above or below this strip is actual hair.
                    if(start==lo-4 && end==hi+4) continue;
                    if(start==lo-4) start=lo+1;
                    if(end==hi+4) end=hi-1;
                    for(int y=start;y<end;y++) hair[(511-y)*512+x]=default(Color32);
                }
            }
        }

        // The two low bunches on this specific delivery end on the same scanline.
        // Map their existing strands to separate tapered spans below the ears.
        // Screen y increases downward. Leave face, loose temple hair and user layers alone.
        static void FitTails(Color32[] hair) {
            var row=new Color32[512];
            for(int y=400;y<=465;y++) {
                int offset=(511-y)*512;
                Array.Copy(hair,offset,row,0,512);
                for(int side=0;side<2;side++) {
                    int lo=side==0?26:346,hi=side==0?149:460;
                    float t=Mathf.Clamp01((y-400f)/(side==0?62:54));
                    float width=1-t*t;
                    float center=side==0?78+(y-400)*.225f:372+(y-400)*.57f;
                    float bend=(side==0?15:-3)*t*t;
                    for(int x=lo;x<=hi;x++) {
                        float u=center+(x-center-bend)/Mathf.Max(.01f,width);
                        if(t>=1 || u<lo || u>=hi) { hair[offset+x]=default(Color32); continue; }
                        int j=(int)u;
                        hair[offset+x]=Portrait.Mix(row[j],row[j+1],u-j);
                    }
                }
            }
        }

        // Only move eyebrows, eyes and mouth. Preserve idle jaw shading,
        // silhouette and neck registration, including during tint changes.
        static void Motion(Color32[] face,Color32[] frame) {
            for(int y=182;y<406;y++) for(int x=149;x<426;x++) {
                int i=(511-y)*512+x;
                if(frame[i].a!=255 || face[i].a!=255) continue;
                int d=Math.Min(Math.Min(y-182,406-y),Math.Min(x-149,426-x));
                // Stay inside the diagonal cheek and chin line on both sexes.
                d=Math.Min(d,Math.Min(407,322+(x-149)/2)-y);
                if(d>0) face[i]=Portrait.Mix(face[i],frame[i],Math.Min(1f,d/12f));
            }
        }

        // Shade the luminance ramp without turning outlines into flat blocks.
        static Color32 Tint(Color32 p,Color dye,float v) {
            Color low=new Color(.04f,.035f,.065f);
            Color mid=new Color(.065f+dye.r*.85f,.055f+dye.g*.85f,.075f+dye.b*.85f);
            var c=v<.63f?Color.Lerp(low,mid,v/.63f):Color.Lerp(mid,Color.white,(v-.63f)*1.38f);
            c.a=p.a/255f;
            return c;
        }
        void Overlay(Color32[] face,Color32[] layer,Color dye) {
            for(int i=0;i<face.Length;i++) {
                var p=layer[i];
                if(p.a==0) continue;
                float v=(p.r+2*p.g+p.b)/1020f;
                var ink=Tint(p,dye,v);
                if(p.a==255 || face[i].a==0) { face[i]=ink; continue; }
                Color bg=face[i],fg=ink;
                float alpha=fg.a+bg.a*(1-fg.a);
                var c=Color.Lerp(bg,fg,fg.a/alpha);
                c.a=alpha;
                face[i]=c;
            }
        }

        public Color32[] Render(Match m,out Color32[] beard,string action=null) {
            // Never tint the shared source. Only this caller's copy is mutable.
            bool anchored=action!=null && (Tactical || (stock.Contains(action) && stock.Contains(m.face)));
            var face=(Color32[])Load(anchored?m.face:(action??m.face)).Clone();
            if(anchored) Motion(face,Load(action));
            for(int i=0;i<face.Length;i++) {
                var p=face[i];
                if(p.a==0) continue;
                if(p.g>p.r+24 && p.g>p.b+16) {
                    face[i]=Tint(p,m.eyes,p.g/255f);
                } else if(p.r>p.g+10 && p.g>p.b+5 && p.r>95) {
                    // Use the character's actual skin base with warm ramp shadows.
                    Color baseTone=m.skin;
                    baseTone.r*=p.r/255f;
                    baseTone.g*=p.g/217f;
                    baseTone.b*=p.b/188f;
                    baseTone.a=p.a/255f;
                    face[i]=baseTone;
                }
            }
            if(Tactical) {
                // Reserve the shared neckline below the chin. Hair and beard
                // remain connected to the same rig across every animation.
                Array.Clear(face,0,512*54);
                for(int y=54;y<95;y++) {
                    int half=47+(y-54)*3/4;
                    for(int x=145;x<320;x++) {
                        int index=y*512+x;
                        if(Math.Abs(x-230)>half) face[index]=default(Color32);
                    }
                }
            }
            beard=m.beard==null ? null : Load(m.beard);
            if(beard!=null) Overlay(face,beard,m.dye);
            if(m.hair!=null) Overlay(face,Load(m.hair),m.dye);
            return face;
        }

        public Sprite Battle(Match m,string state=null) {
            if(m==null) return null;
            string key=m.key,action=null;
            if(state!=null) {
                action=m.face+"-"+state;
                if(!paths.ContainsKey(action)) return null;
                key+="-"+state;
            }
            Sprite s;
            if(heads.TryGetValue(key,out s)) {
                recent.Remove(key);
                recent.Add(key);
                return s;
            }
            if(heads.Count>=24) {
                var used=new HashSet<Sprite>();
                foreach(var binding in Resources.FindObjectsOfTypeAll<HeadBinding>())
                    if(binding) {
                        if(binding.Idle) used.Add(binding.Idle);
                        if(binding.Applied) used.Add(binding.Applied);
                    }
                // The budget limits reusable entries, never simultaneous actors.
                // After a crowded battle, release all excess unbound frames in one scan.
                for(int i=0;i<recent.Count && heads.Count>=24;) {
                    var remove=recent[i];
                    if(used.Contains(heads[remove])) { i++; continue; }
                    Release(heads[remove]);
                    heads.Remove(remove);
                    recent.RemoveAt(i);
                }
            }
            Color32[] unused;
            var pixels=Render(m,out unused,action);
            var tex=new Texture2D(512,512,TextureFormat.RGBA32,true);
            try {
                tex.wrapMode=TextureWrapMode.Clamp;
                tex.filterMode=FilterMode.Trilinear;
                tex.SetPixels32(pixels);
                tex.Apply(true,true);
                var pivot=Tactical ? new Vector2(230f/512,265f/512) : new Vector2(.43f,.45f);
                s=Sprite.Create(tex,new Rect(0,0,512,512),pivot,512/(Tactical?.995f:1.26f),0,SpriteMeshType.FullRect);
                s.name=(state==null?"ReArt.Head.":"ReArt.Expression.")+key;
                heads.Add(key,s);
                recent.Add(key);
                return s;
            } catch { Object.Destroy(tex); throw; }
        }
        static void Release(Sprite s) {
            if(s) { Object.Destroy(s.texture); Object.Destroy(s); }
        }
        public void Dispose() {
            foreach(var head in heads.Values) Release(head);
            decoded.Clear();
            inputs.Clear();
            heads.Clear();
            recent.Clear();
        }
    }
}
