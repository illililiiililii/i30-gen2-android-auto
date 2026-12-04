/* ARM diagnostic with an in-process double. The layout hypotheses below are
 * confined to this executable. It has no VID1 or DeviceIoControl entry point. */
#include "../ce_minimal.h"
#include <stddef.h>
#include <string.h>

enum {
    REQUEST_BYTES = 0x22c, LENGTH_OFFSET = 0x28, SLOT_OFFSET = 0x74, DEINIT_SLOT_OFFSET = 0x18c,
    INPUT_LIMIT = 300 * 1024, MOCK_SLOT = 3,
    ALLOCATE = 0x00220800, FREE = 0x00220804, INIT = 0x00220808,
    DECODE = 0x0022080c, CLEANUP = 0x00220810, DEINIT = 0x0022081c
};

typedef struct MockDsp {
    unsigned fail, ordinal, trace_length;
    uint32_t trace[8];
    unsigned width, height, opens, allocations, slots;
    uint8_t *input_buffer;
    int wrong_size, bad_slot;
} MockDsp;

static int request(MockDsp *dsp, uint32_t call, uint32_t *input, size_t bytes)
{
    if (dsp->trace_length == sizeof(dsp->trace) / sizeof(dsp->trace[0]))
        return 0;
    dsp->trace[dsp->trace_length++] = call;
    if (!dsp->opens || bytes != ((call == ALLOCATE || call == FREE) ? 12U : REQUEST_BYTES)) {
        dsp->wrong_size = 1;
        return 0;
    }
    int ok = ++dsp->ordinal != dsp->fail;
    switch (call) {
    case ALLOCATE:
        if (!ok || input[2] != INPUT_LIMIT || dsp->allocations)
            return 0;
        dsp->input_buffer = HeapAlloc(GetProcessHeap(), 0, INPUT_LIMIT);
        if (!dsp->input_buffer)
            return 0;
        ++dsp->allocations;
        return 1;
    case INIT:
        if (!ok || !dsp->allocations || dsp->slots || input[2] != dsp->width ||
            input[3] != dsp->height || input[0] != 6U)
            return 0;
        ++dsp->slots;
        input[SLOT_OFFSET / 4] = dsp->fail == 7 ? 17U : MOCK_SLOT;
        return 1;
    case DECODE:
        return ok && dsp->slots == 1U && input[SLOT_OFFSET / 4] == MOCK_SLOT &&
               input[LENGTH_OFFSET / 4] >= 4U && input[LENGTH_OFFSET / 4] <= INPUT_LIMIT &&
               dsp->input_buffer[0] == 0 && dsp->input_buffer[1] == 0 &&
               dsp->input_buffer[2] == 1 && (dsp->input_buffer[3] & 31U) == 5U;
    case CLEANUP:
        return ok && dsp->slots == 1U && input[SLOT_OFFSET / 4] == MOCK_SLOT;
    case DEINIT:
        if (!dsp->slots || input[DEINIT_SLOT_OFFSET / 4] != MOCK_SLOT) {
            dsp->bad_slot = 1;
            return 0;
        }
        if (ok)
            --dsp->slots;
        return ok;
    case FREE:
        if (!dsp->allocations || dsp->slots || !ok)
            return 0;
        HeapFree(GetProcessHeap(), 0, dsp->input_buffer);
        dsp->input_buffer = 0;
        --dsp->allocations;
        return 1;
    }
    return 0;
}

/* Closing the mock reclaims its handle-owned resources if cleanup fails.
 * That behavior is a fixture contract, not a claim about the stock driver. */
static void close_mock(MockDsp *dsp)
{
    if (dsp->input_buffer)
        HeapFree(GetProcessHeap(), 0, dsp->input_buffer);
    dsp->input_buffer = 0;
    dsp->slots = dsp->allocations = dsp->opens = 0;
}

static int run(MockDsp *dsp, const uint8_t *packet, size_t size)
{
    if (!packet || size < 4U || size > INPUT_LIMIT)
        return 0;
    uint32_t mem[] = {0, 0, INPUT_LIMIT};
    uint32_t frame[REQUEST_BYTES / 4] = {0};
    frame[0] = 6;
    frame[2] = dsp->width;
    frame[3] = dsp->height;
    ++dsp->opens;
    int allocated = request(dsp, ALLOCATE, mem, sizeof(mem));
    int initialized = allocated && request(dsp, INIT, frame, sizeof(frame));
    unsigned slot = frame[SLOT_OFFSET / 4];
    if (initialized && (slot == 0 || slot > 16U)) {
        close_mock(dsp);
        return 0;
    }
    if (initialized) {
        memcpy(dsp->input_buffer, packet, size);
        frame[LENGTH_OFFSET / 4] = (uint32_t)size;
    }
    int decoded = initialized && request(dsp, DECODE, frame, sizeof(frame));
    int cleaned = !initialized || request(dsp, CLEANUP, frame, sizeof(frame));
    frame[DEINIT_SLOT_OFFSET / 4] = slot;
    int stopped = !initialized || request(dsp, DEINIT, frame, sizeof(frame));
    int released = !allocated || request(dsp, FREE, mem, sizeof(mem));
    close_mock(dsp);
    return decoded && cleaned && stopped && released;
}

void i30_ce_entry(void)
{
    static const uint32_t expected[][6] = {
        {ALLOCATE, INIT, DECODE, CLEANUP, DEINIT, FREE},
        {ALLOCATE}, {ALLOCATE, INIT, FREE}, {ALLOCATE, INIT, DECODE, CLEANUP, DEINIT, FREE},
        {ALLOCATE, INIT, DECODE, CLEANUP, DEINIT, FREE},
        {ALLOCATE, INIT, DECODE, CLEANUP, DEINIT, FREE},
        {ALLOCATE, INIT, DECODE, CLEANUP, DEINIT, FREE},
        {ALLOCATE, INIT}
    };
    static const unsigned lengths[] = {6, 1, 3, 6, 6, 6, 6, 2};
    /* Annex B IDR marker and mock payload. The double never decodes it. */
    static const uint8_t packet[] = {0, 0, 1, 0x65, 0x88, 0x80};
    MockDsp invalid = {0};
    if (run(&invalid, packet, 0) || run(&invalid, packet, INPUT_LIMIT + 1U) || invalid.trace_length)
        ExitThread(3);
    static const unsigned sizes[][2] = {{320, 240}, {480, 272}, {640, 360}, {800, 480}};
    for (unsigned mode = 0; mode < sizeof(sizes) / sizeof(sizes[0]); ++mode) {
        for (unsigned fail = 0; fail < sizeof(lengths) / sizeof(lengths[0]); ++fail) {
            MockDsp dsp = {.fail = fail, .width = sizes[mode][0], .height = sizes[mode][1]};
            if (run(&dsp, packet, sizeof(packet)) != (fail == 0) || dsp.opens || dsp.allocations || dsp.slots ||
                dsp.input_buffer || dsp.wrong_size || dsp.bad_slot || dsp.trace_length != lengths[fail])
                ExitThread(1);
            for (unsigned i = 0; i < lengths[fail]; ++i)
                if (dsp.trace[i] != expected[fail][i])
                    ExitThread(2);
        }
    }
    OutputDebugStringW(L"DSP H.264 mock lifecycle passed (32 lifecycle, 2 input bounds).\r\n");
    ExitThread(0);
}
