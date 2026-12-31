#!/usr/bin/env python3
"""Structural regressions for the app-local PE export proxy generator."""
from pathlib import Path
import hashlib
import struct
import subprocess
import tempfile
import unittest

from prepare import ALIAS, PE, PEError, SYMBOL, prepare_bytes, read_exports


class ExportProxyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="we-userenv-test-")
        cls.root = Path(cls.temporary.name)
        (cls.root / "source.s").write_text(".text\n.globl fake\nfake: ret\n")
        subprocess.run(["as", "--64", str(cls.root / "source.s"), "-o",
                        str(cls.root / "source.o")], check=True)
        cls.template = Path(__file__).with_name("we_userenv_compat.dll").read_bytes()
        cls.original = cls.fixture("source", "")

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    @classmethod
    def fixture(cls, filename, addition):
        definition = cls.root / (filename + ".def")
        definition.write_text("LIBRARY userenv.dll\nEXPORTS\n"
                              "CreateEnvironmentBlock=fake @1\n"
                              "DestroyEnvironmentBlock=fake @3\n"
                              "OtherName=fake @7\n"
                              "Forwarded=kernel32.GetLastError @12\n"
                              "GetUserProfileDirectoryW=fake @13\n"
                              "USERENV_138=fake @138 NONAME\n" + addition)
        output = cls.root / (filename + ".dll")
        subprocess.run(["ld", "-mi386pep", "--no-insert-timestamp", "--dll",
                        "--entry", "fake", str(definition), str(cls.root / "source.o"),
                        "-o", str(output)], check=True)
        return output.read_bytes()

    def test_preserve_every_name_ordinal_and_hole(self):
        before = hashlib.sha256(self.original).digest()
        proxy = prepare_bytes(self.original, self.template)
        self.assertEqual(before, hashlib.sha256(self.original).digest())
        original = read_exports(self.original)
        result = read_exports(proxy)
        self.assertEqual(result["dll"], "userenv.dll")
        self.assertEqual(result["base"], original["base"])
        self.assertEqual({name: ordinal for name, ordinal in result["names"].items()
                          if name != SYMBOL}, original["names"])
        for index, old in enumerate(original["functions"]):
            expected = f"{ALIAS}.#{original['base'] + index}" if old else 0
            self.assertEqual(result["functions"][index], expected)
        self.assertEqual(result["functions"][137], ALIAS + ".#138")
        self.assertNotIn("USERENV_138", result["names"])
        self.assertEqual(result["names"][SYMBOL], 139)
        template_exports = read_exports(self.template)
        code = template_exports["functions"][template_exports["names"][SYMBOL]
                                               - template_exports["base"]]
        self.assertEqual(result["functions"][-1], code)
        pe = PE(proxy)
        self.assertEqual(pe.data[pe.table + (pe.section_count - 1) * 40:
                                 pe.table + (pe.section_count - 1) * 40 + 6], b".weexp")
        out = self.root / "proxy.dll"
        out.write_bytes(proxy)
        dump = subprocess.run(["objdump", "-p", str(out)], text=True, capture_output=True,
                              check=True).stdout
        self.assertIn("Forwarder RVA -- we_userenv_orig.#138", dump)
        self.assertIn(SYMBOL, dump)

    def test_existing_native_implementation_needs_no_proxy(self):
        native = self.fixture("complete", SYMBOL + "=fake @5\n")
        self.assertIsNone(prepare_bytes(native, b"template not needed"))

    def test_reject_malformed_images(self):
        for data in (b"", b"MZ" + b"\0" * 80, self.original[:100]):
            with self.assertRaises(PEError):
                prepare_bytes(data, self.template)
        source = PE(self.original)
        wrong_machine = bytearray(self.original)
        struct.pack_into("<H", wrong_machine, source.header + 4, 0x14c)
        with self.assertRaisesRegex(PEError, "x64"):
            prepare_bytes(wrong_machine, self.template)
        too_many = bytearray(self.original)
        directory = source.at(source.export_rva, 40)
        struct.pack_into("<I", too_many, directory + 20, 0xffffffff)
        with self.assertRaisesRegex(PEError, "export range"):
            prepare_bytes(too_many, self.template)
        invalid_named_slot = bytearray(self.original)
        ordinals = source.u32(directory + 36)
        struct.pack_into("<H", invalid_named_slot, source.at(ordinals, 2), 2)
        # Slot #3 is occupied, so use the vacant slot #2 instead.
        struct.pack_into("<H", invalid_named_slot, source.at(ordinals, 2), 1)
        with self.assertRaisesRegex(PEError, "no function"):
            prepare_bytes(invalid_named_slot, self.template)

    def test_template_must_have_safe_header_space_and_alignment(self):
        pe = PE(self.template)
        cramped = bytearray(self.template)
        struct.pack_into("<I", cramped, pe.optional + 60,
                         pe.table + pe.section_count * 40)
        with self.assertRaisesRegex(PEError, "spare PE"):
            prepare_bytes(self.original, cramped)
        unaligned = bytearray(self.template)
        struct.pack_into("<I", unaligned, pe.optional + 36, 1500)
        with self.assertRaisesRegex(PEError, "alignment"):
            prepare_bytes(self.original, unaligned)

    def test_original_self_forwarders_fail_closed(self):
        circular = self.fixture("circular", "Circular=userenv.SomeFunction @15\n")
        with self.assertRaisesRegex(PEError, "circular"):
            prepare_bytes(circular, self.template)


if __name__ == "__main__":
    unittest.main()
