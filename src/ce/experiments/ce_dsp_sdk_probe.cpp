/* Standalone CE 6.0 Device Manager discovery probe. Link coredll.lib. */
#if !defined(_WIN32_WCE) || _WIN32_WCE != 0x600
#error Build with a Windows Embedded CE 6.0 SDK.
#endif
#include <windows.h>

static void report_error(const wchar_t *name, const wchar_t *step, DWORD error)
{
    wchar_t message[96];
    wsprintfW(message, L"GD13MY DSP %s %s, GetLastError=%lu\r\n", name, step, error);
    OutputDebugStringW(message);
}

static int lookup(const wchar_t *name)
{
    DEVMGR_DEVICE_INFORMATION device = {0};
    device.dwSize = sizeof(device);
    HANDLE search = FindFirstDevice(DeviceSearchByLegacyName, name, &device);
    if (search == INVALID_HANDLE_VALUE) {
        report_error(name, L"lookup failed", GetLastError());
        return 1;
    }

    // The search handle belongs to the probe. Device Manager's handles do not.
    if (!FindClose(search)) {
        report_error(name, L"search close failed", GetLastError());
        return 2;
    }
    wchar_t message[96];
    wsprintfW(message, L"GD13MY DSP %s registered. Driver capabilities are untested.\r\n", name);
    OutputDebugStringW(message);
    return 0;
}

int WINAPI WinMain(HINSTANCE, HINSTANCE, LPWSTR command, int)
{
    if (command && *command && lstrcmpW(command, L"--admission")) {
        OutputDebugStringW(L"GD13MY DSP probe option: --admission\r\n");
        return 4;
    }
    const int video = lookup(L"VID1:");
    if (!command || !*command || video != 0)
        return video;
    const int bridge = lookup(L"DSP1:");
    if (bridge != 0)
        return bridge;
    OutputDebugStringW(L"GD13MY DSP H.264 disabled: DMA and decoder teardown contract unverified.\r\n");
    return 3;
}
