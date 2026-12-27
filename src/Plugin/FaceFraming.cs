using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace ReArt {
    // Coordinates are normalized from top left. Z is the amount of the artwork
    // visible across the mask. The eye line sits just above the mask centre.
    public sealed class FaceFraming : BaseMeshEffect {
        static readonly Dictionary<string,Vector3> markers=new Dictionary<string,Vector3> {
            {"Alchemist",new Vector3(.486f,.34f,.27f)},
            {"Bartender",new Vector3(.45f,.318f,.28f)},
            {"Blacksmith",new Vector3(.47f,.312f,.35f)},
            {"CeciliaStandardSprite",new Vector3(.44f,.344f,.31f)},
            {"GilbertStandardSprite",new Vector3(.43f,.327f,.29f)},
            {"Merchant",new Vector3(.475f,.33f,.34f)},
            {"Priest",new Vector3(.456f,.325f,.26f)},
            {"Priest2",new Vector3(.449f,.35f,.27f)},
            {"Trainer",new Vector3(.436f,.316f,.31f)},
            {"Trainer2",new Vector3(.44f,.421f,.26f)},
            {"Trainer3",new Vector3(.46f,.35f,.29f)},
            {"Trainer4",new Vector3(.48f,.359f,.40f)},
            {"TrainerArcaneKnight",new Vector3(.445f,.45f,.205f)},
            {"TrainerBard",new Vector3(.535f,.347f,.28f)},
            {"TrainerMonk",new Vector3(.352f,.36f,.29f)},
            {"TrainerPaladin",new Vector3(.447f,.296f,.34f)},
            {"BodyguardTrainer",new Vector3(.484f,.344f,.37f)}
        };
        // Some conversation buttons have no building portrait. They point at
        // a dialogue frame, with a different crop even for the same actor.
        // All expressions belonging to one speaker share a camera.
        static readonly Dictionary<string,Vector3> speakers=new Dictionary<string,Vector3> {
            {"Alissa",new Vector3(.512f,.298f,.26f)},
            {"Astrid",new Vector3(.50f,.375f,.265f)},
            {"Bai",new Vector3(.50f,.314f,.255f)},
            {"Barret",new Vector3(.50f,.256f,.334f)},
            {"Cecilia",new Vector3(.50f,.291f,.253f)},
            {"Dary",new Vector3(.465f,.273f,.25f)},
            {"Eden",new Vector3(.50f,.265f,.259f)},
            {"Elan",new Vector3(.498f,.267f,.25f)},
            {"Emily",new Vector3(.50f,.293f,.26f)},
            {"Falken",new Vector3(.50f,.254f,.316f)},
            {"Fiola",new Vector3(.501f,.315f,.283f)},
            {"Gilbert",new Vector3(.506f,.274f,.248f)},
            {"Hopi",new Vector3(.50f,.291f,.266f)},
            {"Luana",new Vector3(.497f,.428f,.195f)},
            {"Majika",new Vector3(.494f,.292f,.258f)},
            {"Merchant",new Vector3(.499f,.261f,.323f)},
            {"Misasa",new Vector3(.50f,.334f,.236f)},
            {"Nora",new Vector3(.50f,.302f,.265f)},
            {"Rogue",new Vector3(.52f,.315f,.368f)},
            {"Saintess",new Vector3(.49f,.43f,.195f)},
            {"Selene",new Vector3(.496f,.342f,.228f)},
            {"Seran",new Vector3(.511f,.42f,.158f)},
            {"Shen",new Vector3(.50f,.355f,.275f)},
            {"Tavi",new Vector3(.50f,.258f,.277f)},
            {"Tsuki",new Vector3(.498f,.376f,.238f)},
            {"Vinzent",new Vector3(.484f,.291f,.25f)},
            {"Witch",new Vector3(.507f,.40f,.269f)},
            {"WitchAlternate",new Vector3(.493f,.447f,.186f)},
            {"Yu",new Vector3(.485f,.35f,.245f)},
            {"Zoldak",new Vector3(.499f,.243f,.267f)},
            {"Kaede",new Vector3(.519f,.445f,.324f)},
            {"Bodyguard",new Vector3(.50f,.348f,.37f)},
            {"TheEmperor",new Vector3(.501f,.419f,.296f)},
            {"Fran",new Vector3(.526f,.29f,.324f)},
            {"Soldier",new Vector3(.585f,.504f,.241f)}
        };
        static readonly Dictionary<string,Vector2> starters=new Dictionary<string,Vector2> {
            {"Corvin-M-F01-H29",new Vector2(.54f,.39f)},
            {"Danika",new Vector2(.55f,.45f)},
            {"Elan",new Vector2(.48f,.383f)},
            {"Eliana-F-F03-H04",new Vector2(.532f,.34f)},
            {"Galatea-F-F01-H35",new Vector2(.58f,.39f)},
            {"Giselle-F-F02-H43",new Vector2(.57f,.35f)},
            {"Isolde-F-F09-H26",new Vector2(.57f,.405f)},
            {"Kaldor",new Vector2(.577f,.41f)},
            {"Perrin-M-F01-H37",new Vector2(.59f,.352f)},
            {"Ronan-M-F01-H09-B10",new Vector2(.595f,.344f)},
            {"Ronan-M-F08-H14-B09",new Vector2(.59f,.42f)},
            {"Ronan-M-F11-H45",new Vector2(.576f,.43f)},
            {"Saende",new Vector2(.567f,.38f)},
            {"Talia",new Vector2(.485f,.39f)},
            {"Ursula-F-F02-H29",new Vector2(.51f,.31f)},
            {"Vivan",new Vector2(.548f,.36f)},
            {"Vivan-M-F05-H14",new Vector2(.57f,.32f)},
            {"Yovan",new Vector2(.604f,.346f)}
        };

        Sprite target;
        RectTransform window;
        Vector3 eye;
        Image slot;
        static bool Masked(RectTransform rect) {
            return rect && (rect.GetComponent<Mask>() || rect.GetComponent<RectMask2D>());
        }
        internal static void Marker(Image image,Sprite s,string key,string group,string view) {
            // Only the small masked slots, never LocationNPC or the dialogue canvas.
            if(image.name!="NpcImage" && image.name!="NPCImage" && image.name!="TrainerImage") return;
            Vector3 focus;
            if(!markers.TryGetValue(key,out focus) &&
               ((view!=null && view!="extra") || group==null || !speakers.TryGetValue(group,out focus))) return;
            Fit(image,s,image.transform.parent as RectTransform,focus);
        }
        public static void Portrait(Image image,Sprite s,string actor,Vector2 computed) {
            Vector2 pos=computed;
            if(actor!=null && !starters.TryGetValue(actor,out pos)) return;
            var parent=image.transform.parent;
            if(!parent || pos==Vector2.zero) return;
            Fit(image,s,parent.parent as RectTransform,new Vector3(pos.x,pos.y,actor=="Talia"?.48f:actor=="Yovan"?.53f:actor=="Danika"?.59f:.67f));
        }
        static void Fit(Image image,Sprite s,RectTransform mask,Vector3 pos) {
            if(!Masked(mask)) return;
            var effect=image.GetComponent<FaceFraming>();
            if(!effect) effect=image.gameObject.AddComponent<FaceFraming>();
            effect.slot=image;
            effect.window=mask;
            effect.target=s;
            effect.eye=pos;
            image.SetVerticesDirty();
        }
        public override void ModifyMesh(VertexHelper vh) {
            if(!IsActive() || !slot || !target || slot.overrideSprite!=target ||
                !window || slot.type!=Image.Type.Simple || vh.currentVertCount!=4 ||
                !slot.transform.IsChildOf(window)) return;
            var rt=slot.rectTransform;
            var box=window.rect;
            Vector3 center=rt.InverseTransformPoint(window.TransformPoint(box.center));
            Vector3 width=rt.InverseTransformVector(window.TransformVector(Vector3.right*box.width));
            Vector3 height=rt.InverseTransformVector(window.TransformVector(Vector3.up*box.height));
            if(width.x<1 || height.y<1 || height.y>width.x*1.35f || width.x>height.y*1.35f) return;
            UIVertex a=default(UIVertex),b=default(UIVertex),v=default(UIVertex);
            vh.PopulateUIVertex(ref a,0);
            vh.PopulateUIVertex(ref b,2);
            Vector3 size=b.position-a.position;
            // Preserve large, unzoomed busts and non-standard custom layouts.
            if(size.x<width.x*1.12f || size.y<1) return;
            float w=width.x/eye.z,h=w*target.rect.height/target.rect.width;
            for(int i=0;i<4;i++) {
                vh.PopulateUIVertex(ref v,i);
                Vector3 p=v.position;
                p.x=center.x+((p.x-a.position.x)/size.x-eye.x)*w;
                p.y=center.y+height.y*.04f+((p.y-a.position.y)/size.y-1+eye.y)*h;
                v.position=p;
                vh.SetUIVertex(v,i);
            }
        }
    }
}
