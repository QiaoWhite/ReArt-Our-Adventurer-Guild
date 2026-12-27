using System;
using System.IO;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Security.Cryptography;

namespace GuildRepaint {
    // Sample the game's bottom-up DXT5 blocks directly at the size of the preview.
    static class PackPreview {
        static int Channel(int a,int b,int index) {
            return index==0?a:index==1?b:index==2?(2*a+b)/3:(a+2*b)/3;
        }
        static int Red(int c) { return (c>>11)*255/31; }
        static int Green(int c) { return ((c>>5)&63)*255/63; }
        static int Blue(int c) { return (c&31)*255/31; }

        static void Pixel(byte[] data,int width,int x,int y,byte[] pixels,int p) {
            int block=((y>>2)*(width>>2)+(x>>2))*16;
            int i=(y&3)*4+(x&3);
            int ai=block+2+(3*i>>3);
            int idx=((data[ai]+256*data[ai+1])>>((3*i)&7))&7;
            int a=data[block],b=data[block+1];
            int alpha=idx==0?a:idx==1?b:a>b?((8-idx)*a+(idx-1)*b)/7:
                idx==6?0:idx==7?255:((6-idx)*a+(idx-1)*b)/5;
            int c=BitConverter.ToUInt16(data,block+8),d=BitConverter.ToUInt16(data,block+10);
            int choice=(data[block+12+(i>>2)]>>(2*(i&3)))&3;
            pixels[p]=(byte)Channel(Blue(c),Blue(d),choice);
            pixels[p+1]=(byte)Channel(Green(c),Green(d),choice);
            pixels[p+2]=(byte)Channel(Red(c),Red(d),choice);
            pixels[p+3]=(byte)alpha;
        }

        static Bitmap ReadScenery(Storage store,Slot s) {
            byte[] bytes=Storage.ReadFile(store.Local((s.Asset.StartsWith("Title/")?"Packs/Doubao/":"")+s.Asset));
            using(var hash=SHA256.Create())
                if(!String.Equals(BitConverter.ToString(hash.ComputeHash(bytes)).Replace("-",""),
                    s.Hash,StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("内置场景校验失败");
            string[] offset=s.Basis.Split(',');
            int x=int.Parse(offset[0]),y=int.Parse(offset[1]);
            using(var stream=new MemoryStream(bytes))
            using(var im=Image.FromStream(stream,false,true)) {
                if(im.Width!=s.Width || im.Height!=s.Height || x<0 || y<0 || x+s.Width>s.W || y+s.Height>s.H)
                    throw new InvalidDataException("场景裁剪尺寸错误");
                var canvas=new Bitmap(s.W,s.H,PixelFormat.Format32bppArgb);
                try {
                    using(var g=Graphics.FromImage(canvas)) {
                        g.CompositingMode=System.Drawing.Drawing2D.CompositingMode.SourceCopy;
                        g.DrawImageUnscaled(im,x,s.H-y-im.Height);
                    }
                    return canvas;
                } catch { canvas.Dispose(); throw; }
            }
        }
        public static Bitmap Read(Storage store,Slot s,bool fullSize=false) {
            if(s.Asset.StartsWith("Scenery/",StringComparison.Ordinal) ||
               (s.Asset.StartsWith("Title/") && s.File.StartsWith("Scenes/"))) return ReadScenery(store,s);
            const string root="Packs/Doubao/";
            byte[] raw=Storage.ReadFile(store.Local(root+s.Asset));
            if(s.Asset.EndsWith(".png")) return Storage.Validate(s,raw);
            int w=s.Width,h=s.Height;
            if(w<4 || h<4 || w>4096 || h>4096 || w%4!=0 || h%4!=0) throw new InvalidDataException("图片尺寸错误");
            if(s.Basis.Length!=0) {
                var basis=Storage.ReadFile(store.Local(root+s.Basis));
                if(basis.Length!=w*h) throw new InvalidDataException("表情底图长度错误");
                raw=ReArt.FrameDelta.Apply(basis,raw);
            }
            using(var hash=SHA256.Create()) {
                if(raw.Length!=w*h || !String.Equals(BitConverter.ToString(hash.ComputeHash(raw)).Replace("-",""),
                    s.Hash,StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("内置图校验失败");
            }
            double scale=Math.Min(1,Math.Min(992.0/w,540.0/h));
            int tw=fullSize?s.W:Math.Max(1,(int)Math.Round(w*scale));
            int th=fullSize?s.H:Math.Max(1,(int)Math.Round(h*scale));
            byte[] pixels=new byte[tw*th*4];
            for(int y=0;y<th;y++)
                for(int x=0;x<tw;x++)
                    Pixel(raw,w,((2*x+1)*w)/(2*tw),h-1-((2*y+1)*h)/(2*th),pixels,(y*tw+x)*4);
            Bitmap result=new Bitmap(tw,th,PixelFormat.Format32bppArgb);
            var bits=result.LockBits(new Rectangle(0,0,tw,th),ImageLockMode.WriteOnly,result.PixelFormat);
            try { Marshal.Copy(pixels,0,bits.Scan0,pixels.Length); }
            finally { result.UnlockBits(bits); }
            return result;
        }
    }
}
