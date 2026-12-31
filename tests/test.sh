#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
gcc -std=gnu11 -Os -mabi=ms -mno-red-zone -fshort-wchar -ffreestanding -fno-stack-protector -fno-asynchronous-unwind-tables -fno-ident -fpie -fno-jump-tables -Wall -Wextra -Werror -c ../src/panel.c -o "$tmp/test.o"
gcc -fshort-wchar -O1 -Wall mock.c "$tmp/test.o" -o "$tmp/app"
for layout in split classic; do
 for vis in stop pause play hidden preview; do
  for target in original direct; do
    "$tmp/app" "--we-$layout-$vis-$target" > "$tmp/log"
    if [[ "$vis" != hidden && "$vis" != preview ]]; then grep -q 'Control exit code = 0' "$tmp/log"; fi
    grep -q 'Window layout (15=complete) = 15' "$tmp/log"
    grep -q 'Attached class, visible WPEDesktopDX11Window' "$tmp/log"
    grep -q 'Host stopped, requests received = 1' "$tmp/log"
    grep -q 'Tracking GUI PID = 449' "$tmp/log"
    grep -q 'GUI exit code = 3228369023' "$tmp/log"
  done
 done
done
GUI_QUERY_DENIED=1 "$tmp/app" --we-split-hidden-original > "$tmp/denied"
test "$(grep -c 'Tracking GUI PID = 449' "$tmp/denied")" = 1
grep -q 'GUI process query unavailable' "$tmp/denied"
GUI_CONCURRENT=1 "$tmp/app" --we-split-hidden-original > "$tmp/concurrent"
for pid in 449 450 451;do
    test "$(grep -c "Tracking GUI PID = $pid" "$tmp/concurrent")" = 1
    test "$(grep -c "GUI exit PID = $pid" "$tmp/concurrent")" = 1
done
grep -q 'GUI exit code = 3228369023' "$tmp/concurrent"
grep -q 'GUI exit code = 3221225477' "$tmp/concurrent"
grep -q 'GUI exit code = 0' "$tmp/concurrent"
GUI_PID_REUSE=1 "$tmp/app" --we-split-hidden-original > "$tmp/reused"
test "$(grep -c 'Tracking GUI PID = 449' "$tmp/reused")" = 2
test "$(grep -c 'GUI exit PID = 449' "$tmp/reused")" = 2
GUI_DENIED_REAPPEAR=1 "$tmp/app" --we-split-hidden-original > "$tmp/reappeared"
test "$(grep -c 'Tracking GUI PID = 449' "$tmp/reappeared")" = 2
test "$(grep -c 'GUI process query unavailable' "$tmp/reappeared")" = 2
GUI_CAPACITY=1 "$tmp/app" --we-split-hidden-original > "$tmp/capacity"
test "$(grep -c 'Tracking GUI PID = ' "$tmp/capacity")" = 8
test "$(grep -c 'GUI exit PID = ' "$tmp/capacity")" = 8
test "$(grep -c 'GUI tracking capacity reached = 8' "$tmp/capacity")" = 1
echo 'GUI handles passed: concurrent exits, PID reuse, denied queries/reappearance and eight-slot limit'
NO_UI=1 "$tmp/app" "--we-split-stop-original" | grep 'Control not sent'
EXISTING=1 "$tmp/app" "--we-split-preview-original" | grep 'Existing Progman'
echo 'Host tests passed (Win64 mock, 20 combinations and existing window)'
folder="$tmp/Games Here/wallpaper_engine"
mkdir -p "$folder/we-bridge"
cp ../launch.sh ../panelhost.exe "$folder/we-bridge/"
touch "$folder"/{launcher.exe,wallpaper64.exe}
cd "$folder"
mkdir bin we-bridge/video
echo test > we-bridge/video/we_video_engine.dll
for f in mfmediaengine.dll bin/{mfmediaengine.dll,.we-video-v1.json,mfreadwrite.dll,we_mfbase.dll};do echo test > "$f";done
cat > "$tmp/fakeproton" <<'TEST'
#!/bin/bash
if [[ "$1" != run || "$2" != */diagnostics64.exe ]]; then
    test "$WINEDLLOVERRIDES" = "${EXPECTED:-we_video_engine=n;mfmediaengine=b;mfreadwrite=n,b}" || exit 14
fi
printf '%s\n' "$@"
TEST
chmod +x "$tmp/fakeproton"
SteamAppId=431960 bash ./we-bridge/launch.sh "$tmp/fakeproton" 'Proton - Experimental' waitforexitandrun "$folder/launcher.exe" -run wallpaper64.exe -nobrowse > "$tmp/got"
printf '%s\n' 'Proton - Experimental' waitforexitandrun "$folder/we-bridge/panelhost.exe" --we-split-preview-original -run wallpaper64.exe -nobrowse --force-renderer-accessibility > "$tmp/want"
diff "$tmp/want" "$tmp/got"
bash ./we-bridge/launch.sh --pause --classic --direct "$tmp/fakeproton" run "$folder/launcher.exe" > "$tmp/got"
grep -q -- '--we-classic-pause-direct' "$tmp/got"
bash ./we-bridge/launch.sh "$tmp/fakeproton" run "$folder/bin/diagnostics64.exe" > "$tmp/got"
grep -q 'diagnostics64.exe' "$tmp/got"
if SteamAppId=7 bash ./we-bridge/launch.sh "$tmp/fakeproton" run "$folder/launcher.exe" 2>/dev/null; then exit 1; fi
WINEDLLOVERRIDES="foo,mfmediaengine=b;MFReadWrite.dll=n;bar=" EXPECTED="foo=b;bar=;we_video_engine=n;mfmediaengine=b;mfreadwrite=n,b" bash ./we-bridge/launch.sh "$tmp/fakeproton" run "$folder/launcher.exe" > "$tmp/got"
grep -q -- '--we-split-preview-original' "$tmp/got"
echo 'Steam command tests passed (spaces, modes, diagnostics, unrelated AppID)'

bash ./we-bridge/launch.sh --preview "$tmp/fakeproton" run "$folder/launcher.exe" > "$tmp/got"
grep -q -- '--we-split-preview-original' "$tmp/got"

cat > "$tmp/trace" <<'TEST'
#!/bin/bash
set -eu
[[ "$PROTON_LOG" = 1 && "$WINEDEBUG" = *+mfplat* && "$WINEDEBUG" = *+seh* && "$WINEDEBUG" = *warn+module* && "$PROTON_LOG_DIR" = "$PWD/we-bridge" ]]
[[ "$3" = --we-split-preview-original ]]
TEST
chmod +x "$tmp/trace"
bash ./we-bridge/launch.sh --preview --trace-media "$tmp/trace" run "$folder/launcher.exe"
echo 'Media trace and preview passed'
cat > "$tmp/debug" <<'TEST'
#!/bin/bash
set -eu
[[ "$PROTON_LOG" = 1 && "$WINEDEBUG" = *+seh* && "$WINEDEBUG" = *+pid* && "$WINEDEBUG" = *warn+module* && "$WINEDEBUG" != *,+mfplat* ]]
TEST
chmod +x "$tmp/debug"
bash ./we-bridge/launch.sh --debug "$tmp/debug" run "$folder/launcher.exe"
echo 'Lightweight exception and module diagnostics passed'
echo old > we-bridge/decoder.log
for f in mfreadwrite.dll we_mfbase.dll;do echo test > "$f";done
cat > "$tmp/checkmode" <<'TEST'
#!/bin/bash
set -eu
[[ "${WE8_SKIP_PROBE:-}" == "${EXPECTED_SKIP:-}" ]]
TEST
chmod +x "$tmp/checkmode"
WE8_SKIP_PROBE=1 bash ./we-bridge/launch.sh --preview "$tmp/checkmode" run "$folder/launcher.exe"
EXPECTED_SKIP=1 bash ./we-bridge/launch.sh --skip-probe --preview "$tmp/checkmode" run "$folder/launcher.exe"
test "$(grep -c 'WE Bridge launch' we-bridge/decoder.log)" = 2
echo 'Reader test and session separation passed'
