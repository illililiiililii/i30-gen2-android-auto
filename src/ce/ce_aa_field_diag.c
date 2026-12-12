#include "ce_aa_field_diag.h"

enum { LOG_LIMIT = 128 * 1024, SAMPLE_MS = 5000, OPEN_ALWAYS = 4, CREATE_ALWAYS = 2,
       EVENT_LINE_CAPACITY = 128,
       GENERIC_WRITE = 0x40000000U, FILE_SHARE_READ = 1, FILE_END = 2, INVALID_ATTRIBUTES = UINT32_MAX };

typedef struct CeMemoryStatus {
    uint32_t length, load, total_phys, avail_phys, total_page, avail_page, total_virtual, avail_virtual;
} CeMemoryStatus;

uint32_t GetFileAttributesW(const CE_WCHAR *);
uint32_t SetFilePointer(CE_HANDLE, int32_t, int32_t *, uint32_t);
uint32_t GetIdleTime(void);
void GlobalMemoryStatus(CeMemoryStatus *);
int WriteFile(CE_HANDLE, const void *, uint32_t, uint32_t *, void *);

static const CE_WCHAR log_path[] = L"\\DiskA3\\i30-aa-diagnostics.log";

static CE_HANDLE open_log(unsigned disposition)
{
    CE_HANDLE file = CreateFileW(log_path, GENERIC_WRITE, FILE_SHARE_READ, 0, disposition, 0, 0);
    return file == (CE_HANDLE)-1 ? 0 : file;
}

void i30_field_close(I30FieldDiag *diag)
{
    if (diag->file)
        CloseHandle(diag->file);
    diag->file = 0;
}

void i30_field_open(I30FieldDiag *diag)
{
    uint32_t mode = GetFileAttributesW(L"\\DiskA3\\i30-aa-diagnostics.opt");
    if (mode == INVALID_ATTRIBUTES || (mode & 0x10U))
        return;
    diag->file = open_log(OPEN_ALWAYS);
    if (!diag->file)
        return;
    int32_t high = 0;
    diag->bytes = SetFilePointer(diag->file, 0, &high, FILE_END);
    if (diag->bytes == UINT32_MAX || high != 0) {
        i30_field_close(diag);
        return;
    }
    i30_field_begin_samples(diag);
}

static char *append_text(char *out, const char *value)
{
    while (*value)
        *out++ = *value++;
    return out;
}

static char *append_number(char *out, uint32_t value)
{
    char reversed[10];
    unsigned count = 0;
    do {
        reversed[count++] = '0' + value % 10U;
        value /= 10U;
    } while (value);
    while (count)
        *out++ = reversed[--count];
    return out;
}

static void write_records(I30FieldDiag *diag, const char *records, uint32_t size)
{
    if (diag->bytes > LOG_LIMIT - size) {
        i30_field_close(diag);
        diag->file = open_log(CREATE_ALWAYS);
        diag->bytes = 0;
    }
    uint32_t written;
    if (!diag->file || !WriteFile(diag->file, records, size, &written, 0) || written != size) {
        i30_field_close(diag);
        return;
    }
    diag->bytes += size;
}

static char *append_event(char *out, uint32_t tick, const char *event, uint32_t a, uint32_t b)
{
    out = append_number(out, tick);
    *out++ = ' ';
    /* Callers supply short fixed event names, never device or peer input. */
    out = append_text(out, event);
    *out++ = ' ';
    out = append_number(out, a);
    *out++ = ' ';
    out = append_number(out, b);
    *out++ = '\n';
    return out;
}

void i30_field_event(I30FieldDiag *diag, const char *event, uint32_t a, uint32_t b)
{
    if (!diag || !diag->file)
        return;
    char line[EVENT_LINE_CAPACITY];
    char *end = append_event(line, GetTickCount(), event, a, b);
    write_records(diag, line, (uint32_t)(end - line));
}

void i30_field_begin_samples(I30FieldDiag *diag)
{
    if (diag->file) {
        diag->sample_tick = GetTickCount();
        diag->idle_ms = GetIdleTime();
    }
}

void i30_field_sample(I30FieldDiag *diag, uint32_t pictures, int final)
{
    if (!diag->file)
        return;
    uint32_t now = GetTickCount(), elapsed = now - diag->sample_tick;
    if (!final && elapsed < SAMPLE_MS)
        return;
    uint32_t idle = GetIdleTime();
    uint32_t idle_delta = idle - diag->idle_ms;
    uint32_t busy = idle == UINT32_MAX || diag->idle_ms == UINT32_MAX || idle_delta > elapsed ?
                    UINT32_MAX : elapsed - idle_delta;
    CeMemoryStatus memory = { .length = sizeof(memory) };
    GlobalMemoryStatus(&memory);
    /* Keep the sample together when the bounded log rolls over. */
#ifdef I30_FIELD_ACCEL_DETAIL
    /* Three uint32 values, three delimiters and at most 40 fixed label bytes. */
    char records[24 * 80];
#else
    char records[5 * EVENT_LINE_CAPACITY];
#endif
    char *end = append_event(records, now, "perf_ms_frames", elapsed, pictures - diag->pictures);
    end = append_event(end, now, "decode_calls_ms", diag->decode_calls, diag->decode_ms);
    end = append_event(end, now, "display_dropped_suppressed", diag->dropped, diag->suppressed);
    end = append_event(end, now, "system_busy_ms_ram_free", busy, memory.avail_phys);
    end = append_event(end, now, "ram_total_va_free", memory.total_phys, memory.avail_virtual);
#ifdef I30_FIELD_ACCEL_DETAIL
    end = append_event(end, now, "pcm_rx_queued_bytes", diag->pcm_received, diag->pcm_queued);
    end = append_event(end, now, "pcm_busy_unfocused_bytes", diag->pcm_busy, diag->pcm_unfocused);
    end = append_event(end, now, "mic_sent_bytes_acks", diag->mic_sent, diag->mic_acks);
    end = append_event(end, now, "vid_init_try_ok", diag->vid_init_attempts, diag->vid_init_ok);
    end = append_event(end, now, "vid_decode_try_ok", diag->vid_requests, diag->vid_completed);
    end = append_event(end, now, "vid_fail_sw_pictures", diag->vid_failed, diag->software_pictures);
    end = append_event(end, now, "vid_return_ok_unknown", diag->vid_return_ok, diag->vid_return_unconfirmed);
    end = append_event(end, now, "ddraw_submit_ok", diag->dd_attempts, diag->dd_presented);
    end = append_event(end, now, "ddraw_unavailable", diag->dd_unavailable, 0);
    end = append_event(end, now, "presentation_samples_ms", diag->frame_latency_samples, diag->frame_latency_ms);
    end = append_event(end, now, "rx_calls_bytes", diag->stages.rx_calls, diag->stages.rx_bytes);
    end = append_event(end, now, "rx_waits_ms", diag->stages.rx_waits, diag->stages.rx_ms);
    end = append_event(end, now, "tls_chunks_ms", diag->stages.tls_chunks, diag->stages.tls_ms);
    end = append_event(end, now, "plain_copy_bytes_ms", diag->stages.copy_bytes, diag->stages.copy_ms);
    end = append_event(end, now, "aap_messages_ms", diag->stages.messages, diag->stages.receive_ms);
    end = append_event(end, now, "video_bytes_ack_ms", diag->stages.video_bytes, diag->stages.ack_ms);
    end = append_event(end, now, "bgra_gdi_ms", diag->stages.bgra_ms, diag->stages.gdi_ms);
    end = append_event(end, now, "ddraw_copy_send_ms", diag->stages.dd_copy_ms, diag->stages.dd_send_ms);
    end = append_event(end, now, "presentation_max_ms", diag->frame_latency_max, 0);
#endif
    write_records(diag, records, (uint32_t)(end - records));
    diag->sample_tick = now;
    diag->idle_ms = idle;
    diag->pictures = pictures;
    diag->decode_calls = diag->decode_ms = 0;
    diag->dropped = diag->suppressed = 0;
#ifdef I30_FIELD_ACCEL_DETAIL
    diag->pcm_received = diag->pcm_queued = diag->pcm_busy = diag->pcm_unfocused = 0;
    diag->mic_sent = diag->mic_acks = 0;
    diag->vid_init_attempts = diag->vid_init_ok = 0;
    diag->vid_requests = diag->vid_completed = diag->vid_failed = 0;
    diag->vid_return_ok = diag->vid_return_unconfirmed = diag->software_pictures = 0;
    diag->dd_attempts = diag->dd_presented = diag->dd_unavailable = 0;
    diag->stages = (I30StageTotals){0};
    diag->frame_latency_samples = diag->frame_latency_ms = diag->frame_latency_max = 0;
#endif
}

uint32_t i30_field_decode_start(const I30FieldDiag *diag)
{
    return diag && diag->file ? GetTickCount() : 0;
}

void i30_field_decode_end(I30FieldDiag *diag, uint32_t start)
{
    if (diag && diag->file) {
        ++diag->decode_calls;
        diag->decode_ms += GetTickCount() - start;
    }
}
