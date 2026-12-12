#include "ce_aa_projection.h"
#include "ce_aa_usb.h"

#include "ce_aa_video.h"
#include "ce_aa_native_win.h"
#include "ce_aa_field_diag.h"
#ifdef I30_FIELD_DIAGNOSTICS
#define FIELD_EVENT(video, name, a, b) i30_field_event((video)->diag, name, a, b)
#else
#define FIELD_EVENT(video, name, a, b) ((void)0)
#endif
#ifdef I30_CE_DDRAW_OUTPUT
#include "ce_aa_ddraw.h"
int32_t SendMessageW(CE_HANDLE, uint32_t, uint32_t, int32_t);
#endif
#ifdef I30_CE_WAVE_NATIVE
#include "ce_wave.h"
#endif
#ifdef I30_UI_CONFIG_EXPERIMENT
#include "ce_aa_uiconfig.h"
#endif

CE_HANDLE GetForegroundWindow(void);
CE_HANDLE GetDC(CE_HANDLE);
CE_HANDLE GetDCEx(CE_HANDLE, CE_HANDLE, uint32_t);
int GetClipBox(CE_HANDLE, CeRect *);
int ReleaseDC(CE_HANDLE, CE_HANDLE);
void *LocalAlloc(uint32_t, uint32_t);
uint32_t GetFileAttributesW(const CE_WCHAR *);
void *LocalFree(void *);
int32_t SendMessageTimeout(CE_HANDLE, unsigned, uint32_t, int32_t, unsigned, unsigned, uint32_t *);

#ifndef I30_VIRTUAL_LCD_BENCH
static CE_HANDLE render_pending = (CE_HANDLE)-1;

static int automatic_render_pending(void)
{
    if (render_pending == (CE_HANDLE)-1)
        render_pending = CreateEventW(0, 1, 0, I30_AA_RENDER_PENDING);
    return render_pending && render_pending != (CE_HANDLE)-1 &&
           WaitForSingleObject(render_pending, 0) == 0U;
}
#endif

enum { VIDEO_CHANNEL = I30_PROJECTION_VIDEO_CHANNEL, CONTROL = 4, H264_BASELINE = 3 };
enum { OPEN = 7, CLOSE = 9, PING = 11, GOODBYE = 15, AUDIO_FOCUS_REQUEST = 18 };
enum { DATA = 0, CODEC = 1, SETUP = 0x8000, START = 0x8001, STOP = 0x8002, FOCUS = 0x8007 };
#ifdef I30_UI_CONFIG_EXPERIMENT
/* 0x8009 is HU->phone; a phone sending it here is ignored, never fatal. */
enum { UPDATE_UI_CONFIG_REQUEST = 0x8009, UPDATE_UI_CONFIG_REPLY = 0x800A };
#endif
enum { PROJECTED = 1, NATIVE = 2, PROJECTED_NO_INPUT = 4 };
enum VideoState { ADVERTISED, OPENED, CONFIGURED, STREAMING };
enum { INPUT_CHANNEL = I30_PROJECTION_INPUT_CHANNEL, INPUT_REPORT = 0x8001, KEY_BINDING = 0x8002,
       KEY_BINDING_RESPONSE = 0x8003, INPUT_FEEDBACK = 0x8004 };
#ifdef I30_PROJECTION_NIGHT_SENSOR
enum { SENSOR_CHANNEL = I30_PROJECTION_SENSOR_CHANNEL, SENSOR_START = 0x8001,
       SENSOR_STARTED = 0x8002, SENSOR_EVENT = 0x8003 };
typedef struct CeLocalTime {
    uint16_t year, month, day_of_week, day, hour, minute, second, milliseconds;
} CeLocalTime;
void GetLocalTime(CeLocalTime *time);
#endif

#ifndef I30_AA_DIAGNOSTICS
#define I30_AA_DIAGNOSTICS 0
#endif

typedef struct Projection {
    const I30SecureChannel *wire;
    CE_HANDLE window;
    CE_HANDLE video_stopped;
    I30Video *decoder;
#ifdef I30_RUNTIME_ACCELERATION
    enum I30Acceleration acceleration;
#endif
#ifdef I30_FIELD_DIAGNOSTICS
    I30FieldDiag *diag;
    unsigned diag_presented;
#endif
#ifdef I30_CE_DDRAW_OUTPUT
    uint8_t *ddraw_frame;
    unsigned ddraw_capacity;
    int ddraw_attempted, ddraw_disabled;
#endif
    enum VideoState state;
    uint32_t session;
    unsigned requested_focus, granted_focus;
    int stock_focus_pending;
    int rendered;
    int input, input_open, input_bound, touch_enabled, pointer_down;
#ifdef I30_CE_WAVE_NATIVE
    int playback, usb_audio, audio_focused;
    enum VideoState audio_state;
    uint32_t audio_session;
    I30Playback *audio_output;
    unsigned audio_used;
    uint8_t *audio_block;
#if I30_AA_DIAGNOSTICS
    int first_audio_queued;
#endif
#endif
#ifdef I30_PROJECTION_NIGHT_SENSOR
    int sensor_open, sensor_subscribed, night_mode;
    uint32_t next_night_sample;
#endif
#ifdef I30_CE_WAVE_CAPTURE
    int microphone, mic_active, mic_pending;
    enum VideoState mic_state;
    uint32_t mic_session;
    uint64_t mic_stamp;
    I30Capture *mic_input;
#endif
    unsigned x, y, touch_timeouts, frames_presented;
#if I30_AA_DIAGNOSTICS
    unsigned diag_messages;
#endif
    uint32_t next_poll, last_tick;
    uint64_t touch_time;
#ifdef I30_UI_CONFIG_EXPERIMENT
    int ui_config_requested;
    I30UiConfig ui_config_reply;
#endif
} Projection;

#if I30_AA_DIAGNOSTICS
static void debug_number(const CE_WCHAR *label, uint32_t value)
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

static void report_projection_message(Projection *video, unsigned channel, unsigned flags,
                                      unsigned code, unsigned length)
{
    unsigned sequence = ++video->diag_messages;
    if (channel == VIDEO_CHANNEL && (code == DATA || code == CODEC) &&
        sequence > 4U && sequence % 30U != 0U)
        return;
    OutputDebugStringW(L"I30_AA_DIAG event=projection_message\r\n");
    debug_number(L"I30_AA_DIAG guest_tick=", GetTickCount());
    debug_number(L"I30_AA_DIAG message_seq=", sequence);
    debug_number(L"I30_AA_DIAG channel=", channel);
    debug_number(L"I30_AA_DIAG flags=", flags);
    debug_number(L"I30_AA_DIAG message_id=", code);
    debug_number(L"I30_AA_DIAG message_len=", length);
}
#endif

static void report_rejected_message(unsigned channel, unsigned flags, unsigned code)
{
    static const char hex[] = "0123456789abcdef";
    CE_WCHAR line[] = L"i30 CE projection rejected AAP channel 00 flags 0 id 0000.\r\n";
    line[39] = hex[(channel >> 4) & 15U];
    line[40] = hex[channel & 15U];
    line[48] = hex[flags & 15U];
    for (unsigned i = 0; i < 4; ++i)
        line[53 + i] = hex[(code >> (12U - 4U * i)) & 15U];
    OutputDebugStringW(line);
#if I30_AA_DIAGNOSTICS
    OutputDebugStringW(L"I30_AA_DIAG event=projection_rejected\r\n");
    debug_number(L"I30_AA_DIAG guest_tick=", GetTickCount());
    debug_number(L"I30_AA_DIAG channel=", channel);
    debug_number(L"I30_AA_DIAG flags=", flags);
    debug_number(L"I30_AA_DIAG message_id=", code);
#endif
}

CE_HANDLE i30_projection_surface(void)
{
#ifdef I30_VIRTUAL_LCD_BENCH
    /* The isolated virtual-phone image owns the LCD for this test. */
    return (CE_HANDLE)1;
#else
    CE_HANDLE window = FindWindowW(I30_NAVIGATION_PROJECTION_CLASS, 0);
    if (window) {
        CeRect rect;
        return (IsWindowVisible(window) || automatic_render_pending()) && i30_stock_display_safe() &&
               i30_projection_above_map(window, GetWindow(window, CE_GW_OWNER)) &&
               GetClientRect(window, &rect) && rect.right - rect.left == I30_VIDEO_WIDTH &&
               rect.bottom - rect.top == I30_VIDEO_HEIGHT ? window : 0;
    }
    window = FindWindowW(L"I30.GD13MY.VideoSurface.1", 0);
    if (!window)
        window = FindWindowW(0, I30_PROJECTION_WINDOW_TITLE);
    return window && window == GetForegroundWindow() ? window : 0;
#endif
}

CE_HANDLE i30_projection_target(void)
{
#ifndef I30_VIRTUAL_LCD_BENCH
    CE_HANDLE window = FindWindowW(I30_NAVIGATION_PROJECTION_CLASS, 0);
    if (window)
        return GetWindow(window, CE_GW_OWNER) ? window : 0;
#endif
    return i30_projection_surface();
}

int i30_projection_has_input(CE_HANDLE window)
{
#ifdef I30_VIRTUAL_LCD_BENCH
    (void)window;
    return 0;
#else
    return window && window == FindWindowW(I30_NAVIGATION_PROJECTION_CLASS, 0);
#endif
}

static int take_varint(const uint8_t **bytes, unsigned *size, uint32_t *value)
{
    *value = 0;
    for (unsigned shift = 0; shift < 32U && *size; shift += 7) {
        uint32_t byte = **bytes;
        ++*bytes;
        --*size;
        if (shift == 28U && byte > 15U)
            return 0;
        *value |= (byte & 127U) << shift;
        if (!(byte & 128U))
            return 1;
    }
    return 0;
}

static int fields(const uint8_t *bytes, unsigned size, uint32_t *field1, uint32_t *field2)
{
    unsigned seen = 0;
    while (size) {
        uint32_t tag, value;
        if (!take_varint(&bytes, &size, &tag) || tag < 8U)
            return -1;
        switch (tag & 7U) {
        case 0:
            if (!take_varint(&bytes, &size, &value))
                return -1;
            if (tag == 8U) {
                *field1 = value;
                seen |= 1U;
            } else if (tag == 16U) {
                *field2 = value;
                seen |= 2U;
            }
            break;
        case 1:
            if (size < 8)
                return -1;
            size -= 8;
            bytes += 8;
            break;
        case 2:
            if (!take_varint(&bytes, &size, &value) || value > size)
                return -1;
            size -= value;
            bytes += value;
            break;
        case 5:
            if (size < 4)
                return -1;
            size -= 4;
            bytes += 4;
            break;
        default:
            return -1;
        }
    }
    return (int)seen;
}

#ifdef I30_CE_DDRAW_OUTPUT
static void yield_ddraw(Projection *video)
{
    if (video->ddraw_attempted) {
        uint32_t ignored;
        SendMessageTimeout(video->window, I30_DDRAW_YIELD_MESSAGE, 0, 0, 0, 100, &ignored);
        video->ddraw_attempted = 0;
    }
}

static void free_ddraw_frame(Projection *video)
{
    if (video->ddraw_frame)
        LocalFree(video->ddraw_frame);
    video->ddraw_frame = 0;
    video->ddraw_capacity = 0;
}
#endif

static void reset_video(Projection *video)
{
#ifdef I30_CE_DDRAW_OUTPUT
    yield_ddraw(video);
    free_ddraw_frame(video);
#ifndef I30_RUNTIME_ACCELERATION
    video->ddraw_disabled = 0;
#endif
#endif
    i30_video_close(video->decoder);
    video->decoder = 0;
    video->requested_focus = 0;
    video->granted_focus = NATIVE;
}

static void stop_video(Projection *video)
{
    const int streaming = video->state == STREAMING;
    /* STOP after yielding to a stock screen closes the decoder. Keep the
     * phone's projected focus request so it can receive the return grant. */
    const unsigned resume_focus = streaming && video->granted_focus == NATIVE &&
        i30_projection_surface() != video->window ? video->requested_focus : 0;
    if (streaming && video->rendered && video->video_stopped)
        SetEvent(video->video_stopped);
    reset_video(video);
    if (streaming) {
        video->state = CONFIGURED;
        video->requested_focus = resume_focus;
    }
}

static CE_HANDLE begin_paint(void *window)
{
#ifdef I30_VIRTUAL_LCD_BENCH
    (void)window;
    return GetDC(0);
#else
    if (i30_projection_surface() != window)
        return 0;
    if (window != FindWindowW(I30_NAVIGATION_PROJECTION_CLASS, 0))
        return GetDC(window);
    if (!IsWindowVisible(window)) {
        uint32_t visible = 0;
        /* The first decoded picture may be the only frame of a static screen. */
        if (!SendMessageTimeout(window, I30_FIRST_PICTURE_MESSAGE, 0, 0, 0, 100, &visible) || !visible ||
            i30_projection_surface() != window)
            return 0;
    }
    enum { DCX_CACHE = 2, DCX_CLIPSIBLINGS = 0x10, NULLREGION = 1 };
    CE_HANDLE dc = GetDCEx(window, 0, DCX_CACHE | DCX_CLIPSIBLINGS);
    CeRect visible;
    if (dc && (GetClipBox(dc, &visible) <= NULLREGION || !i30_stock_display_safe())) {
        ReleaseDC(window, dc);
        return 0;
    }
    return dc;
#endif
}

static void end_paint(void *window, CE_HANDLE dc)
{
#ifdef I30_VIRTUAL_LCD_BENCH
    (void)window;
    ReleaseDC(0, dc);
#else
    ReleaseDC(window, dc);
#endif
}

#ifdef I30_CE_DDRAW_OUTPUT
static CE_HANDLE begin_ddraw_fallback(void *context)
{
    return begin_paint(((Projection *)context)->window);
}

static void end_ddraw_fallback(void *context, CE_HANDLE dc)
{
    end_paint(((Projection *)context)->window, dc);
}

static int present_ddraw(void *context, const I30VideoGeometry *geometry, const uint8_t *pixels,
                         unsigned tag)
{
    Projection *video = context;
#ifdef I30_RUNTIME_ACCELERATION
    if (video->acceleration != I30_ACCEL_DDRAW &&
        !(video->acceleration == I30_ACCEL_DSP && tag == I30_DDRAW_UYVY_TAG))
        return 0;
#endif
    const CE_HANDLE window = video->window;
    const unsigned size = i30_ddraw_packet_pixels(geometry, tag);
    if (video->ddraw_disabled || !size || window != FindWindowW(I30_NAVIGATION_PROJECTION_CLASS, 0) ||
        i30_projection_surface() != window) {
        yield_ddraw(video);
        return 0;
    }
    if (!video->ddraw_frame) {
        /* The GDI candidate ships the provider disabled. Avoid first-frame staging
         * when there is no DLL for the projection window to load. */
        uint32_t attributes = GetFileAttributesW(I30_DDRAW_PROVIDER_PATH);
        if (attributes == UINT32_MAX || (attributes & 0x10U)) {
            I30_FIELD_COUNT(video->diag, dd_unavailable, 1);
            video->ddraw_disabled = 1;
            return 0;
        }
    }
    if (!IsWindowVisible(window)) {
        uint32_t visible = 0;
        if (!SendMessageTimeout(window, I30_FIRST_PICTURE_MESSAGE, 0, 0, 0, 100, &visible) || !visible)
            return 0;
    }
    const unsigned packet_size = sizeof(*geometry) + size;
    if (packet_size > video->ddraw_capacity) {
        uint8_t *larger = LocalAlloc(0, packet_size);
        if (!larger) {
            yield_ddraw(video);
            return 0;
        }
        free_ddraw_frame(video);
        video->ddraw_frame = larger;
        video->ddraw_capacity = packet_size;
    }
    I30_STAGE_BEGIN(dd_copy_tick, video->diag);
    __builtin_memcpy(video->ddraw_frame, geometry, sizeof(*geometry));
    __builtin_memcpy(video->ddraw_frame + sizeof(*geometry), pixels, size);
    const I30DdrawCopy copy = {tag, packet_size, video->ddraw_frame};
    I30_STAGE_END(dd_copy_tick, video->diag, dd_copy_ms);
    I30_FIELD_COUNT(video->diag, dd_attempts, 1);
    I30_STAGE_BEGIN(dd_send_tick, video->diag);
    const int result = SendMessageW(window, I30_DDRAW_COPY_MESSAGE, 0, (int32_t)(uintptr_t)&copy);
    I30_STAGE_END(dd_send_tick, video->diag, dd_send_ms);
    I30_FIELD_COUNT(video->diag, dd_presented, result == 1);
    I30_FIELD_COUNT(video->diag, dd_unavailable, result == -1);
    if (result != 1)
        yield_ddraw(video);
    video->ddraw_attempted = result == 1;
    video->ddraw_disabled = result == -1;
    if (video->ddraw_disabled)
        free_ddraw_frame(video);
    return result == 1;
}

static int present_i420(void *context, const I30VideoGeometry *geometry, const uint8_t *pixels)
{
    return present_ddraw(context, geometry, pixels, I30_DDRAW_FRAME_TAG);
}

#ifdef I30_CE_DSP_VIDEO
static int present_uyvy(void *context, const I30VideoGeometry *geometry, const uint8_t *pixels)
{
    return present_ddraw(context, geometry, pixels, I30_DDRAW_UYVY_TAG);
}
#endif
#endif

static int update_focus(const I30SecureChannel *wire, Projection *video, unsigned unsolicited)
{
    if (!video->requested_focus)
        return 1;
    unsigned focus = i30_projection_surface() == video->window ? video->requested_focus : NATIVE;
    if (unsolicited && focus == video->granted_focus)
        return 1;
    const uint8_t reply[] = {0x80, 8, 8, (uint8_t)focus, 16, (uint8_t)unsolicited};
    /* The owner hides its overlay independently on stock priority changes.
     * Notify the phone before synchronously contacting that same UI thread. */
    int sent = wire->send(wire->context, VIDEO_CHANNEL, 0, reply, sizeof(reply));
#ifdef I30_CE_DDRAW_OUTPUT
    if (focus == NATIVE)
        yield_ddraw(video);
#endif
    if (!sent)
        return 0;
    if (unsolicited) {
        OutputDebugStringW(focus == NATIVE ? L"i30 CE projection yielded to the stock display.\r\n" :
                                             L"i30 CE projection resumed on its authorized surface.\r\n");
    }
    if (video->granted_focus != focus)
        FIELD_EVENT(video, "video_focus", focus, unsolicited);
    video->granted_focus = focus;
    return 1;
}

static int offer_stock_focus(Projection *video)
{
    if (!video->stock_focus_pending || video->state != CONFIGURED ||
        i30_projection_surface() != video->window)
        return 1;
#ifdef I30_CE_WAVE_NATIVE
    if (video->usb_audio && video->playback && video->audio_state < CONFIGURED)
        return 1;
#endif
    video->stock_focus_pending = 0;
    video->requested_focus = PROJECTED;
    if (!update_focus(video->wire, video, 1))
        return 0;
#if I30_AA_DIAGNOSTICS
    OutputDebugStringW(L"I30_AA_DIAG event=stock_startup_video_focus_sent\r\n");
    debug_number(L"I30_AA_DIAG guest_tick=", GetTickCount());
#endif
    return 1;
}

static uint8_t *put_varint(uint8_t *out, uint64_t value)
{
    while (value >= 128U) {
        *out++ = (uint8_t)(value | 128U);
        value >>= 7;
    }
    *out++ = (uint8_t)value;
    return out;
}

static int send_touch(Projection *video, unsigned action, unsigned x, unsigned y)
{
    if (action == I30_TOUCH_DOWN ? video->pointer_down : !video->pointer_down)
        return 1;
    uint32_t now = GetTickCount(), elapsed = now - video->last_tick;
    video->last_tick = now;
    video->touch_time += elapsed ? (uint64_t)elapsed * 1000U : 1U;
    uint8_t report[32] = {INPUT_REPORT >> 8, INPUT_REPORT & 255U, 8};
    uint8_t *length = put_varint(report + 3, video->touch_time);
    *length++ = 0x1a;
    uint8_t *pointer = length + 3;
    length[1] = 0x0a;
    *pointer++ = 8;
    pointer = put_varint(pointer, x);
    *pointer++ = 16;
    pointer = put_varint(pointer, y);
    *pointer++ = 24;
    *pointer++ = 0; /* Single pointer ID. */
    length[2] = (uint8_t)(pointer - (length + 3));
    *pointer++ = 16;
    *pointer++ = 0; /* Action index. */
    *pointer++ = 24;
    *pointer++ = (uint8_t)(action - I30_TOUCH_DOWN);
    *length = (uint8_t)(pointer - (length + 1));
    if (!video->wire->send(video->wire->context, INPUT_CHANNEL, 0, report, (unsigned)(pointer - report)))
        return 0;
    video->pointer_down = action != I30_TOUCH_UP;
    video->x = x;
    video->y = y;
    return 1;
}

static int touch_window(Projection *video, unsigned request, uint32_t *result)
{
    return SendMessageTimeout(video->window, I30_TOUCH_MESSAGE, request, 0, 0, 100, result) != 0;
}

static int reset_pointer(Projection *video)
{
    if (video->touch_enabled) {
        uint32_t result;
        touch_window(video, I30_TOUCH_DISABLE, &result);
        video->touch_enabled = 0;
    }
    video->touch_timeouts = 0;
    return send_touch(video, I30_TOUCH_UP, video->x, video->y);
}

static int poll_touch(void *opaque)
{
    Projection *video = opaque;
    if (!video->input_bound)
        return 1;
    if (video->state != STREAMING || video->granted_focus != PROJECTED)
        return reset_pointer(video);
    uint32_t now = GetTickCount(), sample;
    if ((int32_t)(now - video->next_poll) < 0)
        return 1;
    video->next_poll = now + 20U;
    if (!video->touch_enabled) {
        video->touch_enabled = touch_window(video, I30_TOUCH_ENABLE, &sample) && sample;
        if (!video->touch_enabled)
            return 1;
    }
    for (unsigned i = 0; i < 4; ++i) {
        if (!touch_window(video, I30_TOUCH_READ, &sample)) {
            /* A busy OEM UI thread can miss one poll during a legitimate hold. */
            if (++video->touch_timeouts == 3 || i30_projection_surface() != video->window)
                return reset_pointer(video);
            break;
        }
        video->touch_timeouts = 0;
        if (sample == I30_TOUCH_EMPTY)
            break;
        if (sample == I30_TOUCH_RESET) {
            if (!send_touch(video, I30_TOUCH_UP, video->x, video->y))
                return 0;
            continue;
        }
        unsigned action = I30_TOUCH_ACTION(sample), x = I30_TOUCH_X(sample), y = I30_TOUCH_Y(sample);
        if (action >= I30_TOUCH_DOWN && action <= I30_TOUCH_MOVE && x < I30_VIDEO_WIDTH && y < I30_VIDEO_HEIGHT &&
            !send_touch(video, action, x, y))
            return 0;
    }
    return 1;
}

static int input_message(Projection *video, unsigned flags, unsigned code, const uint8_t *message, unsigned length)
{
    const I30SecureChannel *wire = video->wire;
    if (flags == CONTROL) {
        if (code == CLOSE) {
            int released = reset_pointer(video);
            video->input_open = video->input_bound = 0;
            return released;
        }
        uint32_t priority = 0, service = 0;
        if (code != OPEN || video->input_open || fields(message + 2, length - 2, &priority, &service) != 3 ||
            service != INPUT_CHANNEL)
            return 0;
        const uint8_t accepted[] = {0, 8, 8, 0};
        video->input_open = 1;
        return wire->send(wire->context, INPUT_CHANNEL, CONTROL, accepted, sizeof(accepted));
    }
    if (flags || !video->input_open)
        return 0;
    if (code == INPUT_FEEDBACK)
        return 1;
    if (code != KEY_BINDING || !reset_pointer(video))
        return 0;
    video->input_bound = length == 2 || (length == 4 && message[2] == 0x0a && !message[3]);
    video->next_poll = GetTickCount();
    uint8_t reply[13] = {KEY_BINDING_RESPONSE >> 8, KEY_BINDING_RESPONSE & 255U, 8};
    /* No hardware keys are advertised. Reply STATUS_KEYCODE_NOT_BOUND to nonempty requests. */
    uint8_t *end = put_varint(reply + 3, video->input_bound ? 0 : (uint64_t)-18);
    return wire->send(wire->context, INPUT_CHANNEL, 0, reply, (unsigned)(end - reply));
}

#ifdef I30_PROJECTION_NIGHT_SENSOR
static int sample_night_mode(Projection *video, int initial)
{
    uint32_t now = GetTickCount();
    if (!initial && (int32_t)(now - video->next_night_sample) < 0)
        return 1;
    video->next_night_sample = now + 1000U;
    CeLocalTime time;
    GetLocalTime(&time);
    /* This display mode uses the local clock from 18:00 to 06:00. */
    int night = time.hour >= 18U || time.hour < 6U;
    if (!initial && video->night_mode == night)
        return 1;
    video->night_mode = night;
    const uint8_t event[] = {SENSOR_EVENT >> 8, SENSOR_EVENT & 255U, 0x52, 2, 8, (uint8_t)night};
    return video->wire->send(video->wire->context, SENSOR_CHANNEL, 0, event, sizeof(event));
}

static int sensor_message(Projection *video, unsigned flags, unsigned code,
                          const uint8_t *message, unsigned length)
{
    const I30SecureChannel *wire = video->wire;
    if (flags == CONTROL) {
        if (code == CLOSE) {
            video->sensor_open = video->sensor_subscribed = 0;
            return 1;
        }
        uint32_t priority = 0, service = 0;
        if (code != OPEN || video->sensor_open ||
            fields(message + 2, length - 2, &priority, &service) != 3 || service != SENSOR_CHANNEL)
            return 0;
        const uint8_t accepted[] = {0, 8, 8, 0};
        video->sensor_open = 1;
        return wire->send(wire->context, SENSOR_CHANNEL, CONTROL, accepted, sizeof(accepted));
    }
    if (flags || !video->sensor_open || code != SENSOR_START)
        return 0;
    uint32_t type = 0, period = 0;
    const int request = fields(message + 2, length - 2, &type, &period);
    if (request < 0 || !(request & 1))
        return 0;
    uint8_t reply[13] = {SENSOR_STARTED >> 8, SENSOR_STARTED & 255U, 8};
    int supported = type == I30_PROJECTION_NIGHT_MODE;
    uint8_t *end = put_varint(reply + 3, supported ? 0 : (uint64_t)-9);
    if (!wire->send(wire->context, SENSOR_CHANNEL, 0, reply, (unsigned)(end - reply)))
        return 0;
    if (!supported)
        return 1;
    video->sensor_subscribed = 1;
    return sample_night_mode(video, 1);
}

#endif

#ifdef I30_UI_CONFIG_EXPERIMENT
static int send_ui_config_request(const I30SecureChannel *wire, Projection *video)
{
    uint8_t message[128];
    I30UiConfig config;
    unsigned size;
    i30_uiconfig_experiment_default(&config);
    size = i30_uiconfig_encode(message, sizeof(message), UPDATE_UI_CONFIG_REQUEST, &config);
    if (!size || !wire->send(wire->context, VIDEO_CHANNEL, 0, message, size))
        return 0;
    video->ui_config_requested = 1;
    OutputDebugStringW(L"i30 CE UI config update request sent.\r\n");
    return 1;
}

static void receive_ui_config_reply(Projection *video, const uint8_t *message, unsigned length)
{
    if (length < 2 || message[0] != (unsigned)(UPDATE_UI_CONFIG_REPLY >> 8) ||
        message[1] != (unsigned)(UPDATE_UI_CONFIG_REPLY & 255U) ||
        !i30_uiconfig_decode(message + 2, length - 2, &video->ui_config_reply)) {
        OutputDebugStringW(L"i30 CE UI config update reply rejected.\r\n");
        return;
    }
    OutputDebugStringW(L"i30 CE UI config update reply received.\r\n");
}
#endif

#ifdef I30_CE_WAVE_NATIVE
static int release_audio_output(Projection *video)
{
    video->audio_used = 0;
    if (video->audio_block) {
        LocalFree(video->audio_block);
        video->audio_block = 0;
    }
    if (video->audio_output) {
        MMRESULT result = i30_playback_release(video->audio_output);
        if (result != MMSYSERR_NOERROR)
            OutputDebugStringW(L"i30 CE playback close pending; retaining wave buffers.\r\n");
        FIELD_EVENT(video, "waveout_close", result, 0);
        video->audio_output = 0;
        return result == MMSYSERR_NOERROR;
    }
    return 1;
}

static void release_audio(Projection *video)
{
    video->audio_focused = 0;
    release_audio_output(video);
}

static int lose_audio_focus(Projection *video)
{
    release_audio(video);
    const uint8_t loss[] = {0, 19, 8, 3, 16, 1};
    return video->wire->send(video->wire->context, 0, 0, loss, sizeof(loss));
}

static int yield_preempted_audio(Projection *video)
{
    return !video->audio_focused || i30_projection_surface() == video->window || lose_audio_focus(video);
}

static int audio_focus(Projection *video, const uint8_t *message, unsigned length)
{
    uint32_t request = 0, ignored = 0;
    const int present = fields(message + 2, length - 2, &request, &ignored);
    if (video->usb_audio && video->playback && present > 0 && (present & 1) && request >= 1U && request <= 3U &&
        i30_projection_surface() == video->window) {
        if (!video->audio_output)
            video->audio_output = i30_playback_acquire();
        /* STOP can retain focus but return the device. Recheck the lease. */
        video->audio_focused = video->audio_output != NULL;
    } else {
        release_audio(video);
    }
    const uint8_t reply[] = {0, 19, 8, video->audio_focused ? (request == 1U ? 6U : 2U) : 3U, 16, 0};
    FIELD_EVENT(video, "aa_audio_focus", request, reply[3]);
    return video->wire->send(video->wire->context, 0, 0, reply, sizeof(reply));
}

static int audio_message(Projection *video, unsigned flags, unsigned code,
                         const uint8_t *message, unsigned length)
{
    const I30SecureChannel *wire = video->wire;
    const unsigned channel = I30_PROJECTION_AUDIO_CHANNEL;
    uint32_t one = 0, two = 0;
    if (flags == CONTROL) {
        if (code == CLOSE) {
            release_audio(video);
            video->audio_state = ADVERTISED;
            return 1;
        }
        if (code != OPEN || video->audio_state != ADVERTISED ||
            fields(message + 2, length - 2, &one, &two) != 3 || two != channel)
            return 0;
        const uint8_t accepted[] = {0, 8, 8, 0};
        video->audio_state = OPENED;
        OutputDebugStringW(L"i30 CE PCM playback channel opened.\r\n");
        return wire->send(wire->context, channel, CONTROL, accepted, sizeof(accepted));
    }
    if (flags || video->audio_state == ADVERTISED)
        return 0;
    if (code == DATA) {
        if (video->audio_state != STREAMING || length <= 10U || (length - 10U) % 4U)
            return 0;
        I30_FIELD_COUNT(video->diag, pcm_received, length - 10U);
        unsigned offset = 10U;
        while (video->audio_focused && offset < length) {
            if (!yield_preempted_audio(video))
                return 0;
            if (!video->audio_focused)
                break;
            if (!video->audio_output) {
                video->audio_output = i30_playback_acquire();
                if (!video->audio_output) {
                    if (!lose_audio_focus(video))
                        return 0;
                    break;
                }
            }
            unsigned count = length - offset;
            if (count > I30_PLAYBACK_BYTES - video->audio_used)
                count = I30_PLAYBACK_BYTES - video->audio_used;
            const uint8_t *pcm = message + offset;
            offset += count;
            if (count < I30_PLAYBACK_BYTES) {
                if (!video->audio_block) {
                    video->audio_block = LocalAlloc(0, I30_PLAYBACK_BYTES);
                    if (!video->audio_block) {
                        if (!lose_audio_focus(video))
                            return 0;
                        break;
                    }
                }
                memcpy(video->audio_block + video->audio_used, pcm, count);
                video->audio_used += count;
                if (video->audio_used < I30_PLAYBACK_BYTES)
                    continue;
                pcm = video->audio_block;
            }
            /* WaveOut copies into its retained driver-owned slot before queuing. */
            MMRESULT result = i30_playback_write(video->audio_output, pcm, I30_PLAYBACK_BYTES);
            video->audio_used = 0;
            I30_FIELD_COUNT(video->diag, pcm_queued, result == MMSYSERR_NOERROR ? I30_PLAYBACK_BYTES : 0U);
            I30_FIELD_COUNT(video->diag, pcm_busy, result == WAVERR_STILLPLAYING);
#if I30_AA_DIAGNOSTICS
            if (result == MMSYSERR_NOERROR && !video->first_audio_queued) {
                video->first_audio_queued = 1;
                OutputDebugStringW(L"I30_AA_DIAG event=first_pcm_playback_queued\r\n");
            }
#endif
            if (result != MMSYSERR_NOERROR && result != WAVERR_STILLPLAYING) {
                FIELD_EVENT(video, "waveout_error", result, 0);
                if (!lose_audio_focus(video))
                    return 0;
            }
        }
        uint8_t ack[10] = {0x80, 4, 8};
        I30_FIELD_COUNT(video->diag, pcm_unfocused, length - offset);
        uint8_t *end = put_varint(ack + 3, video->audio_session);
        *end++ = 16;
        *end++ = 1;
        return wire->send(wire->context, channel, 0, ack, (unsigned)(end - ack));
    }
    int present = fields(message + 2, length - 2, &one, &two);
    if (present < 0)
        return 0;
    if (code == SETUP && (present & 1) && one == 1U &&
        (video->audio_state == OPENED || video->audio_state == CONFIGURED)) {
        const uint8_t config[] = {0x80, 3, 8, 2, 16, 1, 26, 1, 0};
        video->audio_state = CONFIGURED;
        return wire->send(wire->context, channel, 0, config, sizeof(config));
    }
    if (code == START && present == 3 && !(one & 0x80000000U) && !two && video->audio_state == CONFIGURED) {
        video->audio_session = one;
        video->audio_state = STREAMING;
        return 1;
    }
    if (code == STOP) {
        if (video->audio_state != STREAMING)
            return 1;
        /* Retain the configured channel while returning the device and its queued PCM. */
        video->audio_state = CONFIGURED;
        return release_audio_output(video) || lose_audio_focus(video);
    }
    return 0;
}
#endif

#ifdef I30_CE_WAVE_CAPTURE
static void stop_microphone(Projection *video)
{
    video->mic_active = video->mic_pending = 0;
    if (video->mic_input) {
        MMRESULT result = i30_capture_release(video->mic_input);
        if (result != MMSYSERR_NOERROR)
            OutputDebugStringW(L"i30 CE capture close pending; retaining wave buffers.\r\n");
        FIELD_EVENT(video, "wavein_close", result, 0);
        video->mic_input = 0;
    }
}

static int pump_microphone(Projection *video)
{
    if (!video->mic_active)
        return 1;
    if (i30_projection_surface() != video->window) {
        stop_microphone(video);
        return 1;
    }
    if (video->mic_pending)
        return 1;
    uint8_t frame[10U + I30_CAPTURE_BYTES] = {0, 0};
    DWORD recorded;
    MMRESULT result = i30_capture_read(video->mic_input, frame + 10U, I30_CAPTURE_BYTES, &recorded);
    if (result != MMSYSERR_NOERROR) {
        FIELD_EVENT(video, "wavein_error", result, 0);
        stop_microphone(video);
        return 1;
    }
    if (!recorded)
        return 1;
    uint64_t stamp = (uint64_t)GetTickCount() * 1000U;
    if (stamp <= video->mic_stamp)
        stamp = video->mic_stamp + 20000U;
    video->mic_stamp = stamp;
    for (unsigned i = 0; i < 8; ++i)
        frame[9U - i] = (uint8_t)(stamp >> (i * 8U));
    video->mic_pending = 1;
    if (!video->wire->send(video->wire->context, I30_PROJECTION_MIC_CHANNEL, 0, frame, 10U + recorded))
        return 0;
    I30_FIELD_COUNT(video->diag, mic_sent, recorded);
    return 1;
}

static int microphone_message(Projection *video, unsigned flags, unsigned code,
                              const uint8_t *message, unsigned length)
{
    const I30SecureChannel *wire = video->wire;
    const unsigned channel = I30_PROJECTION_MIC_CHANNEL;
    uint32_t one = 0, two = 0;
    int present = fields(message + 2, length - 2, &one, &two);
    if (flags == CONTROL) {
        if (code == CLOSE) {
            stop_microphone(video);
            video->mic_state = ADVERTISED;
            return 1;
        }
        if (code != OPEN || present != 3 || two != channel || video->mic_state != ADVERTISED)
            return 0;
        const uint8_t accepted[] = {0, 8, 8, 0};
        video->mic_state = OPENED;
        OutputDebugStringW(L"i30 CE PCM microphone channel opened.\r\n");
        return wire->send(wire->context, channel, CONTROL, accepted, sizeof(accepted));
    }
    if (flags || present < 0 || video->mic_state == ADVERTISED)
        return 0;
    if (code == SETUP && (present & 1) && one == 1U && !video->mic_active) {
        const uint8_t config[] = {0x80, 3, 8, 2, 16, 1, 26, 1, 0};
        video->mic_state = CONFIGURED;
        return wire->send(wire->context, channel, 0, config, sizeof(config));
    }
    if (code == STOP) {
        stop_microphone(video);
        return 1;
    }
    if (code == 0x8004U) {
        if (present == 3 && one == video->mic_session && two && video->mic_pending) {
            I30_FIELD_COUNT(video->diag, mic_acks, 1);
            video->mic_pending = 0;
        }
        return 1;
    }
    if (code != 0x8005U)
        return 0;
    int accepted = 1;
    if (!one) {
        stop_microphone(video);
    } else if (!video->mic_active) {
        accepted = video->mic_state == CONFIGURED && video->rendered &&
                   i30_projection_surface() == video->window;
#ifdef I30_MIC_DIRECT_TRIAL
#ifndef I30_VIRTUAL_LCD_BENCH
#error The direct-request hypothesis is limited to a virtual receiver.
#endif
        /* Some peers appear to send OPEN followed by MIC_REQUEST without SETUP.
         * Exercise only a single, explicitly selected fixed PCM source on the bench.
         * No implicit configuration or capture on OPEN, on focus loss or on resume. */
        if (video->mic_state == OPENED && video->microphone && video->rendered &&
            video->state == STREAMING && video->granted_focus == PROJECTED &&
            i30_projection_surface() == video->window && (present & 1) && one == 1U)
            accepted = 1;
#endif
#ifdef I30_FIELD_ACCEL_DETAIL
        FIELD_EVENT(video, "mic_open_gate", video->mic_state, accepted);
#endif
        if (accepted) {
            video->mic_input = i30_capture_acquire();
            accepted = video->mic_input != NULL;
            if (accepted) {
                ++video->mic_session;
                video->mic_active = 1;
            }
        }
    }
    uint8_t reply[13] = {0x80, 6, 8};
    FIELD_EVENT(video, "aa_microphone", one, accepted);
    uint8_t *end = put_varint(reply + 3, accepted ? 0 : (uint64_t)-254);
    if (accepted && video->mic_active) {
        *end++ = 16;
        end = put_varint(end, video->mic_session);
    }
    return wire->send(wire->context, channel, 0, reply, (unsigned)(end - reply));
}
#endif

static int poll_projection(void *context)
{
    Projection *video = context;
    /* Yield the overlay before a wave driver can block in reset or close. */
    if (!update_focus(video->wire, video, 1))
        return 0;
#ifdef I30_CE_WAVE_NATIVE
    if (!yield_preempted_audio(video))
        return 0;
#endif
#ifdef I30_PROJECTION_NIGHT_SENSOR
    if (video->sensor_subscribed && !sample_night_mode(video, 0))
        return 0;
#endif
#ifdef I30_CE_WAVE_CAPTURE
    if (!pump_microphone(video))
        return 0;
#endif
    return offer_stock_focus(video) && poll_touch(video);
}

static int control(const I30SecureChannel *wire, Projection *video, unsigned code,
                   uint8_t *message, unsigned length)
{
    const uint8_t accepted[] = {0, 8, 8, 0};
    uint32_t priority = 0, service = 0;
    if (code == CLOSE) {
        reset_video(video);
        video->state = ADVERTISED;
        return 1;
    }
    if (code != OPEN || fields(message + 2, length - 2, &priority, &service) != 3 ||
        service != VIDEO_CHANNEL || video->state != ADVERTISED)
        return 0;
    video->state = OPENED;
    OutputDebugStringW(L"i30 CE video channel opened.\r\n");
    return wire->send(wire->context, VIDEO_CHANNEL, CONTROL, accepted, sizeof(accepted));
}

static int paint_packet(const I30SecureChannel *wire, Projection *video, unsigned code,
                        uint8_t *message, unsigned length)
{
    const unsigned prefix = code == DATA ? 10U : 2U;
    uint8_t ack[10] = {0x80, 4, 8};
    unsigned end = 3;
    uint32_t session = video->session;
    if (video->state != STREAMING || length <= prefix)
        return 0;
#ifdef I30_CE_DDRAW_OUTPUT
    const I30VideoTarget target = {video, begin_ddraw_fallback, end_ddraw_fallback, present_i420
#ifdef I30_CE_DSP_VIDEO
                                   , present_uyvy
#endif
    };
#else
    const I30VideoTarget target = {video->window, begin_paint, end_paint};
#endif
    int can_paint = video->granted_focus != NATIVE && i30_projection_surface() == video->window;
#ifdef I30_FIELD_ACCEL_DETAIL
    const uint32_t frame_started = i30_field_decode_start(video->diag);
#endif
    int rendered = i30_video_push(video->decoder, can_paint ? &target : 0, message + prefix, length - prefix);
#ifdef I30_FIELD_ACCEL_DETAIL
    if (rendered > 0 && video->diag && video->diag->file) {
        uint32_t elapsed = GetTickCount() - frame_started;
        I30_FIELD_COUNT(video->diag, frame_latency_samples, 1);
        I30_FIELD_COUNT(video->diag, frame_latency_ms, elapsed);
        if (elapsed > video->diag->frame_latency_max)
            video->diag->frame_latency_max = elapsed;
    }
#endif
    if (rendered < 0) {
        FIELD_EVENT(video, "video_packet_error", code, length - prefix);
        return 0;
    }
    if (rendered > 0) {
#ifdef I30_FIELD_DIAGNOSTICS
        video->diag_presented += (unsigned)rendered;
#endif
        ++video->frames_presented;
#if I30_AA_DIAGNOSTICS
        if (video->frames_presented == 1U || video->frames_presented % 30U == 0U) {
            OutputDebugStringW(L"I30_AA_DIAG event=video_packet_rendered\r\n");
            debug_number(L"I30_AA_DIAG guest_tick=", GetTickCount());
            debug_number(L"I30_AA_DIAG rendered_packets=", video->frames_presented);
        }
#endif
    }
    if (rendered && !video->rendered) {
        video->rendered = 1;
        wire->presented(wire->context);
        OutputDebugStringW(L"i30 CE projection frame presented.\r\n");
#if I30_AA_DIAGNOSTICS
        OutputDebugStringW(L"I30_AA_DIAG event=first_frame_presented\r\n");
#endif
    }
    while (session >= 128U) {
        ack[end++] = (uint8_t)(session | 128U);
        session >>= 7;
    }
    ack[end++] = (uint8_t)session;
    ack[end++] = 16;
    ack[end++] = 1;
    I30_FIELD_COUNT(video->diag, stages.video_bytes, length - prefix);
    I30_STAGE_BEGIN(ack_tick, video->diag);
    int acknowledged = wire->send(wire->context, VIDEO_CHANNEL, 0, ack, end);
    I30_STAGE_END(ack_tick, video->diag, ack_ms);
    return acknowledged;
}

static int media(const I30SecureChannel *wire, Projection *video, unsigned code,
                 uint8_t *message, unsigned length)
{
    uint32_t one = 0, two = 0;
    if (code == DATA || code == CODEC)
        return paint_packet(wire, video, code, message, length);
#ifdef I30_UI_CONFIG_EXPERIMENT
    /* A request in this direction is a peer mistake, not a reason to end a
     * healthy projection. The reply is the phone's answer to our request. */
    if (code == UPDATE_UI_CONFIG_REQUEST)
        return 1;
    if (code == UPDATE_UI_CONFIG_REPLY) {
        receive_ui_config_reply(video, message, length);
        return 1;
    }
#endif
    int present = fields(message + 2, length - 2, &one, &two);
    if (present < 0 || video->state == ADVERTISED)
        return 0;
    switch (code) {
    case SETUP: {
        const uint8_t config[] = {0x80, 3, 8, 2, 16, 1, 26, 1, 0};
        if (!(present & 1) || one != H264_BASELINE ||
            (video->state != OPENED && video->state != CONFIGURED))
            return 0;
        video->state = CONFIGURED;
        return wire->send(wire->context, VIDEO_CHANNEL, 0, config, sizeof(config));
    }
    case START:
        if (present != 3 || (one & 0x80000000U) || two || video->state != CONFIGURED)
            return 0;
#ifdef I30_RUNTIME_ACCELERATION
        video->decoder = i30_video_open_selected(video->acceleration);
#else
        video->decoder = i30_video_open();
#endif
        if (!video->decoder)
            return 0;
#ifdef I30_FIELD_DIAGNOSTICS
        if (video->diag->file)
            i30_video_measure(video->decoder, video->diag);
#endif
        video->session = one;
        video->state = STREAMING;
        if (video->video_stopped)
            EventModify(video->video_stopped, 2U);
        OutputDebugStringW(L"i30 CE H.264 video stream started.\r\n");
#if I30_AA_DIAGNOSTICS
        OutputDebugStringW(L"I30_AA_DIAG event=media_start_accepted\r\n");
        debug_number(L"I30_AA_DIAG guest_tick=", GetTickCount());
#endif
#ifdef I30_UI_CONFIG_EXPERIMENT
        if (!video->ui_config_requested && !send_ui_config_request(wire, video))
            return 0;
#endif
        return 1;
    case STOP:
        stop_video(video);
        return 1;
    case FOCUS: {
        if (!(present & 2))
            return 0;
        video->stock_focus_pending = 0;
        video->requested_focus = (two == PROJECTED || two == PROJECTED_NO_INPUT) ? two : NATIVE;
        return update_focus(wire, video, 0);
    }
    default:
        return 0;
    }
}

int i30_projection_video(const I30SecureChannel *wire, CE_HANDLE window, int input,
                         int playback, int microphone, int usb_audio, int stock_focus, struct I30FieldDiag *diag)
{
    Projection video = { .wire = wire, .window = window, .state = ADVERTISED, .granted_focus = NATIVE,
                         .stock_focus_pending = stock_focus, .input = input, .last_tick = GetTickCount() };
    int graceful = 0;
    unsigned exit_reason = 0;
#ifdef I30_RUNTIME_ACCELERATION
    video.acceleration = i30_acceleration_preference();
#endif
#ifdef I30_CE_WAVE_NATIVE
    video.playback = playback;
    video.usb_audio = usb_audio;
#else
    (void)playback;
    (void)usb_audio;
#endif
#ifdef I30_CE_WAVE_CAPTURE
    video.microphone = microphone;
#else
    (void)microphone;
#endif
#ifdef I30_FIELD_DIAGNOSTICS
    video.diag = diag;
    i30_field_begin_samples(diag);
#ifdef I30_RUNTIME_ACCELERATION
    i30_field_event(diag, "video_mode", (unsigned)video.acceleration, 0);
#endif
#else
    (void)diag;
#endif
    video.video_stopped = CreateEventW(0, 1, 0, I30_AA_VIDEO_STOPPED);
#if I30_AA_DIAGNOSTICS
    OutputDebugStringW(L"I30_AA_DIAG event=projection_receive_loop_started\r\n");
    debug_number(L"I30_AA_DIAG guest_tick=", GetTickCount());
#endif
    /* Staged data and immediately completed USB reads skip the wait callback.
     * Service capture and sensors between messages even under continuous video. */
    while (poll_projection(&video)) {
#ifdef I30_FIELD_DIAGNOSTICS
        i30_field_sample(video.diag, video.diag_presented, 0);
#endif
        unsigned channel, flags, code;
        uint8_t *message;
        I30ReadPoll poll = video.requested_focus || video.stock_focus_pending ? poll_projection :
                           (video.input_bound ? poll_touch : 0);
#ifdef I30_CE_WAVE_NATIVE
        if (video.audio_focused)
            poll = poll_projection;
#endif
#ifdef I30_PROJECTION_NIGHT_SENSOR
        if (video.sensor_subscribed)
            poll = poll_projection;
#endif
#ifdef I30_CE_WAVE_CAPTURE
        if (video.mic_active)
            poll = poll_projection;
#endif
        I30_STAGE_BEGIN(receive_tick, video.diag);
        int size = wire->receive(wire->context, &channel, &flags, &message, poll, &video);
        I30_STAGE_END(receive_tick, video.diag, receive_ms);
        I30_FIELD_COUNT(video.diag, stages.messages, size > 0);
        if (size < 2) {
            OutputDebugStringW(L"i30 CE projection could not receive a protected AAP message.\r\n");
            exit_reason = 1U;
            break;
        }
        code = ((unsigned)message[0] << 8) | message[1];
#if I30_AA_DIAGNOSTICS
        report_projection_message(&video, channel, flags, code, (unsigned)size);
#endif
        if (channel == 0 && !flags) {
            if (code == GOODBYE) {
                const uint8_t reply[] = {0, 16};
                graceful = reset_pointer(&video) && wire->send(wire->context, 0, 0, reply, sizeof(reply));
                exit_reason = graceful ? 2U : 3U;
                break;
            }
            if (code == PING) {
                message[1] = 12;
                if (!wire->send(wire->context, 0, 0, message, (unsigned)size)) {
                    exit_reason = 4U;
                    break;
                }
            } else if (code == AUDIO_FOCUS_REQUEST) {
#ifdef I30_CE_WAVE_NATIVE
                if (!audio_focus(&video, message, (unsigned)size)) {
#else
                /* This service advertises only video. Leave the stock audio source in control. */
                const uint8_t reply[] = {0, 19, 8, 3, 16, 0};
                if (!wire->send(wire->context, 0, 0, reply, sizeof(reply))) {
#endif
                    exit_reason = 5U;
                    break;
                }
#ifdef I30_CE_WAVE_CAPTURE
            } else if (code == 17U) { /* VoiceSessionNotification. */
                uint32_t status = 0, unused = 0;
                if (fields(message + 2, (unsigned)size - 2U, &status, &unused) > 0 && status == 2U)
                    stop_microphone(&video);
#endif
            }
            continue;
        }
        if (channel == INPUT_CHANNEL && video.input) {
            if (!input_message(&video, flags, code, message, (unsigned)size)) {
                report_rejected_message(channel, flags, code);
                exit_reason = 6U;
                break;
            }
            continue;
        }
#ifdef I30_PROJECTION_NIGHT_SENSOR
        if (channel == SENSOR_CHANNEL) {
            if (!sensor_message(&video, flags, code, message, (unsigned)size)) {
                report_rejected_message(channel, flags, code);
                exit_reason = 9U;
                break;
            }
            continue;
        }
#endif
#ifdef I30_CE_WAVE_NATIVE
        if (channel == I30_PROJECTION_AUDIO_CHANNEL && video.playback) {
            if (!audio_message(&video, flags, code, message, (unsigned)size)) {
                report_rejected_message(channel, flags, code);
                exit_reason = 10U;
                break;
            }
            continue;
        }
#endif
#ifdef I30_CE_WAVE_CAPTURE
        if (channel == I30_PROJECTION_MIC_CHANNEL && video.microphone) {
            if (!microphone_message(&video, flags, code, message, (unsigned)size)) {
                report_rejected_message(channel, flags, code);
                exit_reason = 11U;
                break;
            }
            continue;
        }
#endif
        if (channel != VIDEO_CHANNEL ||
            !(flags == CONTROL ? control(wire, &video, code, message, (unsigned)size) :
              !flags && media(wire, &video, code, message, (unsigned)size))) {
            report_rejected_message(channel, flags, code);
            exit_reason = 7U;
            break;
        }
    }
    if (!exit_reason)
        exit_reason = 8U; /* Focus/touch poll stopped before a peer message was handled. */
    FIELD_EVENT(&video, "projection_exit", exit_reason, graceful);
#if I30_AA_DIAGNOSTICS
    OutputDebugStringW(L"I30_AA_DIAG event=projection_receive_loop_exit\r\n");
    debug_number(L"I30_AA_DIAG guest_tick=", GetTickCount());
    debug_number(L"I30_AA_DIAG exit_reason=", exit_reason);
    debug_number(L"I30_AA_DIAG rendered_packets=", video.frames_presented);
#endif
    if (video.touch_enabled) {
        uint32_t result;
        touch_window(&video, I30_TOUCH_DISABLE, &result);
    }
    reset_video(&video);
    if (video.video_stopped)
        CloseHandle(video.video_stopped);
#ifdef I30_CE_WAVE_NATIVE
    release_audio(&video);
#endif
#ifdef I30_CE_WAVE_CAPTURE
    stop_microphone(&video);
#endif
#ifdef I30_FIELD_DIAGNOSTICS
    i30_field_sample(video.diag, video.diag_presented, 1);
    FIELD_EVENT(&video, "projection_cleanup", video.diag_presented, video.granted_focus);
#endif
    return graceful;
}
