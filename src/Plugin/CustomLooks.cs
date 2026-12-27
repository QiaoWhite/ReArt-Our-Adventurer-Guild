using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using BepInEx.Logging;
using UnityEngine;
using Object=UnityEngine.Object;

namespace ReArt {
    // Player-supplied art for appearances that have no built-in recipe. A key
    // contains no player name, save identifier, character name or file path.
    public sealed class CustomLooks : IDisposable {
        readonly ManualLogSource log;
        readonly bool discover;
        readonly Dictionary<string,string> paths=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        readonly Dictionary<string,Sprite> cached=new Dictionary<string,Sprite>();
        readonly HashSet<string> seen=new HashSet<string>();

        public CustomLooks(string dir,bool inspect,ManualLogSource logger) {
            log=logger;
            discover=inspect;
            foreach(var group in new[]{"Portraits","BattleHeads"}) {
                var path=Path.Combine(RosterImage.UserRoot(dir),group);
                if(Directory.Exists(path))
                    foreach(var file in Directory.GetFiles(path,"*.png"))
                        paths[group+"/"+Path.GetFileName(file)]=file;
            }
        }
        public bool Enabled { get { return discover || paths.Count>0; } }
        public static string Key(Character c) {
            if(!c || c.UserPortrait || !c.CharacterClass || !c.Hair || !c.Beard || !c.GetFace() ||
                c.GetFaceExtras().Count!=0 || ArtSession.HasScriptedPortrait(c)) return null;
            string hair=ColorUtility.ToHtmlStringRGB(c.HairColor);
            string gender=c.Gender.ToString();
            string signature=String.Join("|",new[]{c.CharacterClass.ID,gender,c.GetFace().ID,c.Hair.ID,
                c.Beard.ID,c.SkinColor.ID,hair,ColorUtility.ToHtmlStringRGB(c.EyeColor)});
            using(var sha=SHA256.Create()) {
                var bytes=sha.ComputeHash(Encoding.UTF8.GetBytes(signature));
                return gender+"-"+hair+"-"+BitConverter.ToString(bytes,0,12).Replace("-","");
            }
        }
        public Sprite Resolve(Character c,bool battle) {
            if(!Enabled) return null;
            string id=Key(c);
            if(id==null) return null;
            string key=(battle?"BattleHeads/":"Portraits/")+id+".png";
            if(discover && seen.Count<2048 && seen.Add(key)) {
                log.LogInfo("Appearance PNG: Packs/User/"+key);
                ArtSession.Remember(key);
            }
            string path;
            if(!paths.TryGetValue(key,out path)) return null;
            Sprite sprite;
            if(cached.TryGetValue(key,out sprite)) return sprite;
            // Bound the extra texture budget separately from the shipped roster.
            if(cached.Count>=64) return null;
            try {
                sprite=battle ? RosterImage.Read(path,512,1.26f,new Vector2(.43f,.45f))
                              : RosterImage.Read(path,768,13f,new Vector2(.5f,.5f));
                sprite.name=(battle?"ReArt.Head.":"ReArt.Portrait.")+id;
                cached.Add(key,sprite);
                log.LogInfo("ReArt applied User "+key);
                return sprite;
            } catch(Exception ex) {
                paths.Remove(key);
                log.LogWarning("Ignoring "+key+": "+ex.Message);
                return null;
            }
        }
        public void Dispose() {
            foreach(var s in cached.Values) if(s) { Object.Destroy(s.texture); Object.Destroy(s); }
            cached.Clear();
        }
    }
}
