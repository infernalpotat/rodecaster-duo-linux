#!/usr/bin/env python3
"""User-local RØDECaster Duo installer and launcher. Python 3.10+ on Linux."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

VERSION = "0.1.0"
NAME = "rodecaster-duo-linux"
DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
ROOT = DATA / NAME
PREFIX = ROOT / "prefix"
DESKTOP = DATA / "applications" / (NAME + ".desktop")
MARK = ROOT / ".managed-by-duo"
APP = PREFIX / "drive_c/Program Files/RØDE Microphones/RODECaster App/RODECaster App.exe"
FONTS = PREFIX / "drive_c/windows/Fonts"
DLLS = ("dxgi.dll", "d3d10core.dll", "d3d11.dll")
URL = "https://update.rode.com/rc-app/RODECaster_App_WIN.zip"
# Local compatibility pin from the working 2.0.118 package, not a vendor signature.
MSI_SHA256 = "d197294d3688f55c306f84dcd4f49e90ff13b4030e5270431c0ca3e5d25b917d"
FONT_STREAM = "AI_ChainedPackageFile.RODEApplicationFonts.msi"
FONT_NAMES = ("RODE Noto Sans CJK SC B.otf", "RODE Noto Sans CJK SC R.otf",
              "RODE Noto Sans Hindi B.ttf", "RODE Noto Sans Hindi R.ttf")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def tool(name):
    path = shutil.which(name)
    require(path, f"Missing command: {name}. Check the dependencies in README.md.")
    return path


def is_x64(path):
    try:
        with path.open("rb") as f:
            if f.read(2) != b"MZ":
                return False
            f.seek(60)
            f.seek(int.from_bytes(f.read(4), "little"))
            return f.read(6) == b"PE\0\0\x64\x86"
    except OSError:
        return False


def find_dxvk(explicit=None):
    if explicit:
        choices = [Path(explicit).expanduser().resolve()]
    else:
        suffix = "files/lib/wine/dxvk/x86_64-windows"
        choices = [Path("/usr/share/steam/compatibilitytools.d/proton-cachyos-slr") / suffix,
                   Path("/usr/share/dxvk/x64"), Path("/usr/lib/dxvk/x64")]
        for base in (DATA / "Steam", Path.home() / ".steam/root"):
            choices.append(base / "steamapps/common/Proton - Experimental" / suffix)
            for pattern in ("steamapps/common/Proton *", "compatibilitytools.d/*"):
                choices.extend(p / suffix for p in sorted(base.glob(pattern), reverse=True))
    for d in choices:
        if all(is_x64(d / lib) for lib in DLLS):
            return d
    raise RuntimeError("Need a single x64 DXVK directory with " + ", ".join(DLLS)
                       + ". Use --dxvk-dir /path/to/dxvk/x64.")


def unpack(source, work, allow_untested=False):
    """Select one MSI by content. Never unpack paths supplied by the archive."""
    msi = work / "app.msi"
    if zipfile.is_zipfile(source):
        with zipfile.ZipFile(source) as z:
            entries = [e for e in z.infolist() if e.filename.lower().endswith(".msi")
                       and not Path(e.filename).name.startswith("._")]
            require(len(entries) == 1, "Expected one Windows .msi in the RØDE ZIP.")
            require(entries[0].file_size <= 512 * 1024**2, "Unexpectedly large MSI.")
            with z.open(entries[0]) as src, msi.open("wb") as dst:
                shutil.copyfileobj(src, dst)
    else:
        require(source.suffix.lower() == ".msi", "Expected an MSI or ZIP.")
        shutil.copyfile(source, msi)
    digest = hashlib.sha256()
    with msi.open("rb") as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != MSI_SHA256:
        print("Unrecognized MSI SHA-256:", digest.hexdigest(), file=sys.stderr)
        require(allow_untested, "Stopped before running an unknown build. See README.md.")
        print("Using the untested local installer you specified.", file=sys.stderr)
    fonts = work / "fonts.msi"
    with fonts.open("wb") as dst:
        subprocess.run([shutil.which("7zz") or tool("7z"), "e", "-so", str(msi),
                        FONT_STREAM], stdout=dst, check=True)
    with fonts.open("rb") as src:
        require(src.read(8) == bytes.fromhex("d0cf11e0a1b11ae1"),
                "Bundled RØDE fonts MSI missing. The installer format may have changed.")
    return msi, fonts


def environment(launch=False):
    env = os.environ.copy()
    env.pop("WINEARCH", None)
    flags = "winemenubuilder.exe=d"
    if launch:
        flags += ";dxgi,d3d10core,d3d11=n"
    env.update(WINEPREFIX=str(PREFIX), WINEDLLOVERRIDES=flags)
    return env


def quote_exec(value):
    # The Desktop Entry specification unescapes backslashes twice in Exec fields.
    value = str(value)
    require(not any(c in value for c in "\n\r\t"), "Unsupported control character in path.")
    value = value.replace("%", "%%")
    value = "".join(("\\" if c in '\\"$\x60' else "") + c for c in value)
    return '"' + value.replace("\\", "\\\\") + '"'


def desktop_text():
    return f"""[Desktop Entry]
Type=Application
Name=RØDECaster Duo (Wine + DXVK)
Comment=Open the Windows RØDECaster App in a dedicated Wine prefix
Exec={quote_exec(sys.executable)} {quote_exec(ROOT / 'duo.py')} launch
Icon=audio-card
Terminal=false
Categories=AudioVideo;Audio;Mixer;
Keywords=RODE;RODECaster;Duo;Mixer;DXVK;
StartupWMClass=rodecaster app.exe
X-Duo-Managed={NAME}
"""


def check_ownership():
    require(DATA.is_absolute(), "XDG_DATA_HOME must be absolute.")
    quote_exec(ROOT)  # Reject unsupported paths before installing anything.
    require(not ROOT.is_symlink() and not PREFIX.is_symlink() and not MARK.is_symlink(),
            "Refusing a symlinked installation or prefix.")
    if ROOT.exists():
        require(MARK.is_file() and MARK.read_text().strip() == NAME,
                f"Refusing to change an unmanaged directory: {ROOT}")
    require(not DESKTOP.is_symlink(), f"Refusing symlink: {DESKTOP}")
    if DESKTOP.exists():
        require(f"X-Duo-Managed={NAME}" in DESKTOP.read_text().splitlines(),
                f"Refusing to change an unrelated shortcut: {DESKTOP}")


def refresh_menu():
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", str(DESKTOP.parent)], check=False)


def write_menu():
    DESKTOP.parent.mkdir(parents=True, exist_ok=True)
    # Keep a launcher after the downloaded source tree is removed.
    target = ROOT / "duo.py"
    if Path(__file__).resolve() != target:
        with tempfile.TemporaryDirectory(dir=ROOT) as work:
            staged = Path(work) / "duo.py"
            shutil.copyfile(__file__, staged)
            staged.replace(target)
    with tempfile.TemporaryDirectory(dir=DESKTOP.parent) as d:
        entry = Path(d) / DESKTOP.name
        entry.write_text(desktop_text(), encoding="utf-8")
        if shutil.which("desktop-file-validate"):
            subprocess.run(["desktop-file-validate", str(entry)], check=True)
        entry.replace(DESKTOP)
    refresh_menu()


def install(args):
    check_ownership()
    tool("wine")
    dx = find_dxvk(args.dxvk_dir)
    print("Using DXVK from", dx, flush=True)
    require(not args.allow_untested or args.installer, "--allow-untested requires --installer.")
    if APP.is_file() and not args.installer and all((FONTS / f).is_file() for f in FONT_NAMES):
        print("Keeping the installed app and fonts. Refreshing DXVK and the menu.")
    else:
        with tempfile.TemporaryDirectory(prefix="duo-") as temp:
            work = Path(temp)
            if args.installer:
                source = Path(args.installer).expanduser().resolve(strict=True)
            else:
                source = work / "rode.zip"
                print("Downloading the Windows app from", URL, flush=True)
                subprocess.run([tool("curl"), "-fL", "--proto", "=https", "--proto-redir",
                                "=https", "--retry", "2", "-o", str(source), URL], check=True)
            msi, fonts = unpack(source, work, args.allow_untested)
            if not ROOT.exists():
                ROOT.mkdir(mode=0o700, parents=True)
                MARK.write_text(NAME + "\n")
            env = environment()
            if not (PREFIX / "system.reg").is_file():
                subprocess.run([tool("wineboot"), "-u"], env=env, check=True)
            for package in (msi, fonts):
                if package == fonts and all((FONTS / f).is_file() for f in FONT_NAMES):
                    continue
                print("Installing", package.name, "– close the app if it opens.", flush=True)
                subprocess.run(["wine", "msiexec", "/i", str(package)], env=env, check=True)
            require(APP.is_file(), f"Installation incomplete. Expected {APP}")
            require(all((FONTS / f).is_file() for f in FONT_NAMES),
                    "Could not verify the four RØDE fonts. See README.md.")
    # Stage the complete set before replacing any individual file.
    with tempfile.TemporaryDirectory(dir=APP.parent) as temp:
        for lib in DLLS:
            shutil.copyfile(dx / lib, Path(temp) / lib)
        for lib in DLLS:
            (Path(temp) / lib).replace(APP.parent / lib)
    write_menu()
    print("Installed. Open RØDECaster Duo (Wine + DXVK) from the application menu.")


def launch():
    require(APP.is_file() and all(is_x64(APP.parent / lib) for lib in DLLS),
            "Missing app or DXVK files. Run python3 duo.py install.")
    os.chdir(APP.parent)
    os.execvpe("wine", ["wine", str(APP)], environment(launch=True))


def doctor(args):
    print("Duo Linux", VERSION, " / ", platform.system(), platform.machine())
    print("Prefix:", PREFIX)
    for cmd in ("wine", "wineboot", "curl", "7z", "7zz", "vulkaninfo"):
        print(cmd, shutil.which(cmd) or "missing")
    if shutil.which("wine"):
        sys.stdout.flush()
        subprocess.run(["wine", "--version"], check=False)
    try:
        print("DXVK source:", find_dxvk(args.dxvk_dir))
    except RuntimeError as e:
        print(e)
    print("App installed:", APP.is_file(), "/ menu:", DESKTOP.is_file())
    print("RØDE fonts:", sum((FONTS / f).is_file() for f in FONT_NAMES), "of 4")
    print("DXVK libraries:", sum(is_x64(APP.parent / f) for f in DLLS), "of 3")
    nodes = sorted(Path("/sys/bus/hid/devices").glob("0003:19F7:0095.*/hidraw/hidraw*"))
    if not nodes:
        print("No Duo HID interface (19f7:0095) detected. Check the USB data connection.")
    for node in nodes:
        device = Path("/dev") / node.name
        print(device, "read/write access:", os.access(device, os.R_OK | os.W_OK))


def uninstall():
    check_ownership()
    if ROOT.exists():
        backup = ROOT.with_name(NAME + ".backup-" + str(time.time_ns()))
        ROOT.rename(backup)
        print("Retained Wine data in", backup)
    if DESKTOP.exists():
        DESKTOP.unlink()
        refresh_menu()
    print("Menu entry removed. Any system udev rule remains in place.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    sub = parser.add_subparsers(dest="action", required=True)
    setup = sub.add_parser("install", help="install or repair DXVK and the shortcut")
    setup.add_argument("--installer", type=Path, help="local RØDE Windows ZIP or MSI")
    setup.add_argument("--allow-untested", action="store_true", help="accept an unpinned local MSI")
    check = sub.add_parser("doctor", help="show local checks without opening the mixer")
    for item in (setup, check):
        item.add_argument("--dxvk-dir", help="directory containing the three x64 DXVK DLLs")
    sub.add_parser("launch", help="start the installed app")
    sub.add_parser("uninstall", help="remove shortcut and archive the managed Wine folder")
    args = parser.parse_args()
    if args.action == "doctor":
        doctor(args)
        return
    require(os.geteuid() != 0, "Run as your desktop user. Never run Wine with sudo.")
    if args.action == "install":
        require(sys.platform == "linux" and platform.machine() == "x86_64",
                "This release targets x86-64 Linux.")
        install(args)
    elif args.action == "launch":
        launch()
    else:
        uninstall()


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        sys.exit(f"duo: {exc}")
