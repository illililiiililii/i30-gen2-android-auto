#ifndef I30_CE_AA_FIELD_DIAG_H
#define I30_CE_AA_FIELD_DIAG_H

#include "ce_minimal.h"

#ifdef I30_FIELD_ACCEL_DETAIL
typedef struct {
    uint32_t rx_calls, rx_bytes;
    uint32_t rx_waits, rx_ms;
    uint32_t tls_chunks, tls_ms;
    uint32_t copy_bytes, copy_ms;
    uint32_t messages, receive_ms;
    uint32_t video_bytes, ack_ms;
    uint32_t bgra_ms, gdi_ms;
    uint32_t dd_copy_ms, dd_send_ms;
} I30StageTotals;
#endif

typedef struct I30FieldDiag {
    CE_HANDLE file;
    uint32_t bytes, sample_tick, idle_ms, pictures, decode_ms, decode_calls;
    uint32_t dropped, suppressed;
#ifdef I30_FIELD_ACCEL_DETAIL
    I30StageTotals stages;
    uint32_t pcm_received, pcm_queued, pcm_busy, pcm_unfocused, mic_sent, mic_acks;
    uint32_t vid_init_attempts, vid_init_ok, vid_requests, vid_completed, vid_failed;
    uint32_t vid_return_ok, vid_return_unconfirmed, software_pictures;
    uint32_t dd_attempts, dd_presented, dd_unavailable;
    uint32_t frame_latency_samples, frame_latency_ms, frame_latency_max;
#endif
} I30FieldDiag;

#ifdef I30_FIELD_ACCEL_DETAIL
#define I30_STAGE_BEGIN(name, diag) const uint32_t name = i30_field_decode_start(diag)
#define I30_STAGE_END(name, diag, member) I30_FIELD_COUNT(diag, stages.member, GetTickCount() - (name))
#define I30_FIELD_COUNT(diag, member, value) do { if ((diag) && (diag)->file) (diag)->member += (value); } while (0)
#else
#define I30_STAGE_BEGIN(name, diag) ((void)0)
#define I30_STAGE_END(name, diag, member) ((void)0)
#define I30_FIELD_COUNT(diag, member, value) ((void)0)
#endif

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
