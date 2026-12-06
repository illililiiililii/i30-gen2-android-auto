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
        i30_dsp_frame_quarantine(fixture->lease, fixture->ticket))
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
    Fixture fixture = {&lease, i30_dsp_frame_begin(&lease), 0, 0, 0};
    uint32_t ticket = fixture.ticket;

    if (!ticket || i30_dsp_frame_begin(&lease) ||
        i30_dsp_frame_observe(&lease, ticket, I30_DSP_CPU_VISIBLE) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_REPLY_OK) ||
        i30_dsp_frame_can_reuse_input(&lease, ticket) ||
        present(&fixture) != I30_DSP_FRAME_REJECTED ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_PIXELS_COMPLETE) ||
        present(&fixture) != I30_DSP_FRAME_REJECTED ||
        i30_dsp_frame_observe(&lease, ticket, I30_DSP_CPU_VISIBLE) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_OUTPUT_DMA_DONE) ||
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

    fixture.ticket = i30_dsp_frame_begin(&lease);
    if (!fixture.ticket || fixture.ticket == ticket ||
        i30_dsp_frame_observe(&lease, ticket, I30_DSP_REPLY_OK) ||
        !i30_dsp_frame_quarantine(&lease, fixture.ticket) ||
        i30_dsp_frame_begin(&lease) ||
        i30_dsp_frame_observe(&lease, fixture.ticket, I30_DSP_INPUT_RETURNED) ||
        i30_dsp_frame_can_reuse_input(&lease, fixture.ticket) ||
        present(&fixture) != I30_DSP_FRAME_REJECTED ||
        i30_dsp_frame_quiesced(&lease, ticket, I30_DSP_INPUT_DMA_DONE | I30_DSP_OUTPUT_DMA_DONE) ||
        i30_dsp_frame_quiesced(&lease, fixture.ticket, I30_DSP_OUTPUT_DMA_DONE) ||
        !i30_dsp_frame_quiesced(&lease, fixture.ticket, I30_DSP_INPUT_DMA_DONE | I30_DSP_OUTPUT_DMA_DONE))
        ExitThread(5);

    ticket = i30_dsp_frame_begin(&lease);
    if (!ticket || !i30_dsp_frame_observe(&lease, ticket, I30_DSP_NO_FRAME) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_REPLY_OK) ||
        i30_dsp_frame_finish(&lease, ticket) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_INPUT_RETURNED) ||
        i30_dsp_frame_can_reuse_input(&lease, ticket) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_INPUT_DMA_DONE) ||
        i30_dsp_frame_finish(&lease, ticket) ||
        !i30_dsp_frame_observe(&lease, ticket, I30_DSP_OUTPUT_DMA_DONE) ||
        !i30_dsp_frame_finish(&lease, ticket))
        ExitThread(6);

    fixture.ticket = i30_dsp_frame_begin(&lease);
    fixture.directdraw_accepts = 1;
    if (!i30_dsp_frame_observe(&lease, fixture.ticket, I30_DSP_PIXELS_COMPLETE) ||
        !i30_dsp_frame_observe(&lease, fixture.ticket, I30_DSP_INPUT_DMA_DONE) ||
        !i30_dsp_frame_observe(&lease, fixture.ticket, I30_DSP_OUTPUT_DMA_DONE) ||
        !i30_dsp_frame_observe(&lease, fixture.ticket, I30_DSP_CPU_VISIBLE) ||
        !i30_dsp_frame_observe(&lease, fixture.ticket, I30_DSP_REPLY_OK) ||
        !i30_dsp_frame_observe(&lease, fixture.ticket, I30_DSP_INPUT_RETURNED) ||
        present(&fixture) != I30_DSP_FRAME_PRESENTED ||
        fixture.directdraw_calls != 2 || fixture.gdi_calls != 1 ||
        !i30_dsp_frame_finish(&lease, fixture.ticket))
        ExitThread(7);

    OutputDebugStringW(L"Frame lease: reply, pixel completion, visibility, lifetime and display fallback passed.\r\n");
    ExitThread(0);
}
