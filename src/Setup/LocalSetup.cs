// Offline installer. Never trusts target paths, hashes or a file list from a receipt.
// Only the two exact archives and the embedded build manifest define an install.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;

namespace GuildRepaint {
    static partial class LocalSetup {
        internal static bool English;
        internal static string T(string zh,string en) { return English?en:zh; }
        internal const string GameExe="Our Adventuring Guild.exe";
        internal const string Receipt=".reart-local-install";
        internal const string Prefix="BepInEx/plugins/ReArt/";
        // The game's own SteamManager uses this App ID. Keep the local test
        // copy identifiable without changing Steam, the library or its login.
        internal const string AppFile="steam_appid.txt";
        static readonly byte[] LocalId=Encoding.ASCII.GetBytes("2026000\r\n");
        static readonly Part IdPart=new Part{Name=AppFile,Hash=Hash(new MemoryStream(LocalId)),Size=LocalId.Length};
        const string Data="Our Adventuring Guild_Data/";
        const string Bundles=Data+"StreamingAssets/aa/StandaloneWindows64";
        static readonly string[] meta;
        internal static string Version { get { return meta[0]; } }
        static readonly List<Part> parts=new List<Part>();
        static readonly HashSet<string> known=new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        sealed class Part {
            internal string Name,Hash;
            internal bool Loader;
            internal long Size;
        }

        static LocalSetup() {
            using(var reader=new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("Release"))) {
                meta=reader.ReadLine().Split('\t');
                if(meta.Length!=9 || Path.GetFileName(meta[1])!=meta[1] || Path.GetFileName(meta[3])!=meta[3])
                    throw new InvalidDataException(LocalSetup.T("安装包清单不完整","Incomplete package manifest."));
                string line;
                while((line=reader.ReadLine())!=null) {
                    string[] f=line.Split('\t');
                    var entry=new Part { Name=f[0],Hash=f[1],Size=long.Parse(f[2]),Loader=!f[0].StartsWith(Prefix,StringComparison.Ordinal) };
                    if(!known.Add(entry.Name) || entry.Size<1 || entry.Hash.Length!=64 ||
                       entry.Name.StartsWith(Prefix+"Packs/User/",StringComparison.OrdinalIgnoreCase) ||
                       entry.Name.StartsWith(Prefix+"Packs/History/",StringComparison.OrdinalIgnoreCase) ||
                       (entry.Loader && entry.Name!="winhttp.dll" && entry.Name!="doorstop_config.ini" &&
                        entry.Name!=".doorstop_version" && !entry.Name.StartsWith("BepInEx/core/",StringComparison.Ordinal)))
                        throw new InvalidDataException(LocalSetup.T("安装项目无效","Invalid package entry."));
                    parts.Add(entry);
                }
            }
            if(parts.Count==0 || !known.Contains(Prefix+"ReArt.dll") || parts.Last().Name!="winhttp.dll")
                throw new InvalidDataException(LocalSetup.T("缺少模组或加载器","Missing mod or loader."));
        }
        [STAThread] static void Main() {
            English=System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName!="zh";
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new SetupWindow());
        }

        static string Hash(Stream stream) {
            using(var sha=SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
        }
        static void Verify(string file,string sha) {
            using(var stream=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.Read,131072,FileOptions.SequentialScan))
                if(Hash(stream)!=sha) throw new InvalidDataException(LocalSetup.T("文件内容不同，已保留原文件。\r\n","File differs. The existing file was kept.\r\n")+file);
        }
        static void CheckLink(string path) {
            try {
                if((File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)
                    throw new InvalidDataException(LocalSetup.T("请改用没有链接或联接点的独立目录。\r\n","Use a normal local directory without links or junctions.\r\n")+path);
            } catch(FileNotFoundException) {} catch(DirectoryNotFoundException) {}
        }
        internal static string PathIn(string root,string name) {
            string p=root;
            foreach(var bit in name.Split('/')) {
                if(bit.Length==0 || bit.TrimEnd(' ','.')!=bit || bit.IndexOfAny(Path.GetInvalidFileNameChars())>=0)
                    throw new InvalidDataException(LocalSetup.T("无效的相对路径。","Invalid relative path."));
                p=Path.Combine(p,bit);
                CheckLink(p);
            }
            if(p.Length>=255 || !Path.GetFullPath(p).StartsWith(root+"\\",StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException(LocalSetup.T("路径过长或不在所选副本中，请使用较短的独立目录。\r\n","Path too long or outside the selected game. Choose a shorter folder path.\r\n")+p);
            return p;
        }
        static string DirectoryRoot(string path,bool source=false) {
            if(String.IsNullOrWhiteSpace(path) || !Path.IsPathRooted(path)) throw new ArgumentException(LocalSetup.T("请选择独立游戏副本。","Select a separate game copy."));
            string root=Path.GetFullPath(path).TrimEnd('\\');
            if(root.Length<4 || root.StartsWith(@"\\") || !Directory.Exists(root))
                throw new DirectoryNotFoundException(LocalSetup.T("请选择本地磁盘上的独立游戏副本。","Choose a copy on a local drive."));
            for(var dir=new DirectoryInfo(root);dir!=null;dir=dir.Parent) {
                CheckLink(dir.FullName);
                if(!source && (dir.Name.Equals("steamapps",StringComparison.OrdinalIgnoreCase) ||
                   File.Exists(Path.Combine(dir.FullName,"appmanifest_2026000.acf"))))
                    throw new IOException(LocalSetup.T("这里是 Steam 游戏库。可用“新建副本”读取原游戏，再选择库外的文件夹保存。","This is a Steam library. Use New copy to copy the clean installation outside the library."));
            }
            return root;
        }
        static string GameRoot(string path) {
            var root=DirectoryRoot(path);
            if(!File.Exists(PathIn(root,GameExe))) throw new FileNotFoundException(LocalSetup.T("未找到 ","Missing file — ")+GameExe);
            return root;
        }
        static void CheckStock(string path,string expected) {
            try { Verify(path,expected); }
            catch(InvalidDataException) {
                throw new InvalidDataException(LocalSetup.T("游戏版本不同或资源已被旧模组修改。请选择本版支持的干净游戏副本。\r\n","Incompatible game build or modified files. Select a clean copy of the supported build.\r\n")+path);
            }
        }
        static void CheckGame(string root) {
            CheckStock(PathIn(root,GameExe),meta[8]);
            CheckStock(PathIn(root,Data+"Managed/Assembly-CSharp.dll"),meta[5]);
            var dir=PathIn(root,Bundles);
            foreach(var prefix in new[]{"defaultlocalgroup","dlc_package"}) {
                var found=Directory.GetFiles(dir,prefix+"_assets_all*.bundle",SearchOption.TopDirectoryOnly);
                if(found.Length==0 && prefix=="dlc_package") continue;
                if(found.Length!=1) throw new InvalidDataException(LocalSetup.T("资源包缺失或有多个版本。请先准备原版副本。","Missing or ambiguous asset bundle. Use a clean game copy."));
                CheckStock(PathIn(root,Bundles+"/"+Path.GetFileName(found[0])),prefix=="dlc_package"?meta[7]:meta[6]);
            }
        }

        static void CheckIdle() {
            foreach(string name in new[]{Path.GetFileNameWithoutExtension(GameExe),"GuildRepaint"}) {
                var matches=Process.GetProcessesByName(name);
                foreach(var process in matches) process.Dispose();
                if(matches.Length!=0) throw new IOException(LocalSetup.T("请先退出游戏和美术替换器。","Close the game and the art editor before continuing."));
            }
        }
        static ZipArchive Open(int index) {
            string path=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,meta[index]);
            if(!File.Exists(path))throw new FileNotFoundException(T("请解压最外层文件，保留两个 ZIP 原名并放在安装器旁。","Extract the outer ZIP. Keep both inner ZIPs next to setup under their original names.")+"\r\n"+meta[index]);
            var file=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read);
            try {
                if(Hash(file)!=meta[index+1]) throw new InvalidDataException(LocalSetup.T("压缩包校验失败，请使用与安装器同一版的文件。\r\n","Archive verification failed. Keep the matching archives next to this installer.\r\n")+path);
                file.Position=0;
                return new ZipArchive(file,ZipArchiveMode.Read,false);
            } catch { file.Dispose(); throw; }
        }
        static string Stamp(bool loader,bool localId) {
            return "ReArt "+Version+"\n"+meta[2]+"\n"+meta[4]+"\n"+(loader?"own":"shared")+"\n"+
                (localId?"local-id":"existing-id")+"\n";
        }
        static bool OwnsLoader(string receipt,out bool localId) {
            string value=File.ReadAllText(receipt,Encoding.ASCII);
            localId=value.EndsWith("\nlocal-id\n",StringComparison.Ordinal);
            if(value==Stamp(true,localId)) return true;
            if(value==Stamp(false,localId)) return false;
            throw new InvalidDataException(LocalSetup.T("安装记录与本版不符。请用原安装器卸载，保留已有文件。","This copy was installed with another release. Uninstall with its original setup first."));
        }
        static bool NeedLocalId(string root,bool installed) {
            string path=PathIn(root,AppFile);
            if(Directory.Exists(path)) throw new IOException(LocalSetup.T("启动标识位置已有目录。\r\n","A directory occupies the Steam ID file path.\r\n")+path);
            if(!File.Exists(path)) {
                if(installed) throw new FileNotFoundException(LocalSetup.T("副本缺少 Steam 应用标识。\r\n","Missing Steam ID in the selected game copy.\r\n")+path);
                return true;
            }
            if(new FileInfo(path).Length>32 ||
               !new[]{"2026000","2026000\n","2026000\r\n"}.Contains(Encoding.ASCII.GetString(File.ReadAllBytes(path))))
                throw new InvalidDataException(LocalSetup.T("已有启动标识与游戏不符，不会覆盖。\r\n","The existing Steam ID does not match. It was not overwritten.\r\n")+path);
            return false;
        }
        static bool Shared(string root,string sub) {
            string dir=PathIn(root,sub);
            if(!Directory.Exists(dir)) return false;
            foreach(var file in Directory.EnumerateFileSystemEntries(dir)) {
                string name=sub+"/"+Path.GetFileName(file);
                CheckLink(file);
                if(Directory.Exists(file)) {
                    if(Shared(root,name)) return true;
                } else if(file.EndsWith(".dll",StringComparison.OrdinalIgnoreCase) && !known.Contains(name)) return true;
            }
            return false;
        }
        static bool CheckTargets(string root,bool installed,bool owns,bool remove,Action<int,string> report) {
            int index=0,loaders=0;
            foreach(var part in parts) {
                if(index++%100==0) report(20+index*19/parts.Count,LocalSetup.T("正在核对已安装文件和目标位置…","Checking installed files and destination…"));
                if(remove && part.Loader && !owns) continue;
                string path=PathIn(root,part.Name);
                if(Directory.Exists(path)) throw new IOException(LocalSetup.T("文件位置已有目录。\r\n","A directory occupies this file path.\r\n")+path);
                if(!File.Exists(path)) {
                    if(installed && !remove) throw new FileNotFoundException(LocalSetup.T("缺少已安装文件。可使用原安装器卸载后重新安装。\r\n","Missing installed file. Use the original installer to uninstall, then reinstall.\r\n")+path);
                    continue;
                }
                if(!installed && !part.Loader) throw new IOException(LocalSetup.T("目标文件已存在，不会覆盖。\r\n","Destination already exists. No overwrite.\r\n")+path);
                Verify(path,part.Hash);
                if(part.Loader) loaders++;
            }
            if(!installed && loaders!=0 && loaders!=parts.Count(p=>p.Loader))
                throw new InvalidDataException(LocalSetup.T("现有加载器文件不完整，未改动游戏副本。","Existing loader is incomplete. The game copy was left unchanged."));
            return installed ? owns : loaders==0;
        }

        internal static string Run(string action,string path,Action<int,string> report) {
            if(action!="check" && action!="install" && action!="uninstall") throw new ArgumentException(LocalSetup.T("未知操作。","Unknown action."));
            using(var mutex=new Mutex(false,@"Local\ReArt.IndependentSetup")) {
                try {
                    if(!mutex.WaitOne(0)) throw new InvalidOperationException(LocalSetup.T("另一个安装程序正在运行。","Another setup is already running."));
                } catch(AbandonedMutexException) {}
                try { return Execute(action,GameRoot(path),report); }
                finally { mutex.ReleaseMutex(); }
            }
        }
        static string Execute(string action,string root,Action<int,string> report) {
            bool checking=action=="check",removing=action=="uninstall";
            if(!checking) CheckIdle();
            var receipt=PathIn(root,Receipt);
            bool installed=File.Exists(receipt);
            bool development=File.Exists(PathIn(root,".reart-doubao-02.json"));
            if(development && !checking) throw new IOException(LocalSetup.T("该副本已由开发部署工具管理，仅支持检查。","This developer-managed copy can only be checked."));
            if(installed && !checking && !removing) throw new IOException(LocalSetup.T("已有安装记录。升级请先用相应版本卸载，保留玩家图片和配置。","Already installed. To upgrade, uninstall with the matching setup. Your art and settings are kept."));
            if(!installed && removing) throw new IOException(LocalSetup.T("未找到本安装器的记录，已保留全部文件。","No matching install receipt. All files were kept."));
            report(3,LocalSetup.T("正在核对游戏版本与原版资源包…","Verifying the game build and original bundles…"));
            if(!removing) CheckGame(root);
            bool localId=false;
            bool owns=installed && OwnsLoader(receipt,out localId);
            if(!removing) localId=NeedLocalId(root,installed || development);
            else if(localId) {
                string path=PathIn(root,AppFile);
                localId=File.Exists(path) && new FileInfo(path).Length==LocalId.Length &&
                    File.ReadAllBytes(path).SequenceEqual(LocalId);
            }
            if(removing && owns && (Shared(root,"BepInEx/plugins") || Shared(root,"BepInEx/patchers"))) owns=false;
            owns=CheckTargets(root,installed || development,owns,removing,report);
            if(removing) {
                CheckIdle();
                Change(root,receipt,false,owns,localId,null,null,report);
                return LocalSetup.T("已卸载 ReArt。","GuildRepaint uninstalled. ")+(owns?LocalSetup.T("已移除本版安装的加载器。","Removed the loader installed with this version."):LocalSetup.T("已保留共享加载器。","Kept the shared loader."))+LocalSetup.T("\r\n玩家图片、历史备份和配置均已保留。","\r\nYour images, backups and configuration were kept.");
            }
            report(40,LocalSetup.T("正在校验模组和加载器压缩包…","Checking the mod and loader archives…"));
            using(var mod=Open(1))
            using(var loader=Open(3)) {
                if(checking) return installed || development ?
                    LocalSetup.T("已通过检查。核对了 ","Check passed. Verified ")+parts.Count+LocalSetup.T(" 个文件。"," files. ")+(development?LocalSetup.T("该副本由开发部署工具管理。","This is a developer-managed copy."):"") :
                    LocalSetup.T("副本与安装包匹配，可以安装。","Ready to install. ")+(owns?LocalSetup.T("将安装随附的 BepInEx 加载器。","Setup will install the included BepInEx loader. "):LocalSetup.T("将沿用已核验的 BepInEx 加载器。","Setup will reuse the verified BepInEx loader. "))+
                    (localId?LocalSetup.T("将为独立副本创建 steam_appid.txt。","The copy will get a steam_appid.txt file."):LocalSetup.T("将保留副本已有的 Steam 应用标识。","The existing Steam ID will be kept."));
                Change(root,receipt,true,owns,localId,mod,loader,report);
                return LocalSetup.T("已安装 ReArt ","Installed GuildRepaint ")+Version+LocalSetup.T("。请从独立副本启动游戏。\r\n替换器位于 ",". Launch the game from your copy.\r\nArt editor location — ")+Path.Combine(root,@"BepInEx\plugins\ReArt\GuildRepaint.exe");
            }
        }

        // Stage on the destination volume. Rename only after every staged byte
        // was verified. Install the loader last and withdraw it first on removal.
        static void Change(string root,string receipt,bool install,bool owns,bool localId,ZipArchive mod,
                           ZipArchive loader,Action<int,string> report) {
            var list=parts.Where(p=>owns || !p.Loader).ToList();
            if(localId) list.Insert(0,IdPart);
            if(!install) list.Reverse();
            string dir=PathIn(root,".reart-stage-"+Guid.NewGuid().ToString("N"));
            if(Directory.Exists(dir)) throw new IOException(LocalSetup.T("临时目录已存在。","Temporary folder already exists."));
            Directory.CreateDirectory(dir);
            var staged=new Dictionary<Part,string>();
            var moved=new Stack<Part>();
            bool written=false,clean=false;
            try {
                int i=0;
                foreach(var part in list) {
                    string temp=PathIn(dir,(i++).ToString());
                    staged.Add(part,temp);
                    if(!install) continue;
                    if(i%50==1) report(50+i*32/list.Count,LocalSetup.T("正在验证临时文件 ","Verifying staged files ")+i+" / "+list.Count);
                    if(part==IdPart) {
                        using(var dst=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                            dst.Write(LocalId,0,LocalId.Length);
                        Verify(temp,part.Hash);
                        continue;
                    }
                    var entry=(part.Loader?loader:mod).GetEntry(part.Name);
                    if(entry==null || entry.Length!=part.Size) throw new InvalidDataException(part.Name);
                    using(var src=entry.Open())
                    using(var dst=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                        src.CopyTo(dst);
                    Verify(temp,part.Hash);
                }
                CheckIdle();
                if(install) {
                    using(var receiptFile=new FileStream(receipt,FileMode.CreateNew,FileAccess.Write,FileShare.None)) {
                        written=true;
                        var bytes=Encoding.ASCII.GetBytes(Stamp(owns,localId));
                        receiptFile.Write(bytes,0,bytes.Length);
                        receiptFile.Flush(true);
                    }
                }
                i=0;
                foreach(var part in list) {
                    if(i++%50==0) report((install?82:42)+i*(install?17:57)/list.Count,
                        (install?LocalSetup.T("正在安装 ","Installing "):LocalSetup.T("正在卸载 ","Uninstalling "))+i+" / "+list.Count);
                    string dest=PathIn(root,part.Name);
                    if(install) {
                        Directory.CreateDirectory(Path.GetDirectoryName(dest));
                        File.Move(staged[part],dest);
                    } else {
                        if(!File.Exists(dest)) continue;
                        File.Move(dest,staged[part]);
                    }
                    moved.Push(part);
                    if(!install) Verify(staged[part],part.Hash);
                }
                if(!install) File.Delete(receipt);
                clean=true;
            } catch(Exception cause) {
                try {
                    while(moved.Count!=0) {
                        var part=moved.Pop();
                        string dest=PathIn(root,part.Name);
                        if(install) {
                            Verify(dest,part.Hash);
                            File.Move(dest,staged[part]);
                        } else File.Move(staged[part],dest);
                    }
                    if(written) File.Delete(receipt);
                    clean=true;
                } catch(Exception rollback) {
                    throw new IOException(LocalSetup.T("未能完成回退。已保留临时目录。\r\n","Rollback was incomplete. The staging directory was kept.\r\n")+dir+"\r\n"+cause.Message+"\r\n"+rollback.Message,rollback);
                }
                throw;
            } finally {
                if(clean) {
                    CheckLink(dir);
                    foreach(var temp in staged.Values) if(File.Exists(temp)) File.Delete(temp);
                    Directory.Delete(dir,false);
                }
            }
        }
    }
}
