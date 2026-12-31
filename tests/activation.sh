#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
gcc -std=gnu11 -Os -mabi=ms -mno-red-zone -fshort-wchar -ffreestanding -fno-stack-protector -Wall -Wextra -Werror -c ../src/activation.c -o "$tmp/activation.o"
gcc -fshort-wchar activation_mock.c "$tmp/activation.o" -o "$tmp/activation"
"$tmp/activation"
gcc -std=gnu11 -Os -mabi=ms -mno-red-zone -fshort-wchar -ffreestanding -fno-stack-protector -Wall -Wextra -Werror -DWE_ACTIVATE -c ../src/panel.c -o "$tmp/panel.o"
gcc -fshort-wchar -DMOCK_ACTIVATE mock.c "$tmp/panel.o" -o "$tmp/panel"
"$tmp/panel" --we-split-hidden-original > "$tmp/normal"
grep -q 'Video COM activation probe status = 0' "$tmp/normal"
grep -q 'Renderer exit code = 3221225477' "$tmp/normal"
FAIL_REG=1 "$tmp/panel" --we-split-hidden-original > "$tmp/reg"
grep -q 'Video COM failed - WE not started = 5' "$tmp/reg"
FAIL_PROBE=1 "$tmp/panel" --we-split-hidden-original > "$tmp/probe"
grep -q 'Video COM failed - WE not started = 1' "$tmp/probe"
grep -q 'Video COM cleanup status = 0' "$tmp/probe"
echo 'Panel launch gate passed (success, registry failure, probe failure and cleanup)'

OLDER_SESSION=1 "$tmp/panel" --we-split-preview-original > "$tmp/busy"
grep -q 'Video COM session check failed = 170' "$tmp/busy"
BROKEN_SNAPSHOT=1 "$tmp/panel" --we-split-preview-original > "$tmp/snap"
grep -q 'Video COM session check failed = 1' "$tmp/snap"
grep -q 'Video COM previous version = 6' "$tmp/normal"
echo 'Session guard passed: active helper, snapshot failure, old version marker'
