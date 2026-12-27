using System;
using System.Collections.Generic;
using System.IO;
using BepInEx.Logging;
using UnityEngine;
using Object=UnityEngine.Object;

namespace ReArt {
    public sealed class Outfit {
        public string classId,gender,file;
        public int neck,dx,drop,pinch;
        public int[] rim;
        // Top-down collar coordinates on the 768 canvas. Compress only the
        // hollow near the neck. Stay continuous with the original shoulders.
        public float SampleX(int x,int y) {
            float d=x-neck-dx, k=Math.Abs(d)/224f;
            if(k>=1 || pinch==100) return x;
            float strength=(pinch*.01f-1)*(1-k*k)*(1-k*k);
            strength*=Mathf.Clamp01((592-y)/104f);
            return x+d*strength;
        }
        // Trace the seam in source coordinates so pinching the material also
        // moves the lip. Extra points preserve steep V cuts between 40px samples.
        static readonly Dictionary<string,int[]> seams=new Dictionary<string,int[]> {
            {"Archer-Male.png",new[]{-130,427, -106,437, -72,442, -59,445, -51,449, -27,496, -15,494, 6,443, 10,437, 50,428, 114,412}},
            {"Archer-Female.png",new[]{-108,402, -97,408, -45,430, 7,446, 13,452, 36,502, 70,450, 109,433}},
            {"Priest-Female.png",new[]{-128,389, -107,399, -85,407, -54,415, -17,425, -7,431, 12,475, 21,475, 39,432, 68,414, 92,403}},
            {"Priest-Male.png",new[]{-94,384, -70,395, -57,402, -30,410, 23,420, 33,424, 48,471, 57,472, 76,425, 114,411}},
            {"ShieldBearer-Female.png",new[]{-129,431, -90,453, -78,461, -61,495, -58,495, -43,458, -32,452, 25,431, 89,411}},
            {"ShieldBearer-Male.png",new[]{-133,391, -107,417, -76,438, 2,465, 45,484, 53,488, 95,533, 111,465}}
        };
        public float Lip(int x) {
            int[] points;
            if(seams.TryGetValue(file,out points)) {
                float sample=SampleX(x,444)-neck;
                for(int j=2;j<points.Length;j+=2) {
                    if(sample>points[j]) continue;
                    return Mathf.Lerp(points[j-1],points[j+1],
                        (sample-points[j-2])/(points[j]-points[j-2]));
                }
                return points[points.Length-1];
            }
            float u=Mathf.Clamp((SampleX(x,444)-neck)/40f+2,0,4);
            int i=Math.Min(3,(int)u);
            return rim[i]+(rim[i+1]-rim[i])*(u-i);
        }
    }

    // An outfit is independent of the adventurer's face. Composite only the
    // combinations actually encountered; never edit the character's equipment.
    sealed class Wardrobe : IDisposable {
        readonly string dir;
        readonly ManualLogSource log;
        readonly List<string> recent=new List<string>();
        readonly Dictionary<string,Outfit> outfits=new Dictionary<string,Outfit>();
        readonly Dictionary<Sprite,Vector2> eyes=new Dictionary<Sprite,Vector2>();
        public Vector2 Focus(Sprite sprite) { return eyes[sprite]; }
        readonly Dictionary<string,Sprite> cache=new Dictionary<string,Sprite>();
        readonly HashSet<string> bad=new HashSet<string>();
        public Wardrobe(string directory,ManualLogSource logger) {
            dir=directory;
            log=logger;
            var rows=Newtonsoft.Json.JsonConvert.DeserializeObject<Outfit[]>(
                File.ReadAllText(Path.Combine(dir,"outfits.json")));
            foreach(var row in rows) {
                if(row.neck<240 || row.neck>460 || Math.Abs(row.dx)>40 ||
                    row.drop<0 || row.drop>64 || row.pinch<100 || row.pinch>155 ||
                    row.rim==null || row.rim.Length!=5 || Array.Exists(row.rim,n=>n<345 || n>550) ||
                    String.IsNullOrEmpty(row.file) ||
                    row.file!=Path.GetFileName(row.file)) throw new InvalidDataException("Invalid collar");
                outfits.Add(row.classId+"/"+row.gender,row);
            }
        }

        public Sprite Resolve(Character c,Starter[] starters,Recipe talia,Parts parts) {
            Outfit fit;
            if(!c.CharacterClass || !outfits.TryGetValue(c.CharacterClass.ID+"/"+c.Gender,out fit)) return null;
            string actor=null;
            foreach(var r in starters)
                if(r.battle && r.classId!=c.CharacterClass.ID && r.SupportsHead(c)) { actor=r.id; break; }
            if(actor==null && talia!=null && talia.classId!=c.CharacterClass.ID && talia.MatchesHead(c) &&
               ColorUtility.ToHtmlStringRGB(c.HairColor)=="5E5E5E" &&
               ColorUtility.ToHtmlStringRGB(c.EyeColor)=="00B9AC" && c.GetFaceExtras().Count==0) actor="Talia";
            Parts.Match match=null;
            if(actor==null && parts!=null && parts.Enabled) {
                if(talia!=null && talia.Matches(c)) return null;
                foreach(var r in starters) if(r.SupportsHead(c)) return null;
                match=parts.Find(c);
                if(match!=null) actor=match.key;
            }
            if(actor==null) return null;
            string key=actor+"/"+fit.file;
            Sprite found;
            if(cache.TryGetValue(key,out found)) {
                recent.Remove(key);
                recent.Add(key);
                return found;
            }
            if(bad.Contains(key)) return null;
            if(cache.Count>=16) Evict();
            try {
                bool custom,unused;
                var body=Pixels("Outfits",fit.file,768,out custom);
                Color32[] beard=null;
                var face=match==null ? Pixels("Heads",actor+".png",512,out unused) : parts.Render(match,out beard);
                int center=fit.neck+(custom?0:fit.dx);
                int anchor=match!=null?230:actor=="Danika"?246:actor=="Vivan"?225:
                    actor.StartsWith("Isolde-")?241:actor.StartsWith("Eliana-")?218:210;
                int left=center-anchor;
                int down=(actor=="Yovan"?21:0)+(custom?0:fit.drop);
                int bottom=256-down;
                if(!custom && fit.pinch>100) {
                    var line=new Color32[768];
                    for(int row=310;row<592;row++) {
                        int offset=(767-row)*768;
                        Array.Copy(body,offset,line,0,768);
                        for(int col=center-223;col<=center+223;col++) {
                            if(col<1 || col>766) continue;
                            float q=fit.SampleX(col,row);
                            int u=(int)q;
                            body[offset+col]=Portrait.Mix(line[u],line[u+1],q-u);
                        }
                    }
                }
                if(left<0 || left>256) throw new InvalidDataException("Invalid face anchor");
                var lips=new float[512];
                for(int i=0;i<512;i++) lips[i]=fit.Lip(left+i);
                bool female=fit.gender=="FEMALE";
                for(int y=0;y<512;y++) for(int x=0;x<512;x++) {
                    var top=face[y*512+x];
                    if(top.a==0) continue;
                    int n=(y+bottom)*768+x+left;
                    float front=0;
                    if(!custom && y<200 && body[n].a>0) {
                        int rel=x-anchor, local=511-y;
                        bool rear=match!=null && (rel< -79 ||
                            (match.hair=="F-H41" && rel>126 && local>394));
                        if(rear || (rel>=-120 && rel<=108)) {
                            // Jaw line and nape are measured independently from the
                            // master faces. Never draw a dark shadow over the front flap.
                            float jaw=match==null?Mathf.Clamp(411+rel*.45f,368,438):
                                female?Mathf.Clamp(404+rel*.412f,354,433):Mathf.Clamp(407+rel*.53f,360,437);
                            float lip=rear?0:Mathf.Max(jaw,lips[x]-down);
                            front=rear?1:Mathf.Clamp01(.5f+(local-lip)*.8f);
                            if(front>0) {
                                // The beard hangs over the near flap. Interpolate
                                // the two over operations without losing edge opacity.
                                if(beard!=null) front*=1-beard[y*512+x].a/255f;
                                if(body[n].a==255 && front>=1) continue;
                            }
                        }
                    }
                    if((top.a==255 && front<=0) || body[n].a==0) { body[n]=top; continue; }
                    Color bg=body[n],fg=top;
                    float alpha=fg.a+bg.a*(1-fg.a);
                    Color pixel=Color.Lerp(bg,fg,fg.a*(1-front*bg.a)/alpha);
                    pixel.a=alpha;
                    body[n]=pixel;
                }
                var tex=new Texture2D(768,768,TextureFormat.RGBA32,true);
                try {
                    tex.wrapMode=TextureWrapMode.Clamp;
                    tex.filterMode=FilterMode.Trilinear;
                    tex.SetPixels32(body);
                    tex.Apply(true,!(Application.isBatchMode &&
                        Array.IndexOf(Environment.GetCommandLineArgs(),"-reart-lab")>=0));
                    found=Sprite.Create(tex,new Rect(0,0,768,768),new Vector2(.5f,.5f),768/13f,0,SpriteMeshType.FullRect);
                    found.name="ReArt.Outfit."+key;
                    cache.Add(key,found);
                    int ex=match!=null?288:actor=="Yovan"?287:actor=="Danika"?320:actor.StartsWith("Isolde-")?340:314;
                    int ey=match!=null?275:actor=="Danika"?289:actor=="Talia"?299:279;
                    eyes[found]=new Vector2((left+ex)/768f,(down+ey)/768f);
                    recent.Add(key);
                    log.LogInfo("ReArt applied Outfit "+key);
                    return found;
                } catch { Object.Destroy(tex); throw; }
            } catch(Exception ex) {
                bad.Add(key);
                log.LogWarning("Keeping original outfit "+key+" "+ex.Message);
                return null;
            }
        }
        Color32[] Pixels(string group,string name,int side,out bool custom) {
            custom=false;
            string user=Path.Combine(RosterImage.UserRoot(dir),group);
            if(File.Exists(Path.Combine(user,name))) {
                try {
                    var pixels=Portrait.Read(user,name,side,side);
                    int paint=0;
                    foreach(var p in pixels) if(p.a>=64) paint++;
                    if(paint<40 || paint==pixels.Length) throw new InvalidDataException("Expected transparent artwork");
                    custom=true;
                    return pixels;
                }
                catch(Exception ex) { log.LogWarning("Ignoring "+name+": "+ex.Message); }
            }
            return Portrait.Read(Path.Combine(dir,group),name,side,side);
        }
        void Evict() {
            var used=new HashSet<Sprite>();
            foreach(var ui in Resources.FindObjectsOfTypeAll<PortraitUI>())
                if(ui && ui.PortraitFace && ui.PortraitFace.sprite) used.Add(ui.PortraitFace.sprite);
            // A long guild list can legitimately show more than sixteen faces.
            // Do not lose the 17th portrait or dispose pooled images still in use.
            for(int i=0;i<recent.Count && cache.Count>=16;) {
                string victim=recent[i];
                if(used.Contains(cache[victim])) { i++; continue; }
                eyes.Remove(cache[victim]);
                Release(cache[victim]);
                cache.Remove(victim);
                recent.RemoveAt(i);
            }
        }
        static void Release(Sprite s) {
            if(s) { Object.Destroy(s.texture); Object.Destroy(s); }
        }
        public void Dispose() {
            foreach(var sprite in cache.Values) Release(sprite);
            eyes.Clear();
            cache.Clear();
            recent.Clear();
        }
    }
}
