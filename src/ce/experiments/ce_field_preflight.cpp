/* Standalone .061 bench diagnostic. No installer launch or guest storage writes. */
#include <windows.h>
#include <storemgr.h>
#include <windbase.h>

#if !defined(_WIN32_WCE) || _WIN32_WCE != 0x600
#error Build with a Windows Embedded CE 6.0 SDK.
#endif

/* Includes the measured installation peak and a separate operating reserve.
   The published install procedure still requires matching hardware and recovery proof. */
static const DWORD mib = 1024U * 1024U;
static const DWORD app_reserve = 32U * mib;
static const DWORD settings_reserve = 8U * mib;

struct Volume {
    const wchar_t *name;
    const wchar_t *path;
    DWORD reserve;
    DWORD reference_sectors;
    ULARGE_INTEGER total, free, available;
    bool queried;
    bool enumerated;
    bool compatible;
};

static void observe_volume(Volume &volume)
{
    volume.queried = GetDiskFreeSpaceExW(volume.path, &volume.available, &volume.total, &volume.free) != 0;
    if (volume.queried && volume.available.QuadPart < volume.free.QuadPart)
        volume.free = volume.available;
    if (volume.queried && (!volume.total.QuadPart || volume.free.QuadPart > volume.total.QuadPart))
        volume.queried = false;
}

static void partition_inventory(Volume *volumes, unsigned count)
{
    STOREINFO store = {sizeof(store)};
    HANDLE stores = FindFirstStore(&store);
    if (stores == INVALID_HANDLE_VALUE)
        return;
    for (unsigned s = 0; s < 16; ++s) {
        HANDLE handle = OpenStore(store.szDeviceName);
        if (handle != INVALID_HANDLE_VALUE) {
            PARTINFO part = {sizeof(part)};
            HANDLE partitions = FindFirstPartition(handle, &part);
            if (partitions != INVALID_HANDLE_VALUE) {
                for (unsigned p = 0; p < 32; ++p) {
                    for (unsigned i = 0; i < count; ++i) {
                        Volume &v = volumes[i];
                        if (lstrcmpiW(part.szVolumeName, v.name) != 0)
                            continue;
                        /* The .061 storage manager reports exfat.dll even for the
                           baseline's FAT32-formatted DiskA and DiskA3. Require the
                           observed partition type and known profile geometry too. */
                        const bool fat_driver = lstrcmpiW(part.szFileSys, L"fatfs.dll") == 0 ||
                                                lstrcmpiW(part.szFileSys, L"exfat.dll") == 0;
                        const bool compatible = !v.enumerated && store.dwBytesPerSector == 512 &&
                            (part.bPartType == 0x0b || part.bPartType == 0x0c) &&
                            fat_driver && part.snNumSectors == v.reference_sectors;
                        v.enumerated = true;
                        v.compatible = compatible;
                        wchar_t message[256];
                        wsprintfW(message, L"GD13MY part %s fs_driver=%s type=%u attr=%lu sector_size=%lu sectors_hi=%lu sectors_lo=%lu layout=%s\r\n",
                                  v.name, part.szFileSys, (DWORD)part.bPartType, part.dwAttributes,
                                  store.dwBytesPerSector, (DWORD)(part.snNumSectors >> 32), (DWORD)part.snNumSectors,
                                  compatible ? L"MATCH" : L"UNKNOWN/CHANGED");
                        OutputDebugStringW(message);
                    }
                    if (!FindNextPartition(partitions, &part))
                        break;
                }
                FindClosePartition(partitions);
            }
            CloseHandle(handle);
        }
        if (!FindNextStore(stores, &store))
            break;
    }
    FindCloseStore(stores);
}

static bool stock_model()
{
    const char expected[] = "GD13MY.KOR.SOP.00.061\r\n";
    HANDLE file = CreateFileW(L"\\DiskA\\Model.bin", GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, 0, 0);
    if (file == INVALID_HANDLE_VALUE)
        return false;
    char model[sizeof(expected) - 1];
    DWORD count = 0;
    const bool read = ReadFile(file, model, sizeof(model), &count, 0) != 0;
    CloseHandle(file);
    if (!read || count != sizeof(model))
        return false;
    for (unsigned i = 0; i < count; ++i)
        if (model[i] != expected[i])
            return false;
    return true;
}

static bool read_arm_pe(const wchar_t *path)
{
    HANDLE file = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, 0, 0);
    if (file == INVALID_HANDLE_VALUE)
        return false;
    DWORD read = 0;
    DWORD dos[16];
    DWORD pe[2];
    bool valid = ReadFile(file, dos, sizeof(dos), &read, 0) && read == sizeof(dos) &&
                 (dos[0] & 0xffffU) == 0x5a4d && dos[15] >= sizeof(dos) && dos[15] < 0x10000U &&
                 SetFilePointer(file, dos[15], 0, FILE_BEGIN) == dos[15] &&
                 ReadFile(file, pe, sizeof(pe), &read, 0) && read == sizeof(pe) && pe[0] == 0x4550 &&
                 ((pe[1] & 0xffffU) == 0x1c0 || (pe[1] & 0xffffU) == 0x1c2);
    CloseHandle(file);
    return valid;
}

/* 0 absent, 1 present, 2 ambiguous/access failure. Never treat a failed query as
   absence of an update marker. */
static unsigned inspect_path(const wchar_t *path)
{
    if (GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES)
        return 1;
    DWORD code = GetLastError();
    return code == ERROR_FILE_NOT_FOUND || code == ERROR_PATH_NOT_FOUND ? 0 : 2;
}

static void log_status(const wchar_t *name, const wchar_t *state)
{
    wchar_t message[240];
    wsprintfW(message, L"GD13MY %s %s\r\n", name, state);
    OutputDebugStringW(message);
}

static void discover(const wchar_t *name)
{
    DEVMGR_DEVICE_INFORMATION device = {sizeof(device)};
    HANDLE search = FindFirstDevice(DeviceSearchByLegacyName, name, &device);
    const bool registered = search != INVALID_HANDLE_VALUE;
    if (registered)
        FindClose(search);
    log_status(name, registered ? L"REGISTERED (operation UNKNOWN)" : L"UNKNOWN");
}

static bool inspect_paths()
{
    static const struct { const wchar_t *path; bool require_absent; } paths[] = {
        {L"\\DiskA\\install.a", true}, {L"\\DiskA\\i30-aa-usb-pending.opt", true},
        {L"\\DiskA\\i30auto.opt", true}, {L"\\DiskA\\i30boot.opt", true},
        {L"\\DiskA\\i30-aa-safe.opt", true}, {L"\\DiskA3\\i30-aa-usb-audio.opt", false},
        {L"\\DiskA3\\i30-aa-diagnostics.opt", false}, {L"\\DiskA3\\i30-aa-diagnostics.log", false},
        {L"\\DiskA\\Application\\NAVI\\i30usb.dll", false},
        {L"\\DiskA\\Application\\NAVI\\i30-aare-ca.der", false},
        {L"\\DiskA\\Application\\NAVI\\i30-aare-peer-sha256.txt", false},
        {L"\\DiskA\\Application\\NAVI\\i30-emu-utc.bin", true},
        {L"\\DiskA3\\i30-aa-neon-bgra.opt", true}
    };
    bool markers_clear = true;
    for (unsigned i = 0; i < sizeof(paths) / sizeof(paths[0]); ++i) {
        unsigned status = inspect_path(paths[i].path);
        log_status(paths[i].path, status == 0 ? L"ABSENT" : status == 1 ? L"PRESENT" : L"UNKNOWN");
        if (paths[i].require_absent && status != 0)
            markers_clear = false;
    }
    return markers_clear;
}

static bool first_install_software()
{
    const wchar_t path[] = L"\\DiskA3\\i30-aa-accel.opt";
    const unsigned status = inspect_path(path);
    if (status != 1) {
        log_status(path, status == 0 ? L"ABSENT (software default)" : L"UNKNOWN");
        return status == 0;
    }
    HANDLE file = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, 0, 0);
    if (file == INVALID_HANDLE_VALUE)
        return false;
    char value[2];
    DWORD count = 0;
    bool software = ReadFile(file, value, sizeof(value), &count, 0) && count == 1 && value[0] == 'S';
    CloseHandle(file);
    log_status(path, software ? L"SOFTWARE" : L"NONDEFAULT/MALFORMED");
    return software;
}

static void inspect_revision()
{
    HKEY key;
    wchar_t name[80] = {0};
    DWORD type = 0, size = sizeof(name) - sizeof(name[0]);
    if (RegOpenKeyExW(HKEY_LOCAL_MACHINE, L"Ident", 0, KEY_QUERY_VALUE, &key) == ERROR_SUCCESS) {
        LONG status = RegQueryValueExW(key, L"HardwareVersion", 0, &type, reinterpret_cast<BYTE *>(name), &size);
        RegCloseKey(key);
        if (status == ERROR_SUCCESS && type == REG_SZ && name[0]) {
            log_status(L"registry Ident/HardwareVersion (board mapping UNKNOWN)", name);
            return;
        }
    }
    log_status(L"HW revision", L"UNKNOWN");
}

static LRESULT CALLBACK result_window(HWND window, UINT message, WPARAM param, LPARAM data)
{
    if (message == WM_COMMAND && LOWORD(param) == IDOK) {
        DestroyWindow(window);
        return 0;
    }
    if (message == WM_DESTROY) {
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(window, message, param, data);
}

static void show_result(HINSTANCE instance, const wchar_t *result)
{
    const wchar_t window_class[] = L"I30FieldPreflight";
    const wchar_t title[] = L"GD13MY read-only preflight";
    WNDCLASSW spec = {0};
    spec.lpfnWndProc = result_window;
    spec.hInstance = instance;
    spec.hbrBackground = reinterpret_cast<HBRUSH>(COLOR_WINDOW + 1);
    spec.lpszClassName = window_class;
    if (RegisterClassW(&spec)) {
        /* Early service boots can report a desktop wider than the LCD. Keep the
           result inside the upper-left 800x480 without relying on dialog centering. */
        HWND window = CreateWindowExW(0, window_class, title, WS_CAPTION | WS_SYSMENU,
                                      16, 16, 600, 328, 0, 0, instance, 0);
        if (window) {
            HWND label = CreateWindowExW(0, L"STATIC", result, WS_CHILD | WS_VISIBLE | SS_LEFT,
                                          18, 14, 554, 245, window, 0, instance, 0);
            HWND button = CreateWindowExW(0, L"BUTTON", L"OK", WS_CHILD | WS_VISIBLE | BS_DEFPUSHBUTTON,
                                           470, 256, 100, 34, window, reinterpret_cast<HMENU>(IDOK), instance, 0);
            if (label && button) {
                ShowWindow(window, SW_SHOW);
                MSG message;
                while (GetMessageW(&message, 0, 0, 0) > 0) {
                    TranslateMessage(&message);
                    DispatchMessageW(&message);
                }
                return;
            }
            DestroyWindow(window);
        }
    }
    MessageBoxW(0, result, title, MB_OK | MB_ICONINFORMATION);
}

int WINAPI WinMain(HINSTANCE instance, HINSTANCE, LPWSTR, int)
{
    Volume volumes[] = {
        {L"DiskA", L"\\DiskA\\", app_reserve, 524288}, {L"DiskA2", L"\\DiskA2\\", 0, 7340032},
        {L"DiskA3", L"\\DiskA3\\", settings_reserve, 131072}, {L"Temp", L"\\Temp\\", 0, 0}
    };
    partition_inventory(volumes, 3);
    bool volumes_ok = true;
    for (unsigned i = 0; i < sizeof(volumes) / sizeof(volumes[0]); ++i) {
        Volume &v = volumes[i];
        observe_volume(v);
        if (v.reserve && (!v.queried || !v.compatible || v.free.QuadPart < v.reserve))
            volumes_ok = false;
        if (v.reserve)
            log_status(v.name, !v.queried || !v.compatible ? L"space/layout gate UNKNOWN" :
                      v.free.QuadPart < v.reserve ? L"SPACE GATE FAIL" : L"SPACE GATE PASS");
        if (!v.queried) {
            log_status(v.name, L"space UNKNOWN");
            continue;
        }
        wchar_t line[220];
        wsprintfW(line, L"GD13MY space %s total_hi=%lu total_lo=%lu free_hi=%lu free_lo=%lu policy_bytes=%lu\r\n",
                  v.name, v.total.HighPart, v.total.LowPart, v.free.HighPart, v.free.LowPart, v.reserve);
        OutputDebugStringW(line);
    }

    const bool model = stock_model();
    log_status(L"model target GD13MY.KOR.SOP.00.061", model ? L"MATCH" : L"MISMATCH/UNKNOWN");
    static const wchar_t *essential[] = {
        L"\\DiskA\\Application\\uComH_New.exe", L"\\DiskA\\Application\\NAVI\\GDdNavi.exe",
        L"\\DiskA\\Application\\Av\\LibSystem.dll", L"\\DiskA\\Application\\Av\\LibVideo.dll"
    };
    bool cores_ok = true;
    for (unsigned i = 0; i < sizeof(essential) / sizeof(essential[0]); ++i) {
        const bool valid = read_arm_pe(essential[i]);
        log_status(essential[i], valid ? L"ARM_PE (full compatibility UNKNOWN)" : L"BAD/UNKNOWN");
        cores_ok = cores_ok && valid;
    }
    const bool clean = inspect_paths();
    log_status(L"first install markers", clean ? L"CLEAR" : L"BLOCKED/UNKNOWN");
    const bool software_default = first_install_software();
    MEMORYSTATUS memory = {sizeof(memory)};
    SYSTEM_INFO cpu = {0};
    OSVERSIONINFOW version = {sizeof(version)};
    SYSTEMTIME utc = {0};
    GlobalMemoryStatus(&memory);
    STORE_INFORMATION object_store = {0};
    if (GetStoreInformation(&object_store) && object_store.dwStoreSize &&
        object_store.dwFreeSize <= object_store.dwStoreSize) {
        wchar_t line[120];
        wsprintfW(line, L"GD13MY RAM object store total=%lu free=%lu used=%lu before install\r\n",
                  object_store.dwStoreSize, object_store.dwFreeSize,
                  object_store.dwStoreSize - object_store.dwFreeSize);
        OutputDebugStringW(line);
    } else {
        log_status(L"RAM object store", L"UNKNOWN");
    }
    GetSystemInfo(&cpu);
    const bool os = GetVersionExW(&version) && version.dwMajorVersion == 6 && version.dwMinorVersion == 0;
    GetSystemTime(&utc);
    const bool clock = utc.wYear >= 2026 && utc.wYear <= 2044 && utc.wMonth >= 1 &&
                       utc.wMonth <= 12 && utc.wDay >= 1 && utc.wDay <= 31;
    log_status(L"UTC", clock ? L"year in baseline range; exact UTC/cert dates require verification" : L"INVALID/UNKNOWN");
    wchar_t system[240];
    wsprintfW(system, L"GD13MY CE %lu.%lu cpu_arch=%u revision=%u cores=%lu NEON=%u RAM_total=%lu RAM_available=%lu UTC=%04u-%02u-%02u\r\n",
              version.dwMajorVersion, version.dwMinorVersion, (DWORD)cpu.wProcessorArchitecture,
              (DWORD)cpu.wProcessorRevision, cpu.dwNumberOfProcessors, (DWORD)(IsProcessorFeaturePresent(0x8000001bU) != 0),
              memory.dwTotalPhys, memory.dwAvailPhys, (DWORD)utc.wYear, (DWORD)utc.wMonth, (DWORD)utc.wDay);
    OutputDebugStringW(system);
    discover(L"USB1:");
    discover(L"RTC1:");
    discover(L"VID1:");
    discover(L"DSP1:");
    log_status(L"DirectDraw", GetModuleHandleW(L"ddraw.dll") && GetProcAddressW(GetModuleHandleW(L"ddraw.dll"), L"DirectDrawCreate")
               ? L"LOADED/API PRESENT (presentation UNKNOWN)" : L"UNKNOWN");
    inspect_revision();
    log_status(L"physical recovery and TLS enrolment", L"UNKNOWN");
    const bool local = volumes_ok && model && cores_ok && clean && software_default && os && clock;
    log_status(L"local preflight", local ? L"PASS. Physical installation HOLD" : L"FAIL/UNKNOWN. Physical installation HOLD");

    wchar_t result[420];
    wsprintfW(result,
              L"%s\r\n\r\nDiskA free: %lu MiB (require %lu)\r\nDiskA3 free: %lu MiB (require %lu)"
              L"\r\nRAM available: %lu MiB\r\nModel .061 match: %s\r\nUTC year: %u\r\n\r\nHW revision and independent recovery: UNKNOWN",
              local ? L"Local checks passed. Installation HOLD." : L"Local checks failed/unknown. Installation HOLD.",
              (DWORD)(volumes[0].free.QuadPart >> 20), app_reserve >> 20,
              (DWORD)(volumes[2].free.QuadPart >> 20), settings_reserve >> 20,
              memory.dwAvailPhys >> 20, model ? L"yes" : L"no/unknown", (DWORD)utc.wYear);
    show_result(instance, result);
    return local ? 2 : 3;
}
