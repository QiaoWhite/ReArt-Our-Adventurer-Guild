using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Windows.Forms;

namespace GuildRepaint {
    static class EditorText {
        internal static bool English;
        internal static string T(string zh,string en) {return English?en:zh;}
        internal static string Category(string key) {
            if(!English)return key;
            const string prefix="新发现 · ";
            if(key.StartsWith(prefix,StringComparison.Ordinal))return "Discovered · "+Category(key.Substring(prefix.Length));
            switch(key) {
                case "事件":return "Events";
                case "加载图":return "Loading";
                case "剧情":return "Story";
                case "场景":return "Scenes";
                case "派遣卡":return "Assignments";
                case "界面主题":return "UI theme";
                case "物品图标":return "Items";
                case "技能与状态":return "Skills / status";
                case "界面":return "UI";
                case "职业单图":return "Class image";
                case "标题整人":return "Title figure";
                case "标题人物":return "Title layers";
                case "职业插画":return "Class art";
                case "战场地形":return "Terrain";
                case "场景补全":return "World art";
                case "分层组件":return "Parts";
                case "分层表情":return "Expressions";
                case "战棋分层组件":return "Battle parts";
                case "战棋分层表情":return "Battle moods";
                case "职业服装":return "Outfits";
                case "固定胸像":return "Portraits";
                case "战棋服装":return "Battle outfits";
                case "战棋专用":return "Battle heads";
                case "共用头部":return "Shared heads";
                case "战棋表情":return "Battle faces";
                case "战棋":return "Battle";
                case "头像":return "Portrait";
                default:return key;
            }
        }
    }

    sealed class Slot {
        public readonly string File,Group,Note,Asset,Basis,Hash;
        public readonly int W,H,Width,Height;
        public readonly bool Fixed;
        public bool Scenery { get { return File.StartsWith("Scenery/",StringComparison.Ordinal); } }
        public bool World { get { return File.StartsWith("World/",StringComparison.Ordinal); } }
        public bool Native { get { return Asset.Length==0 && (Basis=="native-alpha" || Basis=="native-flat"); } }
        public bool Body { get { return File.StartsWith("Bodies/",StringComparison.Ordinal); } }
        public bool WholeTitle { get { return File.StartsWith("TitleArt/",StringComparison.Ordinal); } }
        public bool Title { get { return File.StartsWith("Title/",StringComparison.Ordinal); } }
        public bool ClassArt { get { return File.StartsWith("Classes/",StringComparison.Ordinal) || Group=="职业单图"; } }
        public Slot(string row) {
            string[] fields=row.Split('\t');
            if(fields.Length!=11) throw new InvalidDataException(EditorText.T("位置表格式错误","Invalid slot table."));
            File=fields[0]; Group=fields[1]; W=int.Parse(fields[2]); H=int.Parse(fields[3]);
            Asset=fields[6]; Basis=fields[7]; Width=int.Parse(fields[8]); Height=int.Parse(fields[9]); Hash=fields[10];
            Fixed=fields[4]=="fixed"; Note=fields[5].Trim();
            if(!File.EndsWith(".png") || File.Split('/').Any(p=>p.Length==0 || p=="." || p==".." ||
                p.IndexOfAny(Path.GetInvalidFileNameChars())>=0 || p.TrimEnd(' ','.')!=p))
                throw new InvalidDataException(EditorText.T("无效的替换位置","Invalid image slot."));
        }
        public string Description() {
            if(!EditorText.English || Basis=="observed")return Note;
            if(Body)return "Keep the entire sheet and all sprite positions. Preserve the original alpha for every cut.";
            if(WholeTitle)return "One transparent character on a 16:9 canvas. Whole artwork overrides the animated layers.";
            if(Title)return "Use a complete set of matching layers. Keep the original alpha and pivot.";
            if(ClassArt)return "Opaque class illustration. Large and small views use the same image.";
            if(Native)return "Player override only. No bundled template. Respect this slot's dimensions and transparency.";
            if(Scenery || World)return "Preserve the canvas, silhouette and anchor. Shared sprites change wherever they occur.";
            if(File.StartsWith("Tactics/"))return "Keep the original pose, head position and transparency. Match expressions to the same character.";
            return "Use the filename to identify this slot. Export the built-in template when available. A shared slot affects every use.";
        }
        public override string ToString() {
            if(EditorText.English)return EditorText.Category(Group)+"    "+File;
            if(Title || WholeTitle || Body) return Group+"    "+Note.Split('｜')[0];
            if(ClassArt) return Group+"    "+Note.Split('·')[0].Trim()+" / "+Path.GetFileNameWithoutExtension(File);
            return Group+"    "+(Scenery?File.Split('/')[1]+" / ":"")+Path.GetFileNameWithoutExtension(File);
        }
        public static List<Slot> Read() {
            using(var reader=new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("Slots"),Encoding.UTF8)) {
                string row;
                var all=new List<Slot>();
                while((row=reader.ReadLine())!=null) all.Add(new Slot(row));
                return all;
            }
        }
        internal static int AppendDiscovered(List<Slot> all,DiscoveredSlots book) {
            var paths=new HashSet<string>(all.Select(s=>s.File),StringComparer.OrdinalIgnoreCase);
            var known=new HashSet<string>(all.Where(s=>!s.File.StartsWith("Images/"))
                .Select(s=>s.W+"x"+s.H+"/"+Path.GetFileName(s.File)),StringComparer.OrdinalIgnoreCase);
            int initial=all.Count;
            foreach(string key in book.All) {
                int w,h;
                if(!DiscoveredSlots.Parse(key,out w,out h) || !paths.Add(key)) continue;
                bool image=key.StartsWith("Images/"),head=key.StartsWith("BattleHeads/"),world=key.StartsWith("World/");
                if(image && known.Contains(w+"x"+h+"/"+Path.GetFileName(key))) continue;
                string group="新发现 · "+(image?"界面":world?"场景":head?"战棋":"头像");
                string note=world?EditorText.T("静态场景散图，需开启 Scenes。按完整画布放图，保留原有透明区与落点。同名、同尺寸、同锚点的同类物件会一起变化。","Static scene asset. Enable Scenes, preserve the canvas and anchor. Shared matches change together."):
                    image?EditorText.T("游戏中见过的界面图。同名且画布、边框和锚点相同的图片一起生效。","A discovered UI image. Exact matches for name, dimensions, border and pivot change together."):
                    (key.Contains("/FEMALE-")?EditorText.T("女","F"):EditorText.T("男","M"))+EditorText.T(" · 发色 #"," · hair #")+Path.GetFileName(key).Split('-')[1]+
                    EditorText.T(" · 对应同一套职业与外观，保持透明背景。"," · Match this class and appearance. Keep a transparent background.")+(head?EditorText.T("参考共用头部，原点约 (220,282)。","Follow the shared head template. Approximate origin (220,282)."):EditorText.T("参考固定胸像的留白。","Preserve the portrait margins."));
                all.Add(new Slot(String.Join("\t",new[]{key,group,w.ToString(),h.ToString(),image?"ratio":"fixed",note,
                    "","observed","0","0",""})));
            }
            return all.Count-initial;
        }
    }

    // Writes accept only embedded slots or validated discovered PNG destinations.
    sealed class Storage {
        readonly string root;
        public Storage(string dir) { root=Path.GetFullPath(dir).TrimEnd('\\'); }
        public string Local(string relative) {
            string full=Path.GetFullPath(Path.Combine(root,relative));
            if(!full.StartsWith(root+"\\",StringComparison.OrdinalIgnoreCase)) throw new IOException(EditorText.T("目标路径越界","Target is outside the art folder."));
            for(string p=full;p!=root;p=Path.GetDirectoryName(p)) {
                if(p==null) throw new IOException(EditorText.T("目标路径无效","Invalid destination."));
                try {
                    if((File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0) throw new IOException(EditorText.T("不支持重定向目录或链接","Redirection and folder links are unsupported."));
                } catch(FileNotFoundException) {} catch(DirectoryNotFoundException) {}
            }
            return full;
        }
        public string Target(Slot slot) { return Local("Packs/User/"+slot.File); }
        string History(Slot slot) { return Local("Packs/History/"+slot.File+".bak"); }
        public bool CanUndo(Slot s) { return File.Exists(History(s)) || File.Exists(Target(s)); }
        static int BigEndian(byte[] b,int n) {
            return (b[n]<<24)|(b[n+1]<<16)|(b[n+2]<<8)|b[n+3];
        }
        internal static byte[] AlphaPlane(Bitmap bitmap) {
            int w=bitmap.Width,h=bitmap.Height;
            if(w<1 || h<1 || w>4096 || h>4096) throw new ArgumentOutOfRangeException("bitmap");
            var plane=new byte[checked(w*h)];
            var row=new byte[4*w];
            var data=bitmap.LockBits(new Rectangle(0,0,w,h),ImageLockMode.ReadOnly,PixelFormat.Format32bppArgb);
            try {
                // Scan0 is the first logical row, including for a negative stride.
                if(Math.Abs((long)data.Stride)<row.Length) throw new InvalidDataException(EditorText.T("PNG 行宽异常","Unexpected PNG stride."));
                for(int y=0;y<h;y++) {
                    Marshal.Copy(IntPtr.Add(data.Scan0,checked(y*data.Stride)),row,0,row.Length);
                    for(int x=0;x<w;x++) plane[y*w+x]=row[x*4+3];
                }
            } finally { bitmap.UnlockBits(data); }
            return plane;
        }
        public static Bitmap Validate(Slot s,byte[] bytes) {
            if(bytes.Length<33 || bytes.Length>(s.Scenery?15:s.World || s.Body?32:s.Fixed?8:32)*1024*1024 ||
               BitConverter.ToUInt64(bytes,0)!=0x0a1a0a0d474e5089UL || BigEndian(bytes,8)!=13 ||
               BigEndian(bytes,12)!=0x49484452) throw new InvalidDataException(EditorText.T("PNG 文件无效或过大","Invalid or oversized PNG."));
            int w=BigEndian(bytes,16),h=BigEndian(bytes,20);
            if(s.WholeTitle) ReArt.VisualRegistry.CheckPortraitHeader(bytes,out w,out h);
            if((s.Title || s.Body) && (bytes[24]!=8 || bytes[25]!=6)) throw new InvalidDataException(EditorText.T("动画分层需要 8 位 RGBA 透明 PNG。","Animated layers require 8-bit RGBA PNGs."));
            if(w<1 || h<1 || (w>4096 && !s.Scenery) || h>4096 ||
                (s.Fixed?(w!=s.W || h!=s.H):Math.Abs((double)w*s.H/(h*(double)s.W)-1)>.002))
                throw new InvalidDataException(EditorText.T("图片尺寸或比例与选中位置不符","The size or aspect ratio does not match this slot."));
            using(var stream=new MemoryStream(bytes))
            using(var im=Image.FromStream(stream,false,true)) {
                if(im.Width!=w || im.Height!=h) throw new InvalidDataException(EditorText.T("PNG 解码失败","PNG decode failed."));
                var result=new Bitmap(im);
                if(s.Title || s.WholeTitle || s.ClassArt || s.Body) {
                    try {
                        var alpha=AlphaPlane(result);
                        if(s.WholeTitle) ReArt.VisualRegistry.CheckPortraitAlpha(alpha);
                        if((s.Title || s.Body) && ReArt.VisualRegistry.AlphaHash(alpha)!=s.Hash)
                            throw new InvalidDataException(EditorText.T("透明轮廓与原动画层不符，请保留本层原始 Alpha。","Keep the original alpha channel for this layer."));
                        if(s.ClassArt && Array.Exists(alpha,a=>a!=255))
                            throw new InvalidDataException(EditorText.T("职业插画必须铺满画面，不能含透明像素。","Class illustrations must be fully opaque."));
                        return result;
                    } catch { result.Dispose(); throw; }
                }
                if(s.Native || (s.Fixed && !s.Scenery)) {
                    int clear=0,paint=0;
                    for(int y=0;y<h;y+=3) for(int x=0;x<w;x+=3) {
                        if(result.GetPixel(x,y).A<64) clear++; else paint++;
                    }
                    if(s.Basis=="native-flat" && clear>0) {
                        result.Dispose();
                        throw new InvalidDataException(EditorText.T("此插图需要不透明背景。","This slot needs an opaque background."));
                    }
                    if((clear==0 && s.Basis!="native-flat" && !s.World) || paint==0 || (s.Group.EndsWith("分层组件") && clear*9<paint)) {
                        result.Dispose();
                        throw new InvalidDataException(EditorText.T("此位置需要有内容、带透明背景的 PNG","Use a non-empty PNG with a transparent background."));
                    }
                }
                return result;
            }
        }
        public static byte[] ReadFile(string path) {
            if(new FileInfo(path).Length>33554432) throw new InvalidDataException(EditorText.T("文件超过 32 MiB","File exceeds 32 MiB."));
            return File.ReadAllBytes(path);
        }
        public Bitmap TitleReference(Slot s) {
            if(!s.WholeTitle) return null;
            var path=Local("Packs/Doubao/TitleCast/"+Path.GetFileName(s.File));
            if(!File.Exists(path)) return null;
            using(var data=new MemoryStream(ReadFile(path)))
            using(var source=Image.FromStream(data,false,true)) {
                if(source.Width!=1330 || source.Height!=1773) throw new InvalidDataException(EditorText.T("内置人物母稿尺寸错误。","Invalid dimensions in bundled title reference."));
                return new Bitmap(source);
            }
        }
        public bool HasTemplate(Slot s) {
            return s!=null && !s.Native && s.Basis!="observed" && (s.Asset.Length!=0 || File.Exists(Local(s.File)));
        }
        public byte[] Template(Slot s) {
            // Always use bundled artwork, even while the player is previewing a replacement.
            if(s.Native || s.Basis=="observed") throw new InvalidDataException(EditorText.T("该位置没有内置图。","No template for this slot."));
            if(s.Asset.Length==0) {
                var raw=ReadFile(Local(s.File));
                using(var img=Validate(s,raw)) if(img.Width==s.W && img.Height==s.H) return raw;
            }
            using(var original=s.Asset.Length==0?Validate(s,ReadFile(Local(s.File))):PackPreview.Read(this,s,true))
            using(var output=new MemoryStream()) {
                if(original.Width==s.W && original.Height==s.H)
                    original.Save(output,System.Drawing.Imaging.ImageFormat.Png);
                else using(var fitted=new Bitmap(original,s.W,s.H))
                    fitted.Save(output,System.Drawing.Imaging.ImageFormat.Png);
                var bytes=output.ToArray();
                using(var check=Validate(s,bytes)) {
                    if(check.Width!=s.W || check.Height!=s.H) throw new InvalidDataException(EditorText.T("模板尺寸错误","Invalid template dimensions."));
                }
                return bytes;
            }
        }
        // Reject a flattened matte on a cutout. New silhouettes are allowed.
        // Sample the same normalized positions even for scalable city layers.
        internal static void CheckMask(Bitmap template,Bitmap candidate) {
            int clear=0,paint=0,ink=0,empty=0;
            int dx=Math.Max(1,template.Width/160),dy=Math.Max(1,template.Height/160);
            for(int y=0;y<template.Height;y+=dy) for(int x=0;x<template.Width;x+=dx) {
                var a=template.GetPixel(x,y).A;
                var b=candidate.GetPixel(x*candidate.Width/template.Width,y*candidate.Height/template.Height).A;
                if(a<16) clear++;
                if(a>=64) paint++;
                if(b<16) empty++;
                if(b>=64) ink++;
            }
            if(paint>=32 && ink==0) throw new InvalidDataException(EditorText.T("画面为空，请检查 PNG 的透明通道。","Blank image. Check the PNG alpha channel."));
            if(clear>=32 && empty==0) throw new InvalidDataException(EditorText.T("内置图有透明区域。请去除不透明底色，保留透明背景。","Remove the solid background. The built-in template uses transparency."));
        }
        public Bitmap Candidate(Slot s,byte[] bytes) {
            var bitmap=Validate(s,bytes);
            try {
                bool layer=s.Asset.StartsWith("Scenery/",StringComparison.Ordinal);
                if((s.Scenery || layer) && HasTemplate(s)) {
                    using(var original=layer ? PackPreview.Read(this,s,true) : Validate(s,ReadFile(Local(s.File))))
                        CheckMask(original,bitmap);
                }
                return bitmap;
            } catch { bitmap.Dispose(); throw; }
        }
        public void Install(Slot s,byte[] bytes) {
            using(var checkedImage=Candidate(s,bytes)) {}
            var target=Target(s);
            var backup=History(s);
            Directory.CreateDirectory(Path.GetDirectoryName(target));
            Directory.CreateDirectory(Path.GetDirectoryName(backup));
            var temp=target+"."+Guid.NewGuid().ToString("N")+".tmp";
            using(var f=new FileStream(temp,FileMode.CreateNew)) f.Write(bytes,0,bytes.Length);
            try {
                if(File.Exists(target)) {
                    if(File.ReadAllBytes(target).SequenceEqual(bytes)) return;
                    if(File.Exists(backup)) Archive(backup);
                    File.Replace(temp,target,backup);
                } else File.Move(temp,target);
            } finally { if(File.Exists(temp)) File.Delete(temp); }
        }
        string Archive(string path) {
            string name=Local("Packs/History/"+Guid.NewGuid().ToString("N")+".png.bak");
            Directory.CreateDirectory(Path.GetDirectoryName(name));
            File.Move(path,name);
            return name;
        }
        public void Undo(Slot s) {
            var target=Target(s);
            var backup=History(s);
            if(File.Exists(backup)) {
                if(File.Exists(target)) File.Replace(backup,target,Local("Packs/History/"+Guid.NewGuid().ToString("N")+".png.bak"));
                else File.Move(backup,target);
            } else if(File.Exists(target)) Archive(target);
        }
    }

    sealed class Installer : Form {
        readonly List<Slot> slots=Slot.Read();
        readonly TextBox search=new TextBox(),location=new TextBox();
        readonly ComboBox groups=new ComboBox();
        readonly ListBox list=new ListBox();
        readonly Label info=new Label(),note=new Label(),count=new Label(),status=new Label();
        readonly PictureBox preview=new PictureBox();
        readonly Button choose=new Button(),apply=new Button(),undo=new Button(),export=new Button();
        readonly Storage storage=new Storage(AppDomain.CurrentDomain.BaseDirectory);
        readonly CheckBox only=new CheckBox {Text=EditorText.T("仅看自定义","Overrides only")};
        readonly CheckBox discover=new CheckBox {Text=EditorText.T("发现新位置","Discover slots")};
        readonly Button compare=new Button();
        readonly HashSet<Slot> overrides=new HashSet<Slot>();
        bool comparing;
        Image alternative;
        string currentStatus;
        byte[] pending;
        Slot Selected { get { return list.SelectedItem as Slot; } }
        static readonly Color ink=Color.FromArgb(35,49,64);
        static readonly Color teal=Color.FromArgb(23,103,96);
        internal bool ChangeLanguage {get;private set;}
        public Installer() {
            Text=EditorText.T("GuildRepaint  ·  美术替换器","GuildRepaint  ·  Art editor");
            Font=new Font("Microsoft YaHei UI",10);
            AutoScaleMode=AutoScaleMode.None;
            BackColor=Color.FromArgb(245,246,244);
            ForeColor=ink;
            ClientSize=new Size(944,648);
            StartPosition=FormStartPosition.CenterScreen;
            FormBorderStyle=FormBorderStyle.FixedSingle;
            MaximizeBox=false;
            var title=new Label {Text=EditorText.T("美术替换器","Art editor"),Font=new Font(Font.FontFamily,18,FontStyle.Bold)};
            Place(title,22,16,146,38);
            var language=new Button { Text=EditorText.English?"中文":"English",FlatStyle=FlatStyle.Flat,ForeColor=teal };
            Place(language,171,17,91,34);
            language.Click+=delegate {
                if(pending!=null && MessageBox.Show(this,EditorText.T("切换语言会放弃尚未应用的预览，是否继续？",
                        "Switch language and discard the unapplied preview?"),language.Text,MessageBoxButtons.OKCancel,
                        MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.OK)return;
                ChangeLanguage=true;
                Close();
            };
            Place(discover,276,18,124,30);
            string discoveryStatus=null;
            try {
                var book=new DiscoveredSlots(storage.Local("Packs/User"));
                Slot.AppendDiscovered(slots,book);
                discover.Checked=book.Enabled;
                bool changing=false;
                discover.CheckedChanged+=delegate {
                    if(changing) return;
                    try {
                        book.Enabled=discover.Checked;
                        status.Text=discover.Checked?EditorText.T("下次启动后进入目标画面，退出游戏并重开替换器，搜索“新发现”。","Open the scene in the game, quit and reopen the editor. Search for Discovered."):
                            EditorText.T("已关闭替换器的记录开关。原有记录与图片保留，配置中的 Discover 仍独立生效。","Discovery off. Existing data stays. The Discover config setting remains independent.");
                    } catch(Exception ex) {
                        changing=true;
                        discover.Checked=!discover.Checked;
                        changing=false;
                        status.Text=ex.Message;
                    }
                };
            } catch(Exception ex) { discover.Enabled=false; discoveryStatus=EditorText.T("未加载发现记录。","Discovery unavailable. ")+ex.Message; }
            Place(count,24,60,250,24);
            Place(only,276,56,124,28);
            only.CheckedChanged+=delegate {
                if(only.Checked) {
                    overrides.Clear();
                    foreach(var row in slots) {
                        try { if(File.Exists(storage.Target(row))) overrides.Add(row); }
                        catch(IOException) { }
                        catch(UnauthorizedAccessException) { }
                    }
                }
                Filter();
            };
            Place(groups,24,90,120,29);
            groups.DropDownStyle=ComboBoxStyle.DropDownList;
            groups.FormattingEnabled=true;
            groups.Format+=delegate(object sender,ListControlConvertEventArgs args){
                args.Value=EditorText.Category((string)args.ListItem);
            };
            groups.Items.Add(EditorText.T("全部分类","All categories"));
            groups.Items.AddRange(slots.Select(s=>s.Group).Distinct().OrderBy(x=>x).Cast<object>().ToArray());
            groups.SelectedIndex=0;
            Place(search,154,90,246,30);
            Place(list,24,130,376,452);
            list.IntegralHeight=false;
            list.BorderStyle=BorderStyle.FixedSingle;
            list.HorizontalScrollbar=true;
            list.ForeColor=ink;
            export.Text=EditorText.T("导出模板","Export PNG");
            export.FlatStyle=FlatStyle.Flat;
            export.BackColor=Color.White;
            export.ForeColor=teal;
            Place(export,810,18,110,34);
            export.Click+=delegate { Try(Export); };
            info.Font=new Font(Font.FontFamily,10,FontStyle.Bold);
            Place(info,422,23,382,32);
            location.ReadOnly=true;
            location.Multiline=true;
            location.BorderStyle=BorderStyle.None;
            location.BackColor=BackColor;
            Place(location,424,62,492,48);
            preview.BackColor=ink;
            preview.SizeMode=PictureBoxSizeMode.Zoom;
            Place(preview,424,114,496,270);
            Place(note,424,396,496,87);
            note.AutoEllipsis=true;
            info.AutoEllipsis=true;
            compare.Text=EditorText.T("对照内置图","View built-in");
            compare.BackColor=Color.White;
            compare.ForeColor=teal;
            compare.FlatStyle=FlatStyle.Flat;
            Place(compare,784,545,136,38);
            compare.Click+=delegate { Try(Compare); };
            SetButton(choose,EditorText.T("选择 PNG","Choose PNG"),424,148);
            SetButton(apply,EditorText.T("应用替换","Apply"),582,148);
            apply.BackColor=teal;
            apply.ForeColor=Color.White;
            SetButton(undo,EditorText.T("撤销 / 移除覆盖","Undo / Remove"),740,180);
            Place(status,424,542,350,58);
            var help=new Label {Text=EditorText.T("搜索中文名、文件名或控件名。仅修改本副本的用户覆盖，重启游戏后生效。","Search by filename, category or slot. Only this copy changes. Restart the game to see new art."),ForeColor=teal};
            Place(help,24,606,904,28);
            search.TextChanged+=delegate { Filter(); };
            groups.SelectedIndexChanged+=delegate { Filter(); };
            list.SelectedIndexChanged+=delegate { ShowSelection(); };
            choose.Click+=delegate { Try(Choose); };
            apply.Click+=delegate { Try(Apply); };
            undo.Click+=delegate { Try(Undo); };
            Filter();
            if(discoveryStatus!=null) status.Text=discoveryStatus;
        }
        void Place(Control c,int x,int y,int w,int h) {
            c.SetBounds(x,y,w,h);
            Controls.Add(c);
        }
        void SetButton(Button b,string text,int x,int w) {
            b.Text=text;
            b.FlatStyle=FlatStyle.Flat;
            b.BackColor=Color.White;
            Place(b,x,488,w,42);
        }
        void Try(Action action) {
            try { action(); } catch(Exception ex) {
                MessageBox.Show(this,ex.Message,EditorText.T("操作未完成","Could not complete"),MessageBoxButtons.OK,MessageBoxIcon.Warning);
            }
        }
        void Filter() {
            string word=search.Text.Trim();
            list.BeginUpdate();
            list.Items.Clear();
            foreach(var s in slots) {
                if(only.Checked && !overrides.Contains(s)) continue;
                if(groups.SelectedIndex!=0 && s.Group!=(string)groups.SelectedItem) continue;
                if((s.File+" "+s.Note+" "+s.Group+" "+EditorText.Category(s.Group)).IndexOf(word,StringComparison.OrdinalIgnoreCase)>=0) list.Items.Add(s);
            }
            count.Text=EditorText.T("替换位置    ","Slots    ")+list.Items.Count+" / "+slots.Count;
            list.EndUpdate();
            if(list.Items.Count>0) list.SelectedIndex=0;
            else ShowSelection();
        }
        void ResetImage(Image image) {
            var old=preview.Image;
            preview.Image=image;
            if(old!=null) old.Dispose();
            if(alternative!=null) alternative.Dispose();
            alternative=null;
            comparing=false;
            compare.Enabled=false;
            compare.Text=EditorText.T("对照内置图","View built-in");
        }
        void Compare() {
            if(!compare.Enabled || Selected==null || preview.Image==null) return;
            if(alternative==null) alternative=Storage.Validate(Selected,storage.Template(Selected));
            var current=preview.Image;
            preview.Image=alternative;
            alternative=current;
            if(!comparing) currentStatus=status.Text;
            comparing=!comparing;
            compare.Text=comparing?EditorText.T("返回替换图","View override"):EditorText.T("对照内置图","View built-in");
            status.Text=comparing?EditorText.T("正在查看内置图，未更改替换内容。","Viewing the built-in image. No changes made."):currentStatus;
            apply.Enabled=!comparing && pending!=null;
            undo.Enabled=!comparing && storage.CanUndo(Selected);
        }
        protected override void Dispose(bool disposing) {
            if(disposing) ResetImage(null);
            base.Dispose(disposing);
        }
        void ShowSelection() {
            var s=Selected;
            pending=null; apply.Enabled=undo.Enabled=false;
            choose.Enabled=s!=null;
            export.Enabled=false;
            ResetImage(null);
            location.Text=note.Text=info.Text=status.Text="";
            if(s==null) { info.Text=EditorText.T("没有匹配的位置","No matches"); return; }
            info.Text=EditorText.Category(s.Group)+"    "+s.W+" × "+s.H+(s.Title || s.Body?EditorText.T("   原轮廓 · 固定尺寸","   Original alpha · fixed"):s.ClassArt?EditorText.T("   等比例 · 不透明 PNG","   Ratio · opaque PNG"):s.Native?
                (s.Fixed?EditorText.T("   固定尺寸","   Fixed size"):EditorText.T("   等比例","   Ratio"))+(s.Basis=="native-flat"?EditorText.T(" · 不透明 PNG"," · Opaque PNG"):EditorText.T(" · 透明 PNG"," · Transparent")):
                s.Scenery || s.World?EditorText.T("   固定尺寸 · 保持原图透明度","   Keep size and alpha"):s.Fixed?EditorText.T("   固定尺寸 · 透明 PNG","   Fixed · transparent"):EditorText.T("   等比例 · 每边最多 4096","   Ratio · max 4096"));
            location.Text="Packs/User/"+s.File;
            note.Text=s.Description();
            try {
                undo.Enabled=storage.CanUndo(s);
                export.Enabled=storage.HasTemplate(s);
                string file=storage.Target(s);
                bool has=File.Exists(file);
                if(!has && !s.Native && s.Basis!="observed" && (s.Fixed || s.Asset.Length==0)) file=storage.Local(s.File);
                if(File.Exists(file)) ResetImage(has?storage.Candidate(s,Storage.ReadFile(file)):
                    Storage.Validate(s,Storage.ReadFile(file)));
                else if(s.Asset.Length!=0) ResetImage(PackPreview.Read(storage,s));
                compare.Enabled=has && export.Enabled && preview.Image!=null;
                status.Text=has?EditorText.T("正在使用玩家覆盖。撤销时优先恢复上一张。","Using custom art. Undo restores the last version first."):
                    (s.Native?EditorText.T("默认显示游戏原图。此位置可自行导入 PNG。","Uses game art. Supply a PNG to override it."):preview.Image==null?EditorText.T("当前使用游戏或模组内置图。选择 PNG 可预览。","Using built-in art. Select a PNG to preview it."):EditorText.T("当前显示内置参考图。","Showing the bundled template."));
                if(s.WholeTitle) {
                    if(!has) ResetImage(storage.TitleReference(s));
                    status.Text=has?EditorText.T("正在使用整张自定义立绘。撤销后恢复图层或内置人物。","Whole-character override. Undo to use layers or bundled art."):
                        (preview.Image==null?EditorText.T("可在 16∶9 透明画布上只放一人。","Place one character on a transparent 16:9 canvas."):EditorText.T("预览为内置白底母稿。导入时使用 16∶9 透明画布。","Preview uses a white reference. Supply a transparent 16:9 PNG."));
                }
                if(s.Title) {
                    var group=slots.Where(other=>other.Title && other.File.Split('/')[1]==s.File.Split('/')[1]).ToList();
                    int present=group.Count(other=>!other.Native || File.Exists(storage.Target(other)));
                    string flat=storage.Local("Packs/User/TitleArt/"+s.File.Split('/')[1]+".png");
                    status.Text=File.Exists(flat)?EditorText.T("优先使用整张自定义立绘，撤销该图后再使用图层。","Undo the whole-character override first to use separate layers."):
                        EditorText.T("角色图层 ","Layers ")+present+" / "+group.Count+(present<group.Count?EditorText.T("。缺件时优先保留内置整幅人物。",". Incomplete sets use bundled art."):EditorText.T("。游戏会在加载时复核整套轮廓。",". Outlines checked at load."));
                }
            } catch(Exception ex) { status.Text=EditorText.T("预览不可用。","Preview unavailable. ")+ex.Message; }
        }
        void Export() {
            var s=Selected;
            if(s==null || !export.Enabled) return;
            using(var dialog=new SaveFileDialog {
                Title=EditorText.T("另存内置图模板（保留原尺寸与透明度）","Export built-in template (keep dimensions and alpha)"),
                Filter=EditorText.T("PNG 图片|*.png","PNG image|*.png"),DefaultExt="png",AddExtension=true,
                RestoreDirectory=true,FileName=Path.GetFileNameWithoutExtension(s.File)+"-template.png"
            }) {
                if(dialog.ShowDialog(this)!=DialogResult.OK) return;
                var path=Path.GetFullPath(dialog.FileName);
                if(!path.EndsWith(".png",StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException(EditorText.T("请选择 PNG 文件名。","Choose a PNG filename."));
                if(path.StartsWith(AppDomain.CurrentDomain.BaseDirectory,StringComparison.OrdinalIgnoreCase))
                    throw new IOException(EditorText.T("请将参考图保存在模组目录之外，避免覆盖游戏正在使用的文件。","Save templates outside the mod directory."));
                var data=storage.Template(s);
                File.WriteAllBytes(path,data);
                status.Text=EditorText.T("已导出内置模板    ","Exported    ")+s.W+" × "+s.H+"    "+Path.GetFileName(path);
            }
        }
        void Choose() {
            using(var dialog=new OpenFileDialog {Filter=EditorText.T("PNG 图片|*.png","PNG image|*.png"),Title=EditorText.T("选择替换图片","Choose an override")}) {
                if(dialog.ShowDialog(this)!=DialogResult.OK) return;
                pending=null;
                apply.Enabled=false;
                ShowSelection();
                var bytes=Storage.ReadFile(dialog.FileName);
                var picture=storage.Candidate(Selected,bytes);
                ResetImage(picture);
                pending=bytes;
                compare.Enabled=export.Enabled;
                apply.Enabled=true;
                status.Text=EditorText.T("待应用    ","Ready    ")+picture.Width+" × "+picture.Height+"    "+Path.GetFileName(dialog.FileName);
            }
        }
        void Apply() {
            if(pending==null) return;
            if(MessageBox.Show(this,EditorText.T("将替换所有共用此位置的图片。已有覆盖会保留备份。\n\n","Replace every image using this slot? Any existing override will be backed up.\n\n")+location.Text,
                EditorText.T("确认应用","Apply"),MessageBoxButtons.OKCancel,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.OK) return;
            storage.Install(Selected,pending);
            ShowSelection();
            status.Text=EditorText.T("已保存。重新启动此副本后生效。","Saved. Restart this game copy to apply the change.");
        }
        void Undo() {
            if(MessageBox.Show(this,EditorText.T("恢复上一张自定义图。如果没有上一张，将移除当前覆盖并保留备份。\n\n","Restore the previous override? If none exists, the current override will be removed and backed up.\n\n")+location.Text,
                EditorText.T("确认撤销","Undo"),MessageBoxButtons.OKCancel,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.OK) return;
            storage.Undo(Selected);
            if(only.Checked && !File.Exists(storage.Target(Selected))) {
                overrides.Remove(Selected);
                Filter();
                return;
            }
            ShowSelection();
        }
        [STAThread] static void Main() {
            EditorText.English=System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName!="zh";
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            if(!File.Exists(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"ReArt.dll"))) {
                MessageBox.Show(EditorText.T("请将替换器保留在此版本的 ReArt 插件目录中。","Keep this editor in its matching ReArt plugin directory.")); return;
            }
            for(;;)using(var form=new Installer()) {
                Application.Run(form);
                if(!form.ChangeLanguage)break;
                EditorText.English=!EditorText.English;
            }
        }
    }
}
