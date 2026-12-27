using System;
using System.IO;
using UnityEngine;
using Object = UnityEngine.Object;

namespace ReArt {
    [Serializable]
    public class Expression {
        public string file;
        public float lx, ly, rx, ry, mouthY, irisWidth, irisHeight, templeInset;
    }

    [Serializable]
    public class Recipe {
        public int version, canvas, left, top, width;
        public string classId, gender, face, hair, beard, skin, body;
        public Expression[] expressions;
        public Fringe fringe;

        public bool Matches(Character c) {
            return MatchesAppearance(c) && c.GetFaceExtras().Count==0;
        }
        protected bool MatchesAppearance(Character c) {
            return MatchesHead(c) && c.CharacterClass.ID==classId;
        }
        // Clothing belongs to a class; an isolated head can follow promotions.
        internal bool MatchesHead(Character c) {
            return c && c.CharacterClass && c.Gender.ToString() == gender && c.Hair && c.Hair.ID == hair &&
                c.Beard && c.Beard.ID == beard && c.SkinColor.ID == skin &&
                c.GetFace() && c.GetFace().ID == face && !c.UserPortrait;
        }
    }

    // Pixels are calibrated in the original artist's top-left coordinates.
    // The texture uploaded to Unity uses a bottom-left origin.
    public sealed class Portrait {
        readonly string folder;
        public readonly Recipe Spec;
        public Portrait(string dir) {
            folder = dir;
            Spec = Newtonsoft.Json.JsonConvert.DeserializeObject<Recipe>(File.ReadAllText(Path.Combine(dir,"talia.json")));
            if (Spec == null || Spec.version != 1 || Spec.canvas < 256 || Spec.canvas > 2048 ||
                Spec.left < 0 || Spec.top < 0 || Spec.width <= 0 || Spec.width > 1280 ||
                Spec.left > 1280 - Spec.width || Spec.top > 1920 - Spec.width ||
                Spec.expressions == null || Spec.expressions.Length == 0)
                throw new InvalidDataException("Unsupported portrait recipe");
            if (Spec.fringe!=null) Spec.fringe.Validate();
        }

        internal static Color32[] Read(string folder,string name, int w, int h) {
            if (String.IsNullOrEmpty(name) || Path.GetFileName(name) != name ||
                !name.EndsWith(".png", StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("Expected a local PNG");
            string path = Path.Combine(folder,name);
            if (new FileInfo(path).Length > 16000000) throw new InvalidDataException(name);
            byte[] b = File.ReadAllBytes(path);
            if (b.Length<24 || BitConverter.ToUInt32(b,0)!=0x474E5089 ||
                b[16]!=0 || b[17]!=0 || b[18]*256+b[19]!=w ||
                b[20]!=0 || b[21]!=0 || b[22]*256+b[23]!=h) throw new InvalidDataException(name);
            Texture2D t = new Texture2D(2,2,TextureFormat.RGBA32,false);
            try {
                if (!t.LoadImage(b,false) || t.width!=w || t.height!=h)
                    throw new InvalidDataException(name);
                return t.GetPixels32();
            } finally { Object.Destroy(t); }
        }

        internal static float Clamp(float x) { return x<0 ? 0 : x>1 ? 1 : x; }
        static float Sq(float x) { return x*x; }
        internal static Color32 Mix(Color32 p,Color32 q,float k) {
            return new Color32((byte)(p.r+(q.r-p.r)*k+.5f),(byte)(p.g+(q.g-p.g)*k+.5f),
                (byte)(p.b+(q.b-p.b)*k+.5f),(byte)(p.a+(q.a-p.a)*k+.5f));
        }
        internal static Color32 Pixel(Color32[] px,int w,int h,float x,float y) {
            int x0=(int)x, y0=(int)y;
            int i=(h-1-y0)*w+x0, j=x0==w-1 ? i : i+1;
            Color32 p=Mix(px[i],px[j],x-x0);
            return y0==h-1 ? p : Mix(p,Mix(px[i-w],px[j-w],x-x0),y-y0);
        }
        static byte Channel(float value) { return (byte)(Clamp(value/255f)*255f+.5f); }
        internal static Color32 Ink(Color32 p, Color tint, float weight, float gain) {
            float v=(p.r+p.g+p.b)/3f;
            Color32 target = new Color32(Channel(v*(.14f+gain*tint.r)),
                Channel(v*(.14f+gain*tint.g)),Channel(v*(.14f+gain*tint.b)),p.a);
            return Mix(p,target,weight);
        }
        internal static Color32 Detail(Color32 p,float x,float y,Expression e,Color32[] detail,Color eyes) {
            // Preserve hairline, outline, jaw and collar. Only blend within the face.
            float side = y < 349 ? 1 : Clamp((412-y)/63);
            float a=Clamp((x-562-(1-side)*50)/13)*Clamp((704-x-(1-side)*39)/9)*
                Clamp((y-276)/23)*Clamp((423-y)/9);
            if (e.lx>e.rx) {
                // The far temple is occluded by a lock in the reversed source.
                // Keep the original temple; mask follows the lock towards the ear.
                float edge=592+Math.Max(0,337-y)*.35f+Math.Max(0,314-y)*.42f+e.templeInset;
                float keep=Clamp((x-edge)/7);
                if (x>=580 && x<624 && y>=301 && y<333 && keep<1) {
                    float fade=Clamp((x-580)/10)*Clamp((333-y)/9)*Clamp((y-301)/8);
                    var skin=Pixel(detail,1024,1024,e.lx-30,e.ly-100);
                    p=Mix(p,skin,fade);
                }
                a*=keep;
            }
            if (a<=0) return p;
            float u=(x-612)/71f;
            // Reversed X landmarks mirror just the face when the source looks left.
            float fx=e.lx+(e.rx-e.lx)*u;
            float fy=e.ly+(e.ry-e.ly)*u+(y-343-2*u)*(e.mouthY-e.ly)/60;
            if (fx<0 || fx>=1023 || fy<0 || fy>=1023) return p;
            var q=Pixel(detail,1024,1024,fx,fy);
            float d=Math.Min(Sq((fx-e.lx)/e.irisWidth)+Sq((fy-e.ly)/e.irisHeight),
                Sq((fx-e.rx)/(.8f*e.irisWidth))+Sq((fy-e.ry)/e.irisHeight));
            if (d<1) {
                var coloured=Ink(q,eyes,Clamp((1-d)*8)*Clamp((q.r-32)/50f),1.08f);
                q=Mix(q,coloured,Clamp((249-q.r)/26f)*.87f);
            }
            return Mix(p,q,a);
        }

        // The lab can bake frequently used combinations, including the entire mip chain.
        // Bind the cache key to the recipe, the actual artwork and the renderer version.
        public string BakedPath(int index,Color hair,Color eyes) {
            string tag="v4-"+index+"-"+ColorUtility.ToHtmlStringRGB(hair)+ColorUtility.ToHtmlStringRGB(eyes);
            using(var sha=System.Security.Cryptography.SHA256.Create()) {
                var files=new System.Collections.Generic.List<string>{"talia.json",Spec.body,Spec.expressions[index].file};
                if (Spec.fringe!=null) files.Add(Spec.fringe.file);
                foreach(string name in files) {
                    if (String.IsNullOrEmpty(name) || Path.GetFileName(name)!=name)
                        throw new InvalidDataException("Invalid local filename");
                    using (var io=File.OpenRead(Path.Combine(folder,name))) {
                        if (io.Length>16000000) throw new InvalidDataException(name);
                        tag+="-"+BitConverter.ToString(sha.ComputeHash(io),0,6).Replace("-","");
                    }
                }
            }
            return Path.Combine(folder,tag+".rgba");
        }

        public Texture2D Load(int index,Color hair,Color eyes,out bool baked) {
            var path=BakedPath(index,hair,eyes);
            baked=false;
            int n=Spec.canvas;
            long bytes=0;
            for (int w=n; w>0; w/=2) bytes+=4L*w*w;
            if (!File.Exists(path) || new FileInfo(path).Length!=bytes) return Compose(index,hair,eyes);
            var t=new Texture2D(n,n,TextureFormat.RGBA32,true);
            try {
                t.wrapMode=TextureWrapMode.Clamp;
                t.filterMode=FilterMode.Trilinear;
                t.LoadRawTextureData(File.ReadAllBytes(path));
                t.Apply(false,true);
                baked=true;
                return t;
            } catch { Object.Destroy(t); throw; }
        }

        public Texture2D Compose(int index,Color hair,Color eyes) {
            var e=Spec.expressions[index];
            if (Math.Abs(e.lx-e.rx)<50 || e.ly>=e.mouthY || e.irisWidth<=0 || e.irisHeight<=0)
                throw new InvalidDataException("Invalid landmarks");
            var body=Read(folder,Spec.body,1280,1920);
            var detail=Read(folder,e.file,1024,1024);
            int n=Spec.canvas;
            var pixels=new Color32[n*n];
            float step=Spec.width/(float)n;
            for (int j=0;j<n;j++) {
                float y=Spec.top+j*step;
                for (int i=0;i<n;i++) {
                    float x=Spec.left+i*step;
                    Color32 p=Pixel(body,1280,1920,x,y);
                    int mx=Math.Max(p.r,Math.Max(p.g,p.b));
                    if (mx<=2) continue;
                    p.a=Channel(255*Clamp((mx-2)/12f));
                    if (x>490 && x<777 && y<430) {
                        // Dark, nearly neutral strands, excluding skin, eyes and collar.
                        if (mx<158 && p.r-p.b<27 && (y<274 || x<562 || x>704 || (x<585 && y>371)))
                            p=Ink(p,hair,Clamp((158-mx)/30f),2.32f);
                        if (x>=562 && x<708 && y>276) p=Detail(p,x,y,e,detail,eyes);
                    }
                    pixels[(n-1-j)*n+i]=p;
                }
            }
            if (Spec.fringe!=null) {
                var front=Spec.fringe;
                front.Draw(Read(folder,front.file,front.width,front.height),Spec,pixels,hair);
            }
            Texture2D result=new Texture2D(n,n,TextureFormat.RGBA32,true);
            try {
                result.wrapMode=TextureWrapMode.Clamp;
                result.filterMode=FilterMode.Trilinear;
                result.SetPixels32(pixels);
                result.Apply(true,false);
                return result;
            } catch { Object.Destroy(result); throw; }
        }
    }
}
