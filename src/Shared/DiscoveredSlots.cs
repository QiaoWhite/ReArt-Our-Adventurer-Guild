// Shared by the Unity plugin and the stand-alone editor. Only validated relative
// PNG slots cross this boundary. Discovery never reads logs or serializes a save.
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;

namespace GuildRepaint {
    sealed class DiscoveredSlots {
        const string Header="ReArt PNG slots v1";
        const string Marker="Discover.enabled";
        const string Journal="Discovered.txt";
        // Make space for 8192 UI paths, 2048 portrait/head pairs and 2048 props.
        const int Limit=8192+2*2048+2048;
        static readonly Encoding Utf8=new UTF8Encoding(false,true);
        static readonly Regex Look=new Regex(@"^(Portraits|BattleHeads)/(MALE|FEMALE)-[0-9A-F]{6}-[0-9A-F]{24}\.png\z",RegexOptions.CultureInvariant);
        static readonly Regex Geometry=new Regex(@"^([1-9][0-9]{0,3})x([1-9][0-9]{0,3})-([1-9][0-9]{0,6})(?:-p([0-9]{1,6})_([0-9]{1,6})-b([0-9]{1,6})_([0-9]{1,6})_([0-9]{1,6})_([0-9]{1,6}))?\z");
        static readonly Regex Reserved=new Regex(@"^(?:CON|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³]|CONIN\$|CONOUT\$)(?:\.|\z)",
            RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        readonly string user;
        readonly HashSet<string> seen=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        readonly List<string> rows=new List<string>();
        int saved;
        internal DiscoveredSlots(string root) {
            user=Path.GetFullPath(root);
            string p=FilePath(Journal);
            if(!File.Exists(p)) return;
            using(var file=OpenBook(p,FileAccess.Read))
            using(var input=new StreamReader(file,Utf8)) {
                string line;
                while(rows.Count<Limit && (line=input.ReadLine())!=null) Add(line);
            }
            saved=rows.Count;
        }
        internal IEnumerable<string> All { get { return rows; } }
        static void RejectLink(string path) {
            if((Directory.Exists(path) || File.Exists(path)) && (File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)
                throw new IOException("发现记录不能放在链接目录中。");
        }
        string FilePath(string leaf) {
            var p=Path.Combine(user,leaf);
            RejectLink(Path.GetDirectoryName(user));
            RejectLink(user);
            RejectLink(p);
            return p;
        }
        static FileStream OpenBook(string path,FileAccess access) {
            var stream=new FileStream(path,FileMode.Open,access,FileShare.Read);
            try {
                if(stream.Length>8*1024*1024) throw new InvalidDataException("发现记录过大。");
                foreach(var b in Utf8.GetBytes(Header+"\n"))
                    if(stream.ReadByte()!=b) throw new InvalidDataException("发现记录格式不匹配，已保留原文件。");
                return stream;
            } catch { stream.Dispose(); throw; }
        }
        internal bool Enabled {
            get {
                string p=FilePath(Marker);
                return File.Exists(p) && new FileInfo(p).Length<64 && File.ReadAllText(p,Utf8)==Header;
            }
            set {
                string p=FilePath(Marker);
                if(File.Exists(p) && !Enabled) throw new IOException("已有同名文件，未修改。\r\n"+p);
                if(value==Enabled) return;
                if(!value) { File.Delete(p); return; }
                Directory.CreateDirectory(user);
                using(var f=new FileStream(p,FileMode.CreateNew,FileAccess.Write))
                using(var output=new StreamWriter(f,Utf8)) output.Write(Header);
            }
        }
        internal static bool Parse(string path,out int w,out int h) {
            w=h=0;
            if(String.IsNullOrEmpty(path) || path.Length>180 || !path.EndsWith(".png",StringComparison.Ordinal)) return false;
            if(Look.IsMatch(path)) {
                w=h=path.StartsWith("Portraits/",StringComparison.Ordinal)?768:512;
                return true;
            }
            var parts=path.Split('/');
            if(parts.Length!=3 || (parts[0]!="Images" && parts[0]!="World") || parts[2].Length<=4 ||
               parts[2].IndexOfAny(Path.GetInvalidFileNameChars())>=0) return false;
            string name=Path.GetFileNameWithoutExtension(parts[2]);
            if(name.Length==0 || name.Trim(' ','.')!=name || Reserved.IsMatch(name) ||
               name.StartsWith("ReArt.",StringComparison.OrdinalIgnoreCase)) return false;
            foreach(char ch in name)
                if(Char.IsControl(ch) || Char.GetUnicodeCategory(ch)==System.Globalization.UnicodeCategory.Format) return false;
            var m=Geometry.Match(parts[1]);
            if(!m.Success) return false;
            w=int.Parse(m.Groups[1].Value); h=int.Parse(m.Groups[2].Value);
            if(w>4096 || h>4096) return false;
            if(!m.Groups[4].Success) return true;
            if(parts[0]=="World" && !parts[1].EndsWith("-b0_0_0_0",StringComparison.Ordinal)) return false;
            return int.Parse(m.Groups[4].Value)<=w*100 && int.Parse(m.Groups[5].Value)<=h*100 &&
                int.Parse(m.Groups[6].Value)+int.Parse(m.Groups[8].Value)<=w*100 &&
                int.Parse(m.Groups[7].Value)+int.Parse(m.Groups[9].Value)<=h*100;
        }
        internal void Add(string path) {
            int w,h;
            if(rows.Count<Limit && Parse(path,out w,out h) && seen.Add(path)) rows.Add(path);
        }
        internal void Save() {
            if(saved>=rows.Count) return;
            string p=FilePath(Journal);
            Directory.CreateDirectory(user);
            bool append=File.Exists(p);
            using(var file=append?OpenBook(p,FileAccess.ReadWrite):new FileStream(p,FileMode.CreateNew,FileAccess.Write))
            using(var writer=new StreamWriter(file,Utf8)) {
                if(!append) writer.Write(Header+"\n");
                else {
                    file.Seek(-1,SeekOrigin.End);
                    if(file.ReadByte()!=10) throw new InvalidDataException("发现记录末尾不完整。");
                }
                for(int i=append?saved:0;i<rows.Count;i++) writer.Write(rows[i]+"\n");
            }
            saved=rows.Count;
        }
    }
}
