#!/usr/bin/env bash
# Standalone gateway smoke tests: fake Steam library + fake host/report.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export HOME="$tmp/Home Space"
mkdir -p "$HOME"

fail() { echo "FAIL: $*" >&2; exit 1; }
contains() { grep -F -- "$2" <<< "$1" >/dev/null || fail "expected: $2; got: $1"; }
make_game() {
  local loc=$1
  mkdir -p "$loc/we-bridge" "$loc/bin"
  : > "$loc/launcher.exe"
  : > "$loc/bin/wallpaperui.exe"
  cp "$here/bridge.sh" "$loc/we-bridge/bridge.sh"
  cat > "$loc/we-bridge/host.py" <<'PY'
import os,sys
print('host args:',repr(sys.argv[1:]))
for name in ('WINEDLLOVERRIDES','WINEDEBUG','PROTON_LOG','PROTON_LOG_DIR','WE8_SKIP_PROBE'):
 print('host env',name,repr(os.environ.get(name)))
PY
  cat > "$loc/we-bridge/report.py" <<'PY'
import sys
print('report args:',repr(sys.argv[1:]))
PY
}

# Flatpak Steam: installed in the default library; spaces in HOME must work.
steam="$HOME/.var/app/com.valvesoftware.Steam/data/Steam"
game="$steam/steamapps/common/wallpaper_engine"
make_game "$game"
mkdir -p "$steam/steamapps/compatdata/431960/pfx/drive_c/windows/system32"
: > "$steam/steamapps/compatdata/431960/pfx/drive_c/windows/system32/mfreadwrite.dll"
mkdir -p "$steam/compatibilitytools.d/GE-Proton11-20-x86_64"
: > "$steam/compatibilitytools.d/GE-Proton11-20-x86_64/proton"

# No permanent variables; parent shell retains its own values.
export WINEDLLOVERRIDES='legacy=n'
export WINEDEBUG='+all'
export PROTON_LOG=1
export PROTON_LOG_DIR="$tmp/log"
export WE8_SKIP_PROBE=1
out=$(cd /; bash "$game/we-bridge/bridge.sh" start --output "$tmp/My Export")
contains "$out" "--steamapps"
contains "$out" "$steam/steamapps"
contains "$out" "$steam/steamapps/compatdata/431960/pfx"
contains "$out" "$tmp/My Export"
for name in WINEDLLOVERRIDES WINEDEBUG PROTON_LOG PROTON_LOG_DIR WE8_SKIP_PROBE; do
  contains "$out" "host env $name None"
done
[[ "$WINEDLLOVERRIDES" == 'legacy=n' && "$WINEDEBUG" == '+all' && "$PROTON_LOG" == 1 ]] || fail 'Parent environment changed'

doctor=$(cd /; bash "$game/we-bridge/bridge.sh" doctor)
contains "$doctor" 'GE-Proton11-20-x86_64'
contains "$doctor" 'bash ./we-bridge/launch.sh %command%'
contains "$doctor" "$game"
report=$(bash "$game/we-bridge/bridge.sh" report --full)
contains "$report" '--full'
contains "$report" "--we"
clean=$(bash "$game/we-bridge/bridge.sh" cleanup)
contains "$clean" '--remove'

if bash "$game/we-bridge/bridge.sh" start --steamapps "$tmp/unrelated" >/dev/null 2>&1; then fail 'Accepted unrelated steamapps'; fi
if bash "$game/we-bridge/bridge.sh" start --no-copy --output /tmp/foo >/dev/null 2>&1; then fail 'Accepted conflicting flags'; fi
if bash "$game/we-bridge/bridge.sh" report --output /tmp/foo >/dev/null 2>&1; then fail 'Accepted output in report'; fi

# Secondary library discovery from Steam's libraryfolders.vdf using a standalone
# copy of bridge.sh. User paths are treated as data, never executed.
other="$tmp/Another Drive/Steam Library"
othergame="$other/steamapps/common/wallpaper_engine"
make_game "$othergame"
mkdir -p "$steam/steamapps"
printf '"libraryfolders"\n{\n "1"\n {\n "path" "%s"\n }\n}\n' "$other" > "$steam/steamapps/libraryfolders.vdf"
mkdir -p "$tmp/shortcut"
cp "$here/bridge.sh" "$tmp/shortcut/bridge.sh"
# Explicit path to this alternate library should win over the Flatpak default.
secondary=$(cd /; bash "$tmp/shortcut/bridge.sh" start --game-dir "$othergame" --no-copy)
contains "$secondary" "$othergame"
contains "$secondary" "$other/steamapps"
contains "$secondary" '--no-copy'
# Make default install disappear so VDF is the only discovery route.
mv "$game" "$game.hidden"
discovered=$(cd /; bash "$tmp/shortcut/bridge.sh" doctor)
contains "$discovered" "$othergame"

# Unexpected files and arbitrary install locations must be rejected.
if bash "$tmp/shortcut/bridge.sh" start --game-dir / >/dev/null 2>&1; then fail 'Accepted invalid game'; fi
if bash "$tmp/shortcut/bridge.sh" start --prefix /does-not-exist >/dev/null 2>&1; then fail 'Accepted invalid prefix'; fi

echo 'Gateway tests: OK (default Flatpak, custom library, prefix, env isolation, doctor, report, cleanup, invalid paths)'
