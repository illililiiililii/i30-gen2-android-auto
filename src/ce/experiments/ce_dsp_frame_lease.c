#include "ce_dsp_frame_lease.h"

enum { IDLE, ACTIVE, PRESENTING, CONSUMED, QUARANTINED, DRAINING, RETIRED };
enum {
    INPUT_RELEASE = I30_DSP_INPUT_RETURNED | I30_DSP_INPUT_DMA_DONE,
    OUTPUT_RELEASE = I30_DSP_OUTPUT_RETURNED | I30_DSP_OUTPUT_DMA_DONE,
    PIXEL_EVENTS = I30_DSP_PIXELS_COMPLETE | I30_DSP_CPU_VISIBLE,
    READABLE_OUTPUT = I30_DSP_PIXELS_COMPLETE | OUTPUT_RELEASE,
    PRESENT_EVENTS = I30_DSP_REPLY_OK | READABLE_OUTPUT | I30_DSP_CPU_VISIBLE,
    REUSE_EVENTS = I30_DSP_REPLY_OK | INPUT_RELEASE,
    DPB_RELEASE = I30_DSP_DPB_DMA_DONE | I30_DSP_DPB_RETURNED
};

static int current(const I30DspFrameLease *lease, uint32_t ticket)
{
    return ticket && ticket == lease->ticket;
}

uint32_t i30_dsp_frame_begin(I30DspFrameLease *lease, int input_device_visible)
{
    if (!input_device_visible || lease->state != IDLE || lease->ticket == UINT32_MAX)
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
    case I30_DSP_OUTPUT_RETURNED:
        break;
    case I30_DSP_PIXELS_COMPLETE:
        if (lease->observed & I30_DSP_NO_FRAME)
            return 0;
        break;
    case I30_DSP_CPU_VISIBLE:
        if ((lease->observed & READABLE_OUTPUT) != READABLE_OUTPUT)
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
    if (!i30_dsp_frame_can_reuse_input(lease, ticket) || (lease->observed & OUTPUT_RELEASE) != OUTPUT_RELEASE ||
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

int i30_dsp_stream_drain(I30DspFrameLease *lease)
{
    if (lease->state != IDLE)
        return 0;
    lease->state = DRAINING;
    return 1;
}

int i30_dsp_stream_retire(I30DspFrameLease *lease, uint32_t ticket, unsigned evidence)
{
    if (ticket != lease->ticket || (lease->state != DRAINING && lease->state != QUARANTINED))
        return 0;
    unsigned required = DPB_RELEASE;
    if (lease->state == QUARANTINED)
        required |= INPUT_RELEASE | OUTPUT_RELEASE;
    if ((evidence & required) != required)
        return 0;
    lease->state = RETIRED;
    return 1;
}
