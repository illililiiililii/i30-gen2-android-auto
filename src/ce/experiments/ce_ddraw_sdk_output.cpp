/* UI-thread-only DirectDraw output for an explicitly enabled CE build. */
#if !defined(_WIN32_WCE) || _WIN32_WCE != 0x600
#error Build with a Windows Embedded CE 6.0 SDK.
#endif
#include <windows.h>
#include <ddraw.h>
#include "../ce_aa_ddraw.h"
#include "../ce_aa_uyvy.h"

typedef int (*DisplaySafe)(void *);

namespace {

LPDIRECTDRAW draw;
LPDIRECTDRAWSURFACE primary, overlay;
HWND owner;
unsigned width, height;
bool shown;

bool paint_destination_key(HWND window, const RECT &client)
{
    // GD13MY .061 uses RGB565 0xf818 as its graphics destination key.
    HDC dc = GetDCEx(window, 0, DCX_CACHE | DCX_CLIPSIBLINGS);
    if (!dc)
        return false;
    HBRUSH key = CreateSolidBrush(RGB(255, 0, 198));
    bool painted = key && FillRect(dc, &client, key) != 0;
    if (key)
        DeleteObject(key);
    ReleaseDC(window, dc);
    return painted;
}

void release()
{
    if (overlay) {
        if (shown)
            overlay->UpdateOverlay(0, primary, 0, DDOVER_HIDE, 0);
        overlay->Release();
    }
    if (primary)
        primary->Release();
    if (draw)
        draw->Release();
    overlay = primary = 0;
    draw = 0;
    owner = 0;
    shown = false;
}

HRESULT open(HWND window, const I30VideoGeometry &geometry)
{
    HRESULT hr = DirectDrawCreate(0, &draw, 0);
    if (FAILED(hr) || !draw)
        return FAILED(hr) ? hr : E_FAIL;
    hr = draw->SetCooperativeLevel(window, DDSCL_NORMAL);
    if (FAILED(hr))
        return hr;

    DDSURFACEDESC desc = {0};
    desc.dwSize = sizeof(desc);
    desc.dwFlags = DDSD_CAPS;
    desc.ddsCaps.dwCaps = DDSCAPS_PRIMARYSURFACE;
    hr = draw->CreateSurface(&desc, &primary, 0);
    if (FAILED(hr) || !primary)
        return FAILED(hr) ? hr : E_FAIL;

    desc.dwFlags = DDSD_CAPS | DDSD_WIDTH | DDSD_HEIGHT | DDSD_PIXELFORMAT;
    desc.dwWidth = geometry.width;
    desc.dwHeight = geometry.height;
    desc.ddsCaps.dwCaps = DDSCAPS_OVERLAY | DDSCAPS_VIDEOMEMORY;
    desc.ddpfPixelFormat.dwSize = sizeof(desc.ddpfPixelFormat);
    desc.ddpfPixelFormat.dwFlags = DDPF_FOURCC;
    desc.ddpfPixelFormat.dwFourCC = MAKEFOURCC('U', 'Y', 'V', 'Y');
    hr = draw->CreateSurface(&desc, &overlay, 0);
    if (FAILED(hr) || !overlay)
        return FAILED(hr) ? hr : E_FAIL;
    owner = window;
    width = geometry.width;
    height = geometry.height;
    return DD_OK;
}

HRESULT paint(HWND window, const I30VideoGeometry &geometry, const unsigned char *pixels,
              DisplaySafe safe, void *context, I30DdrawPack pack)
{
    RECT destination;
    POINT top_left, bottom_right;
    if (!GetClientRect(window, &destination))
        return E_FAIL;
    const RECT client = destination;
    top_left.x = destination.left;
    top_left.y = destination.top;
    bottom_right.x = destination.right;
    bottom_right.y = destination.bottom;
    if (!ClientToScreen(window, &top_left) || !ClientToScreen(window, &bottom_right) ||
        top_left.x < 0 || top_left.y < 0 ||
        bottom_right.x > I30_VIDEO_WIDTH || bottom_right.y > I30_VIDEO_HEIGHT ||
        bottom_right.x - top_left.x != I30_VIDEO_WIDTH ||
        bottom_right.y - top_left.y != I30_VIDEO_HEIGHT)
        return E_FAIL;
    destination.left = top_left.x;
    destination.top = top_left.y;
    destination.right = bottom_right.x;
    destination.bottom = bottom_right.y;

    DDSURFACEDESC lock = {0};
    lock.dwSize = sizeof(lock);
    HRESULT hr = overlay->Lock(0, &lock, DDLOCK_WRITEONLY, 0);
    if (FAILED(hr))
        return hr;
    bool packed = false;
    const DWORD layout = DDSD_PITCH | DDSD_WIDTH | DDSD_HEIGHT;
    if ((lock.dwFlags & layout) == layout && lock.dwWidth >= width && lock.dwHeight >= height &&
        lock.lPitch > 0 && height <= (size_t)-1 / (size_t)lock.lPitch) {
        const size_t pitch = (size_t)lock.lPitch;
        size_t capacity = pitch * height;
        if ((lock.dwFlags & DDSD_SURFACESIZE) && lock.dwSurfaceSize < capacity)
            capacity = lock.dwSurfaceSize;
        packed = pack(&geometry, pixels, (unsigned char *)lock.lpSurface, capacity, pitch);
    }
    hr = overlay->Unlock(0);
    if (FAILED(hr))
        return hr;
    if (!packed || !safe(context))
        return E_FAIL;
    RECT source = {0, 0, (LONG)width, (LONG)height};
    hr = overlay->UpdateOverlay(&source, primary, &destination, DDOVER_SHOW, 0);
    if (SUCCEEDED(hr) && !shown) {
        shown = true;
        if (!safe(context) || !paint_destination_key(window, client))
            return E_FAIL;
    }
    return hr;
}

} // namespace

extern "C" BOOL WINAPI DllMain(HANDLE, DWORD, LPVOID)
{
    return TRUE;
}

extern "C" __declspec(dllexport) int I30DdrawPresentStatus(HWND window, const I30VideoGeometry *geometry,
    const unsigned char *pixels, DisplaySafe safe, void *context, I30DdrawPack pack)
{
    if (!geometry || !pixels || !safe || !i30_ddraw_payload_size(geometry)) {
        release();
        return I30_DDRAW_REJECTED;
    }
    if (!safe(context)) {
        release();
        return I30_DDRAW_DEFERRED;
    }
    if (!pack)
        pack = i30_pack_uyvy;
    HRESULT hr = DD_OK;
    if (owner != window || width != geometry->width || height != geometry->height) {
        release();
        hr = open(window, *geometry);
    }
    if (SUCCEEDED(hr)) {
        hr = paint(window, *geometry, pixels, safe, context, pack);
        if (hr == DDERR_SURFACELOST && safe(context)) {
            release();
            hr = open(window, *geometry);
            if (SUCCEEDED(hr))
                hr = paint(window, *geometry, pixels, safe, context, pack);
        }
    }
    const bool eligible = safe(context) != 0;
    if (SUCCEEDED(hr) && eligible)
        return I30_DDRAW_PRESENTED;
    release();
    if (!eligible || hr == DDERR_WASSTILLDRAWING || hr == DDERR_SURFACEBUSY || hr == DDERR_SURFACELOST)
        return I30_DDRAW_DEFERRED;
    wchar_t message[80];
    wsprintfW(message, L"i30 CE DirectDraw output yielded, HRESULT=0x%08lX.\r\n", (unsigned long)hr);
    OutputDebugStringW(message);
    return I30_DDRAW_REJECTED;
}

extern "C" __declspec(dllexport) int I30DdrawPresentWithPacker(HWND window, const I30VideoGeometry *geometry,
    const unsigned char *pixels, DisplaySafe safe, void *context, I30DdrawPack pack)
{
    if (!pack) {
        release();
        return 0;
    }
    return I30DdrawPresentStatus(window, geometry, pixels, safe, context, pack) == I30_DDRAW_PRESENTED;
}

extern "C" __declspec(dllexport) int I30DdrawPresent(HWND window, const I30VideoGeometry *geometry,
    const unsigned char *pixels, DisplaySafe safe, void *context)
{
    return I30DdrawPresentWithPacker(window, geometry, pixels, safe, context, i30_pack_uyvy);
}

extern "C" __declspec(dllexport) void I30DdrawYield(HWND window)
{
    if (owner == window)
        release();
}
