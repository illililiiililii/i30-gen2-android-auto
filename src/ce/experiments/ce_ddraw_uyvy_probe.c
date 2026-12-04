/* Standalone ARM diagnostic against the DirectDraw operation double. */
#include "ce_aa_overlay_mock.h"
#include <string.h>

static int run(unsigned width, unsigned height, unsigned fault)
{
    I30OverlayMock mock = {.fault = fault};
    I30UyvyOverlay overlay = {&i30_overlay_mock_ops, &mock, 0, 0};
    I30VideoGeometry geometry = {width, height, 0, 0, width, height};
    size_t y_bytes = width * height;
    CE_HANDLE heap = GetProcessHeap();
    uint8_t *i420 = HeapAlloc(heap, 0, (uint32_t)(y_bytes + y_bytes / 2U));
    if (!i420)
        return 0;

    memset(i420, 81, y_bytes);
    memset(i420 + y_bytes, 90, y_bytes / 4U);
    memset(i420 + y_bytes + y_bytes / 4U, 240, y_bytes / 4U);
    int result = i30_uyvy_overlay_present(&overlay, &geometry, i420);
    int expected = fault == 0 || fault == I30_MOCK_LOCK;
    int ok = result == expected;
    if (result) {
        size_t last = (height - 1U) * mock.pitch + (width - 2U) * 2U;
        ok = ok && mock.pixels[0] == 90 && mock.pixels[1] == 81 &&
             mock.pixels[last + 2U] == 240 && mock.pixels[last + 3U] == 81;
        mock.denied = 1;
        ok = ok && !i30_uyvy_overlay_present(&overlay, &geometry, i420) && !mock.pixels;
        mock.denied = 0;
        ok = ok && i30_uyvy_overlay_present(&overlay, &geometry, i420);
    }
    i30_uyvy_overlay_yield(&overlay);
    i30_uyvy_overlay_yield(&overlay);
    HeapFree(heap, 0, i420);
    return ok && !mock.errors && !mock.pixels && !mock.locked && mock.locks == mock.unlocks &&
           mock.opens == mock.closes && mock.hides == mock.closes &&
           mock.restores == (fault == I30_MOCK_LOCK || fault == I30_MOCK_RESTORE);
}

void i30_ce_entry(void)
{
    static const unsigned sizes[][2] = {{320, 240}, {480, 272}, {640, 360}, {800, 480}};
    for (unsigned mode = 0; mode < sizeof(sizes) / sizeof(sizes[0]); ++mode)
        for (unsigned fault = 0; fault <= I30_MOCK_SHORT; ++fault)
            if (!run(sizes[mode][0], sizes[mode][1], fault))
                ExitThread(1);
    OutputDebugStringW(L"DirectDraw UYVY mock lifecycle passed (36 cases).\r\n");
    ExitThread(0);
}
