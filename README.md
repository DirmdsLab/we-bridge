# WE Bridge - Installation and Usage Guide (v18)

**Tested reference setup:** Wallpaper Engine **2.9.74 x64**, **Steam Flatpak**, **GE-Proton11-20**, NixOS, Fish, and **Scene DX11 (HDR Support)**.

WE Bridge runs the Windows version of Wallpaper Engine through Proton to preview scene/video wallpapers, automatically preserve recognized **Wallpaper Settings** changes, and support **Send to Mobile Device -> Export `.mpkg`**. When the host receives an MP4 export from WE, it can also save a copy to `~/Videos/WE-Exports`.

WE Bridge does **not** install Wallpaper Engine or Workshop content, and it does not integrate wallpapers with the Linux desktop.

> **Release scope:** v17 introduced documentation and the Bash gateway, building on the v16 media implementation. v18 adds a resizable preview window. The encoder, writer, stream reader, video/audio DLLs, GUI properties, and automatic settings persistence were not changed for the resize feature. Always exit Wallpaper Engine completely and stop the previous host before updating.

## Quick start (after installation)

Run these commands from your `wallpaper_engine` directory in either Fish or Bash:

```bash
bash ./we-bridge/bridge.sh doctor    # Check game path, steamapps, Proton prefix, and GE-Proton11-20
bash ./we-bridge/bridge.sh start     # Start the host, then click Play in Steam
bash ./we-bridge/bridge.sh report    # Show the most recent report without starting WE
```

Set the following **once** in Steam -> Wallpaper Engine -> **Properties -> Launch Options**:

```text
bash ./we-bridge/launch.sh %command%
```

No permanent Fish `set -U we_bridge`, Bash `export we_bridge`, shell-level `WINEDLLOVERRIDES`, persistent `WINEPREFIX`, or edits to `config.fish`/`.bashrc` are needed. The gateway passes paths as process arguments. `launch.sh` applies game-specific overrides **only to the Steam/Proton process it starts**; the parent terminal environment is not modified.

## 1. Requirements

- Linux x86-64, Steam, a Steam account, and a purchased copy of **Wallpaper Engine** (AppID `431960`).
- Python 3.10+, Bash, `unzip`, FFmpeg with the `libx264` encoder, `ffprobe`, and `mpv` or `ffplay` for audio.
- **Recommended reproducible runtime: GE-Proton11-20.** Do not silently substitute Proton Experimental or the latest GE-Proton release when comparing behavior with the tested setup. [Official GE-Proton11-20 release](https://github.com/GloriousEggroll/proton-ge-custom/releases/tag/GE-Proton11-20).

Example NixOS packages (merge these into your **existing** package list; do not declare `environment.systemPackages` twice):

```nix
environment.systemPackages = with pkgs; [
  python3 bash coreutils unzip ffmpeg-full mpv
];
```

Apply changes with `sudo nixos-rebuild switch` when applicable. On other Linux distributions, install the equivalent dependencies through the distribution's package manager. Verify the encoder:

```bash
ffmpeg -hide_banner -encoders | grep -w libx264
```

### Steam Flatpak

If Steam Flatpak is not installed yet:

```bash
flatpak install flathub com.valvesoftware.Steam
flatpak run com.valvesoftware.Steam
```

On NixOS, Flatpak can be enabled with `services.flatpak.enable = true;`. If Steam is already installed, **do not install a second copy**. For Steam libraries on another SSD/HDD, allow Steam Flatpak to access that specific library directory (replace the example path with the real path), then restart Steam:

```bash
flatpak override --user --filesystem="/mnt/SteamLibrary" com.valvesoftware.Steam
```

Steam native is also supported by the gateway, but the reference setup uses Steam Flatpak.

## 2. Install GE-Proton11-20

### Option A - ProtonUp-Qt (recommended)

1. **Quit Steam completely** using Steam -> Exit, rather than merely closing its window.
2. Install and open [ProtonUp-Qt](https://flathub.org/apps/net.davidotek.pupgui2):

   ```bash
   flatpak install flathub net.davidotek.pupgui2
   flatpak run net.davidotek.pupgui2
   ```

3. In **Install for**, select **Steam (Flatpak)** (not native Steam or Lutris) for this setup.
4. Click **Add version** -> select **GE-Proton** -> select **GE-Proton11-20** -> **Install**.
5. Restart Steam. Open **Library -> Wallpaper Engine -> Properties -> Compatibility**.
6. Enable **Force the use of a specific Steam Play compatibility tool**, then select **GE-Proton11-20**. The displayed name may have an architecture or Flatpak suffix.
7. Start the **64-bit** Wallpaper Engine application once to initialize the Proton prefix, then exit fully through the system tray.

ProtonUp-Qt supports Steam Flatpak and native Steam. Select **11-20 explicitly** rather than relying on a *Latest* option.

### Option B - Manual installation (pinned release)

Download **`GE-Proton11-20-x86_64.tar.gz`** from the [official release page](https://github.com/GloriousEggroll/proton-ge-custom/releases/tag/GE-Proton11-20). Before extraction, verify the downloaded archive against the checksum included in the original project documentation:

```bash
cd "$HOME/Downloads"
printf '%s  %s\n' '7a5212a5ef8329daebd726afa45db6281f8e9d7d7b1f9da17db3020f8c22bff1' 'GE-Proton11-20-x86_64.tar.gz' | sha256sum -c -
```

The checksum was sourced from the [Flathub Proton-GE manifest](https://github.com/flathub/com.valvesoftware.Steam.CompatibilityTool.Proton-GE/blob/master/com.valvesoftware.Steam.CompatibilityTool.Proton.yml). **Do not extract an archive that fails verification.** For Steam Flatpak:

```bash
mkdir -p "$HOME/.var/app/com.valvesoftware.Steam/data/Steam/compatibilitytools.d"
tar -xf "$HOME/Downloads/GE-Proton11-20-x86_64.tar.gz" \
  -C "$HOME/.var/app/com.valvesoftware.Steam/data/Steam/compatibilitytools.d"
```

Restart Steam and select the compatibility tool under Wallpaper Engine's Compatibility settings. For **native Steam**, use `~/.steam/steam/compatibilitytools.d` instead of the Flatpak directory. See the [GE-Proton installation wiki](https://github.com/GloriousEggroll/proton-ge-custom/wiki/Installation).

## 3. Install or update WE Bridge

1. Exit Wallpaper Engine **completely** from the system tray until Steam shows **Play**. Press **Ctrl+C** in the previous host's terminal and let its cleanup finish. Never overwrite the DLLs while the game or host is running.
2. In Steam, open Wallpaper Engine -> **Manage -> Browse local files**. Open a terminal in the directory containing `launcher.exe` and `bin/wallpaperui.exe`.
3. **Clone the public GitHub repository** into the Wallpaper Engine directory. From the game directory run:

   ```bash
   git clone https://github.com/DirmdsLab/we-bridge.git we-bridge
   bash ./we-bridge/bridge.sh doctor
   ```

   This creates `wallpaper_engine/we-bridge/`, containing `bridge.sh` and the other bridge files. If `we-bridge/` already exists from a previous ZIP-based installation, **do not clone over it**. With Wallpaper Engine and the host fully stopped, back it up first:

   ```bash
   mv ./we-bridge "./we-bridge.backup.$(date +%Y%m%d-%H%M%S)"
   git clone https://github.com/DirmdsLab/we-bridge.git we-bridge
   bash ./we-bridge/bridge.sh doctor
   ```

   For future updates to an existing Git clone, instead run:

   ```bash
   git -C ./we-bridge pull --ff-only
   bash ./we-bridge/bridge.sh doctor
   ```

   If `git pull` reports local modifications or a divergent branch, review them before updating. Do not use `git reset --hard` just to force an update. Back up bridge state and settings before replacing an older installation.

4. Set **Steam -> Wallpaper Engine -> Properties -> Launch Options** to exactly:

   ```text
   bash ./we-bridge/launch.sh %command%
   ```

   You only need to set this once. Do **not** append `--no-sandbox`, manual `WINEDLLOVERRIDES=...`, `WINEDEBUG=...`, or a second `%command%`.

5. Start the host:

   ```bash
   bash ./we-bridge/bridge.sh start
   ```

   Keep the host terminal open. Click **Play** in Steam, use Wallpaper Settings, and export scenes as needed. When finished, **exit WE through the tray first**, then press Ctrl+C in the host terminal.

## Known Issues

### Wallpaper Engine UI Crash (0x80000003)

Wallpaper Engine may display a crash dialog caused by `wallpaperui.exe` with error code `0x80000003`.

**Temporary workaround:**
- Ignore the crash dialog and do not click **OK**.
- Wallpaper Engine will continue to function normally while the dialog remains open.
- Clicking **OK** will close the GUI.
- If the GUI closes, it can be reopened through the system tray icon.

This issue can be safely ignored for now, as it does not prevent Wallpaper Engine from functioning.


### No persistent environment variables

`bridge.sh` discovers the `steamapps` path from the installed game and, when present, the Proton prefix at `compatdata/431960/pfx`. It can also inspect Steam library entries in `libraryfolders.vdf`. Paths are passed to the host through `--steamapps` and `--prefix`; the gateway does **not** create universal Fish variables, modify your permanent `PATH`, or edit Steam configuration files. `launch.sh` sets `WINEDLLOVERRIDES` for the game process based on the DLLs staged by the host.

You can invoke the gateway from **any working directory** using an absolute script path. For the typical Steam Flatpak location:

```bash
bash "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common/wallpaper_engine/we-bridge/bridge.sh" start
```

If your Steam library is on a different SSD/HDD, use the actual installed path to `we-bridge/bridge.sh`; the script will resolve the game and prefix locations. No `set we=...` is required.

If you previously configured a universal Fish variable named `we_bridge`, you can optionally remove that old setting **once** in Fish with `set -eU we_bridge`. This is not required for the gateway to work.

## 4. Preview, Wallpaper Settings, and MPKG export

1. Start the host with `bash ./we-bridge/bridge.sh start`, then launch **64-bit** Wallpaper Engine from Steam.
2. Select a wallpaper and edit its checkboxes, sliders, or colors in the GUI. The bridge automatically saves changes it recognizes. **Share JSON or clipboard operations are not required.** If the installed GUI build is not recognized, check the host messages and `auto-status.json`.
3. Export via **Send to Mobile Device -> Export `.mpkg` -> High Performance -> Keep original aspect ratio -> Original -> 30 FPS**. Allow WE to finish packaging. If MP4 copying is enabled, the copy is saved in `~/Videos/WE-Exports`.
4. **Resize the preview window (new in v18):** drag an edge or corner of **WE Video Preview**. You can also use the maximize button or double-click the title bar. Embedded wallpaper renderer windows follow the preview's client area, including after switching wallpapers. If the decorations are difficult to grab on Hyprland, use your configured window-manager resize shortcut.
5. **Window size does not change the decoding resolution.** The preview decoder remains limited to approximately **960x540 at 20 FPS**; enlarging the window scales the display. Export resolution and quality are determined by WE's export dialog. There is no need to start the host with `--lite` or change `WINEDLLOVERRIDES` manually.

**Color note:** Global WE Brightness, Contrast, Saturation, and Hue controls are approximated by FFmpeg filters rather than reproduced pixel-for-pixel from the WE renderer. `schemecolor` affects a scene only if that scene uses the property. Custom LUTs are not emulated.

## 5. Gateway commands and troubleshooting

| Command | Purpose |
| --- | --- |
| `bash ./we-bridge/bridge.sh start` | Detect Steam/WE paths and start the host with process-local settings; then click Play in Steam. |
| `bash ./we-bridge/bridge.sh doctor` | Check `steamapps`, Proton prefix, GE-Proton11-20, Python, and FFmpeg without modifying files. |
| `bash ./we-bridge/bridge.sh report` | Show the latest session diagnostics without starting WE. |
| `bash ./we-bridge/bridge.sh report --full` | Show detailed diagnostics; may include sensitive file paths and logs. |
| `bash ./we-bridge/bridge.sh cleanup` | Remove managed temporary patches **only after WE and the host have fully stopped**. |
| `bash ./we-bridge/bridge.sh start --output "$HOME/Videos/WE-Exports"` | Change the MP4 copy directory for this host session. |
| `bash ./we-bridge/bridge.sh start --no-copy` | Export `.mpkg` without keeping an additional MP4 copy. |

For unusual installation layouts, `bridge.sh` also accepts `--game-dir PATH`, `--steamapps PATH`, and `--prefix PATH`. These are checked against the selected game installation to avoid using a different library inadvertently. Run `bridge.sh --help` for details.

- **GUI crashes but the wallpaper keeps playing:** run `report`. For one diagnostic session, temporarily change Steam Launch Options to `bash ./we-bridge/launch.sh --debug %command%`, then restore the normal options. Logs and dumps may include personal data.
- **MPKG export fails:** make sure the host was running before the game started; choose High Performance and inspect the writer status in the report. Do not run two bridge hosts at once; fully exit before switching sessions.
- **Settings are not persisted:** inspect `we-bridge/auto-status.json`, especially `gui_saved`, `accepted`, `unmatched`, and `pending`. See `CHANGELOG-v16.md` for `schemecolor` limitations.
- **Conflicting DLLs or rollback failure:** do not manually delete `bin/.we-video-v1.json`, `we-bridge/.ui-state.json`, GUI backups, or the Proton prefix. The gateway's `cleanup` command uses the original safe restore mechanism and refuses unrelated files.

### If the preview still cannot be resized

Confirm that **v18** was extracted **after fully exiting Wallpaper Engine and stopping the previous host**. The updated `we-bridge/panelhost.exe` must replace the old file. After starting the host and clicking Play, drag the border of **WE Video Preview**, not the separate `wallpaperui.exe` selection window. Resize diagnostics are recorded in `we-bridge/session.log` as `Preview client width` and `Preview renderer windows resized` (when embedded renderer windows change dimensions). Desktop-mode window behavior outside `--preview` was intentionally left unchanged.

## 6. Building from source and running tests

The v18 release package includes prebuilt Win64 helpers and DLLs. If your Git checkout does not include generated binaries, build them from source before starting the host. Building from source requires a PE64-capable GCC/MinGW toolchain, GNU binutils, Node.js for GUI tests, and FFmpeg. From `we-bridge/` run:

```bash
bash rebuild.sh
bash test.sh
python3 tests/verify_ui.py
```

**Run tests only while WE and the host are stopped.** Some tests use mocks and FFmpeg and do not start the actual Wallpaper Engine application.

## Security scope and references

`launch.sh` rejects arguments that disable CEF sandboxing. The Userenv compatibility bridge does **not** implement a complete Windows sandbox. Do not run this project with `sudo`, and only use wallpaper/content sources you trust. WE Bridge does not require network ports, permanently modify shell startup files, or automatically read the clipboard.

- [Official GE-Proton11-20 release](https://github.com/GloriousEggroll/proton-ge-custom/releases/tag/GE-Proton11-20) and [installation wiki](https://github.com/GloriousEggroll/proton-ge-custom/wiki/Installation).
- [ProtonUp-Qt](https://github.com/DavidoTek/ProtonUp-Qt) for installing GE-Proton on Steam Flatpak/native.
- [Steam Flatpak](https://github.com/flathub/com.valvesoftware.Steam) and [Wallpaper Engine command-line documentation](https://help.wallpaperengine.io/en/functionality/cli.html).
- [FFmpeg filters](https://ffmpeg.org/ffmpeg-filters.html), [Wine Media Foundation IDL](https://github.com/wine-mirror/wine/blob/master/include/mfreadwrite.idl), and [Microsoft IMFByteStream](https://learn.microsoft.com/en-us/windows/win32/api/mfobjects/nf-mfobjects-imfbytestream-getcurrentposition).

Unofficial community project, not affiliated with Wallpaper Engine, Valve, GE-Proton, or Wine.
