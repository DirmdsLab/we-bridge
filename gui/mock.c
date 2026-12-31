/* Exercise Windows x64 calling conventions and published native SID vectors.
 * Only OS APIs are mocked; SHA-256 is computed by the system OpenSSL library. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <openssl/sha.h>
#define ABI __attribute__((ms_abi))
typedef uint32_t U32;
typedef uint16_t U16;
typedef unsigned char U8;
typedef int32_t Status;
typedef void *Handle;
typedef struct { U16 length, maximum; U16 *buffer; } Unicode;
typedef struct { U8 bytes[6]; } Authority;
typedef struct { U8 revision, count; Authority authority; U32 sub[8]; } Sid;
extern Status ABI DeriveAppContainerSidFromAppContainerName(const U16 *, Handle *);
static int unicode_count, alg_count, fail_lower, fail_open, fail_hash, fail_sid;
static U32 last_error;
static unsigned length(const U16 *text) {
    unsigned i = 0;
    while (text[i]) ++i;
    return i;
}
Status ABI RtlInitUnicodeStringEx(Unicode *value, const U16 *text) {
    unsigned n = length(text);
    if (n > 32766) return (Status)0xc0000106u;
    value->length = n * 2;
    value->maximum = value->length + 2;
    value->buffer = (U16 *)text;
    return 0;
}
Status ABI RtlDowncaseUnicodeString(Unicode *out, const Unicode *in, U8 allocate) {
    assert(allocate == 1);
    if (fail_lower) return (Status)0xc0000017u;
    out->length = in->length;
    out->maximum = in->length;
    out->buffer = malloc(in->length);
    assert(out->buffer);
    ++unicode_count;
    for (unsigned i = 0; i < in->length / 2; ++i) {
        U16 c = in->buffer[i];
        out->buffer[i] = c >= 'A' && c <= 'Z' ? c + 32 : c == 0x00c4 ? 0x00e4 : c;
    }
    return 0;
}
void ABI RtlFreeUnicodeString(Unicode *value) {
    assert(unicode_count == 1);
    free(value->buffer);
    --unicode_count;
}
Status ABI BCryptOpenAlgorithmProvider(Handle *out, const U16 *name,
                                      const U16 *implementation, U32 flags) {
    static const U16 sha256[] = L"SHA256";
    assert(!memcmp(name, sha256, sizeof(sha256)) && !implementation && !flags);
    if (fail_open) return (Status)0xc00000bbu;
    *out = (Handle)(uintptr_t)0x12345678;
    ++alg_count;
    return 0;
}
Status ABI BCryptHash(Handle algorithm, U8 *secret, U32 secret_length,
                      U8 *data, U32 size, U8 *out, U32 capacity) {
    assert(algorithm == (Handle)(uintptr_t)0x12345678);
    assert(!secret && !secret_length && capacity == SHA256_DIGEST_LENGTH);
    assert(size && !(size & 1) && data[size - 2]);
    if (fail_hash) return (Status)0xc0000001u;
    assert(SHA256(data, size, out) == out);
    return 0;
}
Status ABI BCryptCloseAlgorithmProvider(Handle algorithm, U32 flags) {
    assert(algorithm == (Handle)(uintptr_t)0x12345678 && !flags && alg_count == 1);
    --alg_count;
    return 0;
}
int ABI AllocateAndInitializeSid(Authority *authority, U8 count,
                                U32 a, U32 b, U32 c, U32 d, U32 e,
                                U32 f, U32 g, U32 h, Handle *out) {
    assert(count == 8 && authority->bytes[5] == 15);
    for (unsigned i = 0; i < 5; ++i) assert(!authority->bytes[i]);
    if (fail_sid) { last_error = 8; return 0; }
    Sid *sid = malloc(sizeof(*sid));
    assert(sid);
    sid->revision = 1;
    sid->count = count;
    sid->authority = *authority;
    U32 values[] = {a, b, c, d, e, f, g, h};
    memcpy(sid->sub, values, sizeof(values));
    *out = sid;
    return 1;
}
U32 ABI GetLastError(void) { return last_error; }
static void vector(const U16 *name, const U32 *expected) {
    Handle result = (Handle)(uintptr_t)0xdeadbeef;
    assert(DeriveAppContainerSidFromAppContainerName(name, &result) == 0);
    Sid *sid = result;
    assert(sid && sid->revision == 1 && sid->count == 8);
    assert(sid->sub[0] == 2 && !memcmp(sid->sub + 1, expected, 7 * sizeof(U32)));
    free(sid);
    assert(!unicode_count && !alg_count);
}
static void failed_call(int *flag, U32 expected) {
    Handle result = (Handle)(uintptr_t)0xdeadbeef;
    *flag = 1;
    assert((U32)DeriveAppContainerSidFromAppContainerName(L"Example.Package", &result) == expected);
    assert(!result && !unicode_count && !alg_count);
    *flag = 0;
}
int main(void) {
    _Static_assert(sizeof(Unicode) == 16, "UNICODE_STRING x64 ABI");
    _Static_assert(sizeof(Sid) == 40, "Package SID layout");
    const U32 photos[] = {2226957697u,3030467180u,2301525u,4248967783u,
                          2024719031u,2325529081u,2915787518u};
    const U32 store[] = {1609473798u,1231923017u,684268153u,4268514328u,
                         882773646u,2760585773u,1760938157u};
    const U32 unicode[] = {1924739954u,3568342053u,456392636u,1259342886u,
                           1861755364u,648638340u,389612747u};
    vector(L"Microsoft.Windows.Photos_8wekyb3d8bbwe", photos);
    vector(L"microsoft.windows.photos_8wekyb3d8bbwe", photos);
    vector(L"microsoft.windowsstore_8wekyb3d8bbwe", store);
    vector(L"\u6e2c\u8a66\u00c4.Package", unicode);
    Handle untouched = (Handle)(uintptr_t)0xdeadbeef;
    assert((U32)DeriveAppContainerSidFromAppContainerName(L"Valid.Name", 0) == 0x80070057u);
    assert((U32)DeriveAppContainerSidFromAppContainerName(0, &untouched) == 0x80070057u);
    assert(untouched == (Handle)(uintptr_t)0xdeadbeef);
    assert((U32)DeriveAppContainerSidFromAppContainerName(L"", &untouched) == 0x80070057u);
    assert(untouched == (Handle)(uintptr_t)0xdeadbeef);
    U16 *too_long = calloc(32768, sizeof(U16));
    assert(too_long);
    for (unsigned i = 0; i < 32767; ++i) too_long[i] = 'x';
    assert((U32)DeriveAppContainerSidFromAppContainerName(too_long, &untouched) == 0x80070057u);
    assert(untouched == (Handle)(uintptr_t)0xdeadbeef);
    free(too_long);
    failed_call(&fail_lower, 0xd0000017u);
    failed_call(&fail_open, 0xd00000bbu);
    failed_call(&fail_hash, 0xd0000001u);
    failed_call(&fail_sid, 0x80070008u);
    puts("GUI SID compatibility: 3 published native Windows vectors, UTF-16 casefold path, x64 ABI, invalid arguments, and resource/error handling passed");
    return 0;
}
