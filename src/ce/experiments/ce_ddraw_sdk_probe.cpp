/* Standalone CE 6.0 SDK probe. Link coredll.lib and ddraw.lib. */
#if !defined(_WIN32_WCE) || _WIN32_WCE != 0x600
#error Build with a Windows Embedded CE 6.0 SDK.
#endif
#include <windows.h>
#include <ddraw.h>

static const wchar_t window_class[] = L"GD13MY_DDrawProbe";
enum { probe_width = 320, probe_height = 240 };

static int report(const wchar_t *step, HRESULT hr)
{
    wchar_t message[96];
    wsprintfW(message, L"GD13MY DirectDraw %s HRESULT=0x%08lX\r\n", step, (unsigned long)hr);
    OutputDebugStringW(message);
    return hr == DD_OK ? 0 : 1;
}

static int report_win32_error(const wchar_t *step)
{
    const DWORD error = GetLastError();
    return report(step, error ? HRESULT_FROM_WIN32(error) : E_FAIL);
}

static int probe_surface(LPDIRECTDRAW draw)
{
    DDSURFACEDESC request = {0};
    request.dwSize = sizeof(request);
    request.dwFlags = DDSD_CAPS | DDSD_WIDTH | DDSD_HEIGHT | DDSD_PIXELFORMAT;
    request.dwWidth = probe_width;
    request.dwHeight = probe_height;
    request.ddsCaps.dwCaps = DDSCAPS_OVERLAY | DDSCAPS_VIDEOMEMORY;
    request.ddpfPixelFormat.dwSize = sizeof(request.ddpfPixelFormat);
    request.ddpfPixelFormat.dwFlags = DDPF_FOURCC;
    request.ddpfPixelFormat.dwFourCC = MAKEFOURCC('U', 'Y', 'V', 'Y');

    LPDIRECTDRAWSURFACE surface = 0;
    HRESULT hr = draw->CreateSurface(&request, &surface, 0);
    int result = report(L"CreateSurface(UYVY overlay)", hr);
    if (!result && surface) {
        DDSURFACEDESC locked = {0};
        locked.dwSize = sizeof(locked);
        hr = surface->Lock(0, &locked, DDLOCK_READONLY, 0);
        result = report(L"Lock", hr);
        if (!result) {
            const bool usable = locked.lpSurface && (locked.dwFlags & DDSD_PITCH) &&
                                locked.lPitch >= probe_width * 2;
            wchar_t message[96];
            wsprintfW(message, L"GD13MY DirectDraw 320x240 UYVY pitch=%ld usable=%u\r\n",
                      (long)locked.lPitch, (unsigned)usable);
            OutputDebugStringW(message);
            result = report(L"Unlock", surface->Unlock(0));
            if (!usable)
                result = 1;
        }
    } else if (!surface && !result) {
        result = report(L"CreateSurface returned no object", E_FAIL);
    }
    if (surface)
        surface->Release();
    return result;
}

int WINAPI WinMain(HINSTANCE instance, HINSTANCE, LPWSTR, int)
{
    WNDCLASSW cls = {0};
    cls.lpfnWndProc = DefWindowProcW;
    cls.hInstance = instance;
    cls.lpszClassName = window_class;
    if (!RegisterClassW(&cls))
        return report_win32_error(L"RegisterClass");

    HWND window = CreateWindowExW(0, window_class, L"GD13MY DirectDraw probe", WS_POPUP,
                                  0, 0, 1, 1, 0, 0, instance, 0);
    int result = 1;
    if (!window) {
        report_win32_error(L"CreateWindowEx");
    } else {
        LPDIRECTDRAW draw = 0;
        HRESULT hr = DirectDrawCreate(0, &draw, 0);
        result = report(L"DirectDrawCreate", hr);
        if (!result && draw) {
            result = report(L"SetCooperativeLevel(NORMAL)", draw->SetCooperativeLevel(window, DDSCL_NORMAL));
            if (!result)
                result = probe_surface(draw);
        } else if (!draw && !result) {
            result = report(L"DirectDrawCreate returned no object", E_FAIL);
        }
        if (draw)
            draw->Release();
        if (!DestroyWindow(window))
            result = report_win32_error(L"DestroyWindow");
    }
    if (!UnregisterClassW(window_class, instance))
        result = report_win32_error(L"UnregisterClass");
    return result;
}
