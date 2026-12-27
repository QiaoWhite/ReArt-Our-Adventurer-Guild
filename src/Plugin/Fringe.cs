using System;
using UnityEngine;

namespace ReArt {
    [Serializable]
    public sealed class Fringe {
        public string file;
        public int width, height;
        public float left, top, spanX, spanY;
        public bool battle;
        public float offsetX, offsetY, pixelsPerUnit, scaleX=1, scaleY=1;
        public Sprite BattleSprite(string dir) {
            if (!(pixelsPerUnit>0 && pixelsPerUnit<10000 && scaleX>0 && scaleX<=3 && scaleY>0 && scaleY<=3)) throw new System.IO.InvalidDataException("Invalid scale");
            var px=Portrait.Read(dir,file,width,height);
            // HairMonoB darkens a neutral texture by multiplying it by the in-game colour.
            for (int i=0;i<px.Length;i++) {
                var p=px[i];
                byte value=(byte)Math.Min(255,Math.Max(0,(p.r+p.g+p.b)-20));
                byte alpha=(byte)(255*Portrait.Clamp((p.a-12)/234f));
                px[i]=new Color32(value,value,value,alpha);
            }
            var t=new Texture2D(width,height,TextureFormat.RGBA32,true);
            try {
                t.wrapMode=TextureWrapMode.Clamp;
                t.filterMode=FilterMode.Trilinear;
                t.SetPixels32(px);
                t.Apply(true,false);
                var s=Sprite.Create(t,new Rect(0,0,width,height),new Vector2(.5f,.5f),
                    pixelsPerUnit,0,SpriteMeshType.FullRect);
                s.name="ReArt.Fringe";
                return s;
            } catch { UnityEngine.Object.Destroy(t); throw; }
        }
        public void Validate() {
            if(width<1 || width>4096 || height<1 || height>4096 ||
                !(spanX>0 && spanY>0 && spanX<=1280 && spanY<=1920))
                throw new System.IO.InvalidDataException("Invalid fringe dimensions");
        }

        // Straight-alpha front layer, in body coordinates. Render after the face so that
        // emotional changes never alter the hairline. Ignore stray low-alpha border noise.
        public void Draw(Color32[] layer, Recipe r, Color32[] canvas, Color hair) {
            int n=r.canvas;
            float units=n/(float)r.width;
            int x0=Math.Max(0,(int)Math.Ceiling((left-r.left)*units));
            int y0=Math.Max(0,(int)Math.Ceiling((top-r.top)*units));
            int x1=Math.Min(n,(int)Math.Ceiling((left+spanX-r.left)*units));
            int y1=Math.Min(n,(int)Math.Ceiling((top+spanY-r.top)*units));
            for(int y=y0; y<y1; y++) for(int x=x0; x<x1; x++) {
                float u=(x/units+r.left-left)*width/spanX;
                float v=(y/units+r.top-top)*height/spanY;
                if(u<0 || v<0 || u>=width || v>=height) continue;
                var lockPixel=Portrait.Pixel(layer,width,height,u,v);
                float a=Portrait.Clamp((lockPixel.a-12)/234f);
                int i=(n-1-y)*n+x;
                var below=canvas[i];
                // A narrow, skin-only contact shadow keeps the tips grounded without
                // touching brows or eyes. Use the actual alpha edge of the detachable layer.
                if(a<1 && below.r>175 && below.r>below.b && y/units+r.top<314 && v>24 && u>4) {
                    float shadow=Portrait.Clamp((Portrait.Pixel(layer,width,height,u-4,v-16).a-12)/234f);
                    below=Portrait.Mix(below,new Color32(170,88,73,below.a),shadow*.21f);
                    canvas[i]=below;
                }
                if(a<=0) continue;
                float opacity=a+below.a*(1-a)/255f;
                var tinted=Portrait.Ink(lockPixel,hair,1,2.32f);
                var col=Portrait.Mix(below,tinted,a/opacity);
                col.a=(byte)(opacity*255+.5f);
                canvas[i]=col;
            }
        }
    }
}
