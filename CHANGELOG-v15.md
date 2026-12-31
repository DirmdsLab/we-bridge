# WE Bridge v15 - GUI color options during MPKG export

Update of **v14**, installed into the same `we-bridge/` directory. The native
writer, reader, media engine, audio, panel binary, Windows GUI helper and v11
FFmpeg handshake are **unchanged**. No clipboard, manual JSON import, or
`--no-sandbox` switch is added.

## Why color correction was missing

The v14 Linux host read `wec_sat` in its color filter while Wallpaper Engine
stores the actual **saturation slider** as `wec_sa`. The v14 GUI export snapshot
also collected `wec_sat`, so native saturation never reached the encoder. The
user's earlier `config.json` contained `wec_e: true, wec_sa: 100`, directly
confirming the key used by the installed application. Other recognized WE
sliders are `wec_brs`, `wec_con` and `wec_hue` (neutral 50).

## Changes

- `gui/properties.js`: includes the real `wec_sa` and the canonical other
  built-in color keys in the single-wallpaper export snapshot. Keeps the
  snapshot limited to its wallpaper and monitor and captures supported RGB
  scene color values as three normalized `0..1` components. Supports native
  RGB strings, an RGB Vec3, and CSS `#RRGGBB` from a GUI callback without
  changing the original WE callback packet.
- `gui/properties.js`: allows the typed `schemecolor` scene-property override
  when the renderer's property map is scalar and that key belongs to the
  selected editor's real default properties. Previously it was excluded.
  Never injects unknown scene keys or changes the underlying WE export request.
- `host.py`: uses `wec_sa` in the existing FFmpeg saturation approximation;
  keeps hue, brightness, contrast, flip, playback speed and audio mux unchanged.
- `host.py` and `report.py`: compact safe `EXPORT color enabled ... sa ...
  scheme ... lut ...` diagnostic so users can see whether the color controls
  reached encoding.
- `settings_sync.py`: recognizes all known WE built-in color keys for the
  validated optional presets and accessibility fallback.
- `tests`: regression for RGB snapshot and persistence, the real native color
  key and neutral values, plus the existing FFmpeg chroma regression.

## Limits

- Linux FFmpeg postprocessing approximates WE's built-in global brightness,
  contrast, saturation and hue filters. Exact native shader parity, HDR
  transfer functions and color profiles are **not** proven.
- A `schemecolor` control only affects a scene that actually uses the scheme
  color; the native GUI-to-renderer contract is not fully documented and a
  modified property response may be sanitized later by Wallpaper Engine.
  The native GUI must confirm that the requested scene tint appears in the
  exported MP4. The new diagnostic logs its presence, not proof of rendering.
- Color LUT presets (`wcc_v`, `wcc_amt`) are identified but not baked into
  FFmpeg output. The report marks `lut 1` if an unsupported LUT is selected.
- The recognized Wallpaper Engine UI build is guarded by SHA-256. If Steam
  updates it, direct hooks intentionally refuse an unrecognized build.

## Install and verify (Fish)

1. Exit WE completely through its tray and stop the current host using Ctrl+C.
2. Run:

   ```fish
   set we "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common/wallpaper_engine"
   unzip -o "$HOME/Downloads/we-bridge-v15.zip" -d "$we"
   python3 "$we/we-bridge/host.py"
   ```

3. Leave Steam Launch Options at:

   ```text
   bash ./we-bridge/launch.sh %command%
   ```

4. In the GUI, enable **Show color options**, change Saturation to a visually
   obvious value (e.g. 0 or 100), change a scene checkbox, then export with
   **Send to Mobile Device > Export .mpkg > High Performance**. No manual
   save/Share JSON/clipboard required. Test without the Lite export workaround.
5. Before another launch, inspect:

   ```fish
   python3 "$we/we-bridge/report.py"
   ```

   For example: `EXPORT color enabled 1 brs 50 con 50 sa 100 hue 50 scheme 1 lut 0`.
   `sa -1` means the export ticket did not contain the expected saturation
   control; `enabled 0` means Show color options was off. The log shows
   capture, not a pixel-perfect visual guarantee. Compare the actual MP4.

## Local verification

- `node tests/ui.js`: captures, stages and persists real `wec_sa` plus RGB.
- `python3 -m unittest discover -s tests`: 103 tests passed on the development
  container prior to the final reporter adjustment; targeted v15 and reporting
  tests were rerun after this adjustment.
- `python3 tests/export/check.py`: FFmpeg H.264/AAC and chroma tests, with
  real grayscale saturation at `wec_sa=0`.
- `python3 tests/combined.py` as an unprivileged user: 900 frames at 30 FPS,
  MP4 copy identical and temporary DLL cleanup verified.
- `bash tests/test.sh`, `bash reader/test.sh`, `bash gui/test.sh`: passed.
- Compared SHA-256 of media binaries, source engine/reader/writer, audio and
  UI panel with v14: all unchanged.

**Real WE/Proton color export is still to be confirmed on the user's PC.**
