/* Compile the production focus and PCM handlers against an isolated LCD and wave lease. */
#define I30_CE_WAVE_NATIVE 1
#define I30_VIRTUAL_LCD_BENCH 1
#include "../src/ce/ce_aa_projection.c"

static I30Playback device;
static unsigned releases, writes, losses, gains, acks;
static Projection session;

void OutputDebugStringW(const CE_WCHAR *text) { (void)text; }
I30Playback *i30_playback_acquire(void) { return &device; }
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
    (void)pcm;
    (void)size;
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
    session.playback = 1;
    session.audio_state = STREAMING;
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
    if (!audio_message(&session, 0, DATA, pcm, sizeof(pcm)) || session.audio_used || acks != 3)
        return 5;
    if (!audio_focus(&session, focus, sizeof(focus)) || !session.audio_focused || gains != 2 || writes)
        return 6;
    return 0;
}
