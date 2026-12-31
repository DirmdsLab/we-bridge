#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
flags=(-std=gnu11 -Os -mabi=ms -mno-red-zone -fshort-wchar -ffreestanding
       -fno-stack-protector -fno-asynchronous-unwind-tables -fno-ident
       -fpie -fno-jump-tables -Wall -Wextra -Werror)
gcc "${flags[@]}" -c derive.c -o "$tmp/derive.o"
nm -u "$tmp/derive.o" | awk '{print $NF}' > "$tmp/names"
cat advapi32.txt bcrypt.txt kernel32.txt ntdll.txt | sort > "$tmp/allowed"
diff -u "$tmp/allowed" "$tmp/names"
libraries=()
for lib in advapi32 bcrypt kernel32 ntdll; do
  { printf 'LIBRARY %s.dll\nEXPORTS\n' "$lib"; cat "$lib.txt"; } > "$tmp/$lib.def"
  awk '{print ".globl "$1"\n"$1": ret"}' "$lib.txt" | as --64 -o "$tmp/defs.o"
  ld -mi386pep --no-insert-timestamp --dll --out-implib "$tmp/$lib.a" \
    "$tmp/$lib.def" "$tmp/defs.o" -o "$tmp/$lib.dll"
  libraries+=("$tmp/$lib.a")
done
ld -mi386pep --no-insert-timestamp --dll --file-alignment 0x1000 \
  --image-base 0x000000026c400000 \
  --entry Entry -s exports.def "$tmp/derive.o" "${libraries[@]}" \
  -o we_userenv_compat.dll
gcc "${flags[@]}" -c probe.c -o "$tmp/probe.o"
nm -u "$tmp/probe.o" | awk '{print $NF}' > "$tmp/probe-names"
cat probe-advapi32.txt probe-kernel32.txt | sort > "$tmp/probe-allowed"
diff -u "$tmp/probe-allowed" "$tmp/probe-names"
for lib in advapi32 kernel32; do
  { printf 'LIBRARY %s.dll\nEXPORTS\n' "$lib"; cat "probe-$lib.txt"; } > "$tmp/probe-$lib.def"
  awk '{print ".globl "$1"\n"$1": ret"}' "probe-$lib.txt" | as --64 -o "$tmp/probe-defs.o"
  ld -mi386pep --no-insert-timestamp --dll --out-implib "$tmp/probe-$lib.a" \
    "$tmp/probe-$lib.def" "$tmp/probe-defs.o" -o "$tmp/probe-$lib.dll"
done
ld -mi386pep --no-insert-timestamp --subsystem console --entry Entry -s \
  "$tmp/probe.o" "$tmp/probe-advapi32.a" "$tmp/probe-kernel32.a" -o probe.exe
