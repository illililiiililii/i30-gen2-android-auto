#ifndef I30_CE_AA_DDRAW_H
#define I30_CE_AA_DDRAW_H

#include "ce_aa_video_frame.h"

/* WM_COPYDATA marshals the bounded, pointer-free payload between CE processes. */
enum {
    I30_DDRAW_COPY_MESSAGE = 0x004a, I30_DDRAW_YIELD_MESSAGE = 0x8004,
    I30_DDRAW_FRAME_TAG = 0x49335531,
    I30_DDRAW_I420_MAX = I30_VIDEO_WIDTH * I30_VIDEO_HEIGHT * 3 / 2
};

typedef struct I30DdrawCopy {
    unsigned tag, size;
    const void *data;
} I30DdrawCopy;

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

#endif
