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
    I30_DSP_OUTPUT_DMA_DONE = 64,
    I30_DSP_OUTPUT_RETURNED = 128 /* No provider references to this output buffer. */
};

enum I30DspStreamCompletion {
    I30_DSP_DPB_DMA_DONE = 256,
    I30_DSP_DPB_RETURNED = 512
};

enum I30DspFrameResult {
    I30_DSP_FRAME_REJECTED = -1,
    I30_DSP_FRAME_DROPPED = 0,
    I30_DSP_FRAME_PRESENTED = 1
};

/* Return nonzero on success. Read or copy pixels synchronously within the call. */
typedef int (*I30DspFrameSink)(void *context, const I30VideoGeometry *geometry,
                               const uint8_t *i420);

/* The provider must establish visibility and ordering for the input buffer
 * before the request can be submitted to the DSP. */
uint32_t i30_dsp_frame_begin(I30DspFrameLease *lease, int input_device_visible);
int i30_dsp_frame_observe(I30DspFrameLease *lease, uint32_t ticket, unsigned completion);
int i30_dsp_frame_can_reuse_input(const I30DspFrameLease *lease, uint32_t ticket);
int i30_dsp_frame_present(I30DspFrameLease *lease, uint32_t ticket,
                          const I30VideoGeometry *geometry, const uint8_t *i420,
                          unsigned bytes, void *context,
                          I30DspFrameSink directdraw, I30DspFrameSink gdi);
int i30_dsp_frame_finish(I30DspFrameLease *lease, uint32_t ticket);
int i30_dsp_frame_quarantine(I30DspFrameLease *lease, uint32_t ticket);

/* Stop submissions after all normal frames have finished. */
int i30_dsp_stream_drain(I30DspFrameLease *lease);

/* Retire a draining or quarantined stream. Report DPB DMA completion and reference
 * return. For a quarantined request also attest both frame buffers. Never
 * reinitialize this lease while a provider can still deliver old events. */
int i30_dsp_stream_retire(I30DspFrameLease *lease, uint32_t ticket, unsigned evidence);

#endif
