#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
flags=(-std=gnu11 -Os -mabi=ms -mno-red-zone -fshort-wchar -ffreestanding -fno-stack-protector -fno-asynchronous-unwind-tables -fno-ident -fpie -fno-jump-tables -Wall -Wextra -Wno-cast-function-type)
gcc "${flags[@]}" -c engine.c -o "$tmp/engine.o"
# GNU ld generates the import library from ordinary Windows API names.
nm -u "$tmp/engine.o" | awk '{print $NF}' > "$tmp/names"
cat kernel32.txt user32.txt gdi32.txt | sort > "$tmp/allowed"
diff -u "$tmp/allowed" "$tmp/names"
for lib in kernel32 user32 gdi32; do
  { printf 'LIBRARY %s.dll\nEXPORTS\n' "$lib"; cat "$lib.txt"; } > "$tmp/$lib.def"
  awk '{print ".globl "$1"\n"$1": ret"}' "$lib.txt" | as --64 -o "$tmp/defs.o"
  ld -mi386pep --no-insert-timestamp --dll --out-implib "$tmp/$lib.a" "$tmp/$lib.def" "$tmp/defs.o" -o "$tmp/$lib.dll"
done
ld -mi386pep --no-insert-timestamp --dll --image-base 0x000000026b400000 --entry Entry -s exports.def "$tmp/engine.o" "$tmp/kernel32.a" "$tmp/user32.a" "$tmp/gdi32.a" -o "$tmp/mfmediaengine.dll"
cp "$tmp/mfmediaengine.dll" mfmediaengine.dll
sed "s/LIBRARY mfmediaengine.dll/LIBRARY we_video_engine.dll/" exports.def > "$tmp/unique.def"
ld -mi386pep --no-insert-timestamp --dll --image-base 0x000000026b400000 --entry Entry -s "$tmp/unique.def" "$tmp/engine.o" "$tmp/kernel32.a" "$tmp/user32.a" "$tmp/gdi32.a" -o we_video_engine.dll
