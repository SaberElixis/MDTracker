"""Build a per-user MSI with a Chinese setup UI using Windows' built-in tools.

Run with x64 CPython 3.12 after build.py. No application database is packaged.
"""
import ctypes
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid
import warnings

with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    import msilib as m
    from msilib import schema, sequence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from version import VERSION

NAME = "游戏王大师决斗统计助手"
UPGRADE = "{ECF8A480-96F2-45DC-9BF6-80DFBA549EED}"
PRODUCT = "{" + str(uuid.uuid5(uuid.UUID(UPGRADE), VERSION)).upper() + "}"
SETUP = f"MDTracker-Setup-v{VERSION}-x64.exe"
REG = r"Software\MDTracker\Setup"


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def codepage(path):
    # Set the MSI string pool before inserting localized text, including on
    # English-language CI runners. All handles are local to this build.
    api = ctypes.WinDLL("msi")
    db = ctypes.c_uint()
    Path("codepage.idt").write_bytes(b"\r\n\r\n936\t_ForceCodepage\r\n")
    result = api.MsiOpenDatabaseW(str(path.resolve()), ctypes.c_void_p(1), ctypes.byref(db))
    if result:
        raise ctypes.WinError(result)
    try:
        result = api.MsiDatabaseImportW(db, str(path.parent.resolve()), "codepage.idt")
        if result:
            raise ctypes.WinError(result)
        result = api.MsiDatabaseCommit(db)
        if result:
            raise ctypes.WinError(result)
    finally:
        api.MsiCloseHandle(db)


def make_msi(exe):
    path = Path("MDTracker.msi")
    db = m.init_database(str(path), schema, "MDTracker", PRODUCT, VERSION, "MDTracker")
    db.Close()
    codepage(path)
    db = m.OpenDatabase(str(path), m.MSIDBOPEN_TRANSACT)
    def add(table, *rows):
        m.add_data(db, table, rows)

    for prop, val in [("ProductName", NAME), ("ProductLanguage", "2052")]:
        view = db.OpenView("UPDATE `Property` SET `Value`=? WHERE `Property`=?")
        rec = m.CreateRecord(2)
        rec.SetString(1, val)
        rec.SetString(2, prop)
        view.Execute(rec)
        view.Close()
    si = db.GetSummaryInformation(10)
    si.SetProperty(m.PID_TEMPLATE, "x64;2052")
    si.SetProperty(m.PID_PAGECOUNT, 500)
    si.SetProperty(m.PID_WORDCOUNT, 10)  # Compressed, no elevated rights required
    si.SetProperty(m.PID_APPNAME, "MDTracker Setup")
    si.Persist()
    del si
    add("Property", ("UpgradeCode", UPGRADE), ("ARPNOMODIFY", "1"),
        ("ARPPRODUCTICON", "app.ico"),
        ("SecureCustomProperties", "OLDPRODUCTS;NEWERPRODUCTS;INSTALLDIR"),
        ("INSTALLLEVEL", "1"))
    add("Icon", ("app.ico", m.Binary(str(ROOT / "assets/icon.ico"))))
    add("Upgrade", (UPGRADE, None, VERSION, None, 0, None, "OLDPRODUCTS"),
        (UPGRADE, VERSION, None, None, 2, None, "NEWERPRODUCTS"))
    add("LaunchCondition", ("NOT NEWERPRODUCTS OR Installed", "已安装更新版本。 A newer version is installed."),
        ("VersionNT64", "请使用 64 位 Windows。 Use 64-bit Windows."))
    add("Directory", ("TARGETDIR", None, "SourceDir"),
        ("LocalAppDataFolder", "TARGETDIR", "."),
        ("LocalPrograms", "LocalAppDataFolder", "Programs"),
        ("INSTALLDIR", "LocalPrograms", "MDTRACK|MDTracker"),
        ("ProgramMenuFolder", "TARGETDIR", "."), ("DesktopFolder", "TARGETDIR", "."))
    add("Feature", ("Main", None, "MDTracker", None, 1, 1, "INSTALLDIR", 0),
        ("Desktop", None, "Desktop shortcut", None, 2, 2, None, 0))
    # Per-user components use HKCU key paths. Neither component owns the data folder.
    add("Component", ("Core", "{476B0BFC-BD3C-4E32-82EA-622E58941F72}",
        "INSTALLDIR", 260, None, "InstallDir"),
        ("DesktopLink", "{D093494A-A682-4577-AEE6-B78FF44C697D}",
         "DesktopFolder", 260, None, "DesktopFlag"))
    add("Registry", ("InstallDir", 1, REG, "InstallDir", "[INSTALLDIR]", "Core"),
        ("DesktopFlag", 1, REG, "Desktop", "1", "DesktopLink"))
    add("FeatureComponents", ("Main", "Core"), ("Desktop", "DesktopLink"))
    add("File", ("TrackerExe", "Core", "MDTRACK.EXE|MDTracker.exe",
                 exe.stat().st_size, VERSION + ".0", None, 512, 1))
    add("Shortcut", ("MenuLink", "ProgramMenuFolder", "MDTRACK|" + NAME,
                     "Core", "[#TrackerExe]", None, NAME, None, None, None, 1, "INSTALLDIR"),
        ("DesktopShortcut", "DesktopFolder", "MDTSETUP|" + NAME + "（安装版）",
         "DesktopLink", "[#TrackerExe]", None, NAME, None, None, None, 1, "INSTALLDIR"))
    add("CustomAction", ("SetLocation", 51, "ARPINSTALLLOCATION", "[INSTALLDIR]"))
    actions = {"FindRelatedProducts", "CostInitialize", "FileCost", "CostFinalize",
               "InstallValidate", "InstallInitialize", "ProcessComponents",
               "UnpublishFeatures", "UnpublishComponents", "RemoveShortcuts",
               "RemoveRegistryValues", "RemoveFiles", "RemoveFolders", "InstallFiles",
               "CreateShortcuts", "WriteRegistryValues", "RegisterUser", "RegisterProduct",
               "PublishComponents", "PublishFeatures", "PublishProduct", "InstallFinalize"}
    rows = [row for row in sequence.InstallExecuteSequence if row[0] in actions]
    rows += [("SetLocation", None, 1100), ("LaunchConditions", None, 300), ("RemoveExistingProducts", None, 1510)]
    m.add_data(db, "InstallExecuteSequence", rows)
    add("InstallUISequence", ("FindRelatedProducts", None, 200),
        ("LaunchConditions", None, 300), ("CostInitialize", None, 800),
        ("FileCost", None, 900), ("CostFinalize", None, 1000), ("ExecuteAction", None, 1300))
    # FCI uses ANSI paths, so stage the payload with an ASCII relative name.
    shutil.copyfile(exe, "MDTracker.exe")
    m.FCICreate("data.cab", [("MDTracker.exe", "TrackerExe")])
    add("Media", (1, 1, None, "#data.cab", None, None))
    m.add_stream(db, "data.cab", "data.cab")
    db.Commit()
    db.Close()
    return path


def main():
    if not m.Win64 or not m.AMD64:
        raise SystemExit("Use 64-bit CPython 3.12 for Windows x64")
    dist = ROOT / "dist"
    exe = dist / (NAME + ".exe")
    if not exe.is_file():
        raise SystemExit("Run build.py first")
    scratch = ROOT / "build" / "setup"
    scratch.mkdir(exist_ok=True, parents=True)
    os.chdir(scratch)
    msi = make_msi(exe)
    Path("BuildInfo.cs").write_text(
        '[assembly: System.Reflection.AssemblyVersion("' + VERSION + '.0")]\n'
        'static class BuildInfo { public const string Version = "' + VERSION +
        '", Product = "' + PRODUCT + '", Digest = "' + sha256(msi) + '"; }\n',
        encoding="utf-8-sig")
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    target = dist / SETUP
    subprocess.run([str(compiler), "/nologo", "/platform:x64", "/target:winexe",
        "/optimize+", "/codepage:65001", "/r:System.Windows.Forms.dll",
        "/r:System.Drawing.dll", "/win32icon:" + str(ROOT / "assets/icon.ico"),
        "/win32manifest:" + str(ROOT / "installer/setup.manifest"),
        "/resource:MDTracker.msi,MDTracker.msi", "/out:" + str(target),
        str(ROOT / "installer/Setup.cs"), "BuildInfo.cs"], check=True)
    subprocess.run([str(target), "--verify"], check=True, timeout=120)
    (dist / "SHA256SUMS.txt").write_text("".join(
        sha256(file) + "  " + file.name + "\n" for file in (target, exe)), encoding="utf-8")
    print("Verified", target.name, sha256(target))


if __name__ == "__main__":
    main()
