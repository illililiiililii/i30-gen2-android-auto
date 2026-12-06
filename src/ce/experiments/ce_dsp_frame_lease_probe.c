#include "../ce_minimal.h"
#include "ce_dsp_frame_lease.h"

typedef struct Fixture {
    I30DspFrameLease *lease;
    uint32_t ticket;
    unsigned directdraw_calls;
    unsigned gdi_calls;
    int directdraw_accepts;
} Fixture;

static const I30VideoGeometry geometry = {4, 4, 0, 0, 4, 4};
static const uint8_t i420[24] = {81};

static int directdraw(void *context, const I30VideoGeometry *g, const uint8_t *pixels)
{
    Fixture *fixture = context;
    if (g != &geometry || pixels != i420 ||
        i30_dsp_frame_finish(fixture->lease, fixture->ticket) ||
        i30_dsp_frame_quarantine(fixture->lease, fixture->ticket) ||
        i30_dsp_stream_drain(fixture->lease) ||
        i30_dsp_stream_retire(fixture->lease, fixture->ticket, ~0U))
        ExitThread(1);
    ++fixture->directdraw_calls;
    return fixture->directdraw_accepts;
}

static int gdi(void *context, const I30VideoGeometry *g, const uint8_t *pixels)
{
    Fixture *fixture = context;
    if (g != &geometry || pixels != i420)
        ExitThread(2);
    ++fixture->gdi_calls;
    return 1;
}

static int present(Fixture *fixture)
{
    return i30_dsp_frame_present(fixture->lease, fixture->ticket, &geometry, i420,
                                 sizeof(i420), fixture, directdraw, gdi);
}

void i30_ce_entry(void)
{
    I30DspFrameLease lease = {0};
    if (i30_dsp_frame_begin(&lease, 0) || lease.ticket)
        ExitThread(12);
    Fixture fixture = {&lease, i30_dsp_frame_begin(&lease, 1), 0, 0, 0};
    uint32_t ticket = fixture.ticket;

    if (!ticket || i30_dsp_frame_begin(&lease, 1) ||
        i30_dsp_frame_observe(&lease, ticket, I30_DSP_CPU_VISIBLE) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_REPLY_OK) ||
        i30_dsp_frame_can_reuse_input(&lease, ticket) ||
        present(&fixture) != I30_DSP_FRAME_REJECTED ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_PIXELS_COMPLETE) ||
        present(&fixture) != I30_DSP_FRAME_REJECTED ||
        i30_dsp_frame_observe(&lease, ticket, I30_DSP_CPU_VISIBLE) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_OUTPUT_DMA_DONE) ||
        i30_dsp_frame_observe(&lease, ticket, I30_DSP_CPU_VISIBLE) ||
        present(&fixture) != I30_DSP_FRAME_REJECTED ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_OUTPUT_RETURNED) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_CPU_VISIBLE) ||
        i30_dsp_frame_observe(&lease, ticket, I30_DSP_NO_FRAME))
        ExitThread(3);

    I30VideoGeometry bad = {4, 4, 2, 0, 4, 4};
    if (i30_dsp_frame_present(&lease, ticket, &bad, i420, sizeof(i420),
                              &fixture, directdraw, gdi) != I30_DSP_FRAME_REJECTED ||
        i30_dsp_frame_present(&lease, ticket, &geometry, i420, sizeof(i420) - 1U,
                              &fixture, directdraw, gdi) != I30_DSP_FRAME_REJECTED ||
        present(&fixture) != I30_DSP_FRAME_PRESENTED ||
        present(&fixture) != I30_DSP_FRAME_REJECTED ||
        fixture.directdraw_calls != 1 || fixture.gdi_calls != 1 ||
        i30_dsp_frame_finish(&lease, ticket) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_INPUT_RETURNED) ||
        i30_dsp_frame_can_reuse_input(&lease, ticket) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_INPUT_DMA_DONE) ||
        !i30_dsp_frame_finish(&lease, ticket))
        ExitThread(4);

    uint32_t previous = ticket;
    ticket = i30_dsp_frame_begin(&lease, 1);
    if (!ticket || ticket == previous ||
        i30_dsp_frame_observe(&lease, previous, I30_DSP_REPLY_OK) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_NO_FRAME) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_REPLY_OK) ||
        i30_dsp_frame_finish(&lease, ticket) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_INPUT_RETURNED) ||
        i30_dsp_frame_can_reuse_input(&lease, ticket) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_INPUT_DMA_DONE) ||
        i30_dsp_frame_finish(&lease, ticket) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_OUTPUT_DMA_DONE) ||
        i30_dsp_frame_finish(&lease, ticket) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_OUTPUT_RETURNED) ||
        !i30_dsp_frame_finish(&lease, ticket))
        ExitThread(6);

    fixture.ticket = i30_dsp_frame_begin(&lease, 1);
    fixture.directdraw_accepts = 1;
    if (!i30_dsp_frame_observe(&lease, fixture.ticket, I30_DSP_PIXELS_COMPLETE) ||
        !i30_dsp_frame_observe(&lease, fixture.ticket, I30_DSP_INPUT_DMA_DONE) ||
        !i30_dsp_frame_observe(&lease, fixture.ticket, I30_DSP_OUTPUT_DMA_DONE) ||
        !i30_dsp_frame_observe(&lease, fixture.ticket, I30_DSP_OUTPUT_RETURNED) ||
        !i30_dsp_frame_observe(&lease, fixture.ticket, I30_DSP_CPU_VISIBLE) ||
        !i30_dsp_frame_observe(&lease, fixture.ticket, I30_DSP_REPLY_OK) ||
        !i30_dsp_frame_observe(&lease, fixture.ticket, I30_DSP_INPUT_RETURNED) ||
        present(&fixture) != I30_DSP_FRAME_PRESENTED ||
        fixture.directdraw_calls != 2 || fixture.gdi_calls != 1 ||
        !i30_dsp_frame_finish(&lease, fixture.ticket))
        ExitThread(7);

    const unsigned dpb = I30_DSP_DPB_DMA_DONE | I30_DSP_DPB_RETURNED;
    if (i30_dsp_stream_retire(&lease, fixture.ticket, dpb) ||
        !i30_dsp_stream_drain(&lease) || i30_dsp_frame_begin(&lease, 1) ||
        i30_dsp_stream_retire(&lease, fixture.ticket, I30_DSP_DPB_DMA_DONE) ||
        !i30_dsp_stream_retire(&lease, fixture.ticket, dpb) || i30_dsp_frame_begin(&lease, 1))
        ExitThread(8);

    I30DspFrameLease failed = {0};
    fixture.lease = &failed;
    fixture.ticket = i30_dsp_frame_begin(&failed, 1);
    const unsigned buffers[] = {I30_DSP_INPUT_DMA_DONE, I30_DSP_OUTPUT_DMA_DONE,
                                I30_DSP_INPUT_RETURNED, I30_DSP_OUTPUT_RETURNED};
    const unsigned all = dpb | buffers[0] | buffers[1] | buffers[2] | buffers[3];
    if (!fixture.ticket || i30_dsp_stream_retire(&failed, fixture.ticket, all) ||
        !i30_dsp_frame_quarantine(&failed, fixture.ticket) ||
        i30_dsp_frame_observe(&failed, fixture.ticket, I30_DSP_INPUT_RETURNED) ||
        i30_dsp_frame_can_reuse_input(&failed, fixture.ticket) ||
        present(&fixture) != I30_DSP_FRAME_REJECTED ||
        i30_dsp_stream_retire(&failed, fixture.ticket + 1, all) ||
        i30_dsp_stream_retire(&failed, fixture.ticket, all & ~I30_DSP_DPB_DMA_DONE) ||
        i30_dsp_stream_retire(&failed, fixture.ticket, all & ~I30_DSP_DPB_RETURNED))
        ExitThread(9);
    for (unsigned n = 0; n < sizeof(buffers) / sizeof(buffers[0]); ++n) {
        if (i30_dsp_stream_retire(&failed, fixture.ticket, all & ~buffers[n]))
            ExitThread(10);
    }
    if (i30_dsp_frame_begin(&failed, 1) ||
        !i30_dsp_stream_retire(&failed, fixture.ticket, all) ||
        i30_dsp_frame_begin(&failed, 1))
        ExitThread(11);

    OutputDebugStringW(L"Frame lease: DMA, CPU visibility, frame and DPB return, and display fallback passed.\r\n");
    ExitThread(0);
}
