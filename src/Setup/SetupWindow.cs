using System;
using System.Drawing;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace GuildRepaint
{
    sealed class SetupWindow : Form
    {
        private readonly TextBox txtPath = new TextBox();
        private readonly Button btnBrowse = new Button();
        private readonly Button btnCopy = new Button();
        private readonly Button btnCheck = new Button();
        private readonly Button btnInstall = new Button();
        private readonly Button btnUninstall = new Button();
        private readonly ProgressBar bar = new ProgressBar();
        private readonly TextBox txtStatus = new TextBox();
        private readonly Button language = new Button();
        private readonly Label title = new Label();
        private readonly Label desc = new Label();
        private string root;
        private bool busy;
        private int generation;

        public SetupWindow()
        {
            AutoScaleDimensions = new SizeF(96, 96);
            AutoScaleMode = AutoScaleMode.Dpi;
            Font = new Font("Microsoft YaHei UI", 10F);
            var ink = Color.FromArgb(35,49,64);
            var teal = Color.FromArgb(23,103,96);
            BackColor = Color.FromArgb(245,246,244);
            ForeColor = ink;
            ClientSize = new Size(752, 442);
            StartPosition = FormStartPosition.CenterScreen;
            MinimumSize = new Size(698, 434);

            title.Text="GuildRepaint   /   "+LocalSetup.Version;
            title.AutoSize=true;
            title.Font=new Font(Font.FontFamily,16F,FontStyle.Bold);
            title.Margin=new Padding(0,1,0,0);
            desc.AutoSize=true;
            desc.MaximumSize=new Size(682,0);
            desc.Margin=new Padding(1,0,0,12);
            var header=new TableLayoutPanel {Dock=DockStyle.Fill,ColumnCount=2,RowCount=1,Margin=Padding.Empty};
            header.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100F));
            header.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,110F));
            header.Controls.Add(title,0,0);
            language.FlatStyle=FlatStyle.Flat;
            language.ForeColor=teal;
            language.Dock=DockStyle.Fill;
            language.Margin=new Padding(2,0,0,9);
            language.Click+=delegate { if(!busy)SetLanguage(!LocalSetup.English); };
            header.Controls.Add(language,1,0);

            txtPath.ReadOnly = true;
            txtPath.TabStop = false;
            txtPath.ForeColor = ink;
            txtPath.BackColor = Color.White;
            txtPath.BorderStyle = BorderStyle.FixedSingle;
            txtPath.Dock = DockStyle.Fill;
            txtPath.Margin = new Padding(0, 6, 8, 6);
            btnBrowse.Width = 100;
            btnBrowse.FlatStyle = FlatStyle.Flat;
            btnBrowse.BackColor = teal;
            btnBrowse.ForeColor = Color.White;
            btnBrowse.FlatAppearance.BorderSize = 0;
            btnBrowse.Dock = DockStyle.Fill;
            btnBrowse.Margin = new Padding(0, 3, 0, 3);
            btnBrowse.Click += Browse_Click;
            btnCopy.FlatStyle = FlatStyle.Flat;
            btnCopy.FlatAppearance.BorderColor = teal;
            btnCopy.ForeColor = teal;
            btnCopy.BackColor = Color.White;
            btnCopy.Dock = DockStyle.Fill;
            btnCopy.Margin = new Padding(0,3,8,3);
            btnCopy.Click += Copy_Click;

            Button[] btns = { btnCheck, btnInstall, btnUninstall };
            string[] acts = { "check", "install", "uninstall" };
            for (int i = 0; i < 3; i++)
            {
                btns[i].Dock = DockStyle.Fill;
                btns[i].Margin = new Padding(0, 0, i==2?0:10, 0);
                btns[i].FlatStyle = FlatStyle.Flat;
                btns[i].BackColor = Color.White;
                btns[i].ForeColor = i==2 ? Color.FromArgb(140,65,44) : teal;
                btns[i].FlatAppearance.BorderColor = Color.FromArgb(199,210,210);
                btns[i].Enabled = false;
                var act = acts[i];
                btns[i].Click += (s, e) => RunAction(act);
            }

            bar.Dock = DockStyle.Fill;
            bar.Minimum = 0; bar.Maximum = 100;
            bar.Margin = new Padding(0, 16, 0, 16);

            txtStatus.Multiline = true;
            txtStatus.ScrollBars = ScrollBars.Vertical;
            txtStatus.ReadOnly = true;
            txtStatus.BackColor = BackColor;
            txtStatus.ForeColor = ink;
            txtStatus.BorderStyle = BorderStyle.None;
            txtStatus.Dock = DockStyle.Fill;

            var buttons = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, RowCount = 1, Height = 40 };
            buttons.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 34F));
            buttons.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 33F));
            buttons.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 33F));
            for (int i = 0; i < 3; i++) buttons.Controls.Add(btns[i], i, 0);

            var one = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, RowCount = 1, Height = 40 };
            one.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100F));
            one.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,118F));
            one.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,122F));
            one.Controls.Add(txtPath, 0, 0);
            one.Controls.Add(btnCopy, 1, 0);
            one.Controls.Add(btnBrowse, 2, 0);

            var body = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 6, Padding = new Padding(22, 16, 22, 16) };
            body.RowStyles.Add(new RowStyle(SizeType.Absolute, 46F));
            body.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            body.RowStyles.Add(new RowStyle(SizeType.Absolute, 54F));
            body.RowStyles.Add(new RowStyle(SizeType.Absolute, 40F));
            body.RowStyles.Add(new RowStyle(SizeType.Absolute, 46F));
            body.RowStyles.Add(new RowStyle(SizeType.Percent, 100F));
            body.Controls.Add(header, 0, 0);
            body.Controls.Add(desc, 0, 1);
            body.Controls.Add(one, 0, 2);
            body.Controls.Add(buttons, 0, 3);
            body.Controls.Add(bar, 0, 4);
            body.Controls.Add(txtStatus, 0, 5);
            Controls.Add(body);
            SetLanguage(LocalSetup.English);
            ActiveControl = btnCopy;

            FormClosing += (s, e) => { if (busy && e.CloseReason == CloseReason.UserClosing) e.Cancel = true; };
        }

        internal void SetLanguage(bool en)
        {
            if(busy)return;
            LocalSetup.English=en;
            language.Text=en?"简体中文":"English";
            Text=LocalSetup.T("GuildRepaint 安装器 ","GuildRepaint   /   Setup ")+LocalSetup.Version;
            desc.Text=LocalSetup.T("模组只安装在 Steam 游戏库外的独立副本。开始前请退出游戏和美术替换器。","Install in a separate game copy outside Steam. Close the game and art editor first.");
            btnCopy.Text=LocalSetup.T("新建副本…","New copy…");
            btnBrowse.Text=LocalSetup.T("选择副本…","Select copy…");
            btnCheck.Text=LocalSetup.T("检查兼容性","Check files");
            btnInstall.Text=LocalSetup.T("安装模组","Install mod");
            btnUninstall.Text=LocalSetup.T("卸载模组","Uninstall mod");
            if(root==null)txtPath.Text=LocalSetup.T("请新建副本，或选择已有游戏副本","Create a copy or choose an existing copy");
            txtStatus.Text=root==null?LocalSetup.T("首次使用\r\n\r\n点“新建副本”选择原游戏和保存位置，建议预留 6 GB。然后检查兼容性并安装模组。手动游玩可能共用存档，请先备份。","First run\r\n\r\nChoose New copy, select the original game and a destination with 6 GB free. Then check the files and install. Manual play can share saves with the original. Back up your saves first."):
                LocalSetup.T("已选中游戏副本。可重新检查兼容性。","Copy selected. You can check the files again.");
            bar.Value=0;
        }

        private void Browse_Click(object sender, EventArgs e)
        {
            using (var dlg = new OpenFileDialog())
            {
                dlg.Title = LocalSetup.T("在独立副本中选择游戏程序","Choose the executable in a separate game copy");
                dlg.RestoreDirectory = true;
                dlg.Filter = LocalSetup.GameExe + "|" + LocalSetup.GameExe;
                if (dlg.ShowDialog(this) != DialogResult.OK) return;
                string name = Path.GetFileName(dlg.FileName);
                if (!string.Equals(name, LocalSetup.GameExe, StringComparison.OrdinalIgnoreCase))
                {
                    txtPath.Text = "";
                    SetRoot(null);
                    txtStatus.Text = LocalSetup.T("文件名必须是 ","Expected ") + LocalSetup.GameExe + LocalSetup.T("，请重新选择。",". Please try again.");
                    return;
                }
                txtPath.Text = dlg.FileName;
                SetRoot(Path.GetDirectoryName(dlg.FileName));
                txtStatus.Text = LocalSetup.T("已选择游戏副本。请先检查兼容性。","Copy selected. Check the files before installing.");
                bar.Value = 0;
            }
        }

        private void SetRoot(string dir)
        {
            root = string.IsNullOrEmpty(dir) ? null : dir;
            bool ok = !busy && root != null;
            btnCheck.Enabled = btnInstall.Enabled = btnUninstall.Enabled = ok;
        }

        private void Copy_Click(object sender, EventArgs e)
        {
            if (busy) return;
            using (var game = new OpenFileDialog())
            using (var dest = new FolderBrowserDialog())
            {
                game.Title = LocalSetup.T("选择原游戏程序，仅用于读取","Choose the original game executable for read-only access");
                game.RestoreDirectory = true;
                game.Filter = LocalSetup.GameExe + "|" + LocalSetup.GameExe;
                if (game.ShowDialog(this) != DialogResult.OK) return;
                if (!String.Equals(Path.GetFileName(game.FileName), LocalSetup.GameExe, StringComparison.OrdinalIgnoreCase))
                {
                    txtStatus.Text = LocalSetup.T("请选择 ","Select ") + LocalSetup.GameExe;
                    return;
                }
                dest.Description = LocalSetup.T("请在 Steam 库外选择文件夹，将在里面新建 ReArt-Game 子目录。","Select a folder outside the Steam library. Setup will create ReArt-Game inside it.");
                if (dest.ShowDialog(this) != DialogResult.OK) return;
                string source = Path.GetDirectoryName(game.FileName);
                string note = LocalSetup.T("只读取游戏原文件，不复制其他模组、存档和玩家图片。\r\n\r\n原目录\r\n","Only original game files will be copied. Mods, saved games and personal art are excluded.\r\n\r\nSource\r\n") +
                    source + LocalSetup.T("\r\n\r\n新副本\r\n","\r\n\r\nNew copy\r\n") + Path.Combine(dest.SelectedPath, LocalSetup.CopyName) +
                    LocalSetup.T("\r\n\r\n已有同名目录时将停止。确认创建？","\r\n\r\nExisting folders will not be overwritten. Create this copy?");
                if (MessageBox.Show(this, note, LocalSetup.T("新建独立副本","New game copy"), MessageBoxButtons.OKCancel, MessageBoxIcon.Information,
                                    MessageBoxDefaultButton.Button2) == DialogResult.OK)
                    RunAction("copy", source, dest.SelectedPath);
            }
        }

        private async void RunAction(string action, string source=null, string parent=null)
        {
            bool copying = action == "copy";
            if (busy || (!copying && root == null)) return;
            if (action != "check" && !copying)
            {
                string what = action == "install" ? LocalSetup.T("安装","Install") : LocalSetup.T("卸载","Uninstall");
                string msg = LocalSetup.T("将在以下游戏副本中","") + what + LocalSetup.T("模组。\r\n\r\n"," GuildRepaint in this game copy.\r\n\r\n") + root + "\r\n\r\n" +
                    (action == "install" ? LocalSetup.T("若副本缺少 steam_appid.txt，将在此处写入游戏编号 2026000。仍需登录 Steam。","If missing, setup will create steam_appid.txt for game 2026000. Steam sign-in is still required.") :
                    LocalSetup.T("只清理安装器创建且未被修改的启动标识，保留玩家图片和配置。","Only an unchanged Steam ID file created by this installer can be removed. Your art and settings are kept.")) + LocalSetup.T("\r\n\r\n确认继续？","\r\n\r\nContinue?");
                var r = MessageBox.Show(this, msg, what + LocalSetup.T("确认"," confirmation"), MessageBoxButtons.OKCancel, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2);
                if (r != DialogResult.OK) return;
            }
            busy = true;
            language.Enabled=false;
            btnCopy.Enabled = btnBrowse.Enabled = btnCheck.Enabled = btnInstall.Enabled = btnUninstall.Enabled = false;
            bar.Value = 0;
            txtStatus.Text = LocalSetup.T("正在执行，请稍候…","Working… Please wait.");
            string target = root;
            int current = ++generation;
            IProgress<Tuple<int, string>> progress = new Progress<Tuple<int, string>>(t =>
            {
                if (!busy || current != generation || IsDisposed) return;
                bar.Value = Math.Max(0, Math.Min(100, t.Item1));
                if (!String.IsNullOrEmpty(t.Item2)) txtStatus.Text = t.Item2;
            });
            try
            {
                Action<int,string> report = (p, s) => progress.Report(Tuple.Create(p, s));
                string result = await Task.Run(() => copying ? LocalSetup.CreateCopy(source, parent, report)
                                                              : LocalSetup.Run(action, target, report));
                bar.Value = 100;
                if (copying)
                {
                    root = result;
                    txtPath.Text = Path.Combine(root, LocalSetup.GameExe);
                    txtStatus.Text = LocalSetup.T("独立副本已建立并选中。请检查兼容性，然后安装模组。\r\n\r\n","Game copy created and selected. Check the files, then install.\r\n\r\n") + root;
                }
                else txtStatus.Text = result;
            }
            catch (Exception ex)
            {
                txtStatus.Text = LocalSetup.T("操作未完成\r\n","Could not complete the action\r\n") + ex.Message;
            }
            finally
            {
                busy = false;
                language.Enabled=true;
                btnBrowse.Enabled = btnCopy.Enabled = true;
                SetRoot(root);
            }
        }
    }
}
