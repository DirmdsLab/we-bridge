#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
flags=(-std=gnu11 -Os -mabi=ms -mno-red-zone -fshort-wchar -ffreestanding -fno-stack-protector -fno-asynchronous-unwind-tables -fno-ident -fpie -fno-jump-tables -Wall -Wextra -Werror)
gcc "${flags[@]}" -DWE_ACTIVATE -c panel.c -o "$tmp/panel.o"
gcc "${flags[@]}" -c activation.c -o "$tmp/activation.o"
gcc "${flags[@]}" -c settings_events.c -o "$tmp/events.o"
ld -r "$tmp/panel.o" "$tmp/activation.o" "$tmp/events.o" -o "$tmp/combined.o"
nm -u "$tmp/combined.o" | awk '{print $NF}' | sort > "$tmp/symbols"
cat kernel32.txt user32.txt comctl32.txt advapi32.txt ole32.txt oleacc.txt oleaut32.txt | sort > "$tmp/allowed"
diff -u "$tmp/allowed" "$tmp/symbols"
for lib in kernel32 user32 comctl32 advapi32 ole32 oleacc oleaut32; do
  { printf 'LIBRARY %s.dll\nEXPORTS\n' "$lib"; cat "$lib.txt"; } > "$tmp/$lib.def"
  # ld needs definitions to generate an import archive. Only the generated
  # .a is linked, the temporary DLL and definitions are discarded.
  awk '{print ".globl "$1"\n"$1": ret"}' "$lib.txt" | as --64 -o "$tmp/defs.o"
  ld -mi386pep --no-insert-timestamp --dll --out-implib "$tmp/$lib.a" "$tmp/$lib.def" "$tmp/defs.o" -o "$tmp/$lib.dll"
done
ld -mi386pep --no-insert-timestamp --subsystem windows --entry Entry -s "$tmp/combined.o" "$tmp/kernel32.a" "$tmp/user32.a" "$tmp/comctl32.a" "$tmp/advapi32.a" "$tmp/ole32.a" "$tmp/oleacc.a" "$tmp/oleaut32.a" -o "$tmp/panelhost.exe"
cp "$tmp/panelhost.exe" ../panelhost.exe
