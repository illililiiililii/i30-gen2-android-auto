#include "ce_aa_video.h"
#include "ce_aa_rgb565.h"

#ifdef I30_VIDEO_DDRAW_EXPERIMENT
#ifndef I30_VIDEO_UYVY_STAGING
#error The experimental overlay needs the existing I420 output path.
#endif
#include "experiments/ce_aa_uyvy_overlay.h"
#endif

#include "h264bsd_decoder.h"
#include "ce_aa_field_diag.h"

#ifdef I30_CE_DSP_VIDEO
#include "experiments/ce_dsp_video.h"
#endif

#include <stddef.h>
#include <stdlib.h>

#ifdef I30_VIDEO_NEON_BGRA
void i30_yuv420_bgra_neon(unsigned width, unsigned height, const uint8_t *data, uint8_t *out);
#endif
#ifdef I30_VIDEO_NEON_BGRA_OPT_IN
int IsProcessorFeaturePresent(uint32_t feature);
uint32_t GetFileAttributesW(const CE_WCHAR *path);
enum { NEON_BGRA_OFF, NEON_BGRA_ENABLED, NEON_BGRA_UNAVAILABLE };
#endif

typedef struct BitmapHeader {
    uint32_t size;
    int32_t width, height;
    uint16_t planes, bits;
    uint32_t format, image_size;
    int32_t x_density, y_density;
    uint32_t colors_used, colors_important;
} BitmapHeader;

typedef struct Rgb565BitmapHeader {
    BitmapHeader info;
    uint32_t red, green, blue;
} Rgb565BitmapHeader;

_Static_assert(sizeof(BitmapHeader) == 40, "WinCE BITMAPINFOHEADER");
_Static_assert(sizeof(Rgb565BitmapHeader) == 52, "WinCE 16-bit BI_BITFIELDS header");

enum { I30_BI_BITFIELDS = 3U, I30_SRCCOPY = 0x00cc0020U };

int StretchDIBits(CE_HANDLE, int, int, int, int, int, int, int, int,
                  const void *, const BitmapHeader *, unsigned, uint32_t);

struct I30Video {
    storage_t decoder;
#ifdef I30_FIELD_DIAGNOSTICS
    I30FieldDiag *diag;
#endif
    unsigned picture;
#ifdef I30_VIDEO_NEON_BGRA_OPT_IN
    unsigned neon_bgra;
#endif
#ifdef I30_CE_DSP_VIDEO
    I30DspVideo *dsp;
    int dsp_requested;
    uint8_t *dsp_i420;
    unsigned dsp_i420_bytes;
#endif
#ifdef I30_VIDEO_DDRAW_EXPERIMENT
    I30UyvyOverlay *overlay;
#endif
    uint16_t *frame565;       /* Reused direct-conversion frame; never written during a blit. */
    u32 *bgra_frame;
    unsigned bgra_capacity;  /* Pixels, grown only when the coded size increases. */
#ifdef I30_VIDEO_RGB565
    unsigned rgb565_rejected;
#endif
};

/* Decoder allocations are process-local and bounded for the selected 800x480 profile. */
void *malloc(size_t size)
{
    if (!size || size > 4U * 1024U * 1024U)
        return 0;
    return HeapAlloc(GetProcessHeap(), 0, (uint32_t)size);
}

void free(void *memory)
{
    if (memory)
        HeapFree(GetProcessHeap(), 0, memory);
}

#ifdef I30_RUNTIME_ACCELERATION
I30Video *i30_video_open_selected(enum I30Acceleration acceleration)
#else
I30Video *i30_video_open(void)
#endif
{
    I30Video *video = malloc(sizeof(*video));
    if (!video)
        return 0;
    video->picture = 0;
#ifdef I30_VIDEO_NEON_BGRA_OPT_IN
    video->neon_bgra = NEON_BGRA_OFF;
#ifdef I30_RUNTIME_ACCELERATION
    if (acceleration == I30_ACCEL_NEON)
#else
    uint32_t marker = GetFileAttributesW(L"\\DiskA3\\i30-aa-neon-bgra.opt");
    if (marker != UINT32_MAX && !(marker & 0x10U))
#endif
        video->neon_bgra = IsProcessorFeaturePresent(I30_PF_ARM_NEON) ?
                           NEON_BGRA_ENABLED : NEON_BGRA_UNAVAILABLE;
#endif
#ifdef I30_VIDEO_DDRAW_EXPERIMENT
    video->overlay = 0;
#endif
    video->frame565 = 0;
    video->bgra_frame = 0;
    video->bgra_capacity = 0;
#ifdef I30_VIDEO_RGB565
    video->rgb565_rejected = 0;
#endif
    if (h264bsdInit(&video->decoder, 1) != H264BSD_RDY) {
        free(video);
        return 0;
    }
#ifdef I30_CE_DSP_VIDEO
#ifdef I30_RUNTIME_ACCELERATION
    video->dsp_requested = acceleration == I30_ACCEL_DSP;
#else
    video->dsp_requested = 1;
#endif
    video->dsp = video->dsp_requested ? i30_dsp_video_open() : 0;
    video->dsp_i420 = 0;
    video->dsp_i420_bytes = 0;
#endif
#ifdef I30_FIELD_DIAGNOSTICS
    video->diag = 0;
#endif
    return video;
}

#ifdef I30_FIELD_DIAGNOSTICS
void i30_video_measure(I30Video *video, I30FieldDiag *diag)
{
    video->diag = diag;
#ifdef I30_VIDEO_NEON_BGRA_OPT_IN
    i30_field_event(diag, "neon_bgra", video->neon_bgra, 0);
#endif
#ifdef I30_CE_DSP_VIDEO
    if (video->dsp)
        i30_dsp_video_measure(video->dsp, diag);
    else if (video->dsp_requested)
        i30_field_event(diag, "dsp_fallback", I30_DSP_STATE_ALLOC_FAILED, 0);
#endif
}
#endif

#ifdef I30_VIDEO_DDRAW_EXPERIMENT
void i30_video_yield_overlay(I30Video *video)
{
    if (video)
        i30_uyvy_overlay_yield(video->overlay);
}

void i30_video_set_overlay(I30Video *video, I30UyvyOverlay *overlay)
{
    if (video && video->overlay != overlay) {
        i30_video_yield_overlay(video);
        video->overlay = overlay;
    }
}
#endif

void i30_video_close(I30Video *video)
{
    if (video) {
#ifdef I30_CE_DSP_VIDEO
        i30_dsp_video_close(video->dsp);
        free(video->dsp_i420);
#endif
#ifdef I30_VIDEO_DDRAW_EXPERIMENT
        i30_video_yield_overlay(video);
#endif
        h264bsdShutdown(&video->decoder);
        free(video->frame565);
        free(video->bgra_frame);
        free(video);
    }
}

#ifdef I30_VIDEO_RGB565
/* Allocate the bounded 800x480 frame once per stream, never per frame. The
 * decoder is already restricted to this coded size by i30_video_push(). */
static uint16_t *frame565_buffer(I30Video *video)
{
    if (!video->frame565)
        video->frame565 = malloc(sizeof(uint16_t) * I30_VIDEO_WIDTH * I30_VIDEO_HEIGHT);
    return video->frame565;
}
#endif

static u32 *bgra_buffer(I30Video *video, unsigned pixels)
{
    if (pixels > video->bgra_capacity) {
        u32 *frame = malloc(sizeof(*frame) * pixels);
        if (!frame)
            return 0;
        free(video->bgra_frame);
        video->bgra_frame = frame;
        video->bgra_capacity = pixels;
    }
    return video->bgra_frame;
}

/* External symbol so ARM fixtures can time the direct color conversion. */
__attribute__((noinline)) void i30_yuv420_to_rgb565(unsigned width, unsigned height, const uint8_t *luma,
                          const uint8_t *cb, const uint8_t *cr, uint16_t *out)
{
    i30_yuv420_to_rgb565_impl(width, height, luma, cb, cr, out);
}

static int paint_from_yuv_bgra(I30Video *video, const I30VideoTarget *target,
                               const I30VideoGeometry *geometry, const uint8_t *data)
{
    u32 *pixels = bgra_buffer(video, geometry->coded_w * geometry->coded_h);
    if (!pixels)
        return -1;
    I30_STAGE_BEGIN(bgra_tick, video->diag);
#ifdef I30_VIDEO_NEON_BGRA
    if (
#ifdef I30_VIDEO_NEON_BGRA_OPT_IN
        video->neon_bgra == NEON_BGRA_ENABLED &&
#endif
        geometry->coded_w % 8U == 0)
        i30_yuv420_bgra_neon(geometry->coded_w, geometry->coded_h, data, (uint8_t *)pixels);
    else
#endif
        h264bsdConvertToBGRA(geometry->coded_w, geometry->coded_h, (u8 *)data, pixels);
    I30_STAGE_END(bgra_tick, video->diag, bgra_ms);

    const BitmapHeader info = {sizeof(info), (int32_t)geometry->coded_w, -(int32_t)geometry->coded_h,
                               1, 32, 0, geometry->coded_w * geometry->coded_h * 4U, 0, 0, 0, 0};
    CE_HANDLE dc = target->begin(target->context);
    if (!dc)
        return 0;
#ifdef I30_VIRTUAL_LCD_BENCH
    OutputDebugStringW(L"i30 LCD blit begin\r\n");
#endif
    I30_STAGE_BEGIN(gdi_tick, video->diag);
    int painted = StretchDIBits(dc, 0, 0, I30_VIDEO_WIDTH, I30_VIDEO_HEIGHT,
                                (int)geometry->left, (int)geometry->top,
                                (int)geometry->width, (int)geometry->height,
                                pixels, &info, 0, I30_SRCCOPY);
    I30_STAGE_END(gdi_tick, video->diag, gdi_ms);
    target->end(target->context, dc);
#ifdef I30_VIRTUAL_LCD_BENCH
    OutputDebugStringW(L"i30 LCD blit end\r\n");
#endif
    return painted > 0 ? 1 : -1;
}

#ifdef I30_VIDEO_RGB565
enum { RGB565_ALLOC_FAILED = -2, RGB565_BLIT_REJECTED = -1 };

static int paint_from_yuv565(I30Video *video, const I30VideoTarget *target,
                            const I30VideoGeometry *geometry, const uint8_t *data)
{
    uint16_t *pixels = frame565_buffer(video);
    const unsigned pixels_count = geometry->coded_w * geometry->coded_h;
    if (!pixels)
        return RGB565_ALLOC_FAILED;
    const size_t chroma = (size_t)pixels_count / 4U;
    i30_yuv420_to_rgb565(geometry->coded_w, geometry->coded_h, data, data + pixels_count,
                         data + pixels_count + chroma, pixels);
    const Rgb565BitmapHeader info = {
        {sizeof(info.info), (int32_t)geometry->coded_w, -(int32_t)geometry->coded_h,
         1, 16, I30_BI_BITFIELDS, (uint32_t)pixels_count * 2U, 0, 0, 0, 0},
        I30_RGB565_RED_MASK, I30_RGB565_GREEN_MASK, I30_RGB565_BLUE_MASK};
    CE_HANDLE dc = target->begin(target->context);
    if (!dc)
        return 0;
#ifdef I30_VIRTUAL_LCD_BENCH
    OutputDebugStringW(L"i30 LCD blit begin\r\n");
#endif
    int painted = StretchDIBits(dc, 0, 0, I30_VIDEO_WIDTH, I30_VIDEO_HEIGHT,
                                (int)geometry->left, (int)geometry->top,
                                (int)geometry->width, (int)geometry->height,
                                pixels, &info.info, 0, I30_SRCCOPY);
    target->end(target->context, dc);
#ifdef I30_VIRTUAL_LCD_BENCH
    OutputDebugStringW(L"i30 LCD blit end\r\n");
#endif
    return painted > 0 ? 1 : RGB565_BLIT_REJECTED;
}
#endif

static int paint_i420(I30Video *video, const I30VideoTarget *target,
                      const I30VideoGeometry *geometry, const uint8_t *data)
{
#ifdef I30_VIDEO_UYVY_STAGING
#ifdef I30_VIDEO_DDRAW_EXPERIMENT
    if (i30_uyvy_overlay_present(video->overlay, geometry, data))
        return 1;
#endif
    if (target->present_yuv && target->present_yuv(target->context, geometry, data))
        return 1;
#endif
#ifdef I30_VIDEO_RGB565
#ifdef I30_RUNTIME_ACCELERATION
    if (video->neon_bgra == NEON_BGRA_ENABLED)
        return paint_from_yuv_bgra(video, target, geometry, data);
#endif
    if (!video->rgb565_rejected) {
        int painted = paint_from_yuv565(video, target, geometry, data);
        if (painted >= 0)
            return painted;
        if (painted == RGB565_BLIT_REJECTED) {
            video->rgb565_rejected = 1;
            free(video->frame565);
            video->frame565 = 0;
            OutputDebugStringW(L"i30 CE GDI rejected 16-bit DIB; using BGRA fallback.\r\n");
        }
    }
#endif
    return paint_from_yuv_bgra(video, target, geometry, data);
}

static int account_picture(I30Video *video, const I30VideoTarget *target, int painted, int replay)
{
#ifdef I30_FIELD_DIAGNOSTICS
    if (video->diag && !replay) {
        video->diag->suppressed += target == 0;
        video->diag->dropped += target != 0 && painted <= 0;
    }
#else
    (void)video;
    (void)target;
    (void)replay;
#endif
    return painted;
}

static int paint(I30Video *video, const I30VideoTarget *target, int replay)
{
    storage_t *decoder = &video->decoder;
    I30VideoGeometry geometry = {h264bsdPicWidth(decoder) * 16U, h264bsdPicHeight(decoder) * 16U, 0, 0, 0, 0};
    unsigned cropped, id, keyframe, errors;
    if (!geometry.coded_w || !geometry.coded_h ||
        geometry.coded_w > I30_VIDEO_WIDTH || geometry.coded_h > I30_VIDEO_HEIGHT)
        return account_picture(video, target, -1, replay);
    h264bsdCroppingParams(decoder, &cropped, &geometry.left, &geometry.width,
                          &geometry.top, &geometry.height);
    if (!cropped) {
        geometry.left = geometry.top = 0;
        geometry.width = geometry.coded_w;
        geometry.height = geometry.coded_h;
    }
    if (!geometry.width || !geometry.height || geometry.left >= geometry.coded_w ||
        geometry.width > geometry.coded_w - geometry.left || geometry.top >= geometry.coded_h ||
        geometry.height > geometry.coded_h - geometry.top)
        return account_picture(video, target, -1, replay);
    const uint8_t *data = h264bsdNextOutputPicture(decoder, &id, &keyframe, &errors);
    if (!data)
        return 0;
    return account_picture(video, target, target ? paint_i420(video, target, &geometry, data) : 0, replay);
}

#ifdef I30_VIDEO_DDRAW_EXPERIMENT
#define I30_VIDEO_PUSH_ERROR(video) (i30_video_yield_overlay(video), -1)
#else
#define I30_VIDEO_PUSH_ERROR(video) (-1)
#endif

static int decode_software(I30Video *video, const I30VideoTarget *target, uint8_t *bytes, unsigned size, int replay)
{
    int pictures = 0;
    unsigned stalled = 0;
    if (!video || !bytes || !size || size > I30_VIDEO_INPUT_LIMIT)
        return I30_VIDEO_PUSH_ERROR(video);
#ifdef I30_VIDEO_DDRAW_EXPERIMENT
    if (!target)
        i30_video_yield_overlay(video);
#endif
    while (size) {
        u32 used = 0;
#ifdef I30_FIELD_DIAGNOSTICS
        uint32_t started = video->diag ? i30_field_decode_start(video->diag) : 0;
#endif
        u32 result = h264bsdDecode(&video->decoder, bytes, size, video->picture, &used);
#ifdef I30_FIELD_DIAGNOSTICS
        if (video->diag)
            i30_field_decode_end(video->diag, started);
#endif
        if (result > H264BSD_HDRS_RDY || used > size || (!used && ++stalled > 2U))
            return I30_VIDEO_PUSH_ERROR(video);
        if (result == H264BSD_HDRS_RDY &&
            (h264bsdProfile(&video->decoder) != 66 ||
             h264bsdPicWidth(&video->decoder) > I30_VIDEO_WIDTH / 16U ||
             h264bsdPicHeight(&video->decoder) > I30_VIDEO_HEIGHT / 16U))
            return I30_VIDEO_PUSH_ERROR(video);
        if (result == H264BSD_PIC_RDY) {
            I30_FIELD_COUNT(video->diag, software_pictures, !replay);
            int frame = paint(video, target, replay);
            if (frame < 0)
                return I30_VIDEO_PUSH_ERROR(video);
            pictures += frame;
            ++video->picture;
        }
        if (used) {
            stalled = 0;
            bytes += used;
            size -= used;
        }
    }
    return pictures;
}

#ifdef I30_CE_DSP_VIDEO
typedef struct DspOutput {
    I30Video *video;
    const I30VideoTarget *target;
} DspOutput;

static int software_fallback(void *context, uint8_t *bytes, unsigned size, int display)
{
    DspOutput *out = context;
    return decode_software(out->video, display ? out->target : 0, bytes, size, !display);
}

static int display_dsp(void *context, const I30VideoGeometry *geometry, const uint8_t *uyvy)
{
    DspOutput *out = context;
    I30Video *video = out->video;
    if (!out->target)
        return account_picture(video, 0, 0, 0);
#ifdef I30_CE_DDRAW_OUTPUT
    if (out->target->present_uyvy && out->target->present_uyvy(out->target->context, geometry, uyvy))
        return 1;
#endif
    /* Each row contains U Y0 V Y1 pairs. For GDI, downsample chroma over
     * two rows to route the packed hardware result through the I420 painter. */
    const unsigned w = geometry->coded_w, h = geometry->coded_h;
    const unsigned pixels = w * h, bytes = pixels * 3U / 2U;
    if (bytes > video->dsp_i420_bytes) {
        uint8_t *frame = malloc(bytes);
        if (!frame)
            return account_picture(video, out->target, -1, 0);
        free(video->dsp_i420);
        video->dsp_i420 = frame;
        video->dsp_i420_bytes = bytes;
    }
    uint8_t *y = video->dsp_i420, *u = y + pixels, *v = u + pixels / 4U;
    const unsigned stride = w * 2U;
    for (unsigned row = 0; row < h; row += 2U) {
        for (unsigned col = 0; col < w; col += 2U) {
            const uint8_t *a = uyvy + row * stride + col * 2U, *b = a + stride;
            const unsigned i = row * w + col;
            y[i] = a[1];
            y[i + 1] = a[3];
            y[i + w] = b[1];
            y[i + w + 1] = b[3];
            *u++ = (a[0] + b[0] + 1U) / 2U;
            *v++ = (a[2] + b[2] + 1U) / 2U;
        }
    }
    /* The packed path already tried DirectDraw. */
    I30VideoTarget target = *out->target;
#ifdef I30_CE_DDRAW_OUTPUT
    target.present_yuv = 0;
#endif
    return account_picture(video, &target, paint_i420(video, &target, geometry, y), 0);
}
#endif

int i30_video_push(I30Video *video, const I30VideoTarget *target, uint8_t *bytes, unsigned size)
{
#ifdef I30_CE_DSP_VIDEO
    if (video && bytes && size && size <= I30_VIDEO_INPUT_LIMIT) {
        DspOutput output = {video, target};
        return i30_dsp_video_push(video->dsp, bytes, size, &output, software_fallback, display_dsp);
    }
#endif
    return decode_software(video, target, bytes, size, 0);
}
