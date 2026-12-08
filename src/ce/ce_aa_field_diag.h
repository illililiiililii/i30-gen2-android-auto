#ifndef I30_CE_AA_FIELD_DIAG_H
#define I30_CE_AA_FIELD_DIAG_H

#include "ce_minimal.h"

typedef struct I30FieldDiag {
    CE_HANDLE file;
    uint32_t bytes, sample_tick, idle_ms, pictures, decode_ms, decode_calls;
    uint32_t dropped, suppressed;
} I30FieldDiag;

enum I30DspFallback {
    I30_DSP_UNSUPPORTED_PACKET = 1, I30_DSP_HISTORY_LIMIT, I30_DSP_INPUT_LIMIT,
    I30_DSP_NO_RANDOM_ACCESS, I30_DSP_START_FAILED, I30_DSP_DECODE_FAILED,
    I30_DSP_STATE_ALLOC_FAILED, I30_DSP_CLOSE_QUARANTINED, I30_DSP_PRESENT_FAILED
};

void i30_field_open(I30FieldDiag *diag);
void i30_field_close(I30FieldDiag *diag);
void i30_field_event(I30FieldDiag *diag, const char *event, uint32_t a, uint32_t b);
void i30_field_begin_samples(I30FieldDiag *diag);
void i30_field_sample(I30FieldDiag *diag, uint32_t pictures, int final);
uint32_t i30_field_decode_start(const I30FieldDiag *diag);
void i30_field_decode_end(I30FieldDiag *diag, uint32_t start);

#endif
