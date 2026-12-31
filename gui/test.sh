#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
gcc -std=gnu11 -Os -mabi=ms -mno-red-zone -fshort-wchar -ffreestanding \
  -fno-stack-protector -fno-asynchronous-unwind-tables -fno-ident \
  -fpie -fno-jump-tables -Wall -Wextra -Werror -c derive.c -o "$tmp/derive.o"
gcc -std=gnu11 -O2 -fshort-wchar -Wall -Wextra -Werror mock.c "$tmp/derive.o" \
  -lcrypto -o "$tmp/mock"
"$tmp/mock"
objdump -p we_userenv_compat.dll > "$tmp/info"
python3 - "$tmp/info" <<'PY'
from pathlib import Path
import re
import sys
text = Path(sys.argv[1]).read_text()
for library in ('advapi32.dll', 'bcrypt.dll', 'kernel32.dll', 'ntdll.dll'):
    assert 'DLL Name: ' + library in text, library
assert re.search(r'\[[ ]*0\].* DeriveAppContainerSidFromAppContainerName', text)
assert 'Forwarder RVA' not in text
assert 'DLL Name: userenv.dll' not in text
print('GUI helper PE imports and direct export passed')
PY
python3 test_prepare.py
