#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
gcc -std=gnu11 -Os -mabi=ms -mno-red-zone -fshort-wchar -ffreestanding -fno-stack-protector -fpie -fno-jump-tables -Wall -Wextra -Werror -c reader.c -o "$tmp/reader.o"
gcc -fshort-wchar -O1 -Wall -Werror mock.c "$tmp/reader.o" -o "$tmp/test"
# Generate an isolated container fixture so a clean checkout works offline.
ffmpeg -nostdin -v error -f lavfi -i 'color=blue:s=64x64:r=5:d=1' -an -c:v libx264 -threads 1 "$tmp/fixture.mp4"
"$tmp/test" "$tmp/fixture.mp4"
objdump -p mfreadwrite.dll > "$tmp/info"
grep -q 'MFCreateSourceReaderFromByteStream' "$tmp/info"
! grep -q 'Forwarder RVA.*MFCreateSourceReaderFromByteStream' "$tmp/info" || exit 1
[[ $(grep -c 'Forwarder RVA.*we_mfbase' "$tmp/info") -eq 6 ]]
echo 'Renderer DLL export table OK'
