// Dedicated one-way copy from the player's installed game. Only pinned game
// files, never plugins, configuration, personal images, saves or other extras.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;

namespace GuildRepaint {
    static partial class LocalSetup {
        internal const string CopyName="ReArt-Game";
        static IEnumerable<Part> OriginalFiles() {
            using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("GameFiles"))
            using(var reader=new StreamReader(stream)) {
                var knownNames=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                string line;
                while((line=reader.ReadLine())!=null) {
                    var f=line.Split('\t');
                    if(f.Length!=3 || !knownNames.Add(f[0]) || f[1].Length!=64 ||
                       !(f[0]==GameExe || f[0]=="UnityPlayer.dll" || f[0]=="UnityCrashHandler64.exe" ||
                         f[0].StartsWith(Data,StringComparison.Ordinal) ||
                         f[0].StartsWith("MonoBleedingEdge/",StringComparison.Ordinal)))
                        throw new InvalidDataException(LocalSetup.T("游戏副本清单无效。","Invalid game copy manifest."));
                    yield return new Part{Name=f[0],Hash=f[1],Size=long.Parse(f[2])};
                }
                if(!knownNames.Contains(GameExe)) throw new InvalidDataException(LocalSetup.T("游戏副本清单不完整。","Incomplete game copy manifest."));
            }
        }
        internal static string CreateCopy(string from,string parent,Action<int,string> report) {
            CheckIdle();
            var source=DirectoryRoot(from,true);
            parent=DirectoryRoot(parent);
            var target=PathIn(parent,CopyName);
            if(Directory.Exists(target) || File.Exists(target))
                throw new IOException(LocalSetup.T("副本目录已存在，未覆盖。请选其他位置或直接选择已有副本。\r\n","A copy already exists. Choose a different destination or use Select copy.\r\n")+target);
            if((target+"\\").StartsWith(source+"\\",StringComparison.OrdinalIgnoreCase))
                throw new IOException(LocalSetup.T("请选择原游戏目录之外的位置。","Select a folder outside the original game directory."));
            report(1,LocalSetup.T("正在核对原游戏和资源包…","Checking original game files…"));
            CheckGame(source);
            var stage=PathIn(parent,".ra-"+Guid.NewGuid().ToString("N").Substring(0,12));
            if(Directory.Exists(stage) || File.Exists(stage)) throw new IOException(LocalSetup.T("临时目录已存在。","Temporary folder already exists."));
            var list=new List<Part>();
            long total=0;
            foreach(var entry in OriginalFiles()) {
                var file=PathIn(source,entry.Name);
                if(entry.Name.StartsWith(Bundles+"/dlc_package_assets_all",StringComparison.Ordinal) &&
                   !File.Exists(file)) continue;
                if(!File.Exists(file) || new FileInfo(file).Length!=entry.Size)
                    throw new InvalidDataException(LocalSetup.T("原游戏文件缺失或版本不同。\r\n","A required file is missing or has a different version.\r\n")+entry.Name);
                PathIn(stage,entry.Name);
                list.Add(entry);
                total+=entry.Size;
            }
            var drive=new DriveInfo(Path.GetPathRoot(parent));
            if(drive.AvailableFreeSpace<total+1073741824L)
                throw new IOException(LocalSetup.T("磁盘空间不足。建议为游戏副本、模组和临时文件预留 6 GB。","Not enough disk space. Allow at least 6 GB for the game copy, mod and temporary files."));
            var made=new List<string>();
            var dirs=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            Action<string> ensure=dir=>{
                for(string d=dir;d!=stage;d=Path.GetDirectoryName(d)) {
                    if(!d.StartsWith(stage+"\\",StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException(LocalSetup.T("无效的副本目录。","Invalid game copy directory."));
                    dirs.Add(d);
                }
                Directory.CreateDirectory(dir);
            };
            Directory.CreateDirectory(stage);
            try {
                int last=0;
                long copied=0;
                byte[] block=new byte[1024*1024];
                foreach(var entry in list) {
                    string src=PathIn(source,entry.Name), dst=PathIn(stage,entry.Name);
                    ensure(Path.GetDirectoryName(dst));
                    using(var input=new FileStream(src,FileMode.Open,FileAccess.Read,FileShare.Read))
                    using(var output=new FileStream(dst,FileMode.CreateNew,FileAccess.Write,FileShare.None)) {
                        made.Add(entry.Name);
                        int count;
                        while((count=input.Read(block,0,block.Length))>0) {
                            output.Write(block,0,count);
                            copied+=count;
                            int next=4+(int)(copied*92/total);
                            if(next>last) {
                                last=next;
                                report(next,LocalSetup.T("正在建立独立副本   ","Copying original files   ")+(copied/1048576)+" / "+(total/1048576)+" MiB");
                            }
                        }
                    }
                    CheckStock(dst,entry.Hash);
                }
                foreach(var sub in new[]{"CustomPartyBackgrounds","CustomPartyEmblems","CustomPortraits","CustomTranslation"})
                    ensure(PathIn(stage,Data+sub));
                report(98,LocalSetup.T("正在完成副本检查…","Verifying the new copy…"));
                CheckLink(stage);
                DirectoryRoot(parent);
                Directory.Move(stage,target);
                return target;
            } catch {
                // Never recursively remove a directory. Only remove files created above.
                DirectoryRoot(parent);
                CheckLink(stage);
                foreach(var name in made) File.Delete(PathIn(stage,name));
                foreach(var dir in dirs.OrderByDescending(d=>d.Length)) {
                    string rel=dir.Substring(stage.Length+1).Replace('\\','/');
                    string path=PathIn(stage,rel);
                    if(Directory.Exists(path)) Directory.Delete(path,false);
                }
                Directory.Delete(stage,false);
                throw;
            }
        }
    }
}
