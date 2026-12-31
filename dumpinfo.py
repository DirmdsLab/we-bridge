"""Read selected minidump facts without loading DLLs or opening a live process.

Only captured, bounds-checked memory is used for delay-load names. This module
never scans arbitrary strings and never returns module paths or raw memory.
Missing bytes, unsupported layouts and ambiguous mappings stay unknown.

Format references (Microsoft):
https://learn.microsoft.com/en-us/windows/win32/api/minidumpapiset/ns-minidumpapiset-minidump_exception_stream
https://learn.microsoft.com/en-us/windows/win32/api/minidumpapiset/ns-minidumpapiset-minidump_memory_list
https://learn.microsoft.com/en-us/windows/win32/api/minidumpapiset/ns-minidumpapiset-minidump_thread
https://learn.microsoft.com/en-us/cpp/build/reference/understanding-the-helper-function
https://learn.microsoft.com/en-us/cpp/build/reference/error-handling-and-notification
"""
from pathlib import Path
import os
import re
import struct

MAX_STREAMS = 4096
MAX_ENTRIES = 16384
MAX_READ = 2 * 1024 * 1024
LIMIT64 = 1 << 64


def _basename(value, extensions=r'dll|exe'):
    if not value or any(ord(char) < 32 or ord(char) > 126 for char in value):
        return None
    name = value.replace('\\', '/').rsplit('/', 1)[-1]
    if re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_. -]{0,126}[.](?:' + extensions + ')', name, re.I):
        return name
    return None


class _Dump:
    def __init__(self, handle):
        self.handle = handle
        self.size = os.fstat(handle.fileno()).st_size
        self.streams = {}
        self.ranges = []
        header = self.get(0, 32)
        if not header or header[:4] != b'MDMP':
            raise ValueError('header')
        count, offset = struct.unpack_from('<II', header, 8)
        if count > MAX_STREAMS:
            raise ValueError('stream count')
        directory = self.get(offset, count * 12)
        if directory is None:
            raise ValueError('directory')
        for kind, size, rva in struct.iter_unpack('<III', directory):
            # Invalid optional streams cannot invalidate valid exception facts.
            if self.in_file(rva, size):
                self.streams.setdefault(kind, []).append((rva, size))

    def in_file(self, at, size):
        return 0 <= at <= self.size and 0 <= size <= self.size - at

    def get(self, at, size):
        if not self.in_file(at, size) or size > MAX_READ:
            return None
        self.handle.seek(at)
        result = self.handle.read(size)
        return result if len(result) == size else None

    def one(self, kind, minimum):
        items = self.streams.get(kind, ())
        if len(items) != 1 or items[0][1] < minimum:
            return None
        return self.get(items[0][0], minimum)

    def _range(self, address, size, rva):
        if (size and address < LIMIT64 and size <= LIMIT64 - address
                and self.in_file(rva, size)):
            self.ranges.append((address, size, rva))

    def memories(self):
        budget = MAX_ENTRIES
        for rva, size in self.streams.get(5, ()):  # MemoryListStream
            if size < 4:
                continue
            count = struct.unpack('<I', self.get(rva, 4))[0]
            if count > MAX_ENTRIES or count * 16 > size - 4:
                continue
            budget -= count
            if budget < 0:
                self.ranges = []
                return
            entries = self.get(rva + 4, count * 16)
            for address, length, data in struct.iter_unpack('<QII', entries):
                self._range(address, length, data)
        for rva, size in self.streams.get(9, ()):  # Memory64ListStream
            if size < 16:
                continue
            count, data = struct.unpack('<QQ', self.get(rva, 16))
            if count > MAX_ENTRIES or count * 16 > size - 16:
                continue
            budget -= count
            if budget < 0:
                self.ranges = []
                return
            entries = self.get(rva + 16, count * 16)
            for address, length in struct.iter_unpack('<QQ', entries):
                self._range(address, length, data)
                data += length
                if data > self.size:
                    break
        # A normal minidump may capture DelayLoadInfo only in a thread's stack.
        for rva, size in self.streams.get(3, ()):  # ThreadListStream
            if size < 4:
                continue
            count = struct.unpack('<I', self.get(rva, 4))[0]
            if count > MAX_ENTRIES or count * 48 > size - 4:
                continue
            budget -= count
            if budget < 0:
                self.ranges = []
                return
            entries = self.get(rva + 4, count * 48)
            for at in range(0, len(entries), 48):
                address, length, data = struct.unpack_from('<QII', entries, at + 24)
                self._range(address, length, data)
        # Bound work even in a malicious file with many repeated stream entries.
        if len(self.ranges) > MAX_ENTRIES:
            self.ranges = []
        else:
            self.ranges = list(set(self.ranges))

    def prefix(self, address, count):
        """Contiguous captured prefix, rejecting holes or conflicting overlaps."""
        if not address or count > 4096 or address >= LIMIT64 or count > LIMIT64 - address:
            return b''
        data, present, conflict = bytearray(count), bytearray(count), bytearray(count)
        for start, size, rva in self.ranges:
            lo, hi = max(address, start), min(address + count, start + size)
            if lo >= hi:
                continue
            part = self.get(rva + lo - start, hi - lo)
            if part is None:
                continue
            for offset, value in enumerate(part, lo - address):
                if present[offset] and data[offset] != value:
                    conflict[offset] = 1
                data[offset] = value
                present[offset] = 1
        end = 0
        while end < count and present[end] and not conflict[end]:
            end += 1
        return bytes(data[:end])

    def memory(self, address, count):
        result = self.prefix(address, count)
        return result if len(result) == count else None

    def cstring(self, address, maximum):
        raw = self.prefix(address, maximum + 1)
        end = raw.find(b'\0')
        if end < 0 or end > maximum:
            return None
        try:
            return raw[:end].decode('ascii')
        except UnicodeDecodeError:
            return None

    def module_at(self, ip):
        stream = self.one(4, 4)  # ModuleListStream
        if not stream:
            return None
        count = struct.unpack('<I', stream)[0]
        rva, size = self.streams[4][0]
        if count > MAX_ENTRIES or count * 108 > size - 4:
            return None
        entries = self.get(rva + 4, count * 108)
        found = []
        matches = 0
        for at in range(0, len(entries), 108):
            base, length, _, _, name_rva = struct.unpack_from('<QIIII', entries, at)
            if not length or length > LIMIT64 - base or not base <= ip < base + length:
                continue
            matches += 1
            if matches > 1:
                return None
            count_raw = self.get(name_rva, 4)
            if count_raw is None:
                continue
            name_size = struct.unpack('<I', count_raw)[0]
            if not name_size or name_size > 4096 or name_size % 2:
                continue
            raw = self.get(name_rva + 4, name_size)
            if raw is None:
                continue
            try:
                name = _basename(raw.decode('utf-16-le').rstrip('\0'))
            except UnicodeDecodeError:
                continue
            if name:
                found.append((name, ip - base))
        return found[0] if len(found) == 1 else None

    def delay(self, pointer, architecture):
        result = {'status': 'unavailable'}
        layouts = {
            # Default Windows ABI layout of delayimp.h DelayLoadInfo.
            # cb, pidd, ppfn, szDll, (BOOL + union), hmod, pfn, DWORD error.
            'x86': (36, 'I', 12, 16, 20, 32),
            'x64': (72, 'Q', 24, 32, 40, 64),
        }
        if architecture not in layouts:
            result['reason'] = 'unsupported-architecture'
            return result
        size, pointer_type, dll_at, named_at, proc_at, error_at = layouts[architecture]
        if architecture == 'x86' and pointer >= 1 << 32:
            result['reason'] = 'invalid-pointer'
            return result
        raw = self.memory(pointer, size)
        if raw is None:
            result['reason'] = 'memory-not-captured'
            return result
        if struct.unpack_from('<I', raw)[0] != size:
            result['reason'] = 'layout-mismatch'
            return result
        by_name = struct.unpack_from('<I', raw, named_at)[0]
        if by_name not in (0, 1):
            result['reason'] = 'invalid-import-kind'
            return result
        result['status'] = 'partial'
        result['last_error'] = struct.unpack_from('<I', raw, error_at)[0]
        dll_pointer = struct.unpack_from('<' + pointer_type, raw, dll_at)[0]
        name = _basename(self.cstring(dll_pointer, 1024), r'dll')
        if name:
            result['module'] = name
        if by_name:
            proc_pointer = struct.unpack_from('<' + pointer_type, raw, proc_at)[0]
            symbol = self.cstring(proc_pointer, 512)
            if symbol and re.fullmatch(r'[A-Za-z_?@$][A-Za-z0-9_?@$.-]{0,511}', symbol):
                result['name'] = symbol
        else:
            ordinal = struct.unpack_from('<I', raw, proc_at)[0]
            if 1 <= ordinal <= 65535:
                result['ordinal'] = ordinal
        if 'module' in result and ('name' in result or 'ordinal' in result):
            result['status'] = 'captured'
        else:
            result['reason'] = 'name-bytes-unavailable-or-invalid'
        return result


def read_dump(path):
    """Return selected exception facts, or None for invalid/missing metadata.

    Keys: tid, code, ip, architecture; operation/address for access violations;
    optional fault_module/fault_offset; delay_load for MSVC delay-load failures.
    architecture is the captured SystemInfo architecture. A layout mismatch is
    left unknown (including ambiguous cross-architecture/WOW64 dumps).
    File access is read-only and bounded; no local DLL or process is consulted.
    """
    try:
        with Path(path).open('rb') as handle:
            dump = _Dump(handle)
            raw = dump.one(6, 168)  # MINIDUMP_EXCEPTION_STREAM, packed at 4 bytes
            if raw is None:
                return None
            tid = struct.unpack_from('<I', raw)[0]
            code = struct.unpack_from('<I', raw, 8)[0]
            ip = struct.unpack_from('<Q', raw, 24)[0]
            count = struct.unpack_from('<I', raw, 32)[0]
            if count > 15:
                return None
            parameters = struct.unpack_from('<' + 'Q' * count, raw, 40)
            system = dump.one(7, 56)
            architecture = None
            if system is not None:
                architecture = {0: 'x86', 9: 'x64', 12: 'ARM64'}.get(struct.unpack_from('<H', system)[0])
            result = {'tid': tid, 'code': code, 'ip': ip, 'architecture': architecture}
            if code == 0xc0000409 and count and parameters[0]<=0xffffffff:
                result['fast_fail']=parameters[0]
            if code == 0xc0000005 and count >= 2:
                result.update(operation=parameters[0], address=parameters[1])
            module = dump.module_at(ip)
            if module:
                result.update(fault_module=module[0], fault_offset=module[1])
            if code in (0xc06d007e, 0xc06d007f):
                if not count or not parameters[0]:
                    result['delay_load'] = {'status': 'unavailable', 'reason': 'missing-info-pointer'}
                else:
                    dump.memories()
                    result['delay_load'] = dump.delay(parameters[0], architecture)
            return result
    except (OSError, ValueError, struct.error):
        return None


def main(argv=None):
    """Inspect retained dumps directly; a new WE/Proton session is unnecessary."""
    import argparse
    import json
    parser = argparse.ArgumentParser(description='Read selected crash metadata and captured delay-load names; no raw memory or paths are printed.')
    parser.add_argument('dumps', nargs='+', metavar='DUMP.mdmp', help='One or more existing minidump files')
    args = parser.parse_args(argv)
    status = 0
    for path in args.dumps:
        info = read_dump(path)
        if info is None:
            status = 1
            info = {'error': 'metadata exception tidak tersedia; berkas tidak dapat dibaca atau format tidak valid'}
        # JSON escaping also prevents control characters in a filename from
        # becoming terminal commands or additional untrusted output lines.
        print(json.dumps({'dump': Path(path).name, 'info': info}, ensure_ascii=True))
    return status


if __name__ == '__main__':
    raise SystemExit(main())
