/* Actual-Proton smoke test. Pass the absolute Windows path of bin/userenv.dll.
 * No registry/profile/token changes. The ordinary temporary environment block
 * is freed through the original DLL; returned SIDs are freed with FreeSid. */
typedef unsigned int U32;
typedef unsigned short U16;
typedef unsigned char U8;
typedef void *Handle;
typedef int Status;
extern const U16 *GetCommandLineW(void);
extern int SetDllDirectoryW(const U16 *);
extern Handle LoadLibraryExW(const U16 *, Handle, U32);
extern Handle GetProcAddress(Handle, const char *);
extern int FreeLibrary(Handle);
extern U32 GetLastError(void);
extern int GetModuleHandleExW(U32, const U16 *, Handle *);
extern U32 GetModuleFileNameW(Handle, U16 *, U32);
extern Handle GetStdHandle(U32);
extern int WriteFile(Handle, const void *, U32, U32 *, Handle);
extern int IsValidSid(Handle);
extern U32 GetLengthSid(Handle);
extern Handle FreeSid(Handle);
extern void ExitProcess(U32) __attribute__((noreturn));
typedef Status (*Derive)(const U16 *, Handle *);
typedef int (*CreateEnv)(Handle *, Handle, int);
typedef int (*DestroyEnv)(Handle);
static U16 path[32768], directory[32768], loaded[32768];
static U32 last_status;

static void emit(const char *text) {
    U32 count = 0, written = 0;
    while (text[count]) ++count;
    WriteFile(GetStdHandle((U32)-11), text, count, &written, 0);
}
static void number(U32 value) {
    static const char digits[] = "0123456789abcdef";
    char output[11] = {'0', 'x'};
    for (U32 i = 0; i < 8; ++i) output[i + 2] = digits[(value >> (28 - i * 4)) & 15];
    output[10] = 0;
    emit(output);
}
static int space(U16 c) { return c == ' ' || c == '\t'; }
static const U16 *argument(const U16 *input, U16 *output) {
    U32 count = 0;
    int quoted = 0;
    while (space(*input)) ++input;
    while (*input) {
        U16 c = *input++;
        if (c == '"') { quoted = !quoted; continue; }
        if (!quoted && space(c)) break;
        if (count >= 32767) return 0;
        output[count++] = c;
    }
    output[count] = 0;
    return count && !quoted ? input : 0;
}
static int arguments(void) {
    const U16 *next = argument(GetCommandLineW(), path);
    if (!next || !(next = argument(next, path))) return 0;
    while (space(*next)) ++next;
    if (*next) return 0;
    U32 index = 0, separator = 0;
    while (path[index]) {
        directory[index] = path[index];
        if (path[index] == '\\' || path[index] == '/') separator = index;
        ++index;
    }
    if (!separator) return 0;
    directory[separator] = 0;
    return 1;
}
static U16 lower(U16 c) { return c >= 'A' && c <= 'Z' ? c + 32 : c; }
static int alias(Handle address) {
    Handle module = 0;
    if (!GetModuleHandleExW(6, (const U16 *)address, &module)) return 0;
    U32 count = GetModuleFileNameW(module, loaded, 32768);
    if (!count || count >= 32768) return 0;
    const U16 *name = loaded;
    for (U32 i = 0; i < count; ++i)
        if (loaded[i] == '\\' || loaded[i] == '/') name = loaded + i + 1;
    static const U16 expected[] = L"we_userenv_orig.dll";
    U32 i = 0;
    while (name[i] && expected[i] && lower(name[i]) == expected[i]) ++i;
    return !name[i] && !expected[i];
}
static int vector(Derive derive, const U16 *name, const U32 *expected) {
    Handle result = 0;
    last_status = (U32)derive(name, &result);
    if (last_status || !result) return 0;
    int valid = IsValidSid(result) && GetLengthSid(result) == 40;
    if (valid) {
        const U8 *bytes = result;
        const U32 *parts = (const U32 *)(bytes + 8);
        valid = bytes[0] == 1 && bytes[1] == 8 && bytes[7] == 15 && parts[0] == 2;
        for (U32 i = 2; i < 7; ++i) if (bytes[i]) valid = 0;
        for (U32 i = 0; i < 7; ++i) if (parts[i + 1] != expected[i]) valid = 0;
    }
    if (FreeSid(result)) valid = 0;
    return valid;
}
static U32 probe(void) {
    if (!arguments()) return 2;
    if (!SetDllDirectoryW(directory)) { last_status = GetLastError(); return 3; }
    Handle module = LoadLibraryExW(path, 0, 8);
    if (!module) { last_status = GetLastError(); return 10; }
    Derive derive = (Derive)GetProcAddress(module, "DeriveAppContainerSidFromAppContainerName");
    U32 result = 0;
    if (!derive) { last_status = GetLastError(); result = 11; goto done; }
    static const U32 photos[] = {2226957697u,3030467180u,2301525u,4248967783u,
                                2024719031u,2325529081u,2915787518u};
    static const U32 store[] = {1609473798u,1231923017u,684268153u,4268514328u,
                               882773646u,2760585773u,1760938157u};
    static const U32 unicode[] = {1924739954u,3568342053u,456392636u,1259342886u,
                                 1861755364u,648638340u,389612747u};
    if (!vector(derive, L"Microsoft.Windows.Photos_8wekyb3d8bbwe", photos) ||
        !vector(derive, L"microsoft.windows.photos_8wekyb3d8bbwe", photos) ||
        !vector(derive, L"microsoft.windowsstore_8wekyb3d8bbwe", store) ||
        !vector(derive, L"\u6e2c\u8a66\u00c4.Package", unicode)) {
        result = 12; goto done;
    }
    Handle sentinel = (Handle)0x1234;
    if ((U32)derive(0, &sentinel) != 0x80070057u || sentinel != (Handle)0x1234 ||
        (U32)derive(L"", &sentinel) != 0x80070057u || sentinel != (Handle)0x1234 ||
        (U32)derive(L"valid", 0) != 0x80070057u) {
        result = 13; goto done;
    }
    CreateEnv create = (CreateEnv)GetProcAddress(module, "CreateEnvironmentBlock");
    DestroyEnv destroy = (DestroyEnv)GetProcAddress(module, "DestroyEnvironmentBlock");
    if (!create || !destroy || !alias((Handle)create) || !alias((Handle)destroy)) {
        last_status = GetLastError(); result = 14; goto done;
    }
    Handle environment = 0;
    if (!create(&environment, 0, 0)) { last_status = GetLastError(); result = 15; goto done; }
    if (!destroy(environment)) { last_status = GetLastError(); result = 16; }
done:
    FreeLibrary(module);
    return result;
}
void Entry(void) {
    U32 result = probe();
    if (result) {
        emit("GUI_USERENV_PROBE FAIL stage="); number(result);
        emit(" status="); number(last_status); emit("\r\n");
    } else {
        emit("GUI_USERENV_PROBE PASS: SID vectors, invalid arguments, alias exports and environment block\r\n");
    }
    ExitProcess(result);
}
