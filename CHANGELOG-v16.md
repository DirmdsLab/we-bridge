# WE Bridge v16 — GUI crash regression containment

Base: v15. This updates the existing `we-bridge` folder, not a second host.

## Evidence from the user's v15 report

- GUI main PID 492 exited after 28.533 seconds with `0xc0000005`.
- Renderer PID 432 remained alive, and no new writer activity was observed.
- No new GUI dump and no Proton trace were available; the crash location/cause is **not proven**.
- GUI state observer `GUI MSAA hook = 0` is a failed fallback hook, **not** an exception code.
- v15 changes relative to the user-confirmed exporting v14 changed only Python color paths and
  `gui/properties.js`; all DLL binaries (reader/writer/media/panel) are unchanged.

## Containment

1. Reset the GUI hook logic to v14's previously functioning path, keeping the real `wec_sa`
   saturation capture and v15's Linux FFmpeg `wec_sa` color filter.
2. Keep all GUI checkbox/slider state, snapshot and native exporter calls; no clipboard flow.
3. Keep `schemecolor` in export metadata if present, but **do not add missing `schemecolor`
   into the native response** until its wire contract is verified. Existing native keys
   continue to use the original v14 type-matching logic.
4. Do not alter host encoder, writer, reader, video/audio DLLs, Proton overrides, or sandbox
   configuration. The fix is a regression containment, **not proof** that `0xc0000005`
   is eliminated. We do not have a minidump from the session.
5. Reporter explicitly distinguishes GUI access violation from video/encoder faults.

## Install (Fish)

Close WE fully via tray, stop the existing host, then extract the v16 ZIP into the WE root:

```fish
set we "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common/wallpaper_engine"
unzip -o "$HOME/Downloads/we-bridge-v16.zip" -d "$we"
python3 "$we/we-bridge/host.py"
```

Steam Launch Options (unchanged):

```text
bash ./we-bridge/launch.sh %command%
```

Test GUI for >= 1 minute, change a checkbox, adjust global saturation and export one scene.
Check `python3 "$we/we-bridge/report.py"` after closing. No `--no-sandbox`.

If GUI still exits 0xc0000005, close WE completely, set Launch Options to
`bash ./we-bridge/launch.sh --debug %command%` **for one diagnostic run**, reproduce,
and collect `we-bridge/steam-431960.log` and the newest `bin/wallpaperui*.mdmp` if
created. Restore normal Launch Options after the diagnostic run; debug logging
adds overhead. Do not delete the config or Wine prefix. Verify private paths/content
before uploading a raw log/dump.
