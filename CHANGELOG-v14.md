# WE Bridge v14 — v11 export recovery + direct GUI settings

**Basis:** User-supplied `we-bridge(2).zip` (31 December 2026), with the encoder/handshake restored from the separately verified `we-video-v11.zip`. This is an update of the current `we-bridge` directory, not an instruction to run an obsolete v11 host.

## Evidence from the report

- Settings capture works on the user's current build: `gui_saved=6`, `accepted=6`, `unmatched=0`, `pending=0`, `scene_matched=1`.
- The video reader produced `snapshot ready` and media engine returned `SetSourceFromByteStream 00000000`. This is distinct from the writer error.
- At `3840x1620 30 fps`, the new resource watcher logged `available_mib=2205 psi_full_pct=5` and `memory_stall`. Its source killed the encoder whenever PSI full reached 5%; the writer later reported `Host error or timeout at stage 00000003`, followed by a stage-1 failure. The exact causal sequence for every failed export cannot be proven from the summarized output alone, but the abort policy is a concrete failure path.
- `bin/mfreadwrite.dll` is byte-identical between the supplied bridge and v11, so replacing that DLL cannot fix a Linux host that intentionally stops its encoder.

## Source changes

- `host.py`: restored original v11-style FFmpeg invocation and sink handshake. Removed fixed producer pacing, automatic process termination based on global PSI, and the session-wide blocked flag. Kept high-quality output, audio mux, and MP4 copy.
- `host.py`: retained the latest GUI snapshot injection and scene persistence, desktop flip/color/rate filters, source-quality promotion for export, validated file ownership, and automatic restore of temporary DLLs.
- `host.py`: explicit `EXPORT ERROR` logging, allowing report collection after failure.
- `tests/test_v11_export_recovery.py`: static invariant and bad-PSI regression. Existing end-to-end tests cover 900-frame handoff and GUI property persistence.
- Other GUI and video files (including native DLLs) are copied **unchanged** from the supplied bridge. No sandbox bypass was added.

## Caveats

- No actual Wallpaper Engine renderer/Proton on the test machine. Tests use Wine ABI mocks, simulated WE writer, FFmpeg and synthetic GUI. Confirm the result on the user's desktop.
- Returning to the proven v11 pacing restores capacity for heavier loads. Removing the overly strict PSI killer also removes that automatic emergency cancellation: if the computer had previously frozen, begin with a smaller export and keep a resource monitor open.
- The current UI hook recognizes a specific build; if Steam updates the vendor JS, it intentionally does not patch unknown files. Status will fall back to MSAA and may not save every setting.
