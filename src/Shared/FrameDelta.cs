using System;
using System.IO;

namespace ReArt {
    static class FrameDelta {
        public static byte[] Apply(byte[] basis,byte[] delta) {
            int size=basis.Length;
            if(delta.Length<4 || BitConverter.ToUInt32(delta,0)!=0x31444652) throw new InvalidDataException("Frame header");
            var result=(byte[])basis.Clone();
            int end=0;
            for(int i=4;i<delta.Length;) {
                if(delta.Length-i<8) throw new InvalidDataException("Short frame");
                int start=BitConverter.ToInt32(delta,i),length=BitConverter.ToInt32(delta,i+4);
                i+=8;
                if(start<end || length<=0 || start>size-length || length>delta.Length-i ||
                   (start&15)!=0 || (length&15)!=0) throw new InvalidDataException("Frame range");
                Buffer.BlockCopy(delta,i,result,start,length);
                end=start+length;
                i+=length;
            }
            return result;
        }
    }
}
