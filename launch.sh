#!/usr/bin/env bash
# Run inside Steam (native or Flatpak, outside Proton) via the game's Launch Options.
set -eu
dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -L)
log="$dir/launch.log"
umask 077
printf 'WE Bridge | Steam wrapper started\n' > "$log"
fail(){ printf 'ERROR %s\n' "$1" | tee -a "$log" >&2; exit 2; }
layout=split; visibility=preview; target=original; cleanup=0; debug=0; skip=0; probe_gui=0; auto_accessibility=on
# Reject unsafe CEF switches, including ones supplied to the original launcher.
for arg in "$@"; do
    case "${arg,,}" in
        -no-sandbox*|/no-sandbox*|--single-process|--in-process-gpu|--disable-namespace-sandbox|*--no-sandbox*|*--disable-sandbox*|*--disable-gpu-sandbox*|*--disable-setuid-sandbox*|*--disable-seccomp-filter-sandbox*|*--disable-web-security*|*--no-zygote-sandbox*|--gui-compat)
            fail 'Unsafe sandbox override rejected. Use bash ./we-bridge/launch.sh %command%' ;;
    esac
done
while (( $# )); do
    case "$1" in
        --cleanup-com) cleanup=1 ;;
        --debug) debug=1 ;;
        --quiet) debug=0 ;;
        --trace-media) debug=2 ;;
        --probe-gui) probe_gui=1 ;;
        --no-auto-settings) auto_accessibility=off ;;
        --skip-probe) skip=1 ;;
        --preview) visibility=preview ;;
        --classic) layout=classic ;;
        --split) layout=split ;;
        --stop) visibility=stop ;;
        --normal) visibility=hidden ;;
        --pause) visibility=pause ;;
        --play) visibility=play ;;
        --direct) target=direct ;;
        *) break ;;
    esac
    shift
done
[[ -r "$dir/panelhost.exe" ]] || fail 'panelhost.exe missing'
[[ -r "$dir/../wallpaper64.exe" && -r "$dir/../launcher.exe" ]] || fail 'Place we-bridge directly in wallpaper_engine'
[[ "${SteamAppId:-431960}" = 431960 ]] || fail 'Only for Steam AppID 431960'
args=("$@")
pos=-1
for idx in "${!args[@]}"; do
    case "${args[idx],,}" in
        launcher.exe|*/launcher.exe|wallpaper64.exe|*/wallpaper64.exe|wallpaper32.exe|*/wallpaper32.exe)
            pos=$idx; break ;;
    esac
done
if ((pos < 0)); then
    printf '%s\n' 'No normal WE executable detected. Passing through the Steam command.' >> "$log"
    (( $# )) || fail 'Missing Steam %command%'
    exec "$@"
fi
((pos>0)) || fail 'Missing Proton command before the game EXE'
exe=${args[pos]##*/}
case "${exe,,}" in
    wallpaper64.exe) target=direct ;;
    wallpaper32.exe) fail 'Select the 64-bit launcher' ;;
esac
if [[ "${args[pos+1]:-}" == -run && "${args[pos+2]:-}" == wallpaper32.exe ]]; then
    fail 'Select the 64-bit launcher'
fi
printf 'Found %s | %s | %s | %s\n' "$exe" "$layout" "$visibility" "$target" >> "$log"
if ((cleanup)); then
    exec "${args[@]:0:pos}" "$dir/panelhost.exe" --we-clean-com
fi
# The GUI bridge is enabled only for a complete, hash-checked pair listed in
# the host's exact managed manifest. Parse its deliberately narrow JSON shape
# in Bash so Steam's Flatpak needs no additional Python dependency.
declare -A managed
read_manifest(){
    local rest=$1 key value end match
    local opening='^[[:space:]]*\{'
    local field='^[[:space:]]*"((bin/)?(mfmediaengine|mfreadwrite|we_mfbase)[.]dll|bin/(userenv|we_userenv_orig)[.]dll)"[[:space:]]*:[[:space:]]*"([0-9a-f]{64})"[[:space:]]*([,}])'
    [[ $rest =~ $opening ]] || return 1
    rest=${rest:${#BASH_REMATCH[0]}}
    while :; do
        [[ $rest =~ $field ]] || return 1
        match=${BASH_REMATCH[0]}; key=${BASH_REMATCH[1]}; value=${BASH_REMATCH[5]}; end=${BASH_REMATCH[6]}
        [[ -z ${managed[$key]+present} ]] || return 1
        managed[$key]=$value
        rest=${rest:${#match}}
        [[ $end == '}' ]] && break
    done
    [[ $rest =~ ^[[:space:]]*$ ]] || return 1
    for key in bin/we_mfbase.dll bin/mfreadwrite.dll bin/mfmediaengine.dll mfmediaengine.dll; do
        [[ -n ${managed[$key]-} ]] || return 1
    done
    return 0
}
# Paired optional keys must be present together; keep these checks separate
# from the parser to avoid accepting partial legacy/GUI layouts.
manifest_pairs(){
    if [[ -n ${managed[mfreadwrite.dll]-} || -n ${managed[we_mfbase.dll]-} ]]; then
        [[ -n ${managed[mfreadwrite.dll]-} && -n ${managed[we_mfbase.dll]-} ]] || return 1
    fi
    if [[ -n ${managed[bin/userenv.dll]-} || -n ${managed[bin/we_userenv_orig.dll]-} ]]; then
        [[ -n ${managed[bin/userenv.dll]-} && -n ${managed[bin/we_userenv_orig.dll]-} ]] || return 1
    fi
    return 0
}
gui_active=0
marker="$dir/../bin/.we-video-v1.json"
metadata=''
if [[ -f "$marker" && ! -L "$marker" ]]; then metadata=$(<"$marker"); fi
if [[ -e "$dir/../bin/userenv.dll" || -L "$dir/../bin/userenv.dll" ||
      -e "$dir/../bin/we_userenv_orig.dll" || -L "$dir/../bin/we_userenv_orig.dll" ||
      "$metadata" == *'"bin/userenv.dll"'* || "$metadata" == *'"bin/we_userenv_orig.dll"'* ]]; then
    read_manifest "$metadata" && manifest_pairs || fail 'GUI bridge metadata incomplete or invalid; close WE and restart host.py'
    if [[ -n ${managed[bin/userenv.dll]-} ]]; then
        command -v sha256sum >/dev/null || fail 'sha256sum is required to verify the managed GUI bridge'
        for name in bin/userenv.dll bin/we_userenv_orig.dll; do
            file="$dir/../$name"
            [[ -f "$file" && -s "$file" && ! -L "$file" ]] || fail 'GUI bridge pair missing or symlinked; restart host.py'
            actual=$(sha256sum -- "$file") || fail 'Unable to verify GUI bridge'
            [[ ${actual%% *} == "${managed[$name]}" ]] || fail 'GUI bridge file changed; close WE and inspect before restarting host.py'
        done
        gui_active=1
        echo 'GUI bridge active: managed userenv proxy and original alias verified' >> "$log"
    else
        echo 'GUI bridge inactive: userenv files are outside the managed manifest' >> "$log"
    fi
else
    echo 'GUI bridge inactive: no managed pair (host may have detected an existing API or --no-gui-fix)' >> "$log"
fi
# Keep Steam's runtime / Proton / prefix arguments unchanged. The Windows
# helper starts the original game after creating the window hierarchy.
# The tested panel workaround and the sink writer must share ONE override
# string. Keep unrelated per-game settings, including comma-separated DLLs.
merged=""
IFS=';' read -r -a entries <<< "${WINEDLLOVERRIDES-}"
for entry in "${entries[@]}"; do
    [[ "$entry" == *=* ]] || continue
    remain=""
    IFS=',' read -r -a names <<< "${entry%%=*}"
    for name in "${names[@]}"; do
        key=${name,,}
        key=${key//[[:space:]]/}
        case "${key%.dll}" in
            mfmediaengine|mfreadwrite|we_video_engine|"") continue ;;
            userenv) if ((gui_active)); then continue; fi ;;
        esac
        remain="${remain:+$remain,}$name"
    done
    if [[ -n "$remain" ]]; then merged+="${remain}=${entry#*=};"; fi
done
[[ -s "$dir/video/we_video_engine.dll" ]] || fail 'Video DLL missing'
[[ -s "$dir/../mfmediaengine.dll" && -s "$dir/../bin/mfmediaengine.dll" && -s "$dir/../bin/.we-video-v1.json" ]] || fail 'Run we-bridge/host.py first'
export WINEDLLOVERRIDES="${merged}we_video_engine=n;mfmediaengine=b;mfreadwrite=n,b"
if ((gui_active)); then WINEDLLOVERRIDES+=';userenv=n,b'; fi
printf 'Active: %s\n' "$WINEDLLOVERRIDES" >> "$log"
if [[ -s "$dir/../bin/mfreadwrite.dll" && -s "$dir/../bin/we_mfbase.dll" && -s "$dir/../bin/.we-video-v1.json" ]]; then
    printf '%s\n' 'Writer files detected' >> "$log"
else
    printf '%s\n' 'WARNING: writer absent. Close WE and run host.py before starting WE to export.' | tee -a "$log" >&2
fi
unset WE8_SKIP_PROBE
if [[ -s "$dir/../mfreadwrite.dll" && -s "$dir/../we_mfbase.dll" ]]; then
    if ((skip)); then
        export WE8_SKIP_PROBE=1
        echo 'Reader mode skip probe' >> "$log"
    else
        echo 'Reader files detected, snapshot mode' >> "$log"
    fi
else
    ((skip==0)) || fail 'Do not use --skip-probe with --builtin-reader'
    echo 'No reader adapter in renderer directory' >> "$log"
fi
# Delimit launches even when a new Proton session reuses the previous PID.
if [[ -f "$dir/decoder.log" && ! -L "$dir/decoder.log" ]]; then
    printf '\n--- WE Bridge launch ---\n' >> "$dir/decoder.log"
fi
# Record the cursor, not an old success from before this Steam launch.
writer="$dir/../bin/we-export.log"
if [[ -f "$writer" && ! -L "$writer" ]]; then
    cursor=$(stat -c '%s' -- "$writer" 2>/dev/null || true)
    if [[ $cursor =~ ^[0-9]+$ ]]; then printf 'Writer log offset = %s\n' "$cursor" >> "$log"; fi
elif [[ ! -e "$writer" ]]; then
    echo 'Writer log offset = 0' >> "$log"
fi
if ((debug==2)); then
    export PROTON_LOG_DIR="$dir"
    export PROTON_LOG=1
    export WINEDEBUG="-all,+timestamp,+pid,+tid,err+all,warn+module,+seh,+loaddll,+mfplat,+mfreadwrite"
    echo 'Media trace enabled, including module lookup failures' >> "$log"
elif ((debug)); then
    export PROTON_LOG_DIR="$dir"
    export PROTON_LOG=1
    export WINEDEBUG="-all,+timestamp,+pid,+tid,err+all,warn+module,+seh,+loaddll,warn+mfmediaengine,warn+mfplat,warn+mf,warn+winegstreamer,warn+mfreadwrite,warn+ole"
    echo 'Exception and module diagnostics enabled' >> "$log"
else
    unset PROTON_LOG PROTON_LOG_DIR
    export WINEDEBUG='-all'
    echo 'Proton diagnostics disabled (--quiet)' >> "$log"
fi
if ((probe_gui)); then
    ((gui_active)) || fail 'No verified managed GUI bridge available for --probe-gui'
    [[ -s "$dir/gui/probe.exe" ]] || fail 'gui/probe.exe missing'
    gui_path=$(cd -- "$dir/../bin" && pwd -L)/userenv.dll
    gui_path="Z:${gui_path//\//\\}"
    printf 'GUI probe only; output: %s\n' "$dir/gui/probe.log" >> "$log"
    exec "${args[@]:0:pos}" "$dir/gui/probe.exe" "$gui_path" > "$dir/gui/probe.log" 2>&1
fi
game_args=("${args[@]:pos+1}")
# Chromium/CEF may keep its web accessibility tree disabled unless a screen
# reader is present. Request it explicitly so native WinEventHook may observe
# the user changing controls. This does not turn off Chromium's sandbox.
if [[ -s "$dir/.ui-state.json" ]]; then
    echo 'Direct GUI properties active' >> "$log"
elif [[ "$target" != direct && "$auto_accessibility" == on ]]; then
    force_seen=0
    disable_seen=0
    for argument in "${game_args[@]}"; do
        case "$argument" in
            --force-renderer-accessibility|--force-renderer-accessibility=*) force_seen=1 ;;
            --disable-renderer-accessibility|--disable-renderer-accessibility=*) disable_seen=1 ;;
        esac
    done
    if ((disable_seen)); then
        echo 'WARNING: GUI accessibility disabled by existing argument; automatic settings may not work' >> "$log"
    elif ((force_seen)); then
        echo 'GUI accessibility requested: existing --force-renderer-accessibility preserved' >> "$log"
    else
        game_args+=(--force-renderer-accessibility)
        echo 'GUI accessibility requested: --force-renderer-accessibility (CEF delivery unverified)' >> "$log"
    fi
else
    echo 'GUI accessibility auto-request skipped (direct mode or --no-auto-settings)' >> "$log"
fi
exec "${args[@]:0:pos}" "$dir/panelhost.exe" "--we-$layout-$visibility-$target" "${game_args[@]}"
