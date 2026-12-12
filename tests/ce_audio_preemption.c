/* Compile the production focus and PCM handlers against an isolated LCD and wave lease. */
#define I30_CE_WAVE_NATIVE 1
#define I30_CE_WAVE_CAPTURE 1
#define I30_VIRTUAL_LCD_BENCH 1
#include "../src/ce/ce_aa_projection.c"

#ifdef I30_FIELD_DIAGNOSTICS
static I30FieldDiag counters = {.file = (CE_HANDLE)1};
void i30_field_begin_samples(I30FieldDiag *diag) { (void)diag; }
void i30_field_event(I30FieldDiag *diag, const char *event, uint32_t a, uint32_t b)
{
    (void)diag; (void)event; (void)a; (void)b;
}
void i30_field_sample(I30FieldDiag *diag, uint32_t pictures, int final)
{
    (void)diag; (void)pictures; (void)final;
}
void i30_video_measure(I30Video *video, I30FieldDiag *diag) { (void)video; (void)diag; }
uint32_t i30_field_decode_start(const I30FieldDiag *diag) { (void)diag; return 0; }
#endif

static I30Playback device;
static int deny_acquire;
static unsigned mic_frames, mic_reads, mic_closes;
static I30Capture capture;
static unsigned mic_responses, mic_last_ok;
uint32_t GetTickCount(void) { return 500; }
int32_t SendMessageTimeout(CE_HANDLE window, unsigned message, uint32_t request, int32_t data,
                           unsigned flags, unsigned timeout, uint32_t *result)
{
    (void)window; (void)message; (void)request; (void)data;
    (void)flags; (void)timeout; (void)result;
    return 0;
}
I30Capture *i30_capture_acquire(void) { return &capture; }
MMRESULT i30_capture_release(I30Capture *in)
{
    if (in != &capture)
        return MMSYSERR_INVALHANDLE;
    ++mic_closes;
    return MMSYSERR_NOERROR;
}
MMRESULT i30_capture_read(I30Capture *in, BYTE *pcm, DWORD capacity, DWORD *size)
{
    if (in != &capture || capacity != I30_CAPTURE_BYTES)
        return MMSYSERR_INVALPARAM;
    ++mic_reads;
    pcm[0] = 67;
    *size = capacity;
    return MMSYSERR_NOERROR;
}
static unsigned acquires, releases, writes, losses, gains, acks, stock_focus_replies, video_gains;
static unsigned video_stops, decoder_closes;
static Projection session;
static const BYTE *last_pcm;
static unsigned pcm_head, pcm_tail;
static uint8_t scratch[I30_PLAYBACK_BYTES];

void *LocalAlloc(uint32_t flags, uint32_t bytes) { (void)flags; return bytes == sizeof(scratch) ? scratch : 0; }
void *LocalFree(void *buffer) { (void)buffer; return 0; }

void OutputDebugStringW(const CE_WCHAR *text) { (void)text; }
void i30_video_close(I30Video *decoder) { if (decoder) ++decoder_closes; }
int EventModify(CE_HANDLE event, uint32_t action)
{
    if (event == session.video_stopped && action == 3U)
        ++video_stops;
    return 1;
}
I30Playback *i30_playback_acquire(void)
{
    ++acquires;
    return deny_acquire ? 0 : &device;
}
MMRESULT i30_playback_release(I30Playback *out)
{
    if (out != &device)
        return MMSYSERR_INVALHANDLE;
    ++releases;
    return MMSYSERR_NOERROR;
}
MMRESULT i30_playback_write(I30Playback *out, const BYTE *pcm, DWORD size)
{
    (void)out;
    last_pcm = pcm;
    pcm_head = pcm[0];
    pcm_tail = pcm[size - 1];
    ++writes;
    return MMSYSERR_NOERROR;
}
CE_HANDLE CreateEventW(void *security, int manual, int initial, const CE_WCHAR *name)
{
    (void)security; (void)manual; (void)initial; (void)name;
    return 0;
}
int CloseHandle(CE_HANDLE handle) { (void)handle; return 1; }
CE_HANDLE GetDC(CE_HANDLE window) { (void)window; return 0; }
int ReleaseDC(CE_HANDLE window, CE_HANDLE dc) { (void)window; (void)dc; return 1; }
I30Video *i30_video_open(void) { return 0; }
int i30_video_push(I30Video *video, const I30VideoTarget *target, uint8_t *bytes, unsigned size)
{
    (void)video; (void)target; (void)bytes; (void)size;
    return -1;
}

static int immediate_receive(void *context, unsigned *channel, unsigned *flags, uint8_t **message,
                             I30ReadPoll poll, void *poll_context)
{
    static uint8_t notification[] = {0, 17, 8, 1};
    static uint8_t goodbye[] = {0, 15};
    static unsigned count;
    (void)context; (void)poll; /* The USB transfer already completed. */
    *channel = *flags = 0;
    if (!count++) {
        Projection *video = poll_context;
        video->mic_active = 1;
        video->mic_input = &capture;
        video->mic_state = CONFIGURED;
        *message = notification;
        return sizeof(notification);
    }
    *message = goodbye;
    return sizeof(goodbye);
}

static int record(void *context, unsigned channel, unsigned flags, const uint8_t *data, unsigned size)
{
    (void)context;
    if (channel == I30_PROJECTION_MIC_CHANNEL && flags == CONTROL &&
        size == 4 && data[1] == 8 && data[3] == 0)
        return 1;
    if (flags)
        return 0;
    if (channel == I30_PROJECTION_MIC_CHANNEL && size >= 4 && data[1] == 6) {
        ++mic_responses;
        mic_last_ok = data[3] == 0;
        return 1;
    }
    if (!channel && size == 2 && data[1] == 16)
        return 1;
    if (channel == I30_PROJECTION_AUDIO_CHANNEL && size == 6 && data[1] == 4)
        ++acks;
    else if (channel == I30_PROJECTION_MIC_CHANNEL && size == 10 + I30_CAPTURE_BYTES && data[10] == 67)
        ++mic_frames;
    else if (!channel && size == 6 && data[1] == 19 && data[3] == 3 && data[5] == 1)
        ++losses;
    else if (!channel && size == 6 && data[1] == 19 && data[3] == 6 && data[5] == 0)
        ++gains;
    else if (!channel && size == 6 && data[1] == 19 && data[3] == 3 && data[5] == 0)
        ++stock_focus_replies;
    else if (channel == VIDEO_CHANNEL && size == 6 && data[1] == 8 && data[3] == PROJECTED && data[5] == 1)
        ++video_gains;
    else
        return 0;
    return 1;
}

int exercise(void)
{
    static const I30SecureChannel channel = {.send = record};
    const uint8_t focus[] = {0, 18, 8, 1};
    const uint8_t pcm[14] = {0};
#ifdef I30_FIELD_DIAGNOSTICS
    session.diag = &counters;
#endif
    session.wire = &channel;
    session.window = (CE_HANDLE)1;
    session.state = CONFIGURED;
    session.granted_focus = NATIVE;
    session.stock_focus_pending = 1;
    session.playback = 1;
    if (!audio_focus(&session, focus, sizeof(focus)) || stock_focus_replies != 1 ||
        acquires || session.audio_output || session.audio_focused)
        return 7;
    if (!offer_stock_focus(&session) || session.stock_focus_pending || session.granted_focus != PROJECTED ||
        video_gains != 1 || !offer_stock_focus(&session) || video_gains != 1)
        return 8;
    session.audio_state = STREAMING;
    if (!audio_message(&session, 0, DATA, pcm, sizeof(pcm)) || acks != 1 || writes || session.audio_block)
        return 13;

    session.usb_audio = 1;
    session.audio_state = ADVERTISED;
    session.granted_focus = NATIVE;
    session.requested_focus = 0;
    session.stock_focus_pending = 1;
    if (!offer_stock_focus(&session) || !session.stock_focus_pending || video_gains != 1)
        return 9;
    session.audio_state = STREAMING;
    if (!offer_stock_focus(&session) || session.stock_focus_pending || video_gains != 2)
        return 10;
    if (!audio_focus(&session, focus, sizeof(focus)) || !session.audio_focused)
        return 1;
    if (!audio_message(&session, 0, DATA, pcm, sizeof(pcm)) || session.audio_used != 4)
        return 2;
    session.window = (CE_HANDLE)2; /* The isolated surface still belongs to window 1. */
    if (!audio_message(&session, 0, DATA, pcm, sizeof(pcm)) || session.audio_used ||
        session.audio_output || session.audio_focused || releases != 1 || losses != 1)
        return 3;
    if (!yield_preempted_audio(&session) || releases != 1 || losses != 1)
        return 4;
    session.window = (CE_HANDLE)1;
    if (!audio_message(&session, 0, DATA, pcm, sizeof(pcm)) || session.audio_used || acks != 4)
        return 5;
    if (!audio_focus(&session, focus, sizeof(focus)) || !session.audio_focused || gains != 2 || writes)
        return 6;
    static uint8_t full[10 + I30_PLAYBACK_BYTES];
    full[10] = 42;
    full[sizeof(full) - 1] = 10;
    if (!audio_message(&session, 0, DATA, full, sizeof(full)) || writes != 1 ||
        last_pcm != full + 10 || pcm_head != 42 || pcm_tail != 10 || session.audio_used)
        return 11;
    full[10] = 99;
    full[sizeof(full) - 5] = 71;
    if (!audio_message(&session, 0, DATA, pcm, sizeof(pcm)) ||
        !audio_message(&session, 0, DATA, full, sizeof(full)) || writes != 2 ||
        last_pcm != session.audio_block || pcm_head != 0 || pcm_tail != 71 || session.audio_used != 4)
        return 12;
    const uint8_t stop[] = {0x80, STOP & 255U};
    const uint8_t start[] = {0x80, START & 255U, 8, 11, 16, 0};
    if (!audio_message(&session, 0, STOP, stop, sizeof(stop)) ||
        session.audio_state != CONFIGURED || !session.audio_focused || session.audio_output ||
        session.audio_block || session.audio_used || releases != 2 || losses != 1)
        return 14;
    if (!audio_message(&session, 0, START, start, sizeof(start)) || acquires != 2 ||
        !audio_message(&session, 0, DATA, full, sizeof(full)) ||
        acquires != 3 || writes != 3 || pcm_head != 99 || !session.audio_focused)
        return 15;
    if (!audio_message(&session, 0, STOP, stop, sizeof(stop)) || releases != 3)
        return 16;
    session.window = (CE_HANDLE)2;
    if (!audio_message(&session, 0, START, start, sizeof(start)) ||
        !audio_message(&session, 0, DATA, full, sizeof(full)) ||
        acquires != 3 || releases != 3 || losses != 2 || session.audio_focused)
        return 17;
    /* A phone can stop video during rear-camera preemption. Close the
     * decoder and make the original focus request eligible on return. */
    session.state = STREAMING;
    session.granted_focus = NATIVE;
    session.requested_focus = PROJECTED;
    session.decoder = (I30Video *)1;
    session.rendered = 1;
    session.video_stopped = (CE_HANDLE)3;
    stop_video(&session);
    if (session.state != CONFIGURED || session.requested_focus != PROJECTED ||
        session.granted_focus != NATIVE || session.decoder || video_stops != 1 || decoder_closes != 1)
        return 18;
    const unsigned grants_before = video_gains;
    if (!update_focus(&channel, &session, 1) || video_gains != grants_before)
        return 19;
    session.window = (CE_HANDLE)1;
    if (!update_focus(&channel, &session, 1) || video_gains != grants_before + 1 ||
        session.granted_focus != PROJECTED)
        return 20;
    session.state = STREAMING;
    stop_video(&session);
    if (session.state != CONFIGURED || session.requested_focus ||
        !update_focus(&channel, &session, 1) || video_gains != grants_before + 1)
        return 21;
    /* STOP released the wave handle while retaining the previous focus.
     * Repeating GAIN cannot acknowledge a device that is now busy. */
    if (!audio_focus(&session, focus, sizeof(focus)) ||
        !audio_message(&session, 0, STOP, stop, sizeof(stop)) ||
        session.audio_output || !session.audio_focused)
        return 22;
    deny_acquire = 1;
    if (!audio_focus(&session, focus, sizeof(focus)) || session.audio_focused ||
        session.audio_output || stock_focus_replies != 2)
        return 23;

    /* One unacknowledged frame at most, including continuously readable USB. */
    session.mic_active = 1;
    session.mic_input = &capture;
    session.mic_state = CONFIGURED;
    session.mic_session = 3;
    if (!poll_projection(&session) || !poll_projection(&session) ||
        mic_frames != 1 || mic_reads != 1 || !session.mic_pending)
        return 24;
    const uint8_t ack[] = {0x80, 4, 8, 3, 16, 1};
    if (!microphone_message(&session, 0, 0x8004, ack, sizeof(ack)) ||
        !poll_projection(&session) || mic_frames != 2 || mic_reads != 2)
        return 25;
    session.window = (CE_HANDLE)2;
    if (!poll_projection(&session) || mic_reads != 2 || mic_closes != 1 ||
        session.mic_input || session.mic_active || session.mic_pending)
        return 26;
#ifdef I30_FIELD_ACCEL_DETAIL
    if (counters.pcm_received != 4 * I30_PLAYBACK_BYTES + 20 ||
        counters.pcm_queued != 3 * I30_PLAYBACK_BYTES ||
        counters.pcm_unfocused != I30_PLAYBACK_BYTES + 12 || counters.pcm_busy ||
        counters.mic_sent != 2 * I30_CAPTURE_BYTES || counters.mic_acks != 1)
        return 28;
#endif
    const I30SecureChannel stream = {.send = record, .receive = immediate_receive};
    if (!i30_projection_video(&stream, (CE_HANDLE)1, 0, 0, 1, 0, 0, NULL) ||
        mic_frames != 3 || mic_reads != 3 || mic_closes != 2)
        return 27;

    /* OPEN, explicit request, close. No intervening source SETUP. */
    Projection probe = {.wire = &channel, .window = (CE_HANDLE)1, .microphone = 1,
                        .state = STREAMING, .granted_focus = PROJECTED};
    const uint8_t open[] = {0, 7, 8, 1, 16, I30_PROJECTION_MIC_CHANNEL};
    const uint8_t request[] = {0x80, 5, 8, 1, 32, 1};
    const uint8_t done[] = {0x80, 5, 8, 0};
    if (!microphone_message(&probe, CONTROL, OPEN, open, sizeof(open)) ||
        probe.mic_state != OPENED || probe.mic_input)
        return 29;
    if (!microphone_message(&probe, 0, 0x8005, request, sizeof(request)) ||
        mic_last_ok || probe.mic_input)
        return 30;
    probe.rendered = 1;
    probe.window = (CE_HANDLE)2;
    if (!microphone_message(&probe, 0, 0x8005, request, sizeof(request)) ||
        mic_last_ok || probe.mic_input)
        return 31;
    probe.window = (CE_HANDLE)1;
    if (!microphone_message(&probe, 0, 0x8005, request, sizeof(request)) || mic_responses != 3)
        return 32;
#ifdef I30_MIC_DIRECT_TRIAL
    if (!mic_last_ok || !probe.mic_input || !pump_microphone(&probe) || mic_frames != 4 ||
        !pump_microphone(&probe) || mic_frames != 4)
        return 33;
#else
    if (mic_last_ok || probe.mic_input || mic_frames != 3)
        return 34;
#endif
    if (!microphone_message(&probe, 0, 0x8005, done, sizeof(done)) ||
        !mic_last_ok || probe.mic_input || probe.mic_pending || probe.mic_active)
        return 35;
    return 0;
}
