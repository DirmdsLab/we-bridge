#!/usr/bin/env python3
"""Build an app-local userenv proxy from our template and the selected runtime.

Only the original export metadata is read. Original DLL bytes are never edited.
Every occupied original ordinal forwards to the unmodified local alias
we_userenv_orig.dll, including ordinal-only exports. The template supplies just
DeriveAppContainerSidFromAppContainerName. This module performs no installation,
registry writes, downloads, or source/target file replacements.
"""
from pathlib import Path
import struct

SYMBOL = "DeriveAppContainerSidFromAppContainerName"
ALIAS = "we_userenv_orig"
LIMIT_EXPORTS = 4096


class PEError(ValueError):
    """Unsupported or malformed input; no compatibility proxy was produced."""


def _align(value, alignment):
    return (value + alignment - 1) & ~(alignment - 1)


class PE:
    def __init__(self, data):
        self.data = bytes(data)
        if len(self.data) < 64 or self.data[:2] != b"MZ":
            raise PEError("DLL has no DOS header")
        self.header = self.u32(60)
        self.need(self.header, 24)
        if self.data[self.header:self.header + 4] != b"PE\0\0":
            raise PEError("DLL has no PE signature")
        if self.u16(self.header + 4) != 0x8664:
            raise PEError("GUI compatibility requires an x64 userenv DLL")
        if not self.u16(self.header + 22) & 0x2000:
            raise PEError("PE image is not a DLL")
        self.section_count = self.u16(self.header + 6)
        self.optional = self.header + 24
        self.optional_size = self.u16(self.header + 20)
        self.need(self.optional, self.optional_size)
        if (self.optional_size < 240 or self.u16(self.optional) != 0x20b
                or self.u32(self.optional + 108) < 16):
            raise PEError("Unsupported PE32+ optional header")
        if not 1 <= self.section_count <= 95:
            raise PEError("Unsupported PE section count")
        self.table = self.optional + self.optional_size
        self.need(self.table, 40 * self.section_count)
        self.sections = []
        for index in range(self.section_count):
            start = self.table + 40 * index
            size, rva, raw_size, raw = struct.unpack_from("<IIII", self.data, start + 8)
            if raw_size:
                self.need(raw, raw_size)
            if rva + max(size, raw_size) > 0x100000000:
                raise PEError("Section RVA overflows PE address space")
            self.sections.append({"size": size, "rva": rva,
                                  "raw_size": raw_size, "raw": raw,
                                  "flags": self.u32(start + 36)})
        # Ambiguous overlapping sections are not suitable forwarding sources.
        spans = sorted((s["rva"], s["rva"] + max(s["size"], s["raw_size"]))
                       for s in self.sections if max(s["size"], s["raw_size"]))
        if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
            raise PEError("Overlapping PE sections")
        self.export_rva, self.export_size = struct.unpack_from("<II", self.data,
                                                              self.optional + 112)

    def need(self, offset, size):
        if offset < 0 or size < 0 or offset + size > len(self.data):
            raise PEError("Truncated PE data")

    def u16(self, offset):
        self.need(offset, 2)
        return struct.unpack_from("<H", self.data, offset)[0]

    def u32(self, offset):
        self.need(offset, 4)
        return struct.unpack_from("<I", self.data, offset)[0]

    def at(self, rva, size):
        for section in self.sections:
            relative = rva - section["rva"]
            if 0 <= relative and relative + size <= section["raw_size"]:
                return section["raw"] + relative
        raise PEError("PE RVA is not backed by file data")

    def string(self, rva, *, limit=512, until=None):
        offset = self.at(rva, 1)
        section = next(s for s in self.sections
                       if s["rva"] <= rva < s["rva"] + s["raw_size"])
        available = section["raw_size"] - (rva - section["rva"])
        if until is not None:
            available = min(available, until - rva)
        stop = self.data.find(b"\0", offset, offset + min(available, limit + 1))
        if stop < 0:
            raise PEError("Unterminated or oversized PE export name")
        try:
            name = self.data[offset:stop].decode("ascii")
        except UnicodeDecodeError as exc:
            raise PEError("Non-ASCII PE export name") from exc
        if not name or any(ord(char) < 32 or ord(char) > 126 for char in name):
            raise PEError("Invalid PE export name")
        return name

    def exports(self):
        if not self.export_rva or self.export_size < 40 or self.export_size > 16777216:
            raise PEError("Missing or unsupported PE export directory")
        self.at(self.export_rva, self.export_size)
        offset = self.at(self.export_rva, 40)
        dll_rva, base, count, named, addresses, names, ordinals = struct.unpack_from(
            "<IIIIIII", self.data, offset + 12)
        if (not 1 <= count <= LIMIT_EXPORTS or named > LIMIT_EXPORTS
                or not base or base + count > 65536):
            raise PEError("Unsupported PE export range")
        address_offset = self.at(addresses, count * 4)
        name_offset = self.at(names, named * 4) if named else 0
        ordinal_offset = self.at(ordinals, named * 2) if named else 0
        functions = []
        end = self.export_rva + self.export_size
        for index in range(count):
            value = self.u32(address_offset + index * 4)
            if self.export_rva <= value < end:
                value = self.string(value, until=end)
            elif value:
                self.at(value, 1)
            functions.append(value)
        by_name = {}
        previous = None
        for index in range(named):
            name = self.string(self.u32(name_offset + index * 4))
            ordinal = self.u16(ordinal_offset + index * 2)
            if ordinal >= count or not functions[ordinal]:
                raise PEError("Named PE export has no function")
            if previous is not None and name <= previous:
                raise PEError("Duplicate or unsorted PE export names")
            previous = name
            by_name[name] = base + ordinal
        return {"dll": self.string(dll_rva), "base": base,
                "functions": functions, "names": by_name}


def read_exports(data):
    """Return validated {dll, base, functions, names}; names map to ordinals.

    A function is an RVA integer, a forwarder string, or zero for a vacant slot.
    This parser intentionally only supports the x64 GUI DLL format we use.
    """
    return PE(data).exports()


def prepare_bytes(original_bytes, template_bytes=None):
    """Return userenv.dll proxy bytes, or None if the original has the API.

    The caller stages original_bytes unchanged as we_userenv_orig.dll in the
    same application directory. All original names/ordinals/holes survive.
    Invalid/unsupported inputs raise PEError before a result is returned.
    """
    original = read_exports(original_bytes)
    if original["dll"].lower() != "userenv.dll":
        raise PEError("Selected source is not userenv.dll")
    if SYMBOL in original["names"]:
        return None
    for value in original["functions"]:
        if isinstance(value, str):
            target = value.rsplit(".", 1)[0].lower()
            if target in ("userenv", "userenv.dll", ALIAS, ALIAS + ".dll"):
                raise PEError("Original userenv has a potentially circular forwarder")
    if template_bytes is None:
        template_bytes = Path(__file__).with_name("we_userenv_compat.dll").read_bytes()
    template = PE(template_bytes)
    exposed = template.exports()
    if set(exposed["names"]) != {SYMBOL}:
        raise PEError("GUI template has unexpected exports")
    code = exposed["functions"][exposed["names"][SYMBOL] - exposed["base"]]
    if (not isinstance(code, int) or not code
            or not any(s["flags"] & 0x20000000 and
                       s["rva"] <= code < s["rva"] + s["raw_size"]
                       for s in template.sections)):
        raise PEError("GUI template has no executable derivation implementation")
    section_alignment = template.u32(template.optional + 32)
    file_alignment = template.u32(template.optional + 36)
    if (file_alignment < 512 or file_alignment > 65536 or
            section_alignment < file_alignment or section_alignment > 65536 or
            file_alignment & (file_alignment - 1) or
            section_alignment & (section_alignment - 1)):
        raise PEError("Unsupported template section alignment")
    first_data = min(s["raw"] for s in template.sections if s["raw_size"])
    header_end = template.table + (template.section_count + 1) * 40
    if header_end > min(first_data, template.u32(template.optional + 60)):
        raise PEError("GUI template has no spare PE section-header space")
    if template.u32(template.optional + 112 + 4 * 8):
        raise PEError("Signed GUI templates cannot be extended")
    count = len(original["functions"])
    if count >= LIMIT_EXPORTS or original["base"] + count >= 65536:
        raise PEError("No available ordinal for the compatibility export")
    named = dict(original["names"])
    named[SYMBOL] = original["base"] + count
    sorted_names = sorted(named)
    if len(sorted_names) > LIMIT_EXPORTS:
        raise PEError("Too many named exports")
    rva = _align(max(s["rva"] + max(s["size"], s["raw_size"])
                     for s in template.sections), section_alignment)
    address_at = 40
    names_at = address_at + (count + 1) * 4
    ordinals_at = names_at + len(sorted_names) * 4
    directory = bytearray(_align(ordinals_at + len(sorted_names) * 2, 4))

    def string(value):
        address = rva + len(directory)
        directory.extend(value.encode("ascii") + b"\0")
        return address

    dll_rva = string("userenv.dll")
    for index, value in enumerate(original["functions"]):
        destination = string(f"{ALIAS}.#{original['base'] + index}") if value else 0
        struct.pack_into("<I", directory, address_at + index * 4, destination)
    struct.pack_into("<I", directory, address_at + count * 4, code)
    for index, name in enumerate(sorted_names):
        struct.pack_into("<I", directory, names_at + index * 4, string(name))
        struct.pack_into("<H", directory, ordinals_at + index * 2,
                         named[name] - original["base"])
    struct.pack_into("<IIHHIIIIIII", directory, 0, 0, 0, 0, 0, dll_rva,
                     original["base"], count + 1, len(sorted_names),
                     rva + address_at, rva + names_at, rva + ordinals_at)
    raw_size = _align(len(directory), file_alignment)
    raw = _align(len(template.data), file_alignment)
    if rva + raw_size > 0xffffffff or raw + raw_size > 0xffffffff:
        raise PEError("Generated proxy exceeds PE address limits")
    result = bytearray(template.data)
    result.extend(b"\0" * (raw - len(result)))
    result.extend(directory)
    result.extend(b"\0" * (raw_size - len(directory)))
    header = template.table + template.section_count * 40
    result[header:header + 40] = struct.pack("<8sIIIIIIHHI", b".weexp\0\0",
                                         len(directory), rva, raw_size, raw,
                                         0, 0, 0, 0, 0x40000040)
    struct.pack_into("<H", result, template.header + 6, template.section_count + 1)
    struct.pack_into("<I", result, template.optional + 8,
                     template.u32(template.optional + 8) + raw_size)
    struct.pack_into("<I", result, template.optional + 56,
                     _align(rva + len(directory), section_alignment))
    struct.pack_into("<I", result, template.optional + 64, 0)  # checksum unused for this DLL
    struct.pack_into("<II", result, template.optional + 112, rva, len(directory))
    # Validate the final product before giving it to the caller.
    check = read_exports(result)
    if check["base"] != original["base"] or check["names"] != named:
        raise PEError("Generated proxy changed export names or ordinals")
    for index, value in enumerate(original["functions"]):
        expected = f"{ALIAS}.#{original['base'] + index}" if value else 0
        if check["functions"][index] != expected:
            raise PEError("Generated proxy did not preserve an original export slot")
    if check["functions"][count] != code:
        raise PEError("Generated proxy lost its derivation implementation")
    return bytes(result)
