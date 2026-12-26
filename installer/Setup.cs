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
    static readonly Color Bg = Color.FromArgb(15, 25, 41);
    static readonly Color Card = Color.FromArgb(27, 45, 68);
    static readonly Color Pale = Color.FromArgb(168, 190, 215);
    static readonly Color Mint = Color.FromArgb(96, 227, 194);
    readonly TextBox folder = new TextBox();
    readonly CheckBox desktop = new CheckBox();
    readonly Button install, browse, cancel;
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
            ForeColor=main?Bg:Color.White, Cursor=Cursors.Hand};
        b.FlatAppearance.BorderSize=0;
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
        Text=NameCN+" · 安装程序";
        BackColor=Bg;
        ForeColor=Color.White;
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
        Caption(NameCN,93,22,440,34,22,Color.White,true);
        Caption("Windows x64     /     v"+BuildInfo.Version+"     /     仅当前用户",94,55,445,25,13,Mint,false);
        Caption("安装位置",30,100,500,26,15,Color.White,true);
        folder.Text=String.IsNullOrWhiteSpace(previous)?Path.Combine(Local,"Programs","MDTracker"):previous.TrimEnd('\\');
        folder.SetBounds(32,137,432,31);
        folder.ForeColor=Color.White;
        folder.BackColor=Card;
        folder.BorderStyle=BorderStyle.FixedSingle;
        folder.ReadOnly=repair;
        Controls.Add(folder);
        browse=ActionButton("浏览…",475,132,87,35,false);
        browse.Enabled=!repair;
        browse.Click+=delegate {
            using (FolderBrowserDialog f=new FolderBrowserDialog()) {
                f.Description="选择安装位置。将自动创建 MDTracker 子文件夹。";
                f.SelectedPath=folder.Text;
                if (f.ShowDialog(this)==DialogResult.OK) {
                    string p=f.SelectedPath;
                    folder.Text=String.Equals(Path.GetFileName(p),"MDTracker",StringComparison.OrdinalIgnoreCase)
                        ? p : Path.Combine(p,"MDTracker");
                }
            }
        };
        Caption("战绩数据库",30,185,460,25,15,Color.White,true);
        TextBox data=new TextBox {Text=RecordPath(), ReadOnly=true, BorderStyle=BorderStyle.None,
            BackColor=Bg, ForeColor=Pale, TabStop=false};
        data.SetBounds(32,216,530,26);
        Controls.Add(data);
        Caption("安装后可在「存储设置」更改战绩位置。升级或卸载时保留数据库。",30,241,530,24,13,Pale,false);
        desktop.Text="创建桌面快捷方式（安装版）";
        desktop.Checked=previous==null || priorDesktop;
        desktop.Enabled=!repair;
        desktop.SetBounds(32,278,525,32);
        Controls.Add(desktop);
        info=Caption(repair?"已安装当前版本，可修复程序文件。":"安装后可从开始菜单打开助手。",30,318,535,27,13,Mint,false);
        cancel=ActionButton("取消",298,365,102,39,false);
        cancel.Click+=delegate {Close();};
        install=ActionButton(repair?"修复安装":"开始安装",412,365,150,39,true);
        install.Click+=delegate {StartInstall();};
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
            if(actual!=BuildInfo.Digest)throw new InvalidDataException("安装文件校验失败，请重新下载安装包。");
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
                throw new ArgumentException(@"请选择本地磁盘上的完整目录，例如 D:\Apps\MDTracker。");
            string dir=Path.GetFullPath(input).TrimEnd('\\');
            if(dir.Length<4 || dir.Length>220 || dir.IndexOfAny(new char[]{'*','?','\r','\n'})>=0)
                throw new ArgumentException("请选用较短的有效安装目录，不能直接安装在磁盘根目录。");
            using(Mutex existing=OpenTracker())
                if(existing!=null)throw new InvalidOperationException("请先退出正在运行的统计助手，然后重试。");
            if(!repair && File.Exists(Path.Combine(dir,"MDTracker.exe")) &&
               !String.Equals((string)Registry.GetValue(@"HKEY_CURRENT_USER\"+InstallKey,"InstallDir",""),
                             dir+"\\",StringComparison.OrdinalIgnoreCase))
                throw new IOException("此目录已有同名程序，请选择其他目录。");
            bool shortcut=desktop.Checked;
            working=true;
            install.Enabled=cancel.Enabled=browse.Enabled=desktop.Enabled=folder.Enabled=false;
            info.Text="正在校验安装包并启动 Windows Installer…";
            int result=await System.Threading.Tasks.Task.Run(()=>Run(false,dir,repair,shortcut));
            if(result==1602) {info.Text="已取消安装。";return;}
            if(result!=0 && result!=3010)
                throw new IOException("安装失败（Windows Installer "+result+"）。请检查路径、磁盘空间及写入权限。");
            working=false;
            MessageBox.Show(this,result==3010?"请重新启动 Windows 后再使用。":"安装完成，可从开始菜单打开助手。",NameCN);
            Close();
        } catch(Exception ex) {
            info.Text="请检查后重试。";
            MessageBox.Show(this,ex.Message,NameCN,MessageBoxButtons.OK,MessageBoxIcon.Warning);
        } finally {
            working=false;
            if(!IsDisposed){
                install.Enabled=cancel.Enabled=folder.Enabled=true;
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
