# RØDECaster Duo on Linux

Run the Windows [RØDECaster App](https://rode.com/en/apps/rodecaster-app) from the Linux application menu. This unofficial installer sets up [Wine](https://www.winehq.org/), installs the fonts bundled with the app, and puts three matching [DXVK](https://github.com/doitsujin/dxvk) libraries next to the executable so the interface redraws when you click the mixer.

**Scope** — One RØDECaster Duo setup worked on CachyOS with the hardware and software below. The installer automates those steps. It is an experimental community release. [RØDE does not officially support Linux](https://help.rode.com/hc/en-us/articles/9028082796175-Are-R%C3%98DE-USB-Products-Supported-on-Linux-Computers).

| Component | Working configuration |
| --- | --- |
| Hardware | RØDECaster Duo, USB ID `19f7:0095`, firmware 1.7.6 |
| Host | CachyOS x86-64, NVIDIA graphics, PipeWire 1.6.12 |
| Windows app | RØDECaster App 2.0.118 |
| Compatibility layer | Wine 11.23 and the x64 DXVK set from Proton-CachyOS SLR |

The installer creates a separate Wine folder. It leaves the default Wine prefix, existing manual installations, PipeWire routing, firmware and microphone presets alone. It needs no recording or audio capture. If you already have a working manual installation, there is no need to install a second copy.

## Quick start

Download the source ZIP from GitHub, extract it and open a terminal in the directory containing `duo.py`. All commands below work in Fish and Bash. Run them as your desktop user.

### 1. Check the prerequisites

Use x86-64 Linux, Python 3.10+, a desktop Wine installation with `wineboot`, a working Vulkan driver, curl, 7-Zip (`7z` or `7zz`) and a matched set of 64-bit DXVK libraries. A USB data cable is required for mixer control. Connect the Duo over USB 1 and close other copies of the control app.

For CachyOS or Arch, these packages provide the common tools. Skip this command if you already have them or use a different Wine package.

```sh
sudo pacman -S --needed python wine curl 7zip desktop-file-utils vulkan-tools
```

```sh
python3 duo.py doctor
```

Look for a **DXVK source** and **read/write access: True**. Missing app files are expected before installation. Only one of `7z` and `7zz` is required. The diagnostic reads device metadata without opening the mixer.

**If DXVK is missing**, extract an [official DXVK release](https://github.com/doitsujin/dxvk/releases) and use its `x64` folder with `--dxvk-dir` in step 3. The installer also looks for CachyOS Proton, common system packages and Steam Proton installations. Other combinations of Wine, DXVK and drivers are unverified.

### 2. Allow USB control if needed

Skip this section if the diagnostic already reports read/write access. If no interface appears, check the cable and port first. This rule is for the Duo with ID `19f7:0095` on systems using udev and systemd-logind. It gives the active local user access to that model's HID interface. It does not grant access to every HID device.

Inspect [the rule](70-rodecaster-duo.rules) first. If a rule with the same filename exists, compare the files before deciding whether to change it. The copy command skips an existing file.

```sh
sudo cp -n 70-rodecaster-duo.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger --settle --subsystem-match=hidraw --property-match=ID_VENDOR_ID=19f7 --property-match=ID_MODEL_ID=0095
python3 duo.py doctor
```

If access still fails, reconnect the USB cable when the mixer is idle and rerun the diagnostic. Reconnecting interrupts audio. Never run the installer or Wine as root.

### 3. Install and open

```sh
python3 duo.py install
```

The command retrieves the Windows ZIP from RØDE over HTTPS. Review and complete the installer prompts. If the app opens during setup, close it so setup can finish installing the fonts. Once the terminal reports success, open **RØDECaster Duo (Wine + DXVK)** from the application menu or run the following.

```sh
python3 duo.py launch
```

Click the Duo and open a settings page. Minimize and restore the window to check that it still draws correctly. Test while the device is idle. Use the mixer's own update process or a supported platform for firmware updates.

## Installer options

| Goal | Command |
| --- | --- |
| Supply DXVK yourself | `python3 duo.py install --dxvk-dir /path/to/dxvk/x64` |
| Use an existing official ZIP or MSI | `python3 duo.py install --installer "/path/to/RODECaster_App_WIN.zip"` |
| Repair the menu and refresh the three libraries | Close the app and run `python3 duo.py install` again |
| Check files and permissions | `python3 duo.py doctor` |
| Remove the menu entry and archive the installation | Close the app and run `python3 duo.py uninstall` |

You can combine `--installer` and `--dxvk-dir`. If you used a custom DXVK path, pass it again for repairs. Use files from a trusted source. The architecture check cannot tell whether three unrelated libraries work together.

### When RØDE changes the download

Automatic installation accepts only the exact MSI from the working 2.0.118 download. Its SHA-256 is `d197294d3688f55c306f84dcd4f49e90ff13b4030e5270431c0ca3e5d25b917d`. This is a community compatibility check, not a signature from RØDE. A repackaged ZIP with the same MSI works.

If the installer reports an unknown build, it stops before executing the MSI. To test a newer build, obtain it from [RØDE](https://rode.com/en/apps/rodecaster-app), check the source and review the changes first. The following explicitly accepts a different **local** build. It may fail if RØDE has changed the layout or fonts.

```sh
python3 duo.py install --installer "/path/to/new-official.zip" --allow-untested
```

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Audio works but no Duo appears | Check the USB ID and the HID permissions in step 2. Close the app before retrying. A working audio connection alone does not establish control access. |
| Missing fonts | Close the app. Rerun install and complete the separate fonts installer. The app expects the four RØDE Noto Sans files included in the Windows package. |
| Clicks do nothing or the restored window turns black | Launch from the new menu entry. Run `vulkaninfo --summary` and verify the GPU is listed. Check for 3 of 3 DXVK libraries with `doctor`. |
| Crash mentioning `DXGID3D10CreateDevice` | Close the app and reinstall with all three DXVK libraries from one x64 directory. Mixing a DXVK `dxgi.dll` with the built-in Wine D3D10/11 libraries caused this crash on the original system. |
| Menu entry missing | Log out and back in, or on KDE Plasma run `kbuildsycoca6`. Try `python3 duo.py launch` for terminal diagnostics. |

## What gets installed

Under `$XDG_DATA_HOME` (normally `~/.local/share`), the project creates the following.

- `rodecaster-duo-linux/prefix/` contains the Windows app, its fonts and a dedicated Wine environment.
- `rodecaster-duo-linux/duo.py` runs the app after you delete the extracted source folder.
- `applications/rodecaster-duo-linux.desktop` adds the menu shortcut with a standard audio icon.

The launcher selects `dxgi.dll`, `d3d10core.dll` and `d3d11.dll` from DXVK for this app. It suppresses Wine's automatic menu entries in the dedicated prefix. Wine runs with your user permissions. A separate prefix is not a security sandbox.

Uninstall prints the location of a timestamped backup. Inspect the backup before deleting it yourself. An optional system USB rule stays installed because other software may use it. If **you created the rule for this project** and no longer need it, compare it with the supplied file, then remove it and reload udev.

```sh
sudo rm /etc/udev/rules.d/70-rodecaster-duo.rules
sudo udevadm control --reload-rules
```

The change applies on the next reconnect.

## Contributing

Run `python3 -m unittest discover -s tests -v` before submitting changes. Tests use temporary directories and simulated Wine commands. They need no hardware, network, live audio or administrator rights. If available, `udevadm verify ./70-rodecaster-duo.rules` checks the USB rule. See [CONTRIBUTING.md](CONTRIBUTING.md) for the manual test checklist.

Reports from other distributions are welcome. Include the app, firmware, Wine and DXVK versions, GPU, desktop session and the last successful step. Redact usernames, serial numbers and personal paths. Please keep recordings, settings, Windows installers and Wine folders out of issues and pull requests.

## Credits and licensing

This independent project is unaffiliated with RØDE. The [MIT license](LICENSE) covers this project's original code and documentation. The RØDE application, fonts, Wine, DXVK and Proton are obtained separately and retain their own terms. No vendor binaries or logos are included.

Thanks to the [DXVK project](https://github.com/doitsujin/dxvk), the [JUCE repaint discussion](https://github.com/robbert-vdh/yabridge/issues/390) and the [RØDECaster Video Linux project](https://github.com/infinityespi/rodecaster-linux) for documenting related Wine issues. This Duo setup uses USB HID and an unmodified application executable.
