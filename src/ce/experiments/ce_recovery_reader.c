/* Read-only experiment. Success describes a scan, never permission to install. */
#include <stdint.h>
#include <string.h>
#include <bearssl_hash.h>
#include <zlib.h>

#ifdef HOST_TEST
#include <windows.h>
#include <stdio.h>
static int fault;
#else
#include "ce_minimal.h"
typedef CE_HANDLE HANDLE;
typedef uint32_t DWORD;
typedef CE_WCHAR WCHAR;
typedef struct { DWORD fields[10]; WCHAR cFileName[260]; } WIN32_FIND_DATAW;
#define dwFileAttributes fields[0]
#define INVALID_HANDLE_VALUE ((HANDLE)-1)
extern HANDLE FindFirstFileW(const WCHAR *, WIN32_FIND_DATAW *);
extern int FindNextFileW(HANDLE, WIN32_FIND_DATAW *);
extern int FindClose(HANDLE);
extern DWORD GetFileSize(HANDLE, DWORD *);
extern DWORD SetFilePointer(HANDLE, long, long *, DWORD);
#endif

typedef struct {
    const WCHAR *path;
    unsigned size;
    unsigned char digest[32];
    unsigned check_crc, crc, check_blocks, blocks[32];
} File;
#include "trusted.h"

#define COUNT(x) (sizeof(x) / sizeof((x)[0]))
#define BLOCK (32U * 1024 * 1024)
typedef struct {
    HANDLE handles[COUNT(files)];
    unsigned char input[65536], output[32768], header[10192];
    unsigned table[256];
    unsigned char seen[COUNT(files)];
} Scan;

static unsigned le32(const unsigned char *p)
{
    return p[0] | p[1] << 8 | p[2] << 16 | (unsigned)p[3] << 24;
}

static int equal(const WCHAR *a, const WCHAR *b)
{
    while (*a) {
        unsigned c = *a++;
        if (c >= 'A' && c <= 'Z') c += 32;
        if (c != *b++) return 0;
    }
    return !*b;
}

static int join(WCHAR path[260], const WCHAR *root, const WCHAR *name)
{
    unsigned n = 0;
    while (*root && n < 258) path[n++] = *root++;
    if (*root) return 0;
    path[n++] = '\\';
    while (*name && n < 259) path[n++] = *name++;
    path[n] = 0;
    return !*name;
}

/* Reject extra paths, ambiguous enumeration, aliases and duplicate matches. */
static int inventory(Scan *s, const WCHAR *root, const WCHAR *prefix)
{
    WCHAR dir[260], pattern[260], relative[260];
    WIN32_FIND_DATAW data;
    HANDLE search;
    int ok = 1;
    if (*prefix) {
        if (!join(dir, root, prefix)) return 0;
        root = dir;
    }
    if (!join(pattern, root, L"*")) return 0;
    search = FindFirstFileW(pattern, &data);
    if (search == INVALID_HANDLE_VALUE) return 0;
    do {
        unsigned i;
        const WCHAR *name = data.cFileName;
        data.cFileName[259] = 0;
        if (equal(name, L".") || equal(name, L"..")) continue;
        if (data.dwFileAttributes & 0x400) { ok = 0; break; }
        if (data.dwFileAttributes & 16) {
            if (*prefix || !(equal(name,L"common") || equal(name,L"gd") ||
                             equal(name,L"gd13my") || equal(name,L"gd14my")) ||
                !inventory(s, root, name)) { ok = 0; break; }
        } else {
            if (*prefix) {
                if (!join(relative, prefix, name)) { ok = 0; break; }
                name = relative;
            }
            for (i = 0; i < COUNT(files) && !equal(name, files[i].path); i++) {}
            if (i == COUNT(files) || s->seen[i]++) { ok = 0; break; }
        }
    } while (FindNextFileW(search, &data));
    if (GetLastError() != 18) ok = 0; /* ERROR_NO_MORE_FILES */
    return FindClose(search) && ok;
}

static HANDLE open_read(const WCHAR *name)
{
    return CreateFileW(name, 0x80000000U, 1, NULL, 3, 0, NULL);
}

static int exact(HANDLE f, void *p, DWORD n)
{
    DWORD got = 0;
    return ReadFile(f, p, n, &got, NULL) && got == n;
}

static unsigned crc(Scan *s, unsigned value, const unsigned char *p, unsigned n)
{
    value = ~value;
    while (n--) value = (value >> 8) ^ s->table[(value ^ *p++) & 255];
    return ~value;
}

static int scan_file(Scan *s, unsigned i)
{
    const File *f = &files[i];
    unsigned pos = 0, whole = 0, block = 0;
    unsigned char digest[32];
    br_sha256_context sha;
    br_md5_context md;
    br_sha256_init(&sha);
    if (i == 3) br_md5_init(&md);
    while (pos < f->size) {
        unsigned n = f->size - pos;
        if (n > sizeof(s->input)) n = sizeof(s->input);
        HANDLE source = s->handles[i];
#ifdef HOST_TEST
        if (fault == 4 && i == 2) source = INVALID_HANDLE_VALUE;
#endif
        if (!exact(source, s->input, n)) return 0;
#ifdef HOST_TEST
        if ((fault == 1 && i == 1) || (fault == 2 && i == 2)) s->input[0] ^= 1;
#endif
        br_sha256_update(&sha, s->input, n);
        if (i == 3) br_md5_update(&md, s->input, n);
        if (i == 1) {
            if (n != sizeof(s->header)) return 0;
            memcpy(s->header, s->input, n);
        }
        if (f->check_crc) whole = crc(s, whole, s->input, n);
        if (f->check_blocks) {
            block = crc(s, block, s->input, n);
            if ((pos+n) % BLOCK == 0 || pos+n == f->size) {
                if (block != f->blocks[pos / BLOCK]) return 0;
                block = 0;
            }
        }
        pos += n;
    }
    br_sha256_out(&sha, digest);
    if (memcmp(digest, f->digest, 32) || (f->check_crc && whole != f->crc)) return 0;
    if (i == 3) {
        br_md5_out(&md, digest);
        if (memcmp(digest, installer_md5, 16)) return 0;
    }
    return 1;
}

static voidpf alloc_z(voidpf opaque, unsigned n, unsigned size)
{
    (void)opaque;
    if (!size || n > 65536U / size) return NULL;
    return HeapAlloc(GetProcessHeap(), 8, n * size);
}

static void free_z(voidpf opaque, voidpf p)
{
    (void)opaque;
    if (p) HeapFree(GetProcessHeap(), 0, p);
}

static int chunk(Scan *s, br_sha256_context *sha, const unsigned char *desc)
{
    z_stream z = {0};
    br_md5_context md;
    unsigned char digest[16];
    unsigned left = le32(desc+28), size = le32(desc+24), made = 0;
    int ok = 0;
    br_md5_init(&md);
    z.zalloc = alloc_z;
    z.zfree = free_z;
    if (inflateInit(&z) != Z_OK) return 0;
    for (;;) {
        int result;
        unsigned n;
        if (!z.avail_in && left) {
            n = left > sizeof(s->input) ? sizeof(s->input) : left;
            if (!exact(s->handles[2], s->input, n)) break;
#ifdef HOST_TEST
            if (fault == 6) s->input[0] ^= 1;
#endif
            br_sha256_update(sha, s->input, n);
            z.next_in = s->input;
            z.avail_in = n;
            left -= n;
        }
        z.next_out = s->output;
        z.avail_out = sizeof(s->output);
        result = inflate(&z, Z_NO_FLUSH);
        n = sizeof(s->output) - z.avail_out;
        if (n > size - made) break;
        made += n;
        br_md5_update(&md, s->output, n);
        if (result == Z_STREAM_END) {
            br_md5_out(&md, digest);
            ok = !left && !z.avail_in && made == size && !memcmp(desc, digest, 16);
            break;
        }
        if (result != Z_OK) break;
    }
    return inflateEnd(&z) == Z_OK && ok;
}

static int archive(Scan *s)
{
    br_md5_context md;
    br_sha256_context sha;
    unsigned char digest[32];
    unsigned pos = 0, i;
    if (memcmp(s->header, "HACO STDAVN UPGRADE IMAGE", 26) ||
        le32(s->header+0x24) != sizeof(s->header) || le32(s->header+0x104) != 119) return 0;
    br_md5_init(&md);
    br_md5_update(&md, s->header+0x38, sizeof(s->header)-0x38);
    br_md5_out(&md, digest);
    if (memcmp(digest, s->header+0x28, 16) || SetFilePointer(s->handles[2], 0, NULL, 0)) return 0;
    br_sha256_init(&sha);
    for (i = 0; i < COUNT(offsets); ++i) {
        const unsigned char *desc = s->header + offsets[i];
        if (le32(desc+16) || le32(desc+20) != pos || !chunk(s, &sha, desc)) return 0;
        pos += le32(desc+28);
    }
    br_sha256_out(&sha, digest);
    return pos == files[2].size && !memcmp(digest, files[2].digest, 32);
}

static int verify(Scan *s, const WCHAR *root, const WCHAR *model)
{
    unsigned i, j;
    WCHAR path[260];
#ifdef GD13MY_MANUAL_INVENTORY
    /* Separate service diagnostic. Never claim model approval, even on a match. */
    (void)model;
#else
    HANDLE unit = open_read(model);
    DWORD hi = 0;
    br_sha256_context sha;
    unsigned char digest[32];
    int match;
    if (unit == INVALID_HANDLE_VALUE) return 1;
    match = files[0].size == 59 && GetFileSize(unit, &hi) == files[0].size &&
            !hi && exact(unit, s->input, files[0].size);
    if (!CloseHandle(unit) || !match) return 1;
    br_sha256_init(&sha);
    br_sha256_update(&sha, s->input, files[0].size);
    br_sha256_out(&sha, digest);
    if (memcmp(digest, files[0].digest, 32)) return 1;
#endif
    for (i = 0; i < 256; ++i) {
        unsigned v = i;
        for (j = 0; j < 8; ++j) v = (v >> 1) ^ ((v & 1) ? 0xedb88320U : 0);
        s->table[i] = v;
    }
    if (!inventory(s, root, L"")) return 2;
    for (i = 0; i < COUNT(files); ++i) {
        DWORD hi = 0;
        if (!s->seen[i] || !join(path, root, files[i].path)) return 2;
#ifdef HOST_TEST
        if (fault == 3 && i == 1 && !join(path, root, L"missing.hdr")) return 2;
#endif
        s->handles[i] = open_read(path);
        if (s->handles[i] == INVALID_HANDLE_VALUE ||
            GetFileSize(s->handles[i], &hi) != files[i].size || hi) return 3;
    }
    for (i = 0; i < COUNT(files); ++i) {
        if (!scan_file(s, i)) return 4;
        if (i == 2 && !archive(s)) return 5;
#ifndef HOST_TEST
        if (i == 2) OutputDebugStringW(L"GD13MY reader APP verified\r\n");
#endif
    }
    memset(s->seen, 0, sizeof(s->seen));
    if (!inventory(s, root, L"")) return 6;
    for (i = 0; i < COUNT(files); ++i) if (!s->seen[i]) return 6;
#ifdef GD13MY_MANUAL_INVENTORY
    return 10; /* Data matched. Unit identity unknown. Installation remains on hold. */
#else
    return 0;
#endif
}

static int run(const WCHAR *root, const WCHAR *model)
{
    Scan *s = HeapAlloc(GetProcessHeap(), 8, sizeof(Scan));
    unsigned i;
    int status;
    if (!s) return 7;
    status = verify(s, root, model);
    for (i = 0; i < COUNT(files); ++i)
        if (s->handles[i] && s->handles[i] != INVALID_HANDLE_VALUE &&
            !CloseHandle(s->handles[i])) status = 8;
    if (!HeapFree(GetProcessHeap(), 0, s)) status = 8;
    return status;
}

#ifdef HOST_TEST
int wmain(int argc, WCHAR **argv)
{
    if (argc != 4) return 9;
    fault = _wtoi(argv[3]);
    printf("scan_bytes=%u\n", (unsigned)sizeof(Scan));
#ifdef GD13MY_MANUAL_INVENTORY
    return run(argv[1], NULL);
#else
    return run(argv[1], argv[2]);
#endif
}
#elif defined(GD13MY_MANUAL_INVENTORY)
/* Explicit launch from an already available CE service shell only.
   Keep the inspected 57-file tree below USB, away from OEM root launch paths. */
void i30_ce_entry(void)
{
    int status;
    OutputDebugStringW(L"GD13MY inventory only, unit unknown, HOLD\r\n");
    status = run(L"\\DiskB\\USB", NULL);
    OutputDebugStringW(status == 10 ? L"GD13MY 57 files match, unit unknown, HOLD\r\n"
                                   : L"GD13MY inventory rejected, HOLD\r\n");
    ExitThread(status);
}
#else
extern void Sleep(DWORD ms);

void i30_ce_entry(void)
{
    int status;
    unsigned attempts;
    WCHAR rejected[] = L"GD13MY reader rejected 0 HOLD\r\n";
    OutputDebugStringW(L"GD13MY reader waiting\r\n");
    /* A probe started with the CE shell can precede USB enumeration.
       Only wait for initial mount. A failed scan is never retried. */
    for (attempts = 0; attempts < 360; ++attempts) {
        HANDLE media = open_read(L"\\DiskB\\model.bin");
        if (media != INVALID_HANDLE_VALUE) {
            if (CloseHandle(media)) break;
            attempts = 360;
            break;
        }
        Sleep(500);
    }
    if (attempts == 360) {
        OutputDebugStringW(L"GD13MY reader unavailable HOLD\r\n");
        ExitThread(9);
    }
    OutputDebugStringW(L"GD13MY reader start\r\n");
    status = run(L"\\DiskB", L"\\DiskA\\Model.bin");
    rejected[23] = (WCHAR)('0' + status);
    OutputDebugStringW(status ? rejected : L"GD13MY reader 57 matched HOLD\r\n");
    ExitThread(status);
}
#endif
