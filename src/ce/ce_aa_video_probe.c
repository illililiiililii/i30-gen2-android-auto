#include "ce_aa_video.h"

#ifdef I30_VIDEO_UYVY_STAGING
#include "ce_aa_uyvy.h"
#ifdef I30_VIDEO_DDRAW_EXPERIMENT
#include "experiments/ce_aa_overlay_mock.h"
#endif
#endif

CE_HANDLE GetDC(CE_HANDLE window);
int ReleaseDC(CE_HANDLE window, CE_HANDLE dc);

static CE_HANDLE begin_paint(void *context)
{
    (void)context;
    return GetDC(0);
}

static void end_paint(void *context, CE_HANDLE dc)
{
    (void)context;
    ReleaseDC(0, dc);
}

#if defined(I30_VIDEO_UYVY_STAGING) && !defined(I30_VIDEO_DDRAW_EXPERIMENT)
enum { UYVY_PITCH = I30_VIDEO_WIDTH * 2 + 32, UYVY_BYTES = UYVY_PITCH * I30_VIDEO_HEIGHT };

typedef struct UyvyStage {
    uint8_t *bytes;
    unsigned frames;
} UyvyStage;

static int stage_uyvy(void *context, const I30VideoGeometry *geometry, const uint8_t *i420)
{
    UyvyStage *stage = context;
    if (!i30_pack_uyvy(geometry, i420, stage->bytes, UYVY_BYTES, UYVY_PITCH))
        return 0;
    ++stage->frames;
    return 1;
}
#endif

/* Bench-only entry. A projection session supplies its display context and USB payload. */
void i30_ce_entry(void)
{
    CE_HANDLE file = CreateFileW(L"\\DiskA\\Application\\NAVI\\i30-video.h264", 0x80000000U, 1, 0, 3, 0x80, 0);
    CE_HANDLE heap = GetProcessHeap();
    int painted = 0;
    if (file != (CE_HANDLE)-1) {
        uint32_t length = 0, surplus = 0;
        uint8_t trailing;
        uint8_t *bytes = HeapAlloc(heap, 0, I30_VIDEO_INPUT_LIMIT);
        if (bytes && ReadFile(file, bytes, I30_VIDEO_INPUT_LIMIT, &length, 0) && length &&
            ReadFile(file, &trailing, 1, &surplus, 0) && !surplus) {
            I30Video *video = i30_video_open();
            if (video) {
#ifdef I30_VIDEO_DDRAW_EXPERIMENT
                I30OverlayMock mock = {0};
                I30UyvyOverlay overlay = {&i30_overlay_mock_ops, &mock, 0, 0};
                const I30VideoTarget target = {0, begin_paint, end_paint, 0};
                i30_video_set_overlay(video, &overlay);
                painted = i30_video_push(video, &target, bytes, length) > 0;
                const uint8_t drain[] = {0, 0, 1, 9, 0xf0};
                for (unsigned i = 0; i < sizeof(drain); ++i)
                    bytes[i] = drain[i];
                i30_video_push(video, 0, bytes, sizeof(drain));
                painted = painted && !mock.pixels && !mock.errors && mock.opens == mock.closes;
                i30_video_set_overlay(video, 0);
#elif defined(I30_VIDEO_UYVY_STAGING)
                UyvyStage stage = {HeapAlloc(heap, 0, UYVY_BYTES), 0};
                const I30VideoTarget target = {&stage, begin_paint, end_paint, stage_uyvy};
                painted = i30_video_push(video, &target, bytes, length) > 0;
                OutputDebugStringW(stage.frames ?
                    L"i30 CE UYVY staged in memory.\r\n" :
                    L"i30 CE UYVY staging unavailable.\r\n");
                if (stage.bytes)
                    HeapFree(heap, 0, stage.bytes);
#else
                const I30VideoTarget target = {0, begin_paint, end_paint};
                painted = i30_video_push(video, &target, bytes, length) > 0;
#endif
            }
            i30_video_close(video);
        }
        if (bytes)
            HeapFree(heap, 0, bytes);
        CloseHandle(file);
    }
#ifdef I30_VIDEO_UYVY_STAGING
    OutputDebugStringW(painted ? L"i30 CE H.264 output consumed.\r\n" : L"i30 CE H.264 video probe failed.\r\n");
#else
    OutputDebugStringW(painted ? L"i30 CE H.264 picture painted.\r\n" : L"i30 CE H.264 video probe failed.\r\n");
#endif
    ExitThread(painted ? 0U : 1U);
}
