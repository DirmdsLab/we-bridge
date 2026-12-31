#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
flags=(-std=gnu11 -Os -mabi=ms -mno-red-zone -fshort-wchar -ffreestanding -fno-stack-protector -fno-asynchronous-unwind-tables -fno-ident -fpie -fno-jump-tables -Wall -Wextra -Wno-cast-function-type)
gcc "${flags[@]}" -c reader.c -o "$tmp/reader.o"
# GNU ld generates the import library from ordinary Windows API names.
nm -u "$tmp/reader.o" | awk '{print $NF}' > "$tmp/names"
diff -u kernel32.txt "$tmp/names"
{ printf 'LIBRARY KERNEL32.dll\nEXPORTS\n'; cat kernel32.txt; } > "$tmp/kernel.def"
awk '{print ".globl "$1"\n"$1": ret"}' kernel32.txt | as --64 -o "$tmp/defs.o"
ld -mi386pep --no-insert-timestamp --dll --out-implib "$tmp/kernel.a" "$tmp/kernel.def" "$tmp/defs.o" -o "$tmp/defs.dll"
ld -mi386pep --no-insert-timestamp --dll --image-base 0x000000027b400000 --entry Entry -s exports.def "$tmp/reader.o" "$tmp/kernel.a" -o "$tmp/mfreadwrite.dll"
cp "$tmp/mfreadwrite.dll" mfreadwrite.dll
