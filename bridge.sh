#!/usr/bin/env bash
# WE Bridge entrypoint. All temporary environment changes are restricted to
# child processes. No shell startup file, Steam config, or Proton prefix is edited.
set -euo pipefail

APP_ID=431960
GE_VERSION=GE-Proton11-20
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)

usage() {
  cat <<'EOF'
WE Bridge gateway

Usage:
  bash /path/to/wallpaper_engine/we-bridge/bridge.sh [start|doctor|report|cleanup] [options]

Commands:
  start     Start the Linux host; then press Play in Steam. (default)
  doctor    Print detected Steam, game, Proton, and dependency paths.
  report    Read the latest bridge report without starting WE.
  cleanup   Remove only bridge-managed temporary files (close WE first).

Options:
  --game-dir PATH    Wallpaper Engine installation directory.
  --steamapps PATH   Steam library's steamapps directory.
  --prefix PATH      Existing Proton 431960/pfx directory.
  --output PATH      Copy exported MP4s into this directory (start only).
  --no-copy          Disable MP4 copy (start only).
  --full             Full report history (report only).
  --help             Show this help.

The host gets --steamapps/--prefix explicitly. WINEDLLOVERRIDES and WINEDEBUG
are scoped to the game process by Steam Launch Options' launch.sh, not by this
shell, and are never written to fish, bash, or Steam's global environment.
EOF
}

fail() { printf 'WE Bridge: ERROR: %s\n' "$*" >&2; exit 2; }
warn() { printf 'WE Bridge: WARNING: %s\n' "$*" >&2; }

cmd=start
if (($#)) && [[ $1 != --* ]]; then cmd=$1; shift; fi
case $cmd in start|doctor|report|cleanup) ;; help|-h|--help) usage; exit 0 ;; *) fail "Perintah tidak dikenal: $cmd (gunakan --help)" ;; esac

requested_game=''
requested_apps=''
requested_prefix=''
output=''
no_copy=0
full=0
while (($#)); do
  case $1 in
    --game-dir|--steamapps|--prefix|--output)
      (($# >= 2)) || fail "Nilai untuk $1 belum diberikan"
      [[ -n $2 ]] || fail "Nilai untuk $1 kosong"
      case $1 in
        --game-dir) requested_game=$2 ;;
        --steamapps) requested_apps=$2 ;;
        --prefix) requested_prefix=$2 ;;
        --output) output=$2 ;;
      esac
      shift 2 ;;
    --no-copy) no_copy=1; shift ;;
    --full) full=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) fail "Opsi tidak dikenal: $1" ;;
  esac
done
if [[ $cmd != start && ( -n $output || $no_copy -ne 0 ) ]]; then fail '--output/--no-copy hanya untuk start'; fi
if [[ $cmd != report && $full -ne 0 ]]; then fail '--full hanya untuk report'; fi
if [[ $no_copy -ne 0 && -n $output ]]; then fail '--output dan --no-copy tidak bisa bersamaan'; fi

# Only accept directories with actual game content; do not execute discovered
# strings or trust the Steam library index without checking those files.
is_game() { [[ -f "$1/launcher.exe" && -f "$1/bin/wallpaperui.exe" ]]; }
is_apps() { is_game "$1/common/wallpaper_engine"; }

roots=(
  "$HOME/.var/app/com.valvesoftware.Steam/data/Steam"
  "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam"
  "$HOME/.local/share/Steam"
  "$HOME/.steam/steam"
  "$HOME/.steam/root"
)

# Steam can keep the game on a secondary SSD/HDD library. Parse only quoted
# `path` fields from libraryfolders.vdf; no eval/source/shell expansion.
get_library_paths() {
  local root file line match
  for root in "${roots[@]}"; do
    printf '%s\n' "$root"
    file="$root/steamapps/libraryfolders.vdf"
    [[ -f $file && ! -L $file ]] || continue
    while IFS= read -r line || [[ -n $line ]]; do
      if [[ $line == *'"path"'* ]]; then
        match=$(sed -nE 's/^[[:space:]]*"path"[[:space:]]+"([^"]+)".*/\1/p' <<< "$line")
        [[ -n $match ]] && printf '%s\n' "$match"
      fi
    done < "$file"
  done
}

# Prefer the parent of this bridge; this works even when the library is on a
# custom disk and avoids selecting a second copy of Wallpaper Engine.
game=''
if [[ -n $requested_game ]]; then
  [[ -d $requested_game ]] || fail "Folder game tidak ada: $requested_game"
  game=$(cd -- "$requested_game" && pwd -P)
elif is_game "$SCRIPT_DIR/.."; then
  game=$(cd -- "$SCRIPT_DIR/.." && pwd -P)
elif [[ -n $requested_apps ]]; then
  game="$requested_apps/common/wallpaper_engine"
else
  while IFS= read -r library; do
    if is_game "$library/steamapps/common/wallpaper_engine"; then
      game="$library/steamapps/common/wallpaper_engine"; break
    fi
  done < <(get_library_paths)
fi
[[ -n $game ]] || fail 'Wallpaper Engine tidak ditemukan. Letakkan we-bridge/ di folder game atau gunakan --game-dir.'
is_game "$game" || fail "Folder bukan instalasi Wallpaper Engine yang valid: $game"
game=$(cd -- "$game" && pwd -P)
[[ -d "$game/we-bridge" ]] || fail "Folder we-bridge belum dipasang di $game"
installed=$(cd -- "$game/we-bridge" && pwd -P)
if [[ "$SCRIPT_DIR" != "$installed" ]]; then
  # A standalone copy of just bridge.sh may be launched from a terminal or
  # shortcut. Always use the already-installed bridge files in the game.
  [[ ! -f "$SCRIPT_DIR/host.py" ]] || fail "Ada paket berbeda di $SCRIPT_DIR; pasang paketnya dahulu ke $installed"
  [[ -f "$installed/bridge.sh" ]] || fail "Gateway belum terpasang di $installed"
  SCRIPT_DIR=$installed
fi

apps=$(cd -- "$game/../.." && pwd -P)
if [[ -n $requested_apps ]]; then
  [[ -d $requested_apps ]] || fail "Folder steamapps tidak ada: $requested_apps"
  supplied=$(cd -- "$requested_apps" && pwd -P)
  [[ $supplied == "$apps" ]] || fail "--steamapps harus menunjuk ke library yang berisi game: $apps"
fi
[[ ${apps##*/} == steamapps ]] || fail "Wallpaper Engine harus di steamapps/common/wallpaper_engine: $game"

# Prefix may be stored in a different Steam library from the game. Prefer a
# prefix with an actual 64-bit mfreadwrite.dll; let host.py fallback to GE's
# runtime DLL if the game has not initialized its own prefix yet.
prefix=''
if [[ -n $requested_prefix ]]; then
  [[ -d $requested_prefix ]] || fail "Folder prefix tidak ada: $requested_prefix"
  prefix=$(cd -- "$requested_prefix" && pwd -P)
else
  for candidate in \
    "$apps/compatdata/$APP_ID/pfx" \
    "$HOME/.var/app/com.valvesoftware.Steam/data/Steam/steamapps/compatdata/$APP_ID/pfx" \
    "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/compatdata/$APP_ID/pfx" \
    "$HOME/.local/share/Steam/steamapps/compatdata/$APP_ID/pfx" \
    "$HOME/.steam/steam/steamapps/compatdata/$APP_ID/pfx"; do
    if [[ -f $candidate/drive_c/windows/system32/mfreadwrite.dll ]]; then
      prefix=$(cd -- "$candidate" && pwd -P)
      break
    fi
  done
fi

proton=''
for root in "${roots[@]}"; do
  for name in "${GE_VERSION}-x86_64" "$GE_VERSION"; do
    if [[ -f "$root/compatibilitytools.d/$name/proton" ]]; then
      proton="$root/compatibilitytools.d/$name"
      break 2
    fi
  done
done

if [[ $cmd == doctor ]]; then
  printf 'WE Bridge  | %s\n' "$SCRIPT_DIR"
  printf 'Game       | %s\n' "$game"
  printf 'steamapps  | %s\n' "$apps"
  printf 'Prefix     | %s\n' "${prefix:-belum ditemukan (jalankan WE sekali melalui Steam)}"
  printf 'GE-Proton   | %s\n' "${proton:-$GE_VERSION belum ditemukan di lokasi Steam standar}"
  printf 'Launch Opt | bash ./we-bridge/launch.sh %%command%%\n'
  for dep in bash python3 ffmpeg ffprobe; do
    if command -v "$dep" >/dev/null 2>&1; then printf '%-10s | OK\n' "$dep";
    else printf '%-10s | MISSING\n' "$dep"; fi
  done
  if command -v ffmpeg >/dev/null 2>&1 && ! ffmpeg -hide_banner -encoders 2>/dev/null | grep -w libx264 >/dev/null; then
    warn 'FFmpeg tidak menyediakan libx264.'
  fi
  printf 'Catatan: konfirmasi pilihan GE-Proton11-20 di Steam > Wallpaper Engine > Properties > Compatibility.\n'
  exit 0
fi

[[ -f "$SCRIPT_DIR/host.py" && -f "$SCRIPT_DIR/report.py" ]] || fail 'Paket WE Bridge tidak lengkap.'
command -v python3 >/dev/null || fail 'python3 tidak ditemukan.'
if [[ $cmd == report ]]; then
  command=(python3 "$SCRIPT_DIR/report.py" --we "$game")
  ((full)) && command+=(--full)
  exec "${command[@]}"
fi

host_args=(--steamapps "$apps")
[[ -z $prefix ]] || host_args+=(--prefix "$prefix")
if [[ $cmd == cleanup ]]; then
  printf 'Cleanup hanya aman setelah WE ditutup penuh lewat tray dan host dihentikan.\n'
  exec python3 "$SCRIPT_DIR/host.py" "${host_args[@]}" --remove
fi

command -v ffmpeg >/dev/null || fail 'ffmpeg tidak ditemukan.'
command -v ffprobe >/dev/null || fail 'ffprobe tidak ditemukan.'
if [[ -n $output ]]; then host_args+=(--output "$output"); fi
if ((no_copy)); then host_args+=(--no-copy); fi
if [[ -z $proton ]]; then
  warn "$GE_VERSION tidak terdeteksi di lokasi standar. Pilih runtime ini dalam Steam; lihat README.md."
fi
printf 'WE Bridge: game=%s\n' "$game"
printf 'WE Bridge: steamapps=%s\n' "$apps"
printf 'WE Bridge: host aktif, lalu klik Play di Steam; Launch Options: bash ./we-bridge/launch.sh %%command%%\n'
printf 'WE Bridge: environment khusus game ditetapkan oleh launch.sh; tidak ada env permanen.\n'
# Sanitize only this child host's environment. Steam/Proton's normal per-game
# variables are provided by Steam, and WINEDLLOVERRIDES is set in launch.sh.
exec env -u WINEDLLOVERRIDES -u WINEDEBUG -u PROTON_LOG -u PROTON_LOG_DIR \
  -u WE8_SKIP_PROBE python3 "$SCRIPT_DIR/host.py" "${host_args[@]}"
