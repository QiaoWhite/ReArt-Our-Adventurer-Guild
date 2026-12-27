using System;
using System.IO;
using System.Collections.Generic;

namespace ReArt {
    // Decoding is independent of Unity so the exact runtime reader can be
    // tested on the release files without running Steam or loading a scene.
    internal sealed class TitleMesh {
        internal struct Point {
            public float x,y,u,v;
            public byte b0,b1,b2,b3;
            public float w0,w1,w2,w3;
        }
        internal struct Joint { public int slot,index,number; }
        internal int width,height;
        internal Joint[] joints;
        internal Point[] vertices;
        internal int[] triangles;

        // Only the four reviewed pairs embedded by the packer can be loaded.
        // A mismatched image and mesh must never yield a white rectangle.
        internal static TitleMesh Load(string dir,string role,out byte[] image) {
            using(var reader=new StreamReader(typeof(TitleMesh).Assembly.GetManifestResourceStream("TitleCast"))) {
                string row;
                while((row=reader.ReadLine())!=null) {
                    var v=row.Split('\t');
                    if(v.Length!=3 || v[0]!=role) continue;
                    image=Checked(Path.Combine(dir,role+".png"),v[1],32*1024*1024);
                    return Read(Checked(Path.Combine(dir,role+".rig"),v[2],4*1024*1024));
                }
                throw new InvalidDataException("Unknown title actor "+role);
            }
        }
        static byte[] Checked(string file,string hash,long limit) {
            if(new FileInfo(file).Length>limit) throw new InvalidDataException("Oversize title file");
            var data=File.ReadAllBytes(file);
            if(VisualRegistry.AlphaHash(data)!=hash) throw new InvalidDataException("Unreviewed "+Path.GetFileName(file));
            return data;
        }

        static bool Weight(float x) { return x>=0 && x<=1; }
        internal static TitleMesh Read(byte[] data) {
            using(var reader=new BinaryReader(new MemoryStream(data,false))) {
                if(reader.ReadUInt32()!=0x31544152) throw new InvalidDataException("Unknown title rig");
                int w=reader.ReadInt32(),h=reader.ReadInt32(),n=reader.ReadInt32(),f=reader.ReadInt32(),b=reader.ReadInt32();
                if(w<1 || h<1 || w>4096 || h>4096 || n<3 || n>65534 || f<1 || f>2*n || b<1 || b>63 ||
                   data.Length!=24+12*b+n*36+f*6) throw new InvalidDataException("Invalid title rig size");
                var result=new TitleMesh{width=w,height=h,joints=new Joint[b],vertices=new Point[n],triangles=new int[f*3]};
                var numbers=new HashSet<int>();
                for(int i=0;i<b;i++) {
                    var j=new Joint{slot=reader.ReadInt32(),index=reader.ReadInt32(),number=reader.ReadInt32()};
                    if(j.index<0 || j.index>255 || j.slot<=0 || j.number<=0 || !numbers.Add(j.number))
                        throw new InvalidDataException("Invalid title joint");
                    result.joints[i]=j;
                }
                for(int i=0;i<n;i++) {
                    var p=new Point{x=reader.ReadSingle(),y=reader.ReadSingle(),u=reader.ReadSingle(),v=reader.ReadSingle(),
                       b0=reader.ReadByte(),b1=reader.ReadByte(),b2=reader.ReadByte(),b3=reader.ReadByte(),
                       w0=reader.ReadSingle(),w1=reader.ReadSingle(),w2=reader.ReadSingle(),w3=reader.ReadSingle()};
                    if(!(Math.Abs(p.x)<64 && Math.Abs(p.y)<64 && Weight(p.u) && Weight(p.v) && p.b0<=b && p.b1<=b &&
                          p.b2<=b && p.b3<=b && p.w0>=p.w1 && p.w1>=p.w2 && p.w2>=p.w3 && p.w3>=0 &&
                          Math.Abs(p.w0+p.w1+p.w2+p.w3-1)<.0001f))
                        throw new InvalidDataException("Invalid title vertex");
                    result.vertices[i]=p;
                }
                for(int i=0;i<f*3;i++) {
                    int t=reader.ReadUInt16();
                    if(t>=n) throw new InvalidDataException("Invalid title index");
                    result.triangles[i]=t;
                }
                return result;
            }
        }
    }
}
