# GUI userenv compatibility bridge

## Why this component exists

The latest provided log identifies `USERENV.dll!DeriveAppContainerSidFromAppContainerName`
on the same GUI thread immediately before the `0xc06d007f` delay-load exception.
The fault address in `kernelbase.dll` is the exception dispatch site; the log
identifies the missing API more precisely than the crash-dialog module name.

This bridge supplies that API for a selected Wine/Proton runtime whose x64
`userenv.dll` does not export it. It performs the actual package SID derivation.
It does **not** create an AppContainer profile, change tokens or ACLs, suppress
exceptions, or claim that AppContainer isolation is implemented. No Chromium
or CEF sandbox switches are changed.

## API behavior and implementation

The exported ABI is the Windows x64 equivalent of:

```c
HRESULT WINAPI DeriveAppContainerSidFromAppContainerName(
    PCWSTR name, PSID *sid);
```

`derive.c` checks the name and output pointer, normalizes the name using
`RtlDowncaseUnicodeString`, hashes the resulting UTF-16 bytes with the existing
platform BCrypt SHA-256 implementation, and obtains a real SID allocation from
`AllocateAndInitializeSid`. The identifier is `S-1-15-2` followed by the first
seven little-endian DWORDs of the digest. The UTF-16 terminator is excluded.
The caller releases the allocation with `FreeSid`, as the API contract requires.
There is no custom hash implementation.

A null output pointer, null name, empty name, or name too long for a
`UNICODE_STRING` returns `E_INVALIDARG`. Invalid names preserve the caller's
output pointer. Once validation succeeds, the output is cleared before work;
allocation and platform API failures propagate as failing HRESULTs. Unicode
buffers and hash providers are released on each completed/error path.

The implementation targets ordinary Wine processes and the documented package
SID API. It does not add the separate restricted/nested AppContainer APIs or
broader AppContainer support. Whether the application's embedded CEF continues
past this particular missing function requires a run on the user's actual
Proton installation. A successfully returned SID is not proof of an operational
sandbox.

### Primary references

- [Microsoft API contract](https://learn.microsoft.com/windows/win32/api/userenv/nf-userenv-deriveappcontainersidfromappcontainername)
  documents the signature, `E_INVALIDARG`, and `FreeSid` ownership.
- [Microsoft explanation of app package SIDs](https://devblogs.microsoft.com/oldnewthing/20220502-00/?p=106550)
  describes the `S-1-15-2` identifier and the seven DWORD digest components.
- [Wine draft MR13055](https://gitlab.winehq.org/wine/wine/-/merge_requests/13055)
  and its [patch](https://gitlab.winehq.org/wine/wine/-/merge_requests/13055.diff),
  posted December 23, 2026, provide the UTF-16 lowercase derivation behavior and
  Windows 10 x86/x64 conformance vectors. This was a draft at the time of this
  change, not a claim that the user's installed Proton already contained it.
- [Microsoft PE/COFF export format](https://learn.microsoft.com/windows/win32/debug/pe-format#the-edata-section-image-only)
  specifies export ordinals and forwarder RVAs.

The C helper is a small independent implementation using the platform APIs.
The numerical SID reference vectors are the native Windows results published
in the Wine draft. The additional UTF-16 test is an independently calculated
encoding/casefold regression, not an additional claimed native Windows result.

## App-local installation interface

`prepare.py` does not install anything. Its public functions are:

```python
prepare_bytes(original_bytes, template_bytes=None) -> bytes | None
read_exports(dll_bytes) -> dict
```

The default template is `gui/we_userenv_compat.dll`, adjacent to `prepare.py`.
`prepare_bytes` returns `None` when the original already exports the API. In
that case no bridge should be installed. Unsupported or malformed input raises
`PEError`, a `ValueError` subclass. Reading a missing default template can raise
an ordinary filesystem error.

For a runtime needing the bridge, the host writes only these two app-local
files, with ownership/rollback handled by the host manifest:

| Destination | Contents |
| --- | --- |
| `wallpaper_engine/bin/userenv.dll` | Native proxy generated from this project's template |
| `wallpaper_engine/bin/we_userenv_orig.dll` | Byte-identical copy of the selected runtime's original x64 userenv DLL |

Every occupied original export ordinal forwards to `we_userenv_orig.#N`.
Original names, numeric ordinals, and vacant export slots are retained,
including Wine's ordinal-only 138. The derivation function receives a new
ordinal at the end of the original range. An extra bounded PE section contains
the export metadata; the helper code and import tables remain intact. The
original Wine DLL's bytes are not edited or redistributed in the release.

Loading uses the session's scoped `userenv=n,b` override. Neither the Proton
installation nor the Wine prefix is modified by this component. Foreign files
at these two destinations must not be overwritten. Removal must verify the
manifest's exact hashes before deleting managed files. The host integration
implements those checks.

## Build and validation

```bash
bash gui/build.sh
bash gui/test.sh
```

The build uses the same GNU compiler/binutils Windows x64 ABI approach as the
other DLLs in this package. It produces `we_userenv_compat.dll` and `probe.exe`.
`test.sh` uses the system OpenSSL library only in the Linux test harness; the
shipped DLL uses BCrypt and has no OpenSSL dependency.

Local tests cover:

- Three published native Windows cases: Photos with two case variants, and
  Store with its expected package SID.
- UTF-16 data and the Unicode normalization API boundary, x64 calling
  conventions, null/empty/oversized inputs, error propagation, and allocation
  cleanup.
- Preserving names, holes, existing forwarders, and ordinal-only 138 in the
  generated proxy; appending the missing export; and retaining the helper's
  code RVA.
- Skipping a runtime that already exports the API and rejecting malformed
  PE input, unsafe section layouts, and potentially circular forwarders.

These tests run locally without Wine. They verify the generated artifacts and
the helper's behavior through API mocks, not the actual Proton loader or CEF.

## Optional probe on the user's runtime

After normal installation, the launcher's optional `--probe-gui` mode runs
`gui/probe.exe` under the same captured Proton invocation and DLL override. It
does not start Wallpaper Engine or its panel. The probe's raw interface is:

```text
probe.exe "Z:\absolute\path\wallpaper_engine\bin\userenv.dll"
```

The executable loads the absolute DLL with `LOAD_WITH_ALTERED_SEARCH_PATH`,
checks SID vectors and invalid arguments, frees each returned SID, verifies
the original environment exports resolve to `we_userenv_orig.dll`, and creates
and frees an ordinary temporary environment block. It does not create profiles
or edit the registry, tokens, or ACLs. Normal launch does not run this probe.

The output is a sanitized `GUI_USERENV_PROBE PASS` or
`GUI_USERENV_PROBE FAIL stage=... status=...` line. No environment contents are
printed. Exit status 0 means the smoke test passed. Failure stages are:

| Stage, hexadecimal | Meaning |
| --- | --- |
| `0x02` | Missing or malformed path argument |
| `0x03` | Application DLL search directory setup failed |
| `0x0a` | Proxy load failed |
| `0x0b` | Derivation export unavailable |
| `0x0c` | SID vector/allocation ownership check failed |
| `0x0d` | Invalid-argument behavior differs |
| `0x0e` | Original environment export forwarding or alias identity failed |
| `0x0f` | Original `CreateEnvironmentBlock` failed |
| `0x10` | Original `DestroyEnvironmentBlock` failed |

A passing probe confirms this narrowly scoped bridge on the tested runtime.
It does not prove that every later GUI code path or video feature works.
