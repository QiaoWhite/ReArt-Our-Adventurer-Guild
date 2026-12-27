using System;
using UnityEngine;
using UnityEngine.UI;

namespace ReArt {
    // Only suppress geometry from the specific static Image. Keep child graphics,
    // navigation, raycasts, particles, banner animators and all game references alive.
    public sealed class CityLayer : BaseMeshEffect {
        public override void ModifyMesh(VertexHelper mesh) {
            if(IsActive()) mesh.Clear();
        }
    }

    public sealed class CityView : MonoBehaviour {
        static readonly string[] Keys={
            "HubBase2","HubBase3","HubBase4","HubBase5","HubBase6","HubBase7","HubBase8",
            "HubBase9","HubBase10","HubBase11","HubBase12","HubBase13",
            "ChurchShadow","Church","BlacksmithShadow","Blacksmith","MerchantShadow","Merchant",
            "Tavern","Dormitory","AlchemistShop","Memorial"
        };
        readonly Image[] layers=new Image[Keys.Length];
        readonly CityLayer[] masks=new CityLayer[Keys.Length];
        readonly Image[] found=new Image[Keys.Length];
        SceneryArt scenery;
        bool incomplete;
        float nextLookup;
        readonly Sprite[] originals=new Sprite[Keys.Length];
        Image ground;
        Sprite panorama;
        Func<Sprite> resolve;
        bool shown;
        int count=-1;
        public bool Showing { get { return shown; } }

        internal void Init(Image image,Func<Sprite> acquire,SceneryArt art) {
            scenery=art;
            ground=image;
            resolve=acquire;
        }
        void OnTransformChildrenChanged() { count=-1; }

        void Locate() {
            Hide();
            nextLookup=Time.unscaledTime+.2f;
            count=transform.childCount;
            Array.Clear(found,0,found.Length);
            incomplete=false;
            for(int i=0;i<count;i++) {
                var img=transform.GetChild(i).GetComponent<Image>();
                if(!img || !img.sprite) continue;
                int k=Array.IndexOf(Keys,img.sprite.name);
                if(k<0) continue;
                if(found[k]) { incomplete=true; continue; }
                found[k]=img;
            }
            for(int i=0;i<layers.Length;i++) {
                if(!found[i]) incomplete=true;
                originals[i]=found[i] ? found[i].sprite : null;
                if(layers[i]==found[i]) continue;
                if(layers[i] && scenery!=null) scenery.ResetCity(layers[i]);
                if(masks[i]) { masks[i].enabled=false; Destroy(masks[i]); masks[i]=null; }
                layers[i]=found[i];
            }
        }
        bool Available(Image img) {
            return img.overrideSprite==img.sprite || (scenery!=null && scenery.Owns(img));
        }
        void ResetFallback() {
            if(scenery==null) return;
            if(ground) scenery.ResetCity(ground);
            foreach(var img in layers) if(img) scenery.ResetCity(img);
        }
        void ShowLayers() {
            Hide();
            if(scenery==null) return;
            scenery.CityFallback(ground);
            foreach(var img in layers) if(img) scenery.CityFallback(img);
        }
        static bool Original(Image img,int size,int height,float ppu) {
            var s=img.sprite;
            return s && s.rect.width==size && s.rect.height==height &&
                Mathf.Abs(s.pixelsPerUnit-ppu)<.02f && img.type==Image.Type.Simple &&
                !img.useSpriteMesh && img.isActiveAndEnabled && img.color.a>=.999f;
        }
        bool Ready() {
            if(incomplete || !Original(ground,2048,1152,53.33333f) ||
               (ground.overrideSprite!=panorama && !Available(ground))) return false;
            for(int i=0;i<layers.Length;i++) {
                var img=layers[i];
                if(!Available(img) || !(i<12 ? Original(img,2048,1152,53.33333f)
                    : Original(img,1024,1024,100f))) return false;
            }
            return true;
        }
        void LateUpdate() {
            if(!incomplete || count<0 || Time.unscaledTime>=nextLookup) Sync();
        }
        public void Sync() {
            if(!ground || !ground.sprite || ground.sprite.name!="HubBase1" || !ground.isActiveAndEnabled) {
                Hide(); ResetFallback(); return;
            }
            if(count==transform.childCount && !incomplete) {
                for(int i=0;i<layers.Length;i++) {
                    var img=layers[i];
                    if(!img || !img.sprite || img.sprite!=originals[i]) { count=-1; break; }
                }
            }
            if(count!=transform.childCount || incomplete) Locate();
            if(resolve==null || !Ready()) { ShowLayers(); return; }
            if(shown && panorama && ground.overrideSprite==panorama) return;
            if(!panorama) panorama=resolve();
            if(!panorama) { resolve=null; ShowLayers(); return; }
            ResetFallback();
            try {
                for(int i=0;i<layers.Length;i++) {
                    var img=layers[i];
                    var mask=img.GetComponent<CityLayer>();
                    masks[i]=mask ? mask : img.gameObject.AddComponent<CityLayer>();
                    masks[i].enabled=true;
                }
                ground.overrideSprite=panorama;
                shown=true;
            } catch {
                shown=true;
                resolve=null;
                ShowLayers();
                throw;
            }
        }
        void Hide() {
            if(!shown) return;
            shown=false;
            if(ground && ground.overrideSprite==panorama) ground.overrideSprite=null;
            foreach(var mask in masks) if(mask) mask.enabled=false;
        }
        void OnDisable() { Hide(); ResetFallback(); }
        void OnDestroy() {
            Hide();
            foreach(var mask in masks) if(mask) Destroy(mask);
        }
    }
}