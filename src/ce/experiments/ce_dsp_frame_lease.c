#include "ce_dsp_frame_lease.h"

enum { IDLE, ACTIVE, PRESENTING, CONSUMED, QUARANTINED };
enum {
    PIXEL_EVENTS = I30_DSP_PIXELS_COMPLETE | I30_DSP_CPU_VISIBLE,
    PRESENT_EVENTS = I30_DSP_REPLY_OK | PIXEL_EVENTS,
    DMA_EVENTS = I30_DSP_INPUT_DMA_DONE | I30_DSP_OUTPUT_DMA_DONE,
    REUSE_EVENTS = I30_DSP_REPLY_OK | I30_DSP_INPUT_RETURNED | I30_DSP_INPUT_DMA_DONE
};

static int current(const I30DspFrameLease *lease, uint32_t ticket)
{
    return ticket && ticket == lease->ticket;
}

uint32_t i30_dsp_frame_begin(I30DspFrameLease *lease)
{
    if (lease->state != IDLE || lease->ticket == UINT32_MAX)
        return 0;
    lease->state = ACTIVE;
    lease->observed = 0;
    return ++lease->ticket;
}

int i30_dsp_frame_observe(I30DspFrameLease *lease, uint32_t ticket, unsigned completion)
{
    if (!current(lease, ticket) || (lease->state != ACTIVE && lease->state != CONSUMED))
        return 0;
    switch (completion) {
    case I30_DSP_REPLY_OK:
    case I30_DSP_INPUT_DMA_DONE:
    case I30_DSP_OUTPUT_DMA_DONE:
    case I30_DSP_INPUT_RETURNED:
        break;
    case I30_DSP_PIXELS_COMPLETE:
        if (lease->observed & I30_DSP_NO_FRAME)
            return 0;
        break;
    case I30_DSP_CPU_VISIBLE:
        if ((lease->observed & (I30_DSP_PIXELS_COMPLETE | I30_DSP_OUTPUT_DMA_DONE)) !=
            (I30_DSP_PIXELS_COMPLETE | I30_DSP_OUTPUT_DMA_DONE))
            return 0;
        break;
    case I30_DSP_NO_FRAME:
        if (lease->observed & PIXEL_EVENTS)
            return 0;
        break;
    default:
        return 0;
    }
    lease->observed |= completion;
    return 1;
}

int i30_dsp_frame_can_reuse_input(const I30DspFrameLease *lease, uint32_t ticket)
{
    return current(lease, ticket) && (lease->state == ACTIVE || lease->state == CONSUMED) &&
           (lease->observed & REUSE_EVENTS) == REUSE_EVENTS;
}

static int valid_i420(const I30VideoGeometry *g, unsigned bytes)
{
    if (!g || !g->coded_w || !g->coded_h || !g->width || !g->height ||
        ((g->coded_w | g->coded_h | g->left | g->top | g->width | g->height) & 1U) ||
        g->width > g->coded_w || g->height > g->coded_h ||
        g->left > g->coded_w - g->width || g->top > g->coded_h - g->height)
        return 0;
    uint64_t pixels = (uint64_t)g->coded_w * g->coded_h;
    return pixels <= bytes && bytes - pixels == pixels / 2U;
}

int i30_dsp_frame_present(I30DspFrameLease *lease, uint32_t ticket,
                          const I30VideoGeometry *geometry, const uint8_t *i420,
                          unsigned bytes, void *context,
                          I30DspFrameSink directdraw, I30DspFrameSink gdi)
{
    if (!current(lease, ticket) || lease->state != ACTIVE ||
        (lease->observed & PRESENT_EVENTS) != PRESENT_EVENTS ||
        !i420 || !valid_i420(geometry, bytes))
        return I30_DSP_FRAME_REJECTED;
    lease->state = PRESENTING;
    int shown = (directdraw && directdraw(context, geometry, i420)) ||
                (gdi && gdi(context, geometry, i420));
    lease->state = CONSUMED;
    return shown ? I30_DSP_FRAME_PRESENTED : I30_DSP_FRAME_DROPPED;
}

int i30_dsp_frame_finish(I30DspFrameLease *lease, uint32_t ticket)
{
    if (!i30_dsp_frame_can_reuse_input(lease, ticket) || !(lease->observed & I30_DSP_OUTPUT_DMA_DONE) ||
        (lease->state != CONSUMED && !(lease->observed & I30_DSP_NO_FRAME)))
        return 0;
    lease->state = IDLE;
    return 1;
}

int i30_dsp_frame_quarantine(I30DspFrameLease *lease, uint32_t ticket)
{
    if (!current(lease, ticket) || (lease->state != ACTIVE && lease->state != CONSUMED))
        return 0;
    lease->state = QUARANTINED;
    return 1;
}

int i30_dsp_frame_quiesced(I30DspFrameLease *lease, uint32_t ticket, unsigned stopped)
{
    if (!current(lease, ticket) || lease->state != QUARANTINED || (stopped & DMA_EVENTS) != DMA_EVENTS)
        return 0;
    lease->state = IDLE;
    return 1;
}
