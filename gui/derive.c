/*
 * AppContainer package SID derivation for the missing Wine userenv export.
 *
 * This only computes a package identifier. It does not create a profile,
 * token, ACL, or sandbox, and does not report any such operation successful.
 * Unicode normalization, hashing, and SID allocation use the platform APIs.
 * See README.md for the Microsoft contract and Wine conformance reference.
 */
typedef unsigned int U32;
typedef unsigned short U16;
typedef unsigned char U8;
typedef int Status;
typedef void *Handle;
typedef struct { U16 length, maximum; U16 *buffer; } Unicode;
typedef struct { U8 bytes[6]; } Authority;

extern Status RtlInitUnicodeStringEx(Unicode *, const U16 *);
extern Status RtlDowncaseUnicodeString(Unicode *, const Unicode *, U8);
extern void RtlFreeUnicodeString(Unicode *);
extern Status BCryptOpenAlgorithmProvider(Handle *, const U16 *, const U16 *, U32);
extern Status BCryptHash(Handle, U8 *, U32, U8 *, U32, U8 *, U32);
extern Status BCryptCloseAlgorithmProvider(Handle, U32);
extern int AllocateAndInitializeSid(Authority *, U8, U32, U32, U32, U32,
                                    U32, U32, U32, U32, Handle *);
extern U32 GetLastError(void);

#define INVALID_ARGUMENT ((Status)0x80070057u)
static Status from_nt(Status value) { return (Status)((U32)value | 0x10000000u); }
static Status from_win32(U32 value) {
    return (Status)value <= 0 ? (Status)value : (Status)((value & 0xffffu) | 0x80070000u);
}

Status DeriveAppContainerSidFromAppContainerName(const U16 *name, Handle *sid) {
    Unicode input, folded;
    Handle sha256 = 0;
    U32 digest[8];
    Authority package = {{0, 0, 0, 0, 0, 15}};
    Status status;

    /* Windows preserves *sid for an invalid name, including an empty name. */
    if (!sid || !name || !name[0] || RtlInitUnicodeStringEx(&input, name))
        return INVALID_ARGUMENT;
    *sid = 0;
    status = RtlDowncaseUnicodeString(&folded, &input, 1);
    if (status) return from_nt(status);

    status = BCryptOpenAlgorithmProvider(&sha256, L"SHA256", 0, 0);
    if (!status) {
        /* The UTF-16 terminator is excluded. x64 Windows DWORDs are little-endian. */
        status = BCryptHash(sha256, 0, 0, (U8 *)folded.buffer, folded.length,
                            (U8 *)digest, sizeof(digest));
        BCryptCloseAlgorithmProvider(sha256, 0);
    }
    RtlFreeUnicodeString(&folded);
    if (status) return from_nt(status);

    /* S-1-15-2 followed by the first seven DWORDs of the SHA-256 digest. */
    if (!AllocateAndInitializeSid(&package, 8, 2, digest[0], digest[1], digest[2],
                                  digest[3], digest[4], digest[5], digest[6], sid))
        return from_win32(GetLastError());
    return 0;
}

int Entry(Handle module, U32 reason, Handle reserved) {
    (void)module; (void)reason; (void)reserved;
    return 1;
}
