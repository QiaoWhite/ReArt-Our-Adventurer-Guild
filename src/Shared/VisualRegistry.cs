using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;

namespace ReArt {
    // No Unity types here. Staging and fallback can be tested without starting a player.
    internal static class VisualRegistry {
        internal static string AlphaHash(byte[] plane) {
            using(var sha=SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(plane)).Replace("-","").ToLowerInvariant();
        }
        // A user may supply a single actor on a transparent screen-sized
        // canvas. Do not stretch this new outline through someone else's rig.
        internal static void CheckPortraitHeader(byte[] data,out int w,out int h) {
            if(data.Length<33 || data.Length>32*1024*1024 || BitConverter.ToUInt64(data,0)!=0x0a1a0a0d474e5089UL ||
               BitConverter.ToUInt32(data,8)!=0x0d000000 || BitConverter.ToUInt32(data,12)!=0x52444849 ||
               data[16]!=0 || data[17]!=0 || data[20]!=0 || data[21]!=0 || data[24]!=8 || data[25]!=6)
                throw new InvalidDataException("标题整图需要 8 位 RGBA 透明 PNG。");
            w=data[18]*256+data[19]; h=data[22]*256+data[23];
            if(w<16 || h<9 || w>4096 || h>4096 || w*9!=h*16)
                throw new InvalidDataException("标题整图需要完整 16∶9 透明画布，例如 1280 × 720。");
        }
        internal static void CheckPortraitAlpha(byte[] alpha) {
            int clear=0;
            bool paint=false;
            foreach(var a in alpha) {
                if(a<8) clear++;
                else if(a>=96) paint=true;
            }
            if(!paint || clear*4<alpha.Length)
                throw new InvalidDataException("请仅放置单个人物，并让至少四分之一的画布完全透明。");
        }

        static IEnumerable<string[]> Rows(string resource,int n) {
            using(var reader=new StreamReader(typeof(VisualRegistry).Assembly.GetManifestResourceStream(resource))) {
                string text;
                while((text=reader.ReadLine())!=null) {
                    var v=text.Split('\t');
                    if(v.Length!=n) throw new InvalidDataException(resource);
                    yield return v;
                }
            }
        }
        static float Number(string s) { return float.Parse(s,CultureInfo.InvariantCulture); }

        internal sealed class ClassImage {
            internal string name,master;
            internal int w,h;
            internal float ppu;
            internal bool bundled;
            internal string Legacy { get { return w+"x"+h+"-"+(int)Math.Round(ppu*100)+"/"+name; } }
        }
        internal static IEnumerable<ClassImage> Classes() {
            foreach(var v in Rows("ClassImages",6))
                yield return new ClassImage{name=v[0],master="Classes/"+v[1]+".png",w=int.Parse(v[2]),
                    h=int.Parse(v[3]),ppu=Number(v[4]),bundled=v[5]=="1"};
        }

        internal sealed class Part {
            internal string file,name,page,alpha;
            internal float w,h,ppu;
            internal int tw,th,bones,vertices,x,y,pw,ph;
            internal bool bundled;
        }
        internal static Dictionary<string,List<Part>> Actors() {
            var groups=new Dictionary<string,List<Part>>(StringComparer.Ordinal);
            foreach(var v in Rows("TitleParts",16)) {
                var p=new Part{file=v[0],name=v[1],w=Number(v[2]),h=Number(v[3]),ppu=Number(v[4]),
                    tw=int.Parse(v[5]),th=int.Parse(v[6]),page=v[7],bones=int.Parse(v[8]),vertices=int.Parse(v[9]),
                    alpha=v[10],x=int.Parse(v[11]),y=int.Parse(v[12]),pw=int.Parse(v[13]),ph=int.Parse(v[14]),
                    bundled=v[15]=="1"};
                List<Part> list;
                if(!groups.TryGetValue(p.page,out list)) groups.Add(p.page,list=new List<Part>());
                list.Add(p);
            }
            return groups;
        }
        // A partial delivery cannot be mixed with missing parts. A player may
        // customize one piece of an already complete, reviewed bundle.
        internal static string[] Resolve(List<Part> parts,string user,string root,bool allowCustom,out bool custom) {
            var paths=new string[parts.Count];
            custom=false;
            bool missing=false;
            for(int i=0;i<parts.Count;i++) {
                var p=parts[i];
                var local=Path.Combine(user,p.file);
                if(allowCustom && File.Exists(local)) { paths[i]=local; custom=true; }
                else if(p.bundled && File.Exists(Path.Combine(root,p.file))) paths[i]=Path.Combine(root,p.file);
                else missing=true;
            }
            return missing ? null : paths;
        }
    }
}
