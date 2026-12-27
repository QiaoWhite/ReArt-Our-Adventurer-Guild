using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using BepInEx.Logging;
using Entry=ReArt.SpritePack.Entry;

namespace ReArt {
    internal static class SpeechFrames {
        // A partial install must never alternate art styles during a line.
        // Check a whole actor before changing any entry in the sprite index.
        internal static void Attach(string folder,string user,Dictionary<string,Entry> index,ManualLogSource log) {
            var groups=new Dictionary<string,List<string[]>>(StringComparer.Ordinal);
            using(var reader=new StreamReader(typeof(SpeechFrames).Assembly.GetManifestResourceStream("Speech16"))) {
                string line=reader.ReadLine();
                if(line!="name\tgroup\tfile\tbasis\twidth\theight\tsha256\tpacked")
                    throw new InvalidDataException("Speech index header");
                while((line=reader.ReadLine())!=null) {
                    var f=line.Split('\t');
                    if(f.Length!=8) throw new InvalidDataException("Speech index row");
                    List<string[]> rows;
                    if(!groups.TryGetValue(f[1],out rows)) groups.Add(f[1],rows=new List<string[]>());
                    rows.Add(f);
                }
            }
            foreach(var item in groups) {
                try {
                    var pending=new Dictionary<string,Entry>();
                    foreach(var f in item.Value) {
                        Entry old;
                        if(!index.TryGetValue(f[0],out old) || old.group!=f[1] ||
                           old.width!=int.Parse(f[4]) || old.height!=int.Parse(f[5]) ||
                           f[2]!="Speech16/"+f[1]+"/"+f[0]+(f[3].Length==0?".bc3":".rfd"))
                            throw new InvalidDataException("Speech geometry "+f[0]);
                        bool alias=old.name!=f[0];
                        if(alias && old.file!=f[3]) throw new InvalidDataException("Speech actor mismatch");
                        // A customised actor is a deliberate choice. Never mix it
                        // with our animated variants when an override is missing.
                        if(alias && File.Exists(Path.Combine(user,old.group,old.name+".png"))) continue;
                        var path=Path.Combine(folder,f[2]);
                        var file=new FileInfo(path);
                        if(!file.Exists || file.Length>33554432 || file.Length<4 ||
                           (file.Attributes&FileAttributes.ReparsePoint)!=0)
                            throw new InvalidDataException(f[2]);
                        using(var hash=SHA256.Create())
                        using(var stream=File.OpenRead(path)) {
                            if(!String.Equals(BitConverter.ToString(hash.ComputeHash(stream)).Replace("-",""),f[7],
                                StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("Speech checksum "+f[2]);
                        }
                        var e=new Entry{name=f[0],group=f[1],file=f[2],basis=f[3].Length==0?null:f[3],
                            width=old.width,height=old.height,w=old.w,h=old.h,view=old.view,ppu=old.ppu,
                            border=old.border,pivot=old.pivot,sha256=f[6]};
                        if(alias) e.legacy=e.w+"x"+e.h+"-"+UnityEngine.Mathf.RoundToInt(e.ppu*100)+"/"+e.name;
                        pending.Add(e.name,e);
                    }
                    foreach(var entry in pending) index[entry.Key]=entry.Value;
                } catch(Exception err) {
                    log.LogWarning("Retaining original portrait set for "+item.Key+": "+err.Message);
                }
            }
        }
    }
}
