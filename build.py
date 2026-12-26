from pathlib import Path
import sys, subprocess, hashlib, os, importlib.util, struct

ROOT = Path(__file__).resolve().parent
NAME = "游戏王大师决斗统计助手"


def main():
    if sys.platform != "win32" or struct.calcsize("P") != 8:
        raise SystemExit("Use 64-bit Python on Windows")
    os.chdir(ROOT)
    for line in Path("assets/resource.sha256").read_text().splitlines():
        expected, name = line.split("  ", 1)
        if hashlib.sha256(Path(name).read_bytes()).hexdigest() != expected:
            raise SystemExit(f"Unexpected resource: {name}")
    maa = Path(importlib.util.find_spec("maa").origin).parent / "bin"
    if not (maa / "MaaFramework.dll").is_file():
        raise SystemExit("MaaFramework.dll missing")
    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--windowed",
        "--noupx",
        "--name",
        NAME,
        "--icon",
        str(ROOT / "assets/icon.ico"),
        "--version-file",
        str(ROOT / "assets/windows-version.txt"),
        "--specpath",
        str(ROOT / "build"),
        "--distpath",
        str(ROOT / "dist"),
        "--workpath",
        str(ROOT / "build" / "cache"),
        "--add-data",
        f"{maa}:maa/bin",
    ]
    for item in ["resource", "config", "licenses", "assets/icon.ico"]:
        dest = item if Path(item).is_dir() else str(Path(item).parent)
        args.extend(["--add-data", f"{ROOT / item}:{dest}"])
    subprocess.run([*args, str(ROOT / "app.py")], check=True)
    exe = ROOT / "dist" / (NAME + ".exe")
    subprocess.run([str(exe), "--self-test"], check=True, timeout=120)
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    (exe.parent / "SHA256SUMS.txt").write_text(
        f"{digest}  {exe.name}\n", encoding="utf-8"
    )
    print(exe, digest)


if __name__ == "__main__":
    main()
