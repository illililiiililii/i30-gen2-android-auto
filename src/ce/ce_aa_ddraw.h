#ifndef I30_CE_AA_DDRAW_H
#define I30_CE_AA_DDRAW_H

#include "ce_aa_video_frame.h"
#include <stddef.h>

#define I30_DDRAW_PROVIDER_PATH L"\\DiskA\\Application\\NAVI\\i30ddraw.dll"

/* WM_COPYDATA marshals the bounded, pointer-free payload between CE processes. */
enum {
    I30_DDRAW_COPY_MESSAGE = 0x004a, I30_DDRAW_YIELD_MESSAGE = 0x8004,
    I30_DDRAW_FRAME_TAG = 0x49335531, I30_DDRAW_UYVY_TAG = 0x49335532
};

typedef struct I30DdrawCopy {
    unsigned tag, size;
    const void *data;
} I30DdrawCopy;

typedef int (*I30DdrawPack)(const I30VideoGeometry *, const unsigned char *,
                           unsigned char *, size_t, size_t);

enum I30DdrawResult { I30_DDRAW_REJECTED = -1, I30_DDRAW_DEFERRED = 0, I30_DDRAW_PRESENTED = 1 };

static inline unsigned i30_ddraw_payload_size(const I30VideoGeometry *frame)
{
    if (!frame->coded_w || !frame->coded_h || !frame->width || !frame->height ||
        frame->coded_w > I30_VIDEO_WIDTH || frame->coded_h > I30_VIDEO_HEIGHT ||
        ((frame->coded_w | frame->coded_h | frame->left | frame->width) & 1U) ||
        frame->left >= frame->coded_w || frame->width > frame->coded_w - frame->left ||
        frame->top >= frame->coded_h || frame->height > frame->coded_h - frame->top)
        return 0;
    return frame->coded_w * frame->coded_h * 3U / 2U;
}

static inline unsigned i30_ddraw_packet_pixels(const I30VideoGeometry *frame, unsigned tag)
{
    const unsigned i420 = i30_ddraw_payload_size(frame);
    if (tag == I30_DDRAW_FRAME_TAG)
        return i420;
    if (tag == I30_DDRAW_UYVY_TAG && i420 && !frame->left && !frame->top &&
        frame->width == frame->coded_w && frame->height == frame->coded_h)
        return frame->width * frame->height * 2U;
    return 0;
}

#endif
