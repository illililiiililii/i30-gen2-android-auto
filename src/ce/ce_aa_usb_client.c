#include "aa_wire.h"
#include "ce_aa_usb.h"
#ifdef I30_NATIVE_TLS
#include "ce_aa_tls.h"
#ifdef I30_FIELD_DIAGNOSTICS
#include "ce_aa_field_diag.h"
#define USB_FIELD(link, event, a, b) i30_field_event(&(link)->diag, event, a, b)
#else
#define USB_FIELD(link, event, a, b) ((void)0)
#endif
#endif
#include <stddef.h>

/* Layout checked against GD13MY .061 usbd.dll and the stock usbmsc client. */
typedef struct UsbEndpoint {
    uint32_t size;
    uint8_t descriptor[7];
    const void *extension;
    uint32_t extension_size;
} UsbEndpoint;

typedef struct UsbInterface {
    uint32_t size;
    uint8_t descriptor[9];
    uint32_t extension_size;
    const UsbEndpoint *endpoints;
    const void *extension;
} UsbInterface;

typedef struct UsbConfig {
    uint32_t size;
    uint8_t descriptor[9];
    const void *extension;
    uint32_t interface_count;
    const UsbInterface *interfaces;
    uint32_t extension_size;
} UsbConfig;

typedef struct UsbDevice {
    uint32_t size;
    uint8_t descriptor[18];
    const UsbConfig *configurations;
    const UsbConfig *active;
} UsbDevice;

typedef struct UsbRequest {
    uint8_t request_type, request;
    uint16_t value, index, length;
} UsbRequest;

typedef uint32_t (*UsbNotify)(void *);

typedef struct UsbFunctions {
    uint32_t size;
    void (*unused1[12])(void);
    const UsbDevice *(*device_info)(CE_HANDLE);
    CE_HANDLE (*vendor_transfer)(CE_HANDLE, UsbNotify, void *, uint32_t, const UsbRequest *, void *, uint32_t);
    void (*unused2[8])(void);
    CE_HANDLE (*open_pipe)(CE_HANDLE, const uint8_t *);
    void (*unused3[2])(void);
    int (*close_pipe)(CE_HANDLE);
    void (*unused4[2])(void);
    CE_HANDLE (*bulk_transfer)(CE_HANDLE, UsbNotify, void *, uint32_t, uint32_t, void *, uint32_t);
    void (*unused5[2])(void);
    int (*complete)(CE_HANDLE);
    int (*status)(CE_HANDLE, uint32_t *, uint32_t *);
    void (*unused6[2])(void);
    int (*close_transfer)(CE_HANDLE);
} UsbFunctions;

#if defined(__arm__)
_Static_assert(offsetof(UsbDevice, active) == 0x1c, "CE USB device layout");
_Static_assert(offsetof(UsbConfig, interfaces) == 0x18, "CE USB configuration layout");
_Static_assert(sizeof(UsbInterface) == 0x1c && offsetof(UsbInterface, endpoints) == 0x14, "CE USB interface layout");
_Static_assert(sizeof(UsbEndpoint) == 0x14, "CE USB endpoint stride");
_Static_assert(offsetof(UsbFunctions, vendor_transfer) == 0x38, "CE USB vendor function offset");
_Static_assert(offsetof(UsbFunctions, open_pipe) == 0x5c, "CE USB pipe function offset");
_Static_assert(offsetof(UsbFunctions, bulk_transfer) == 0x74, "CE USB bulk function offset");
_Static_assert(offsetof(UsbFunctions, close_transfer) == 0x90, "CE USB transfer cleanup offset");
_Static_assert(sizeof(UsbRequest) == 8, "USB setup packet size");
#endif

enum { USB_IN = 0x80, USB_NO_WAIT = 0x100, USB_SHORT_TRANSFER_OK = 0x200, USB_BULK = 2,
       USB_MASS_STORAGE = 8, USB_VENDOR_CLASS = 0xff, USB_ADB_SUBCLASS = 0x42 };
enum { USB_INTERFACE_COUNT_MAX = 32, USB_ENDPOINT_COUNT_MAX = 16 };
enum { EVENT_ALREADY_EXISTS = 183, WAIT_TIMEOUT = 258 };
#ifndef I30_AA_DIAGNOSTICS
#define I30_AA_DIAGNOSTICS 0
#endif
enum { USB_TRANSFER_CONTROL, USB_TRANSFER_BULK_IN, USB_TRANSFER_BULK_OUT };
/* The local diagnostic profile runs the guest clock about 30x faster than wall
 * time. Keep its resident video idle deadline long enough for a real phone to
 * open the channel and produce a frame; the production deadline is unchanged. */
#ifdef I30_LOCAL_MTLS_TEST
enum { USB_VERSION_MS = 3000, USB_TLS_MS = 8000, USB_VIDEO_MS = 9000000U };
#else
enum { USB_VERSION_MS = 3000, USB_TLS_MS = 8000, USB_VIDEO_MS = 20000 };
#endif

enum UsbDeadlineStage { USB_STAGE_VERSION, USB_STAGE_TLS, USB_STAGE_VIDEO };

#ifdef I30_VIDEO_BATCH_READ
enum { USB_BATCH_BYTES = 4096 };
CE_HANDLE LocalAlloc(uint32_t, uint32_t);
CE_HANDLE LocalFree(CE_HANDLE);
#endif

typedef struct UsbLink {
    const UsbFunctions *api;
#ifdef I30_FIELD_DIAGNOSTICS
    I30FieldDiag diag;
#endif
    CE_HANDLE stop, input, output, video, out_pending, out_progress;
    uint32_t start;
    unsigned offset, used, read_size, timeout, stage;
#if I30_AA_DIAGNOSTICS
    unsigned diag_transfer_count[3];
#endif
    void (*set_read_size)(void *, unsigned);
#ifdef I30_NATIVE_TLS
    I30ReadPoll poll;
    void *poll_context;
    int resident;
#endif
#ifdef I30_VIDEO_BATCH_READ
    uint8_t *batch;
#endif
    uint8_t staged[512];
} UsbLink;

int i30_ce_entry(CE_HANDLE module, uint32_t reason, void *reserved)
{
    (void)module;
    (void)reason;
    (void)reserved;
    return 1;
}

static unsigned le16(const uint8_t *p)
{
    return p[0] | (unsigned)p[1] << 8;
}

static int running(CE_HANDLE stop)
{
    return WaitForSingleObject(stop, 0) == WAIT_TIMEOUT;
}

static int transfer_allowed(const UsbLink *link)
{
    return running(link->stop) && GetTickCount() - link->start < link->timeout;
}

#if I30_AA_DIAGNOSTICS
static void aa_diag_number(const CE_WCHAR *label, uint32_t value);
#endif

static void report_deadline(UsbLink *link, unsigned kind)
{
    const CE_WCHAR *message;
    if (!running(link->stop)) {
        USB_FIELD(link, "usb_gate_cancelled", kind, link->stage);
        message = kind == 1U ? L"i30 CE USB read cancelled.\r\n" :
                  kind == 2U ? L"i30 CE USB write cancelled.\r\n" :
                               L"i30 CE USB transfer cancelled.\r\n";
    } else {
        USB_FIELD(link, "usb_deadline", kind, link->stage);
        message = kind == 1U ? L"i30 CE USB read deadline reached.\r\n" :
                  kind == 2U ? L"i30 CE USB write deadline reached.\r\n" :
                               L"i30 CE USB transfer timed out.\r\n";
    }
    OutputDebugStringW(message);
#if I30_AA_DIAGNOSTICS
    OutputDebugStringW(L"I30_AA_DIAG event=usb_deadline_or_cancel\r\n");
    aa_diag_number(L"I30_AA_DIAG guest_tick=", GetTickCount());
    aa_diag_number(L"I30_AA_DIAG transfer_kind=", kind);
    aa_diag_number(L"I30_AA_DIAG stage=", link->stage);
#endif
#ifdef I30_LOCAL_MTLS_TEST
    if (running(link->stop)) {
        if (link->stage == USB_STAGE_VIDEO)
            OutputDebugStringW(L"i30 CE USB deadline stage=video.\r\n");
        else if (link->stage == USB_STAGE_TLS)
            OutputDebugStringW(L"i30 CE USB deadline stage=tls.\r\n");
        else
            OutputDebugStringW(L"i30 CE USB deadline stage=version.\r\n");
    }
#endif
}

static CE_HANDLE open_session_event(const CE_WCHAR *name, int manual_reset)
{
    /* Match the menu's named manual-reset events using the CE object API. */
    CE_HANDLE event = CreateEventW(0, manual_reset, 0, name);
    if (event && GetLastError() != EVENT_ALREADY_EXISTS) {
        CloseHandle(event);
        return 0;
    }
    return event;
}

static CE_HANDLE session_event(const CE_WCHAR *name)
{
    return open_session_event(name, 1);
}

static void signal_status(const CE_WCHAR *name)
{
    CE_HANDLE event = session_event(name);
    if (event) {
        SetEvent(event);
        CloseHandle(event);
    }
}

static void transfer_error(uint32_t code)
{
    static const char hex[] = "0123456789abcdef";
    static const CE_WCHAR message[] = L"i30 CE USB transfer error: 0x00000000\r\n";
    CE_WCHAR line[sizeof(message) / sizeof(message[0])];
    for (unsigned i = 0; i < sizeof(line) / sizeof(line[0]); ++i)
        line[i] = message[i];
    for (unsigned i = 0; i < 8; ++i)
        line[sizeof(line) / sizeof(line[0]) - 4U - i] = hex[(code >> (4U * i)) & 15U];
    OutputDebugStringW(line);
}

#if I30_AA_DIAGNOSTICS
static void aa_diag_number(const CE_WCHAR *label, uint32_t value)
{
    CE_WCHAR line[96];
    unsigned length = 0, digits = 0;
    char reverse[10];
    while (*label && length < 82U)
        line[length++] = *label++;
    do {
        reverse[digits++] = (char)('0' + value % 10U);
        value /= 10U;
    } while (value);
    while (digits)
        line[length++] = (CE_WCHAR)reverse[--digits];
    line[length++] = '\r';
    line[length++] = '\n';
    line[length] = 0;
    OutputDebugStringW(line);
}
#endif

static int finish(UsbLink *link, CE_HANDLE transfer, unsigned capacity, int reading, unsigned kind)
{
#ifdef I30_VIDEO_FAST_POLL
    unsigned pause_ms = reading && link->stage == USB_STAGE_VIDEO ? 1U : 10U;
#endif
    uint32_t length = 0, error = 1;
    int result = -1, completed = 0, interrupted = 0;
#if I30_AA_DIAGNOSTICS
    uint32_t started = GetTickCount();
    int reported_wait = 0;
#else
    (void)kind;
#endif
    if (!transfer) {
        USB_FIELD(link, "usb_submit_failed", kind, link->stage);
        OutputDebugStringW(L"i30 CE USB transfer submission failed.\r\n");
#if I30_AA_DIAGNOSTICS
        OutputDebugStringW(L"I30_AA_DIAG event=usb_transfer_submission_failed\r\n");
        aa_diag_number(L"I30_AA_DIAG guest_tick=", GetTickCount());
        aa_diag_number(L"I30_AA_DIAG requested_bytes=", capacity);
        aa_diag_number(L"I30_AA_DIAG transfer_kind=", kind);
#endif
        return -1;
    }
    while (transfer_allowed(link)) {
        if (link->api->complete(transfer)) {
            completed = 1;
            if (!link->api->status(transfer, &length, &error)) {
                OutputDebugStringW(L"i30 CE USB transfer status unavailable.\r\n");
                USB_FIELD(link, "usb_status_unavailable", kind, link->stage);
            } else if (error) {
                transfer_error(error);
                USB_FIELD(link, "usb_transfer_status", kind, error);
            } else if (length > capacity) {
                OutputDebugStringW(L"i30 CE USB transfer length exceeds request.\r\n");
                USB_FIELD(link, "usb_invalid_length", length, capacity);
            } else {
                result = (int)length;
            }
            break;
        }
#if I30_AA_DIAGNOSTICS
        if (!reported_wait && kind == USB_TRANSFER_BULK_IN && link->stage == USB_STAGE_VIDEO &&
            GetTickCount() - started >= 1000U) {
            reported_wait = 1;
            OutputDebugStringW(L"I30_AA_DIAG event=usb_bulk_in_pending\r\n");
            aa_diag_number(L"I30_AA_DIAG guest_tick=", GetTickCount());
            aa_diag_number(L"I30_AA_DIAG requested_bytes=", capacity);
        }
#endif
#ifdef I30_NATIVE_TLS
        if (reading && link->poll && !link->poll(link->poll_context)) {
            OutputDebugStringW(L"i30 CE USB receive interrupted by projection output failure.\r\n");
            USB_FIELD(link, "usb_projection_interrupted", kind, link->stage);
            interrupted = 1;
            break;
        }
#else
        (void)reading;
#endif
#ifdef I30_FIELD_ACCEL_DETAIL
        if (reading && link->stage == USB_STAGE_VIDEO && link->diag.file)
            ++link->diag.stages.rx_waits;
#endif
#ifdef I30_VIDEO_FAST_POLL
        Sleep(pause_ms);
        pause_ms = 10U;
#else
        Sleep(10);
#endif
    }
    /* Stock CloseTransfer aborts unfinished transfers before releasing the handle. */
#if I30_AA_DIAGNOSTICS
    if (kind == USB_TRANSFER_BULK_OUT && link->stage != USB_STAGE_VERSION)
        aa_diag_number(L"I30_AA_DIAG usb_tls_out_close_tick=", GetTickCount());
#endif
    if (!link->api->close_transfer(transfer)) {
        OutputDebugStringW(L"i30 CE USB transfer cleanup failed.\r\n");
        USB_FIELD(link, "usb_transfer_close_failed", kind, link->stage);
        result = -1;
    }
    if (!completed && !interrupted)
        report_deadline(link, kind);
#if I30_AA_DIAGNOSTICS
    {
        unsigned sequence = ++link->diag_transfer_count[kind < 3U ? kind : 0U];
        if (sequence <= 8U || result <= 0 || error || (unsigned)(result < 0 ? 0 : result) != capacity ||
            sequence % 64U == 0U) {
            OutputDebugStringW(kind == USB_TRANSFER_BULK_IN ? L"I30_AA_DIAG event=usb_bulk_in\r\n" :
                               kind == USB_TRANSFER_BULK_OUT ? L"I30_AA_DIAG event=usb_bulk_out\r\n" :
                                                              L"I30_AA_DIAG event=usb_control_transfer\r\n");
            aa_diag_number(L"I30_AA_DIAG guest_tick=", GetTickCount());
            aa_diag_number(L"I30_AA_DIAG transfer_seq=", sequence);
            aa_diag_number(L"I30_AA_DIAG stage=", link->stage);
            aa_diag_number(L"I30_AA_DIAG requested_bytes=", capacity);
            aa_diag_number(L"I30_AA_DIAG actual_bytes=", length);
            aa_diag_number(L"I30_AA_DIAG usb_status=", error);
            aa_diag_number(L"I30_AA_DIAG transfer_complete=", completed);
            aa_diag_number(L"I30_AA_DIAG result=", result < 0 ? 0U : (unsigned)result);
            aa_diag_number(L"I30_AA_DIAG elapsed_guest_ms=", GetTickCount() - started);
        }
    }
#endif
    return result;
}

static int control(UsbLink *link, CE_HANDLE device, uint8_t code, uint16_t index, void *data, uint16_t size)
{
    UsbRequest request = {code == 51 ? 0xc0 : 0x40, code, 0, index, size};
    CE_HANDLE transfer;
    if (!transfer_allowed(link))
        return 0;
    transfer = link->api->vendor_transfer(device, 0, 0,
               USB_NO_WAIT | (code == 51 ? USB_IN : 0U), &request, data, 0);
    return finish(link, transfer, size, 0, USB_TRANSFER_CONTROL) == (int)size;
}

#ifndef I30_AOA_MANUFACTURER
#define I30_AOA_MANUFACTURER "i30 Research"
#endif
#ifndef I30_AOA_MODEL
#define I30_AOA_MODEL "Android Auto"
#endif
#ifndef I30_AOA_VERSION
#define I30_AOA_VERSION "1.0"
#endif

static int start_accessory(UsbLink *link, CE_HANDLE device)
{
    /* AARE v1.6.0 filters model only; identity fields stay build-time diagnostic options. */
    static const char identity[4][36] = {I30_AOA_MANUFACTURER, I30_AOA_MODEL, "i30 GD13MY USB test",
                                         I30_AOA_VERSION};
    uint8_t protocol[2];
    unsigned index, length;
    char payload[sizeof(identity[0])];
    int issued;
    if (!control(link, device, 51, 0, protocol, sizeof(protocol)) ||
        (le16(protocol) != 1U && le16(protocol) != 2U))
        return 0;
    for (index = 0; index < 4; ++index) {
        for (length = 0; identity[index][length]; ++length)
            payload[length] = identity[index][length];
        payload[length] = 0;
        if (!control(link, device, 52, (uint16_t)index, payload, (uint16_t)(length + 1U)))
            return 0;
    }
    /* Tell the menu before issuing START: the phone can disconnect during the transfer. */
    signal_status(I30_AA_SWITCH);
    issued = control(link, device, 53, 0, 0, 0);
    return issued;
}

static int write_link(void *opaque, const uint8_t *data, unsigned size)
{
    UsbLink *link = opaque;
    uint8_t request[16];
    unsigned i;
    if (!transfer_allowed(link)) {
        report_deadline(link, USB_TRANSFER_BULK_OUT);
        return -1;
    }
    if (size > sizeof(request))
        return -1;
    for (i = 0; i < size; ++i)
        request[i] = data[i];
    return finish(link, link->api->bulk_transfer(link->output, 0, 0, USB_NO_WAIT,
                  size, request, 0), size, 0, USB_TRANSFER_BULK_OUT);
}

static int read_link(void *opaque, uint8_t *data, unsigned capacity)
{
    UsbLink *link = opaque;
    unsigned count, i;
    int length;
    if (!capacity)
        return -1;
    if (!transfer_allowed(link)) {
        report_deadline(link, USB_TRANSFER_BULK_IN);
        return -1;
    }
    if (link->offset == link->used) {
        unsigned flags = USB_IN | USB_NO_WAIT;
        unsigned request = link->read_size;
        uint8_t *buffer = link->staged;
#ifdef I30_VIDEO_BATCH_READ
        /* Only aggregate complete packets requested by read_exact. Reading past
         * a TLS body can deadlock if the phone is waiting for our response. */
        if (link->stage == USB_STAGE_VIDEO && link->batch && capacity >= 2U * sizeof(link->staged)) {
            request = capacity < USB_BATCH_BYTES ? capacity : USB_BATCH_BYTES;
            request -= request % sizeof(link->staged);
            buffer = link->batch;
        }
#endif
        if (link->read_size >= sizeof(link->staged))
            flags |= USB_SHORT_TRANSFER_OK;
        for (;;) {
#ifdef I30_FIELD_ACCEL_DETAIL
            I30FieldDiag *diag = link->stage == USB_STAGE_VIDEO ? &link->diag : 0;
            I30_STAGE_BEGIN(rx_tick, diag);
#endif
            length = finish(link, link->api->bulk_transfer(link->input, 0, 0, flags, request,
                                                          buffer, 0), request, 1,
                            USB_TRANSFER_BULK_IN);
#ifdef I30_FIELD_ACCEL_DETAIL
            I30_STAGE_END(rx_tick, diag, rx_ms);
            I30_FIELD_COUNT(diag, stages.rx_calls, 1);
            I30_FIELD_COUNT(diag, stages.rx_bytes, length > 0 ? (unsigned)length : 0U);
#endif
#ifdef I30_NATIVE_TLS
            if (length == 0 && link->stage != USB_STAGE_VERSION) {
                if (link->poll && !link->poll(link->poll_context))
                    break;
                Sleep(1); /* A successful zero-length USB packet carries no stream data. */
                if (!transfer_allowed(link)) {
                    report_deadline(link, USB_TRANSFER_BULK_IN);
                    break;
                }
                continue;
            }
            if (length > 0 && link->resident)
                link->start = GetTickCount();
#endif
            break;
        }
        if (length <= 0)
            return -1;
#ifdef I30_VIDEO_BATCH_READ
        if (buffer == link->batch) {
            for (i = 0; i < (unsigned)length; ++i)
                data[i] = buffer[i];
            return length;
        }
#endif
        link->offset = 0;
        link->used = (unsigned)length;
    }
    count = link->used - link->offset;
    if (count > capacity)
        count = capacity;
    for (i = 0; i < count; ++i)
        data[i] = link->staged[link->offset + i];
    link->offset += count;
    return (int)count;
}

/* The minimum version frame is one bounded bulk read. Only trailing options,
 * when present, use an exact transfer so no partial frame remains staged. */
static void set_read_size(void *opaque, unsigned size)
{
    UsbLink *link = opaque;
    if (size && size <= sizeof(link->staged))
        link->read_size = size;
}

#ifdef I30_NATIVE_TLS
static void start_video(void *opaque)
{
    UsbLink *link = opaque;
    signal_status(I30_AA_MEDIA);
    link->video = session_event(I30_AA_VIDEO_ACTIVE);
    link->resident = link->video != 0;
    /* The resident projection gets an idle deadline. Manual tests remain bounded. */
    link->start = GetTickCount();
    link->timeout = USB_VIDEO_MS;
    link->stage = USB_STAGE_VIDEO;
#ifdef I30_VIDEO_BATCH_READ
    if (!link->batch)
        link->batch = LocalAlloc(0, USB_BATCH_BYTES);
#endif
#ifdef I30_LOCAL_MTLS_TEST
    OutputDebugStringW(L"i30 CE USB video deadline started for the local mTLS diagnostic.\r\n");
#endif
#if I30_AA_DIAGNOSTICS
    OutputDebugStringW(L"I30_AA_DIAG event=video_wait_started\r\n");
    aa_diag_number(L"I30_AA_DIAG guest_tick=", GetTickCount());
    aa_diag_number(L"I30_AA_DIAG video_deadline_ms=", link->timeout);
#endif
}

static void video_presented(void *opaque)
{
    UsbLink *link = opaque;
    if (link->video)
        SetEvent(link->video);
#if I30_AA_DIAGNOSTICS
    OutputDebugStringW(L"I30_AA_DIAG event=video_presented_signal\r\n");
    aa_diag_number(L"I30_AA_DIAG guest_tick=", GetTickCount());
#endif
}

static void poll_read(void *opaque, I30ReadPoll poll, void *context)
{
    UsbLink *link = opaque;
    link->poll = poll;
    link->poll_context = context;
}

static int write_tls(void *opaque, const uint8_t *data, unsigned size)
{
    UsbLink *link = opaque;
    uint8_t packet[512];
    unsigned sent = 0;
    while (sent < size && transfer_allowed(link)) {
        unsigned count = size - sent;
        if (count > sizeof(packet))
            count = sizeof(packet);
        for (unsigned i = 0; i < count; ++i)
            packet[i] = data[sent + i];
        if (link->out_pending)
            SetEvent(link->out_pending);
#if I30_AA_DIAGNOSTICS
        aa_diag_number(L"I30_AA_DIAG usb_tls_out_submit_tick=", GetTickCount());
#endif
        CE_HANDLE transfer = link->api->bulk_transfer(link->output, 0, 0, USB_NO_WAIT,
                                                     count, packet, 0);
#if I30_AA_DIAGNOSTICS
        aa_diag_number(L"I30_AA_DIAG usb_tls_out_submitted_tick=", GetTickCount());
#endif
        int written = finish(link, transfer, count, 0, USB_TRANSFER_BULK_OUT);
        if (link->out_progress)
            SetEvent(link->out_progress);
        if (link->out_pending)
            EventModify(link->out_pending, 2U);
        if (written != (int)count)
            return -1;
        sent += count;
    }
    if (sent < size)
        report_deadline(link, USB_TRANSFER_BULK_OUT);
    return (int)sent;
}
#endif

static int accessory_product(uint32_t product)
{
    /* AOAv2 0x2d02/0x2d03 are audio-only and have no accessory data interface.
     * Accept only the four PIDs that officially expose accessory bulk endpoints. */
    return product == I30_AOA_DATA || product == I30_AOA_ADB_DATA ||
           product == I30_AOA_DATA_AUDIO || product == I30_AOA_DATA_AUDIO_ADB;
}

static int bulk_pair(const UsbInterface *interface, const uint8_t **input, const uint8_t **output)
{
    const uint8_t *in = 0, *out = 0;
    unsigned i, count;
    if (!interface || interface->size != sizeof(*interface) || interface->descriptor[0] != 9U ||
        interface->descriptor[1] != 4U || interface->descriptor[3] != 0U ||
        interface->descriptor[5] != USB_VENDOR_CLASS ||
        interface->descriptor[6] == USB_ADB_SUBCLASS)
        return 0;
    count = interface->descriptor[4];
    if (!count || count > USB_ENDPOINT_COUNT_MAX || !interface->endpoints)
        return 0;
    for (i = 0; i < count; ++i) {
        const UsbEndpoint *endpoint = &interface->endpoints[i];
        const uint8_t *desc = endpoint->descriptor;
        if (endpoint->size != sizeof(*endpoint) || desc[0] != 7U || desc[1] != 5U ||
            (desc[2] & 0x70U) || !(desc[2] & 0x0fU) || !le16(desc + 4))
            return 0;
        if ((desc[3] & 3U) != USB_BULK)
            continue;
        if (desc[2] & USB_IN) {
            if (in)
                return 0;
            in = desc;
        } else {
            if (out)
                return 0;
            out = desc;
        }
    }
    if (!in || !out)
        return 0;
    *input = in;
    *output = out;
    return 1;
}

static int interface_owned(const UsbDevice *info, const UsbInterface *interface)
{
    const UsbConfig *config = info->active;
    unsigned i;
    if (!config || config->size != sizeof(*config) || !config->interfaces ||
        !config->interface_count || config->interface_count > USB_INTERFACE_COUNT_MAX)
        return 0;
    for (i = 0; i < config->interface_count; ++i)
        if (&config->interfaces[i] == interface)
            return 1;
    return 0;
}

static const UsbInterface *accessory_interface(const UsbDevice *info)
{
    const UsbConfig *config = info->active;
    const UsbInterface *best = 0;
    const uint8_t *input, *output;
    unsigned i;
    if (!config || config->size != sizeof(*config) || !config->interfaces ||
        !config->interface_count || config->interface_count > USB_INTERFACE_COUNT_MAX)
        return 0;
    for (i = 0; i < config->interface_count; ++i) {
        const UsbInterface *candidate = &config->interfaces[i];
        if (candidate->size != sizeof(*candidate) || !bulk_pair(candidate, &input, &output))
            continue;
        /* AOA+ADB puts the accessory data interface before the ADB interface. */
        if (!best || candidate->descriptor[2] < best->descriptor[2])
            best = candidate;
    }
    return best;
}

static int negotiate(UsbLink *link, CE_HANDLE device, const UsbInterface *interface, int *accepted)
{
    const uint8_t *input = 0, *output = 0;
    uint16_t minor = 0;
    int success = 0;
    I30Link wire = {link, read_link, write_link, 0, set_read_size};
    if (!bulk_pair(interface, &input, &output))
        return 0;
    link->input = link->api->open_pipe(device, input);
    if (link->input) {
        link->output = link->api->open_pipe(device, output);
        if (link->output) {
            /* USBD owns attachment and removal separately from the AAP session result. */
            *accepted = 1;
            success = i30_aa_negotiate_version(&wire, &minor) == I30_WIRE_OK;
            link->read_size = sizeof(link->staged);
#ifdef I30_NATIVE_TLS
            if (success) {
                signal_status(I30_AA_VERSION);
                link->start = GetTickCount();
                link->timeout = USB_TLS_MS;
                link->stage = USB_STAGE_TLS;
                link->video = 0;
                wire.write = write_tls;
                wire.poll_read = poll_read;
                struct I30FieldDiag *diag = 0;
#ifdef I30_FIELD_DIAGNOSTICS
                diag = &link->diag;
#endif
                enum I30AuthResult result = i30_ce_authenticate(&wire, start_video, video_presented, diag);
#ifdef I30_VIDEO_BATCH_READ
                if (link->batch)
                    LocalFree(link->batch);
                link->batch = 0;
#endif
                USB_FIELD(link, "usb_auth_end", result, link->stage);
#if I30_AA_DIAGNOSTICS
                OutputDebugStringW(L"I30_AA_DIAG event=authentication_session_returned\r\n");
                aa_diag_number(L"I30_AA_DIAG guest_tick=", GetTickCount());
                aa_diag_number(L"I30_AA_DIAG auth_result=", (unsigned)result);
#endif
                if (result == I30_AUTH_CONFIG)
                    signal_status(I30_AA_AUTH_REQUIRED);
                else if (result == I30_AUTH_PHONE_REFUSED)
                    signal_status(I30_AA_APPROVAL);
                else if (result == I30_AUTH_FAILED)
                    signal_status(I30_AA_AUTH_FAILED);
                else if (result == I30_AUTH_MEDIA_FAILED ||
                         (link->video && running(link->video)))
                    signal_status(I30_AA_MEDIA_FAILED);
                if (link->video) {
#if I30_AA_DIAGNOSTICS
                    aa_diag_number(L"I30_AA_DIAG video_active_before_reset=", running(link->video));
#endif
                    EventModify(link->video, 2U); /* EVENT_RESET */
                    CloseHandle(link->video);
                }
            }
#endif
#if I30_AA_DIAGNOSTICS
            OutputDebugStringW(L"I30_AA_DIAG event=usb_accessory_close_output_pipe\r\n");
#endif
            int closed = link->api->close_pipe(link->output);
            if (!closed)
                USB_FIELD(link, "usb_pipe_close_failed", USB_TRANSFER_BULK_OUT, link->stage);
            success = closed && success;
        } else {
            USB_FIELD(link, "usb_pipe_open_failed", USB_TRANSFER_BULK_OUT, link->stage);
        }
        int closed = link->api->close_pipe(link->input);
        if (!closed)
            USB_FIELD(link, "usb_pipe_close_failed", USB_TRANSFER_BULK_IN, link->stage);
        success = closed && success;
    } else {
        USB_FIELD(link, "usb_pipe_open_failed", USB_TRANSFER_BULK_IN, link->stage);
    }
    return success;
}

static int no_storage(const UsbDevice *info)
{
    const UsbConfig *config = info->active;
    unsigned i;
    if (info->descriptor[4] == USB_MASS_STORAGE || !config ||
        config->size != sizeof(*config) || !config->interfaces ||
        !config->interface_count || config->interface_count > USB_INTERFACE_COUNT_MAX)
        return 0;
    for (i = 0; i < config->interface_count; ++i)
        if (config->interfaces[i].size != sizeof(UsbInterface) ||
            config->interfaces[i].descriptor[5] == USB_MASS_STORAGE)
            return 0;
    return 1;
}

int USBDeviceAttach(CE_HANDLE device, const UsbFunctions *api, const UsbInterface *interface,
                    const CE_WCHAR *driver, int *accepted, const CeUsbDriverSettings *settings, uint32_t unused)
{
    const UsbDevice *info;
    uint32_t vendor, product;
    UsbLink link = {0};
    (void)driver;
    (void)settings;
    (void)unused;
    if (!accepted)
        return 0;
    *accepted = 0;
    if (!device || !api || api->size != 0xacU || !api->device_info || !api->vendor_transfer ||
        !api->open_pipe || !api->close_pipe || !api->bulk_transfer || !api->complete ||
        !api->status || !api->close_transfer)
        return 0;
    info = api->device_info(device);
    if (!info || info->size != sizeof(*info) || info->descriptor[0] != 18U || info->descriptor[1] != 1U)
        return 0;
    vendor = le16(info->descriptor + 8);
    product = le16(info->descriptor + 10);
    link.stop = session_event(I30_AA_GATE);
    if (!link.stop)
        return 0;
    link.api = api;
    link.start = GetTickCount();
    link.timeout = USB_VERSION_MS;
    link.stage = USB_STAGE_VERSION;
    link.out_pending = link.out_progress = 0;
    link.read_size = I30_VERSION_FRAME_MIN;
    link.offset = link.used = 0;
    link.set_read_size = 0;
#if I30_AA_DIAGNOSTICS
    link.diag_transfer_count[USB_TRANSFER_CONTROL] = 0;
    link.diag_transfer_count[USB_TRANSFER_BULK_IN] = 0;
    link.diag_transfer_count[USB_TRANSFER_BULK_OUT] = 0;
#endif
#ifdef I30_NATIVE_TLS
    link.poll = 0;
    link.resident = 0;
#endif
    if (running(link.stop) && vendor == I30_SAMSUNG && product == I30_SAMSUNG_MTP &&
        !interface && no_storage(info)) {
        *accepted = start_accessory(&link, device);
    } else if (running(link.stop) && vendor == I30_GOOGLE && accessory_product(product) &&
               interface && interface_owned(info, interface)) {
        const UsbInterface *data = accessory_interface(info);
        if (data) {
#ifdef I30_FIELD_DIAGNOSTICS
            i30_field_open(&link.diag);
            USB_FIELD(&link, "usb_accessory_open", 0, 0);
#endif
            link.out_pending = session_event(I30_AA_OUT_PENDING);
            link.out_progress = open_session_event(I30_AA_OUT_PROGRESS, 0);
#if I30_AA_DIAGNOSTICS
            aa_diag_number(L"I30_AA_DIAG usb_accessory_attach_tick=", GetTickCount());
#endif
            signal_status(I30_AA_SWITCH);
            int success = negotiate(&link, device, data, accepted);
            USB_FIELD(&link, "usb_accessory_end", success, link.stage);
#ifdef I30_FIELD_DIAGNOSTICS
            i30_field_close(&link.diag);
#endif
            signal_status(success ? I30_AA_READY : I30_AA_FAILURE);
            if (link.out_progress)
                CloseHandle(link.out_progress);
            if (link.out_pending)
                CloseHandle(link.out_pending);
        }
    }
#if I30_AA_DIAGNOSTICS
    OutputDebugStringW(L"I30_AA_DIAG event=usb_device_attach_return\r\n");
    aa_diag_number(L"I30_AA_DIAG guest_tick=", GetTickCount());
    aa_diag_number(L"I30_AA_DIAG accepted=", *accepted != 0);
    aa_diag_number(L"I30_AA_DIAG stage=", link.stage);
#endif
    CloseHandle(link.stop);
    return *accepted;
}
