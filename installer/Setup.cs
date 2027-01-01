using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("游戏王大师决斗统计助手安装程序")]
[assembly: AssemblyProduct("MDTracker Setup")]

sealed class Setup : Form
{
    const string NameCN = "游戏王大师决斗统计助手";
    const string InstallKey = @"Software\MDTracker\Setup";
    static readonly string Local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    static readonly string Preference = Path.Combine(Local,"MDTracker","language.txt");
    static bool english = LoadLanguage();
    static bool LoadLanguage()
    {
        try { return File.ReadAllText(Preference).Trim()=="en"; }
        catch(IOException) { return false; }
        catch(UnauthorizedAccessException) { return false; }
    }
    static string T(string zh, string en) {return english ? en : zh;}
    static string Title {get {return T(NameCN,"Master Duel Tracker");}}
    static string RecordPath()
    {
        string home=Path.Combine(Local,"MDTracker");
        string config=Path.Combine(home,"战绩目录.txt");
        try {
            if(File.Exists(config)){
                string dir=File.ReadAllText(config).Trim();
                if(dir!="." && Path.IsPathRooted(dir))return Path.Combine(dir,"战绩.db");
            }
        } catch(IOException){} catch(UnauthorizedAccessException){} catch(ArgumentException){}
        return Path.Combine(home,"战绩.db");
    }
    static readonly Color Ink = Color.FromArgb(16,39,70);
    static readonly Color Bg = Color.FromArgb(237,244,252);
    static readonly Color Card = Color.White;
    static readonly Color Pale = Color.FromArgb(69,95,128);
    static readonly Color Mint = Color.FromArgb(18,97,235);
    readonly TextBox folder = new TextBox();
    readonly CheckBox desktop = new CheckBox();
    readonly Button install, browse, cancel, language;
    readonly Label info;
    readonly bool repair;
    bool working;
    [DllImport("msi.dll", CharSet=CharSet.Unicode)]
    static extern int MsiQueryProductState(string product);

    Label Caption(string value, int x, int y, int width, int height, float size, Color tint, bool bold)
    {
        Label c = new Label {Text=value, ForeColor=tint, BackColor=Color.Transparent,
            Font=new Font("Microsoft YaHei UI", size, bold ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Pixel),
            TextAlign=ContentAlignment.MiddleLeft, AutoEllipsis=true, UseMnemonic=false};
        c.SetBounds(x, y, width, height);
        Controls.Add(c);
        return c;
    }
    Button ActionButton(string value, int x, int y, int width, int height, bool main)
    {
        Button b = new Button {Text=value, FlatStyle=FlatStyle.Flat, BackColor=main?Mint:Card,
            ForeColor=main?Color.White:Ink, Cursor=Cursors.Hand};
        b.FlatAppearance.BorderSize=main?0:1;
        b.FlatAppearance.BorderColor=Color.FromArgb(197,216,239);
        b.FlatAppearance.MouseOverBackColor=main?Color.FromArgb(6,72,189):Color.FromArgb(216,233,255);
        b.SetBounds(x,y,width,height);
        Controls.Add(b);
        return b;
    }
    public Setup()
    {
        AutoScaleMode=AutoScaleMode.Dpi;
        AutoScaleDimensions=new SizeF(96,96);
        ClientSize=new Size(594,430);
        FormBorderStyle=FormBorderStyle.FixedSingle;
        MaximizeBox=false;
        StartPosition=FormStartPosition.CenterScreen;
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        BackColor=Bg;
        ForeColor=Ink;
        Font=new Font("Microsoft YaHei UI",14,FontStyle.Regular,GraphicsUnit.Pixel);
        string previous=null;
        bool priorDesktop=false;
        using (RegistryKey k = Registry.CurrentUser.OpenSubKey(InstallKey))
        {
            if (k!=null) {
                previous=k.GetValue("InstallDir") as string;
                priorDesktop=k.GetValue("Desktop")!=null;
            }
        }
        repair=MsiQueryProductState(BuildInfo.Product)==5;
        PictureBox mark=new PictureBox { Image=Icon.ToBitmap(), SizeMode=PictureBoxSizeMode.Zoom };
        mark.SetBounds(31,29,46,46);
        Controls.Add(mark);
        Label title=Caption("",93,22,365,34,22,Ink,true);
        Label version=Caption("",94,55,365,25,13,Mint,false);
        Label location=Caption("",30,100,500,26,15,Ink,true);
        folder.Text=String.IsNullOrWhiteSpace(previous)?Path.Combine(Local,"Programs","MDTracker"):previous.TrimEnd('\\');
        folder.SetBounds(32,137,432,31);
        folder.ForeColor=Ink;
        folder.BackColor=Card;
        folder.BorderStyle=BorderStyle.FixedSingle;
        folder.ReadOnly=repair;
        Controls.Add(folder);
        browse=ActionButton("",475,132,87,35,false);
        browse.Enabled=!repair;
        browse.Click+=delegate {
            using (FolderBrowserDialog f=new FolderBrowserDialog()) {
                f.Description=T("选择安装位置。将自动创建 MDTracker 子文件夹。","Choose a folder. Setup will create an MDTracker subfolder.");
                f.SelectedPath=folder.Text;
                if (f.ShowDialog(this)==DialogResult.OK) {
                    string p=f.SelectedPath;
                    folder.Text=String.Equals(Path.GetFileName(p),"MDTracker",StringComparison.OrdinalIgnoreCase)
                        ? p : Path.Combine(p,"MDTracker");
                }
            }
        };
        Label database=Caption("",30,185,460,25,15,Ink,true);
        TextBox data=new TextBox {Text=RecordPath(), ReadOnly=true, BorderStyle=BorderStyle.None,
            BackColor=Bg, ForeColor=Pale, TabStop=false};
        data.SetBounds(32,216,530,26);
        Controls.Add(data);
        Label hint=Caption("",30,241,530,24,13,Pale,false);
        desktop.Checked=previous==null || priorDesktop;
        desktop.Enabled=!repair;
        desktop.SetBounds(32,278,525,32);
        Controls.Add(desktop);
        info=Caption("",30,318,535,27,13,Mint,false);
        cancel=ActionButton("",298,365,102,39,false);
        cancel.Click+=delegate {Close();};
        install=ActionButton("",412,365,150,39,true);
        install.Click+=delegate {StartInstall();};
        language=ActionButton("",465,30,97,35,false);
        Action translate=delegate {
            Text=Title+T(" · 安装程序"," · Setup");
            title.Text=Title;
            version.Text="Windows x64     /     v"+BuildInfo.Version+"     /     "+T("仅当前用户","Current user only");
            language.Text=T("English","简体中文");
            location.Text=T("安装位置","Install location");
            browse.Text=T("浏览…","Browse…");
            database.Text=T("战绩数据库","Duel history");
            hint.Text=T("安装后可在「存储设置」更改战绩位置。升级或卸载时保留数据库。",
                        "Change the folder in Storage. Updates and uninstall keep your history.");
            desktop.Text=T("创建桌面快捷方式（安装版）","Create a desktop shortcut");
            info.Text=repair ? T("已安装当前版本，可修复程序文件。","This version is installed. Repair its files below.")
                             : T("安装后可从开始菜单打开助手。","After setup, open the tracker from the Start menu.");
            cancel.Text=T("取消","Cancel");
            install.Text=repair ? T("修复安装","Repair") : T("开始安装","Install");
        };
        language.Click+=delegate {english=!english;translate();};
        translate();
        CancelButton=cancel;
        FormClosing+=delegate(object sender,FormClosingEventArgs e){if(working)e.Cancel=true;};
    }

    static void Unpack(string path)
    {
        using(Stream source=Assembly.GetExecutingAssembly().GetManifestResourceStream("MDTracker.msi"))
        using(FileStream file=new FileStream(path,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None))
        using(SHA256 sha=SHA256.Create())
        {
            source.CopyTo(file);
            file.Position=0;
            string actual=BitConverter.ToString(sha.ComputeHash(file)).Replace("-","").ToLowerInvariant();
            if(actual!=BuildInfo.Digest)throw new InvalidDataException(T("安装文件校验失败，请重新下载安装包。","Verification failed. Download the installer again."));
        }
    }

    static int Run(bool verify, string dir, bool repair, bool shortcut)
    {
        string stage=Path.Combine(Path.GetTempPath(),"MDTracker-"+Guid.NewGuid().ToString("N"));
        string msi=Path.Combine(stage,"MDTracker.msi");
        Directory.CreateDirectory(stage);
        try {
            Unpack(msi);
            if(verify)return 0;
            string options=repair?" REINSTALL=ALL REINSTALLMODE=vomus":
                " ADDLOCAL=Main"+(shortcut?",Desktop":"");
            string args="/i \""+msi+"\" /qb /norestart INSTALLDIR=\""+dir+"\""+options;
            ProcessStartInfo start=new ProcessStartInfo(Path.Combine(Environment.SystemDirectory,"msiexec.exe"),args);
            start.UseShellExecute=false;
            using(Process p=Process.Start(start)) {
                p.WaitForExit();
                return p.ExitCode;
            }
        } finally {
            try {File.Delete(msi); Directory.Delete(stage,false);} catch(IOException){} catch(UnauthorizedAccessException){}
        }
    }

    async void StartInstall()
    {
        if(working)return;
        try {
            string input=folder.Text.Trim();
            if(input.Length<3 || input[1]!=':' || input[2]!='\\' || input.IndexOf('"')>=0)
                throw new ArgumentException(T(@"请选择本地磁盘上的完整目录，例如 D:\Apps\MDTracker。","Enter a full local path such as D:\\Apps\\MDTracker."));
            string dir=Path.GetFullPath(input).TrimEnd('\\');
            if(dir.Length<4 || dir.Length>220 || dir.IndexOfAny(new char[]{'*','?','\r','\n'})>=0)
                throw new ArgumentException(T("请选用较短的有效安装目录，不能直接安装在磁盘根目录。","Choose a valid, shorter folder below the drive root."));
            using(Mutex existing=OpenTracker())
                if(existing!=null)throw new InvalidOperationException(T("请先退出正在运行的统计助手，然后重试。","Close Master Duel Tracker and try again."));
            if(!repair && File.Exists(Path.Combine(dir,"MDTracker.exe")) &&
               !String.Equals((string)Registry.GetValue(@"HKEY_CURRENT_USER\"+InstallKey,"InstallDir",""),
                             dir+"\\",StringComparison.OrdinalIgnoreCase))
                throw new IOException(T("此目录已有同名程序，请选择其他目录。","This folder already contains MDTracker.exe. Choose another folder."));
            bool shortcut=desktop.Checked;
            working=true;
            language.Enabled=install.Enabled=cancel.Enabled=browse.Enabled=desktop.Enabled=folder.Enabled=false;
            info.Text=T("正在校验安装包并启动 Windows Installer…","Verifying files and starting Windows Installer…");
            int result=await System.Threading.Tasks.Task.Run(()=>Run(false,dir,repair,shortcut));
            if(result==1602) {info.Text=T("已取消安装。","Installation canceled.");return;}
            if(result!=0 && result!=3010)
                throw new IOException(T("安装失败（Windows Installer "+result+"）。请检查路径、磁盘空间及写入权限。","Windows Installer error "+result+". Check the path, free space and permissions."));
            working=false;
            if(english!=LoadLanguage()){
                try{
                    Directory.CreateDirectory(Path.GetDirectoryName(Preference));
                    File.WriteAllText(Preference,english?"en":"zh");
                }catch(Exception e){
                    if(!(e is IOException || e is UnauthorizedAccessException))throw;
                    MessageBox.Show(this,T("语言设置未保存，可从主窗口切换语言。",
                        "Language preference could not be saved. Switch languages in the main window."),Title);
                }
            }
            MessageBox.Show(this,result==3010?T("请重新启动 Windows 后再使用。","Restart Windows before opening the tracker."):T("安装完成，可从开始菜单打开助手。","Setup complete. Open the tracker from the Start menu."),Title);
            Close();
        } catch(Exception ex) {
            info.Text=T("请检查后重试。","Check the error and try again.");
            MessageBox.Show(this,ex.Message,Title,MessageBoxButtons.OK,MessageBoxIcon.Warning);
        } finally {
            working=false;
            if(!IsDisposed){
                language.Enabled=install.Enabled=cancel.Enabled=folder.Enabled=true;
                desktop.Enabled=browse.Enabled=!repair;
            }
        }
    }
    static Mutex OpenTracker()
    {
        try {return Mutex.OpenExisting(@"Local\MDTracker_F92987B3_Desktop");}
        catch(WaitHandleCannotBeOpenedException){return null;}
    }

    [STAThread]
    static int Main(string[] args)
    {
        if(args.Length==1 && args[0]=="--verify"){
            try{return Run(true,null,false,false);}catch{return 1;}
        }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Setup());
        return 0;
    }
}
