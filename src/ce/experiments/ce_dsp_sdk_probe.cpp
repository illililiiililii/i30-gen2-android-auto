/* Standalone CE 6.0 Device Manager discovery probe. Link coredll.lib. */
#if !defined(_WIN32_WCE) || _WIN32_WCE != 0x600
#error Build with a Windows Embedded CE 6.0 SDK.
#endif
#include <windows.h>

int WINAPI WinMain(HINSTANCE, HINSTANCE, LPWSTR, int)
{
    DEVMGR_DEVICE_INFORMATION device = {0};
    device.dwSize = sizeof(device);
    HANDLE search = FindFirstDevice(DeviceSearchByLegacyName, L"VID1:", &device);
    if (search == INVALID_HANDLE_VALUE) {
        const DWORD error = GetLastError();
        wchar_t message[80];
        wsprintfW(message, L"GD13MY DSP VID1: lookup failed, GetLastError=%lu\r\n", error);
        OutputDebugStringW(message);
        return 1;
    }

    // The search handle belongs to the probe. Device Manager's handles do not.
    if (!FindClose(search)) {
        OutputDebugStringW(L"GD13MY DSP device search close failed.\r\n");
        return 2;
    }
    OutputDebugStringW(L"GD13MY DSP VID1: registered. Driver capabilities are untested.\r\n");
    return 0;
}
