#ifndef I30_CE_DSP_FRAME_LEASE_H
#define I30_CE_DSP_FRAME_LEASE_H

#include <stdint.h>
#include "../ce_aa_video_frame.h"

/* Zero-initialize once. This single-threaded consumer contract expects
 * separate input and output buffers owned by the provider. A ticket identifies
 * one submission across completion callbacks. */
typedef struct I30DspFrameLease {
    uint32_t ticket;
    unsigned state;
    unsigned observed;
} I30DspFrameLease;

enum I30DspCompletion {
    I30_DSP_REPLY_OK = 1,
    I30_DSP_INPUT_RETURNED = 2,
    I30_DSP_PIXELS_COMPLETE = 4,
    I30_DSP_CPU_VISIBLE = 8,
    I30_DSP_NO_FRAME = 16, /* No output pixels for this submission. */
    I30_DSP_INPUT_DMA_DONE = 32,
    I30_DSP_OUTPUT_DMA_DONE = 64
};

enum I30DspFrameResult {
    I30_DSP_FRAME_REJECTED = -1,
    I30_DSP_FRAME_DROPPED = 0,
    I30_DSP_FRAME_PRESENTED = 1
};

/* Return nonzero on success. Read or copy pixels synchronously within the call. */
typedef int (*I30DspFrameSink)(void *context, const I30VideoGeometry *geometry,
                               const uint8_t *i420);

uint32_t i30_dsp_frame_begin(I30DspFrameLease *lease);
int i30_dsp_frame_observe(I30DspFrameLease *lease, uint32_t ticket, unsigned completion);
int i30_dsp_frame_can_reuse_input(const I30DspFrameLease *lease, uint32_t ticket);
int i30_dsp_frame_present(I30DspFrameLease *lease, uint32_t ticket,
                          const I30VideoGeometry *geometry, const uint8_t *i420,
                          unsigned bytes, void *context,
                          I30DspFrameSink directdraw, I30DspFrameSink gdi);
int i30_dsp_frame_finish(I30DspFrameLease *lease, uint32_t ticket);
int i30_dsp_frame_quarantine(I30DspFrameLease *lease, uint32_t ticket);

/* Call only after all provider references are retired. stopped must attest
 * both input and output DMA completion for this ticket. */
int i30_dsp_frame_quiesced(I30DspFrameLease *lease, uint32_t ticket, unsigned stopped);

#endif
