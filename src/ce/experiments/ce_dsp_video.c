#include "ce_dsp_video.h"
#include "../ce_minimal.h"
#include "../ce_aa_field_diag.h"
#include "h264bsd_byte_stream.h"
#include "h264bsd_nal_unit.h"
#include "h264bsd_pic_param_set.h"
#include "h264bsd_seq_param_set.h"
#include "h264bsd_vlc.h"

#include <stddef.h>
#include <stdlib.h>
#include <string.h>

int DeviceIoControl(CE_HANDLE, uint32_t, void *, uint32_t, void *, uint32_t, uint32_t *, void *);
CE_HANDLE CreateEventW(void *, int, int, const CE_WCHAR *);
void SetLastError(uint32_t);

enum {
    VID_ALLOC = 0x220800, VID_FREE = 0x220804, VID_INIT = 0x220808,
    VID_DECODE = 0x22080c, VID_CLEANUP = 0x220810,
    INPUT_CAPACITY = 300 * 1024, HISTORY_CAPACITY = 2 * 1024 * 1024,
    INITIAL_HISTORY_CAPACITY = 64 * 1024,
    CODEC_H264 = 6, ALREADY_EXISTS = 183,
    SPS = 7, PPS = 8, IDR = 5, PARAMETER_CAPACITY = 1024
};

typedef struct VidMemory {
    uint32_t va, pa, bytes;
} VidMemory;

/* .061 GDDTDMB supplies a writable request. The driver writes back both
 * the decoder slot and response fields. Offsets are in DWORDs here. */
typedef struct VidRequest {
    uint32_t codec, status, width, height, reserved10;
    uint32_t surface_width, surface_height, pitch;
    uint32_t input_va, input_pa, input_size, output_va, output_pa;
    uint32_t reserved34[16];
    uint32_t slot, csc[3], reserved84[66], other_slot, reserved190[39];
} VidRequest;

_Static_assert(sizeof(VidMemory) == 12, "VID memory ABI");
_Static_assert(sizeof(VidRequest) == 556, "VID decoder ABI");
_Static_assert(offsetof(VidRequest, other_slot) == 0x18c, "VID separate table slot");
_Static_assert(offsetof(VidRequest, slot) == 0x74, "VID decoder slot");

struct I30DspVideo {
    CE_HANDLE claim, device;
    VidMemory input, output;
    VidRequest request;
    uint8_t *history;
    unsigned history_size, history_capacity, pending_offset;
    I30VideoGeometry geometry;
    uint8_t sps[PARAMETER_CAPACITY], pps[PARAMETER_CAPACITY];
    unsigned sps_size, pps_size;
    unsigned sps_id, pps_id, pps_sps_id, frame_num_bits;
    int active, software_only, quarantined;
#ifdef I30_FIELD_DIAGNOSTICS
    I30FieldDiag *diag;
#endif
};

static int ioctl_call(I30DspVideo *video, unsigned command, void *buffer, unsigned size, uint32_t *status)
{
    *status = UINT32_MAX;
    /* The stock memory and cleanup wrappers use the BOOL result. The
     * stock INIT/DECODE wrappers consume the four-byte status separately. */
    return DeviceIoControl(video->device, command, buffer, size, status, sizeof(*status), 0, 0);
}

static int release_memory(I30DspVideo *video, VidMemory *memory)
{
    uint32_t status;
    if (!memory->va)
        return 1;
    if (!ioctl_call(video, VID_FREE, memory, sizeof(*memory), &status))
        return 0;
    memory->va = 0;
    return 1;
}

static void stop(I30DspVideo *video)
{
    uint32_t status;
    if (video->quarantined)
        return;
    if (video->active) {
        /* Match GDDTDMB CloseDSPsession-DecodeVideoCleanup. 0x22081c is
         * encoder cleanup and accesses PM state before checking its slot. */
        if (!ioctl_call(video, VID_CLEANUP, &video->request, sizeof(video->request), &status) ||
            video->request.other_slot) {
            video->quarantined = 1;
            return;
        }
        video->active = 0;
    }
    if (video->device) {
        if (!release_memory(video, &video->output) || !release_memory(video, &video->input)) {
            video->quarantined = 1;
            return;
        }
        if (!CloseHandle(video->device)) {
            video->quarantined = 1;
            return;
        }
        video->device = 0;
    }
    if (video->claim) {
        if (!CloseHandle(video->claim)) {
            video->quarantined = 1;
            return;
        }
        video->claim = 0;
    }
}

static int allocate_memory(I30DspVideo *video, VidMemory *memory, unsigned bytes)
{
    uint32_t status;
    memory->bytes = bytes;
    return ioctl_call(video, VID_ALLOC, memory, sizeof(*memory), &status) &&
           memory->va && memory->pa && memory->bytes >= bytes;
}

static int start(I30DspVideo *video)
{
    SetLastError(0);
    CE_HANDLE claim = CreateEventW(0, 1, 0, L"i30.GD13MY.VID1.Experimental");
    if (!claim)
        return 0;
    if (GetLastError() == ALREADY_EXISTS) {
        CloseHandle(claim);
        return 0;
    }
    video->claim = claim;
    CE_HANDLE device = CreateFileW(L"VID1:", 0, 0, 0, 3, 0, 0);
    if (!device || device == (CE_HANDLE)(uintptr_t)-1)
        return 0;
    video->device = device;
    const unsigned w = video->geometry.coded_w, h = video->geometry.coded_h;
    if (!allocate_memory(video, &video->input, INPUT_CAPACITY) ||
        !allocate_memory(video, &video->output, w * h * 2U))
        return 0;

    VidRequest *request = &video->request;
    request->codec = CODEC_H264;
    request->width = request->surface_width = w;
    request->height = request->surface_height = h;
    request->pitch = w * 2U;
    /* Prefixes from the DMB initialization request. The low byte is the
     * neutral user adjustment, zero. */
    request->csc[0] = 0x75720000;
    request->csc[1] = 0x15050000;
    request->csc[2] = 0x29020000;
    uint32_t status;
    if (!ioctl_call(video, VID_INIT, request, sizeof(*request), &status) ||
        status || !request->slot || request->slot > 16U || request->other_slot) {
        /* INIT can have sent commands before the failing return. */
        video->quarantined = 1;
        return 0;
    }
    video->active = 1;
    OutputDebugStringW(L"i30 DSP VID1 decoder initialized.\r\n");
    return 1;
}

static int nal_stream(uint8_t *bytes, unsigned size, strmData_t *data, unsigned kind)
{
    nalUnit_t nal;
    u32 used;
    return !h264bsdExtractNalUnit(bytes, size, data, &used) &&
           !h264bsdDecodeNalUnit(data, &nal) && (unsigned)nal.nalUnitType == kind;
}

static int read_sps(I30DspVideo *video)
{
    uint8_t copy[PARAMETER_CAPACITY];
    memcpy(copy, video->sps, video->sps_size);
    strmData_t data;
    if (!nal_stream(copy, video->sps_size, &data, SPS))
        return 0;
    seqParamSet_t seq = {0};
    const int result = h264bsdDecodeSeqParamSet(&data, &seq);
    free(seq.offsetForRefFrame);
    free(seq.vuiParameters);
    if (result || seq.profileIdc != 66 || seq.levelIdc > 31 || seq.frameCroppingFlag ||
        !seq.picWidthInMbs || seq.picWidthInMbs > I30_VIDEO_WIDTH / 16U ||
        !seq.picHeightInMbs || seq.picHeightInMbs > I30_VIDEO_HEIGHT / 16U)
        return 0;
    const unsigned w = seq.picWidthInMbs * 16U, h = seq.picHeightInMbs * 16U;
    video->geometry = (I30VideoGeometry){w, h, 0, 0, w, h};
    video->sps_id = seq.seqParameterSetId;
    for (unsigned n = seq.maxFrameNum; n > 1U; n >>= 1U)
        ++video->frame_num_bits;
    return 1;
}

static int read_pps(I30DspVideo *video)
{
    uint8_t copy[PARAMETER_CAPACITY];
    memcpy(copy, video->pps, video->pps_size);
    strmData_t data;
    u32 groups;
    if (!nal_stream(copy, video->pps_size, &data, PPS))
        return 0;
    /* Reject FMO before the full parser can allocate any slice-group maps.
     * The IDs and group count alone also accept a truncated PPS. */
    strmData_t prefix = data;
    if (h264bsdDecodeExpGolombUnsigned(&prefix, &video->pps_id) || video->pps_id >= 256U ||
        h264bsdDecodeExpGolombUnsigned(&prefix, &video->pps_sps_id) || video->pps_sps_id >= 32U ||
        h264bsdGetBits(&prefix, 2U) > 1U ||
        h264bsdDecodeExpGolombUnsigned(&prefix, &groups) || groups)
        return 0;
    picParamSet_t pps;
    return !h264bsdDecodePicParamSet(&data, &pps);
}

typedef struct SliceIdentity {
    u32 first_mb, frame, idr;
    unsigned nal_type;
} SliceIdentity;

static int read_slice(const I30DspVideo *video, const uint8_t *bytes, unsigned size,
                      unsigned kind, SliceIdentity *slice)
{
    if (!video->sps_size || !video->pps_size || video->pps_sps_id != video->sps_id)
        return 0;
    uint8_t prefix[32]; /* Start code, NAL header and leading address fields. */
    if (size > sizeof(prefix))
        size = sizeof(prefix);
    memcpy(prefix, bytes, size);
    strmData_t data;
    u32 mode, pps;
    const unsigned mbs = video->geometry.coded_w / 16U * (video->geometry.coded_h / 16U);
    if (!nal_stream(prefix, size, &data, kind) ||
        h264bsdDecodeExpGolombUnsigned(&data, &slice->first_mb) || slice->first_mb >= mbs ||
        h264bsdDecodeExpGolombUnsigned(&data, &mode) || mode > 9U ||
        (mode % 5U != 2U && (kind == IDR || mode % 5U)) ||
        h264bsdDecodeExpGolombUnsigned(&data, &pps) || pps != video->pps_id)
        return 0;
    slice->nal_type = kind;
    slice->frame = h264bsdGetBits(&data, video->frame_num_bits);
    slice->idr = 0;
    return slice->frame != UINT32_MAX && (kind != IDR || !slice->frame) &&
           (kind != IDR || (!h264bsdDecodeExpGolombUnsigned(&data, &slice->idr) && slice->idr <= 65535U));
}

static unsigned find_start(const uint8_t *data, unsigned size, unsigned start)
{
    for (unsigned i = start + 2U; i < size; ++i) {
        if (!data[i - 2U] && !data[i - 1U] && data[i] == 1U)
            return i - 2U;
    }
    return size;
}

static int record_parameter(uint8_t *saved, unsigned *saved_size, const uint8_t *nal, unsigned length)
{
    while (length > 4U && !nal[length - 1U])
        --length; /* Exclude Annex B trailing zero bytes. */
    if (length > PARAMETER_CAPACITY)
        return 0;
    if (*saved_size)
        return *saved_size == length && !memcmp(saved, nal, length);
    memcpy(saved, nal, length);
    *saved_size = length;
    return 1;
}

static int inspect_packet(I30DspVideo *video, const uint8_t *data, unsigned size, unsigned *kinds)
{
    unsigned offset = find_start(data, size, 0);
    if (offset > 1U || size - offset < 4U || (offset && data[0]))
        return 0;
    SliceIdentity previous = {0};
    for (; offset < size;) {
        if (size - offset < 4U || (data[offset + 3U] & 0x80U))
            return 0;
        const unsigned type = data[offset + 3U] & 31U;
        const unsigned next = find_start(data, size, offset + 3U);
        *kinds |= 1U << type;
        if (type == SPS) {
            const int cached = video->sps_size != 0;
            if (!record_parameter(video->sps, &video->sps_size, data + offset, next - offset) ||
                (!cached && !read_sps(video)))
                return 0;
        } else if (type == PPS) {
            const int cached = video->pps_size != 0;
            if (!record_parameter(video->pps, &video->pps_size, data + offset, next - offset) ||
                (!cached && !read_pps(video)))
                return 0;
        } else if (type == 1U || type == IDR) {
            SliceIdentity current;
            if (!read_slice(video, data + offset, next - offset, type, &current))
                return 0;
            if (previous.nal_type ? (current.nal_type != previous.nal_type || current.frame != previous.frame ||
                                     current.idr != previous.idr || current.first_mb <= previous.first_mb) :
                                    current.first_mb != 0)
                return 0;
            previous = current;
        } else if (!type || (type >= 2U && type <= 4U) || type >= 13U) {
            return 0;
        }
        offset = next;
    }
    return 1;
}

static int reserve_history(I30DspVideo *video, unsigned required)
{
    if (required <= video->history_capacity)
        return 1;
    unsigned capacity = video->history_capacity ? video->history_capacity : INITIAL_HISTORY_CAPACITY;
    while (capacity < required)
        capacity *= 2U;
    uint8_t *history = malloc(capacity);
    if (!history)
        return 0;
    if (video->history_size)
        memcpy(history, video->history, video->history_size);
    free(video->history);
    video->history = history;
    video->history_capacity = capacity;
    return 1;
}

static int fallback(I30DspVideo *video, void *context, I30DspSoftwareDecode software,
                    uint8_t *bytes, unsigned size, enum I30DspFallback reason)
{
#ifdef I30_FIELD_ACCEL_DETAIL
    const int owned = video->claim || video->device || video->quarantined;
#endif
    stop(video);
#ifdef I30_FIELD_ACCEL_DETAIL
    I30_FIELD_COUNT(video->diag, vid_return_ok, owned && !video->quarantined);
    I30_FIELD_COUNT(video->diag, vid_return_unconfirmed, owned && video->quarantined);
#endif
#ifdef I30_FIELD_DIAGNOSTICS
    i30_field_event(video->diag, "dsp_fallback", reason, video->quarantined);
#else
    (void)reason;
#endif
    OutputDebugStringW(video->quarantined ?
        L"i30 DSP buffers quarantined. Switching to h264bsd.\r\n" :
        L"i30 DSP switching to h264bsd.\r\n");
    video->software_only = 1;
    const int replay = video->history_size ?
        software(context, video->history, video->history_size, 0) : 0;
    free(video->history);
    video->history = 0;
    video->history_size = video->history_capacity = 0;
    return replay < 0 ? replay : software(context, bytes, size, 1);
}

I30DspVideo *i30_dsp_video_open(void)
{
    I30DspVideo *video = malloc(sizeof(*video));
    if (video)
        memset(video, 0, sizeof(*video));
    return video;
}

#ifdef I30_FIELD_DIAGNOSTICS
void i30_dsp_video_measure(I30DspVideo *video, I30FieldDiag *diag)
{
    video->diag = diag;
}
#endif

void i30_dsp_video_close(I30DspVideo *video)
{
    if (!video)
        return;
#ifdef I30_FIELD_ACCEL_DETAIL
    const int owned = !video->software_only && (video->claim || video->device || video->quarantined);
#endif
    stop(video);
#ifdef I30_FIELD_ACCEL_DETAIL
    I30_FIELD_COUNT(video->diag, vid_return_ok, owned && !video->quarantined);
    I30_FIELD_COUNT(video->diag, vid_return_unconfirmed, owned && video->quarantined);
#endif
#ifdef I30_FIELD_DIAGNOSTICS
    if (video->quarantined && !video->software_only)
        i30_field_event(video->diag, "dsp_fallback", I30_DSP_CLOSE_QUARANTINED, 1);
#endif
    /* After an ambiguous completion the retained CE handles keep the driver
     * mappings and the named claim alive until the process/target resets. */
    free(video->history);
    free(video);
}

int i30_dsp_video_push(I30DspVideo *video, uint8_t *bytes, unsigned size, void *context,
                       I30DspSoftwareDecode software, I30DspPresentUyvy present)
{
    if (!video || video->software_only)
        return software(context, bytes, size, 1);

    unsigned kinds = 0;
    if (!inspect_packet(video, bytes, size, &kinds))
        return fallback(video, context, software, bytes, size, I30_DSP_UNSUPPORTED_PACKET);

    const unsigned headers = (1U << SPS) | (1U << PPS);
    const int keyframe = (kinds & (1U << IDR)) != 0;
    const int picture = keyframe || (kinds & (1U << 1));
    const int can_restart = keyframe && video->sps_size && video->pps_size;
    const unsigned restart_size = (kinds & headers) == headers ? 0 : video->sps_size + video->pps_size;
    const unsigned history_needed = can_restart ? restart_size : video->history_size;
    if (size > HISTORY_CAPACITY - history_needed || !reserve_history(video, history_needed + size))
        return fallback(video, context, software, bytes, size, I30_DSP_HISTORY_LIMIT);
    if (!picture) {
        memcpy(video->history + video->history_size, bytes, size);
        video->history_size += size;
        return 0;
    }
    const unsigned prefix = video->active ? video->pending_offset : 0;
    const unsigned pending = video->history_size - prefix;
    if (size > INPUT_CAPACITY || pending > INPUT_CAPACITY - size)
        return fallback(video, context, software, bytes, size, I30_DSP_INPUT_LIMIT);
    if (!video->active) {
        if (!can_restart)
            return fallback(video, context, software, bytes, size, I30_DSP_NO_RANDOM_ACCESS);
        I30_FIELD_COUNT(video->diag, vid_init_attempts, 1);
        if (!start(video))
            return fallback(video, context, software, bytes, size, I30_DSP_START_FAILED);
        I30_FIELD_COUNT(video->diag, vid_init_ok, 1);
    }

    uint8_t *input = (uint8_t *)(uintptr_t)video->input.va;
    memcpy(input, video->history + prefix, pending);
    memcpy(input + pending, bytes, size);
    VidRequest *request = &video->request;
    request->codec = CODEC_H264;
    request->input_va = video->input.va;
    request->input_pa = 0;
    request->input_size = pending + size;
    request->output_va = video->output.va;
    request->output_pa = 0;
    request->status = UINT32_MAX;

    /* Use the VID allocator's stock mappings. On this experimental path an
     * ordinary successful synchronous DECODE is the same ownership boundary
     * at which DMB unlocks the display surface. Never treat an error that way. */
    uint32_t status;
#ifdef I30_FIELD_DIAGNOSTICS
    uint32_t started = video->diag ? i30_field_decode_start(video->diag) : 0;
#endif
    I30_FIELD_COUNT(video->diag, vid_requests, 1);
    /* An in-place driver response must not redirect later decode or cleanup. */
    const uint32_t owned_slot = request->slot;
    int completed = ioctl_call(video, VID_DECODE, request, sizeof(*request), &status);
#ifdef I30_FIELD_DIAGNOSTICS
    if (video->diag)
        i30_field_decode_end(video->diag, started);
#endif
    if (!completed || request->slot != owned_slot || request->other_slot ||
        status || (request->status != 0U && request->status != 0x65U)) {
        I30_FIELD_COUNT(video->diag, vid_failed, 1);
        video->quarantined = 1;
#ifdef I30_FIELD_DIAGNOSTICS
        i30_field_event(video->diag, "dsp_decode_status", status, request->status);
#endif
        return fallback(video, context, software, bytes, size, I30_DSP_DECODE_FAILED);
    }
    I30_FIELD_COUNT(video->diag, vid_completed, 1);
    /* A successful decode can still fail in the presenter, for example
     * allocating its packed-to-planar fallback. Replay up to this packet and
     * let the software path try it once. A hidden surface returns zero. */
    const int painted = present ? present(context, &video->geometry,
                                         (const uint8_t *)(uintptr_t)video->output.va) : 0;
    if (painted < 0)
        return fallback(video, context, software, bytes, size, I30_DSP_PRESENT_FAILED);
    if (can_restart) {
        if (restart_size) {
            memcpy(video->history, video->sps, video->sps_size);
            memcpy(video->history + video->sps_size, video->pps, video->pps_size);
        }
        video->history_size = restart_size;
    }
    memcpy(video->history + video->history_size, bytes, size);
    video->history_size += size;
    video->pending_offset = video->history_size;
    return painted;
}
