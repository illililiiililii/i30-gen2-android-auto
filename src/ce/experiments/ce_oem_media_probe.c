/* Disposable DiskA entry point. Launch the unchanged external OEM installer. */
#include "../ce_minimal.h"

typedef struct {
    CE_HANDLE process, thread;
    uint32_t process_id, thread_id;
} ProcessInfo;

void Sleep(uint32_t milliseconds);
int CreateProcessW(const CE_WCHAR *, CE_WCHAR *, void *, void *, int, uint32_t, void *,
                   const CE_WCHAR *, void *, ProcessInfo *);

static uint32_t read_media_file(const CE_WCHAR *path, uint8_t *header, uint32_t size)
{
    CE_HANDLE file = CreateFileW(path, 0x80000000U, 1, 0, 3, 0, 0);
    if (file == (CE_HANDLE)-1)
        return 0;
    uint32_t read = 0;
    if (!ReadFile(file, header, size, &read, 0))
        read = 0;
    CloseHandle(file);
    return read;
}

void i30_ce_entry(void)
{
    uint8_t header[128];
    static const CE_WCHAR installer[] = L"\\DiskB\\install.exe";
    OutputDebugStringW(L"I30_OEM_MEDIA probe started\r\n");
    if (read_media_file(L"\\DiskA\\Model.bin", header, sizeof(header)) == 59)
        OutputDebugStringW(L"I30_OEM_MEDIA internal model readable\r\n");

    unsigned attempt;
    for (attempt = 0; attempt < 360; ++attempt) {
        if (read_media_file(installer, header, 2) == 2 && header[0] == 'M' && header[1] == 'Z')
            break;
        Sleep(500);
    }
    if (attempt == 360) {
        OutputDebugStringW(L"I30_OEM_MEDIA external installer unavailable\r\n");
        ExitThread(1);
    }
    OutputDebugStringW(L"I30_OEM_MEDIA external installer readable\r\n");
    if (read_media_file(L"\\DiskB\\i30_2013.ver", header, sizeof(header)))
        OutputDebugStringW(L"I30_OEM_MEDIA external version manifest readable\r\n");
    if (read_media_file(L"\\DiskB\\GD13MY\\install.crc", header, sizeof(header)))
        OutputDebugStringW(L"I30_OEM_MEDIA GD13MY CRC list readable\r\n");
    ProcessInfo child;
    if (!CreateProcessW(installer, 0, 0, 0, 0, 0, 0, 0, 0, &child)) {
        OutputDebugStringW(L"I30_OEM_MEDIA CreateProcess failed\r\n");
        ExitThread(2);
    }
    OutputDebugStringW(L"I30_OEM_MEDIA CreateProcess succeeded\r\n");
    CloseHandle(child.thread);
    uint32_t wait = WaitForSingleObject(child.process, 60000);
    CloseHandle(child.process);
    OutputDebugStringW(wait == 0 ? L"I30_OEM_MEDIA installer exited\r\n" : L"I30_OEM_MEDIA installer wait incomplete\r\n");
    ExitThread(wait == 0 ? 0 : 3);
}
