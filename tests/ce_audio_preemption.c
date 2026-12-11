/* Compile the production focus and PCM handlers against an isolated LCD and wave lease. */
#define I30_CE_WAVE_NATIVE 1
#define I30_VIRTUAL_LCD_BENCH 1
#include "../src/ce/ce_aa_projection.c"

static I30Playback device;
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
    return &device;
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
static int record(void *context, unsigned channel, unsigned flags, const uint8_t *data, unsigned size)
{
    (void)context;
    if (flags)
        return 0;
    if (channel == I30_PROJECTION_AUDIO_CHANNEL && size == 6 && data[1] == 4)
        ++acks;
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
    return 0;
}
