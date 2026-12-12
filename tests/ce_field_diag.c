/* Exercise the CE logger's quota and disabled/error paths without a device. */
#include "../src/ce/ce_aa_field_diag.c"

static const CE_HANDLE test_file = (CE_HANDLE)1;
static uint32_t clock_ms, position, marker = UINT32_MAX;
static unsigned opens, closes, rotations, lines, lines_since_rotation, writes;
static int short_write;

uint32_t GetFileAttributesW(const CE_WCHAR *path) { (void)path; return marker; }
uint32_t GetTickCount(void) { return clock_ms; }
uint32_t GetIdleTime(void) { return clock_ms / 2; }

void GlobalMemoryStatus(CeMemoryStatus *value)
{
    value->total_phys = 32768;
    value->avail_phys = 10240;
}

CE_HANDLE CreateFileW(const CE_WCHAR *path, uint32_t access, uint32_t share, void *security,
                     uint32_t creation, uint32_t flags, CE_HANDLE template_file)
{
    (void)path; (void)access; (void)share; (void)security; (void)flags; (void)template_file;
    ++opens;
    if (creation == CREATE_ALWAYS) {
        ++rotations;
        position = 0;
        lines_since_rotation = 0;
    }
    return test_file;
}

int CloseHandle(CE_HANDLE file)
{
    if (file != test_file)
        return 0;
    ++closes;
    return 1;
}

uint32_t SetFilePointer(CE_HANDLE file, int32_t distance, int32_t *high, uint32_t method)
{
    return file == test_file && !distance && !*high && method == FILE_END ? position : UINT32_MAX;
}

int WriteFile(CE_HANDLE file, const void *data, uint32_t size, uint32_t *written, void *overlapped)
{
    (void)overlapped;
    if (file != test_file || position + size > LOG_LIMIT || ((const char *)data)[size - 1] != '\n')
        return 0;
    ++writes;
    for (uint32_t i = 0; i < size; ++i) {
        if (((const char *)data)[i] == '\n') {
            ++lines;
            ++lines_since_rotation;
        }
    }
    *written = size - short_write;
    position += *written;
    return 1;
}

int exercise(void)
{
    I30FieldDiag diag = {0};
    i30_field_open(&diag);
    i30_field_event(&diag, "ignored", 1, 2);
    if (diag.file || opens || lines)
        return 1;
    marker = 0x10;
    i30_field_open(&diag);
    if (diag.file || opens)
        return 2;

    marker = 0;
    position = LOG_LIMIT - 1;
    i30_field_open(&diag);
    clock_ms = 1200;
    i30_field_decode_end(&diag, 1190);
    i30_field_event(&diag, "route_aa_usb", 1, 1);
    if (opens != 2 || closes != 1 || rotations != 1 || lines != 1 || diag.decode_ms != 10)
        return 3;
    clock_ms = 5000;
    diag.dropped = 1;
    diag.suppressed = 2;
#ifdef I30_FIELD_ACCEL_DETAIL
    const unsigned sample_lines = 24;
    I30_STAGE_BEGIN(start, &diag);
    ++clock_ms;
    I30_STAGE_END(start, &diag, rx_ms);
    if (diag.stages.rx_ms != 1)
        return 7;
    I30_FIELD_COUNT(&diag, pcm_received, 8192);
    I30_FIELD_COUNT(&diag, mic_sent, 640);
    I30_FIELD_COUNT(&diag, vid_requests, 4);
    I30_FIELD_COUNT(&diag, vid_completed, 3);
    I30_FIELD_COUNT(&diag, vid_failed, 1);
    I30_FIELD_COUNT(&diag, dd_presented, 2);
    I30_FIELD_COUNT(&diag, frame_latency_ms, 99);
#else
    const unsigned sample_lines = 5;
#endif
    position = diag.bytes = LOG_LIMIT - 64;
    i30_field_sample(&diag, 60, 0);
    if (rotations != 2 || lines_since_rotation != sample_lines || writes != 2 || lines != sample_lines + 1 ||
        diag.pictures != 60 || diag.decode_calls || diag.dropped || diag.suppressed)
        return 4;
#ifdef I30_FIELD_ACCEL_DETAIL
    if (diag.stages.rx_ms || diag.pcm_received || diag.mic_sent || diag.vid_requests || diag.vid_completed || diag.vid_failed || diag.dd_presented || diag.frame_latency_ms)
        return 6;
#endif
    short_write = 1;
    i30_field_event(&diag, "test_short_write", 0, 0);
    i30_field_event(&diag, "ignored", 0, 0);
    i30_field_close(&diag);
    return diag.file || closes != 3 || lines != sample_lines + 2 ? 5 : 0;
}
