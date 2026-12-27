using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.U2D;
using UnityEngine.U2D.Animation;
using Object=UnityEngine.Object;
using Part=ReArt.VisualRegistry.Part;

namespace ReArt {
    public sealed partial class SceneryArt {
        // The old 22-sprite rig remains the animation driver, including its
        // Animator and SortingGroups. Only the final renderers are substituted.
        sealed class CastInstance : IDisposable {
            internal GameObject root;
            internal Mesh mesh;
            internal Sprite portrait;
            internal void Show(IEnumerable<SpriteRenderer> originals) {
                foreach(var r in originals) {
                    hidden.Add(r);
                    r.forceRenderingOff=true;
                }
            }
            internal Material material;
            internal Texture2D texture;
            internal readonly List<SpriteRenderer> hidden=new List<SpriteRenderer>();
            public void Dispose() {
                foreach(var r in hidden) if(r) r.forceRenderingOff=false;
                hidden.Clear();
                if(root) { root.SetActive(false); Object.Destroy(root); }
                if(portrait) Object.Destroy(portrait);
                if(mesh) Object.Destroy(mesh);
                if(material) Object.Destroy(material);
                if(texture) Object.Destroy(texture);
            }
        }

        readonly List<CastInstance> cast=new List<CastInstance>();
        void PruneMasters(bool all) {
            for(int i=cast.Count-1;i>=0;i--) {
                if(!all && cast[i].root) continue;
                cast[i].Dispose();
                cast.RemoveAt(i);
            }
        }

        static void FillMesh(TitleMesh data,Mesh mesh,Matrix4x4[] bind) {
            int n=data.vertices.Length;
            var points=new Vector3[n];
            var uv=new Vector2[n];
            var normals=new Vector3[n];
            var tangents=new Vector4[n];
            var colors=new Color32[n];
            var skin=new BoneWeight[n];
            for(int i=0;i<n;i++) {
                var p=data.vertices[i];
                points[i]=new Vector3(p.x,p.y,0);
                uv[i]=new Vector2(p.u,p.v);
                normals[i]=Vector3.back;
                tangents[i]=new Vector4(1,0,0,-1);
                colors[i]=new Color32(255,255,255,255);
                skin[i]=new BoneWeight{boneIndex0=p.b0,boneIndex1=p.b1,boneIndex2=p.b2,boneIndex3=p.b3,
                    weight0=p.w0,weight1=p.w1,weight2=p.w2,weight3=p.w3};
            }
            mesh.vertices=points;
            mesh.uv=uv;
            mesh.normals=normals;
            mesh.tangents=tangents;
            mesh.colors32=colors;
            mesh.triangles=data.triangles;
            mesh.bindposes=bind;
            mesh.boneWeights=skin;
            mesh.RecalculateBounds();
            if(mesh.vertexCount!=n || mesh.GetIndexCount(0)!=data.triangles.Length)
                throw new InvalidDataException("Incomplete title mesh");
        }

        static Transform[] Palette(Transform owner,TitleMesh data,Dictionary<int,SpriteRenderer> parts,
                                   out Matrix4x4[] poses) {
            var palette=new Transform[data.joints.Length+1];
            poses=new Matrix4x4[palette.Length];
            palette[0]=owner;
            poses[0]=Matrix4x4.identity;
            for(int i=0;i<data.joints.Length;i++) {
                var joint=data.joints[i];
                var source=parts[joint.slot];
                var skin=source.GetComponent<SpriteSkin>();
                var transforms=skin ? skin.boneTransforms : null;
                var basis=source.sprite.GetBindPoses();
                if(transforms==null || joint.index>=transforms.Length || joint.index>=basis.Length)
                    throw new InvalidDataException("Missing title bones "+source.name);
                var t=transforms[joint.index];
                if(!t || t.name!="bone_"+joint.number || !t.IsChildOf(owner))
                    throw new InvalidDataException("Wrong joint "+joint.number+" on "+owner.name);
                palette[i+1]=t;
                // Read the authored inverse rest pose, never capture frame zero:
                // hair can already be displaced when a save returns to menu.
                poses[i+1]=basis[joint.index]*source.transform.worldToLocalMatrix*owner.localToWorldMatrix;
            }
            return palette;
        }

        void PlayerPortrait(Transform owner,string role,string file,SpriteRenderer front,IEnumerable<SpriteRenderer> originals) {
            if(new FileInfo(file).Length>32*1024*1024) throw new InvalidDataException("Oversize title art");
            var bytes=File.ReadAllBytes(file);
            int width,height;
            VisualRegistry.CheckPortraitHeader(bytes,out width,out height);
            Transform party=owner.parent.parent;
            if(!party || party.name!="MainMenuParty") throw new InvalidDataException("Unknown party parent");
            var state=new CastInstance();
            try {
                state.texture=new Texture2D(2,2,TextureFormat.RGBA32,false);
                if(!state.texture.LoadImage(bytes,false) || state.texture.width!=width || state.texture.height!=height)
                    throw new InvalidDataException("Title art decode");
                var data=state.texture.GetPixels32();
                var alpha=new byte[data.Length];
                for(int i=0;i<data.Length;i++) alpha[i]=data[i].a;
                VisualRegistry.CheckPortraitAlpha(alpha);
                state.texture.wrapMode=TextureWrapMode.Clamp;
                state.texture.filterMode=FilterMode.Bilinear;
                state.texture.Apply(false,true);
                // Menu camera spans ten vertical units. The character node
                // inherits the .465 * .9 scale of the two party groups.
                float ppu=height*.465f*.9f/10f;
                state.portrait=Sprite.Create(state.texture,new Rect(0,0,width,height),new Vector2(.5f,.5f),ppu,
                    0,SpriteMeshType.FullRect);
                state.portrait.name="ReArt.TitleArt."+role;
                state.root=new GameObject(state.portrait.name);
                state.root.SetActive(false);
                state.root.layer=front.gameObject.layer;
                state.root.transform.SetParent(owner,false);
                state.root.transform.position=party.position;
                var dst=state.root.AddComponent<SpriteRenderer>();
                dst.sprite=state.portrait;
                dst.sharedMaterial=front.sharedMaterial;
                dst.sortingLayerID=front.sortingLayerID;
                dst.sortingOrder=front.sortingOrder;
                state.root.SetActive(true);
                if(!dst.enabled || dst.sprite!=state.portrait) throw new InvalidDataException("Title art renderer");
                state.Show(originals);
                cast.Add(state);
            } catch { state.Dispose(); throw; }
            log.LogInfo("ReArt applied player title art "+role);
        }

        void ApplyMaster(Transform owner,List<Part> parts,string playerPath=null) {
            string role=parts[0].file.Split('/')[1];
            string dir=Path.Combine(titleRoot,"TitleCast");
            if(playerPath==null && !Directory.Exists(dir)) return;
            var sources=new Dictionary<int,SpriteRenderer>();
            SpriteRenderer front=null;
            foreach(var p in parts) {
                var child=owner.Find(p.name);
                var r=child ? child.GetComponent<SpriteRenderer>() : null;
                if(!r || !r.enabled || r.forceRenderingOff || r.flipX || r.flipY || r.drawMode!=SpriteDrawMode.Simple ||
                   !r.sprite || r.sprite.name!=p.name || !r.sprite.texture || r.sprite.texture.name!=p.page ||
                   r.sprite.texture.width!=p.pw || r.sprite.texture.height!=p.ph ||
                   Mathf.Abs(r.sprite.pixelsPerUnit-p.ppu)>.001f || r.sprite.GetVertexCount()!=p.vertices ||
                   r.sprite.GetBones().Length!=p.bones || (front && r.sortingLayerID!=front.sortingLayerID))
                    throw new InvalidDataException("Unexpected title renderer "+p.file);
                sources.Add(int.Parse(Path.GetFileNameWithoutExtension(p.file)),r);
                if(!front || front.sortingOrder<r.sortingOrder) front=r;
            }
            if(!front || !front.sharedMaterial || !front.sharedMaterial.shader || !front.sharedMaterial.shader.isSupported
                || !front.sharedMaterial.HasProperty("_MainTex")) throw new InvalidDataException("Title material");
            if(playerPath!=null) {
                PlayerPortrait(owner,role,playerPath,front,sources.Values);
                return;
            }
            byte[] raw;
            var data=TitleMesh.Load(dir,role,out raw);
            Matrix4x4[] poses;
            var bones=Palette(owner,data,sources,out poses);
            var state=new CastInstance();
            try {
                string label="ReArt.TitleCast."+role;
                state.texture=new Texture2D(2,2,TextureFormat.RGBA32,false);
                if(!state.texture.LoadImage(raw,true) || state.texture.width!=data.width || state.texture.height!=data.height)
                    throw new InvalidDataException("Title master decode "+role);
                state.texture.name=label;
                state.texture.wrapMode=TextureWrapMode.Clamp;
                state.texture.filterMode=FilterMode.Bilinear;
                state.material=new Material(front.sharedMaterial);
                state.material.name=label;
                state.material.SetTexture("_MainTex",state.texture);
                state.mesh=new Mesh();
                state.mesh.name=label;
                FillMesh(data,state.mesh,poses);
                state.root=new GameObject(label);
                state.root.SetActive(false);
                state.root.layer=front.gameObject.layer;
                state.root.transform.SetParent(owner,false);
                var dst=state.root.AddComponent<SkinnedMeshRenderer>();
                dst.quality=SkinQuality.Bone4;
                dst.bones=bones;
                dst.rootBone=owner;
                dst.sharedMesh=state.mesh;
                dst.sharedMaterial=state.material;
                dst.sortingLayerID=front.sortingLayerID;
                dst.sortingOrder=front.sortingOrder;
                dst.shadowCastingMode=ShadowCastingMode.Off;
                dst.receiveShadows=false;
                dst.updateWhenOffscreen=true;
                var bounds=state.mesh.bounds;
                bounds.Expand(2f);
                dst.localBounds=bounds;
                state.root.SetActive(true);
                if(dst.sharedMesh!=state.mesh || !dst.enabled || dst.sharedMaterial!=state.material ||
                   dst.bones.Length!=bones.Length || state.material.GetTexture("_MainTex")!=state.texture)
                    throw new InvalidDataException("Title renderer setup "+role);
                // Keep every renderer visible until the complete substitute is ready.
                state.Show(sources.Values);
                cast.Add(state);
            } catch { state.Dispose(); throw; }
            log.LogInfo("ReArt bound title "+role+" to "+data.joints.Length+" existing joints");
        }
    }
}