#!/usr/bin/env python3
"""Synthetic captured-memory fixtures, including malformed/unavailable input.

These verify file-format parsing, not any claim about the user's unprovided dump.
"""
from pathlib import Path
import json
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dumpinfo import read_dump


class Builder:
    def __init__(self):
        self.data = bytearray(32 + 12 * 12)
        self.streams = []

    def alloc(self, data):
        while len(self.data) % 4:
            self.data.append(0)
        at = len(self.data)
        self.data.extend(data)
        return at

    def stream(self, kind, data):
        at = self.alloc(data)
        self.streams.append((kind, len(data), at))
        return at

    def finish(self):
        struct.pack_into('<4sIIIIIQ', self.data, 0, b'MDMP', 0xa793,
                         len(self.streams), 32, 0, 0, 0)
        for i, entry in enumerate(self.streams):
            struct.pack_into('<III', self.data, 32 + i * 12, *entry)
        return bytes(self.data)


def fixture(arch=9, memory='list', by_name=True, cb=None, info_size=None,
            dll=b'C:\\private-user\\system32\\mfplat.dll\0',
            symbol=b'MFCreateVideoRendererActivate\0', ordinal=27,
            named_flag=None, no_system=False, no_parameters=False,
            null_pointer=False, code=0xc06d007f, split=False,
            conflicting=False, equivalent=False, hole=False,
            no_strings=False, module=True, extra_memory=None):
    b = Builder()
    is64 = arch != 0
    base = 0x123456780000 if is64 else 0x100000
    size, dll_at, named_at, proc_at, error_at = (72, 24, 32, 40, 64) if is64 else (36, 12, 16, 20, 32)
    pointer = 'Q' if is64 else 'I'
    dli = bytearray(size)
    struct.pack_into('<I', dli, 0, size if cb is None else cb)
    struct.pack_into('<' + pointer, dli, dll_at, base + 0x100)
    struct.pack_into('<I', dli, named_at, int(by_name) if named_flag is None else named_flag)
    struct.pack_into('<' + pointer, dli, proc_at, base + 0x200 if by_name else ordinal)
    struct.pack_into('<I', dli, error_at, 127 if code == 0xc06d007f else 126)
    if info_size is not None:
        dli = dli[:info_size]
    segments = [(base, bytes(dli))]
    if split:
        segments = [(base, bytes(dli[:17])), (base + 17, bytes(dli[17:]))]
    if hole:
        segments = [(base, bytes(dli[:17])), (base + 18, bytes(dli[18:]))]
    if not no_strings:
        segments += [(base + 0x100, dll), (base + 0x200, symbol)]
    if conflicting:
        segments.append((base, b'\xff'))
    if equivalent:
        segments.append((base, bytes(dli)))
    if extra_memory is not None:
        segments.extend(extra_memory)
    if memory == 'list':
        entries = []
        for address, data in segments:
            entries.append(struct.pack('<QII', address, len(data), b.alloc(data)))
        b.stream(5, struct.pack('<I', len(entries)) + b''.join(entries))
    elif memory == '64':
        data_rva = b.alloc(b''.join(data for _, data in segments))
        b.stream(9, struct.pack('<QQ', len(segments), data_rva) +
                 b''.join(struct.pack('<QQ', address, len(data)) for address, data in segments))
    elif memory == 'thread':
        stack = bytearray(0x400)
        for address, data in segments:
            stack[address-base:address-base+len(data)] = data
        data_rva = b.alloc(stack)
        thread = bytearray(48)
        struct.pack_into('<I', thread, 0, 0x29c)
        struct.pack_into('<QII', thread, 24, base, len(stack), data_rva)
        b.stream(3, struct.pack('<I', 1) + thread)
    elif memory != 'none':
        raise ValueError(memory)
    ip = 0x180002345 if is64 else 0x402345
    exception = bytearray(168)
    struct.pack_into('<I', exception, 0, 0x29c)
    struct.pack_into('<I', exception, 8, code)
    struct.pack_into('<Q', exception, 24, ip)
    struct.pack_into('<I', exception, 32, 0 if no_parameters else (2 if code == 0xc0000005 else 1))
    struct.pack_into('<Q', exception, 40, 0 if null_pointer or code == 0xc0000005 else base)
    b.stream(6, exception)
    if not no_system:
        system = bytearray(56)
        struct.pack_into('<H', system, 0, arch)
        b.stream(7, system)
    if module:
        name = 'C:\\Users\\private-user\\kernelbase.dll'.encode('utf-16-le')
        name_rva = b.alloc(struct.pack('<I', len(name)) + name)
        record = bytearray(108)
        struct.pack_into('<QIIII', record, 0, ip - 0x2345, 0x100000, 0, 0, name_rva)
        b.stream(4, struct.pack('<I', 1) + record)
    return b.finish()


def mutate_stream(blob, kind, action):
    data = bytearray(blob)
    count, directory = struct.unpack_from('<II', data, 8)
    for i in range(count):
        at = directory + i * 12
        found, size, rva = struct.unpack_from('<III', data, at)
        if found == kind:
            action(data, at, size, rva)
            return bytes(data)
    raise AssertionError('missing stream')


class DumpTests(unittest.TestCase):
    def parse(self, data):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'crash.mdmp'
            path.write_bytes(data)
            result = read_dump(path)
            self.assertEqual(path.read_bytes(), data, 'reader must be read-only')
        return result

    def assertCaptured(self, result, name='MFCreateVideoRendererActivate'):
        self.assertEqual(result['delay_load'], {
            'status': 'captured', 'last_error': 127,
            'module': 'mfplat.dll', 'name': name,
        })
        self.assertEqual(result['tid'], 0x29c)
        self.assertEqual(result['code'], 0xc06d007f)
        self.assertEqual(result['fault_module'], 'kernelbase.dll')
        self.assertEqual(result['fault_offset'], 0x2345)
        self.assertNotIn('private-user', str(result))
        self.assertNotIn('C:', str(result))

    def test_fast_fail_parameter_zero(self):
        blob=fixture(code=0xc0000409)
        updated=mutate_stream(blob,6,lambda b,at,n,rva:struct.pack_into('<Q',b,rva+40,7))
        self.assertEqual(self.parse(updated)['fast_fail'],7)
        self.assertNotIn('fast_fail', self.parse(fixture(code=0xc0000409,no_parameters=True)))

    def test_x64_memorylist(self):
        result = self.parse(fixture())
        self.assertCaptured(result)
        self.assertEqual(result['architecture'], 'x64')

    def test_x86_memorylist(self):
        result = self.parse(fixture(arch=0))
        self.assertCaptured(result)
        self.assertEqual(result['architecture'], 'x86')

    def test_memory64(self):
        self.assertCaptured(self.parse(fixture(memory='64')))

    def test_thread_stack(self):
        self.assertCaptured(self.parse(fixture(memory='thread')))

    def test_contiguous_fragments(self):
        self.assertCaptured(self.parse(fixture(split=True)))

    def test_equivalent_overlap(self):
        self.assertCaptured(self.parse(fixture(equivalent=True)))

    def test_conflicting_overlap(self):
        result = self.parse(fixture(conflicting=True))
        self.assertEqual(result['delay_load']['status'], 'unavailable')

    def test_gap_in_structure(self):
        result = self.parse(fixture(hole=True))
        self.assertEqual(result['delay_load']['status'], 'unavailable')

    def test_ordinal_both_architectures(self):
        for arch in (0, 9):
            result = self.parse(fixture(arch=arch, by_name=False))
            self.assertEqual(result['delay_load'], {
                'status': 'captured', 'last_error': 127, 'module': 'mfplat.dll', 'ordinal': 27,
            })

    def test_invalid_ordinal(self):
        for ordinal in (0, 65536, 0xffffffff):
            result = self.parse(fixture(by_name=False, ordinal=ordinal))
            self.assertNotIn('ordinal', result['delay_load'])
            self.assertEqual(result['delay_load']['status'], 'partial')

    def test_loadlibrary_failure(self):
        result = self.parse(fixture(code=0xc06d007e))
        self.assertEqual(result['delay_load']['status'], 'captured')
        self.assertEqual(result['delay_load']['last_error'], 126)

    def test_access_violation(self):
        result = self.parse(fixture(code=0xc0000005))
        self.assertEqual((result['operation'], result['address']), (0, 0))
        self.assertNotIn('delay_load', result)

    def test_missing_memory(self):
        result = self.parse(fixture(memory='none'))
        self.assertEqual(result['delay_load'], {'status': 'unavailable', 'reason': 'memory-not-captured'})

    def test_missing_strings(self):
        result = self.parse(fixture(no_strings=True))
        self.assertEqual(result['delay_load']['status'], 'partial')
        self.assertNotIn('name', result['delay_load'])
        self.assertNotIn('module', result['delay_load'])

    def test_unknown_architecture(self):
        for data in (fixture(no_system=True), fixture(arch=12), fixture(arch=0xffff)):
            self.assertEqual(self.parse(data)['delay_load']['reason'], 'unsupported-architecture')

    def test_layout_mismatch(self):
        self.assertEqual(self.parse(fixture(cb=36))['delay_load']['reason'], 'layout-mismatch')

    def test_short_structure(self):
        for count in (0, 4, 35, 64, 71):
            result = self.parse(fixture(info_size=count))
            self.assertEqual(result['delay_load']['status'], 'unavailable')

    def test_invalid_name_flag(self):
        self.assertEqual(self.parse(fixture(named_flag=2))['delay_load']['reason'], 'invalid-import-kind')

    def test_no_info_pointer(self):
        for data in (fixture(no_parameters=True), fixture(null_pointer=True)):
            self.assertEqual(self.parse(data)['delay_load']['reason'], 'missing-info-pointer')

    def test_only_validated_names(self):
        for symbol in (b'private secret\n\0', b'../../credentials\0', b'\xffbad\0', b'\0', b'A' * 513 + b'\0'):
            result = self.parse(fixture(symbol=symbol))
            self.assertNotIn('name', result['delay_load'])
            self.assertEqual(result['delay_load']['module'], 'mfplat.dll')
        self.assertCaptured(self.parse(fixture(symbol=b'?Create@Factory@@YAPEAXXZ\0')), '?Create@Factory@@YAPEAXXZ')
        for dll in (b'secret.txt\0', b'line\nbreak.dll\0', b'/path/\0', b'missing.dll'):
            self.assertNotIn('module', self.parse(fixture(dll=dll))['delay_load'])

    def test_no_nul_terminated_symbol(self):
        self.assertNotIn('name', self.parse(fixture(symbol=b'MissingNul'))['delay_load'])

    def test_unrelated_exception_no_scan(self):
        self.assertNotIn('delay_load', self.parse(fixture(code=0xe06d7363)))

    def test_out_of_file_memory_range(self):
        data = mutate_stream(fixture(), 5, lambda b, at, size, rva: struct.pack_into('<I', b, rva + 16, len(b) + 99))
        self.assertEqual(self.parse(data)['delay_load']['status'], 'unavailable')

    def test_impossible_memory_counts(self):
        for kind, memory, fmt, value in ((5, 'list', '<I', 0xffffffff), (9, '64', '<Q', 0xffffffffffffffff), (3, 'thread', '<I', 0xffffffff)):
            data = mutate_stream(fixture(memory=memory), kind, lambda b, at, size, rva: struct.pack_into(fmt, b, rva, value))
            self.assertEqual(self.parse(data)['delay_load']['status'], 'unavailable')

    def test_overflowing_memory64_length(self):
        data = mutate_stream(fixture(memory='64'), 9, lambda b, at, size, rva: struct.pack_into('<Q', b, rva + 24, 0xffffffffffffffff))
        self.assertEqual(self.parse(data)['delay_load']['status'], 'unavailable')

    def test_bad_optional_module_name(self):
        def patch(b, at, size, rva):
            name = struct.unpack_from('<I', b, rva + 24)[0]
            struct.pack_into('<I', b, name, 0xffffffff)
        data = mutate_stream(fixture(), 4, patch)
        result = self.parse(data)
        self.assertNotIn('fault_module', result)
        self.assertEqual(result['delay_load']['status'], 'captured')

    def test_bad_optional_directory(self):
        data = mutate_stream(fixture(), 4, lambda b, at, size, rva: struct.pack_into('<I', b, at + 8, len(b) + 1))
        result = self.parse(data)
        self.assertNotIn('fault_module', result)
        self.assertEqual(result['delay_load']['status'], 'captured')

    def test_bad_exception_parameter_count(self):
        data = mutate_stream(fixture(), 6, lambda b, at, size, rva: struct.pack_into('<I', b, rva + 32, 16))
        self.assertIsNone(self.parse(data))

    def test_bad_headers(self):
        for data in (b'', b'MDMP', b'BAD!' + bytes(100), b'MDMP' + bytes(28)):
            self.assertIsNone(self.parse(data))
        data = bytearray(fixture())
        struct.pack_into('<I', data, 8, 0xffffffff)
        self.assertIsNone(self.parse(data))
        data = bytearray(fixture())
        struct.pack_into('<I', data, 12, 0xffffff00)
        self.assertIsNone(self.parse(data))

    def test_all_truncation_boundaries(self):
        # Every byte boundary: incomplete files must not throw or invent strings.
        data = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'truncated.mdmp'
            for cut in range(len(data)):
                path.write_bytes(data[:cut])
                result = read_dump(path)
                if result and 'delay_load' in result:
                    self.assertTrue(result['delay_load'].get('module') in (None, 'mfplat.dll'))
                    self.assertTrue(result['delay_load'].get('name') in (None, 'MFCreateVideoRendererActivate'))

    def test_missing_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(read_dump(Path(tmp) / 'absent.mdmp'))

    def test_cli_valid_and_missing_files(self):
        with tempfile.TemporaryDirectory(prefix='private-user-') as tmp:
            path = Path(tmp) / 'wallpaperui.mdmp'
            path.write_bytes(fixture())
            command = [sys.executable, str(Path(__file__).resolve().parents[1] / 'dumpinfo.py')]
            valid = subprocess.run(command + [str(path)], capture_output=True, text=True)
            self.assertEqual(valid.returncode, 0)
            self.assertFalse(valid.stderr)
            result = json.loads(valid.stdout)
            self.assertEqual(result['dump'], 'wallpaperui.mdmp')
            self.assertCaptured(result['info'])
            self.assertNotIn(tmp, valid.stdout)
            mixed = subprocess.run(command + [str(path), str(Path(tmp) / 'absent.mdmp')], capture_output=True, text=True)
            self.assertEqual(mixed.returncode, 1)
            self.assertFalse(mixed.stderr)
            results = [json.loads(line) for line in mixed.stdout.splitlines()]
            self.assertEqual(len(results), 2)
            self.assertCaptured(results[0]['info'])
            self.assertEqual(results[1]['dump'], 'absent.mdmp')
            self.assertIn('error', results[1]['info'])
            self.assertNotIn(tmp, mixed.stdout)

    def test_cli_escapes_filename_control_characters(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'crash\n\x1b[31m.mdmp'
            path.write_bytes(fixture())
            output = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / 'dumpinfo.py'), str(path)], capture_output=True, text=True, check=True)
            self.assertEqual(len(output.stdout.splitlines()), 1)
            self.assertNotIn('\x1b', output.stdout)
            self.assertEqual(json.loads(output.stdout)['dump'], path.name)


if __name__ == '__main__':
    unittest.main()
