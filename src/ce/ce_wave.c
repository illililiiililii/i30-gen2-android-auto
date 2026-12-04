#include "ce_wave.h"

#ifdef I30_CE_WAVE_NATIVE
#define I30_WAVE_DATA __attribute__((section(".data")))
typedef int32_t WaveLock;
int32_t InterlockedCompareExchange(volatile int32_t *, int32_t, int32_t);
int32_t InterlockedExchange(volatile int32_t *, int32_t);
void *LocalAlloc(uint32_t, uint32_t);
void *LocalFree(void *);
#define LMEM_FIXED 0U
#define LMEM_ZEROINIT 0x40U
#else
#define I30_WAVE_DATA
typedef LONG WaveLock;
#endif

/* Driver-owned buffers must outlive the projection stack and USB session. */
static I30_WAVE_DATA I30Playback *retained_playback = NULL;
static I30_WAVE_DATA volatile WaveLock playback_lease = 0;
#ifdef I30_CE_WAVE_HAS_CAPTURE
static I30_WAVE_DATA I30Capture *retained_capture = NULL;
static I30_WAVE_DATA volatile WaveLock capture_lease = 0;
#endif

static void pcm_format(WAVEFORMATEX *fmt, DWORD rate, WORD channels)
{
    fmt->wFormatTag = WAVE_FORMAT_PCM;
    fmt->nChannels = channels;
    fmt->nSamplesPerSec = rate;
    fmt->nBlockAlign = channels * 2;
    fmt->nAvgBytesPerSec = rate * fmt->nBlockAlign;
    fmt->wBitsPerSample = 16;
    fmt->cbSize = 0;
}

MMRESULT i30_playback_query(UINT device)
{
    WAVEFORMATEX fmt;
    pcm_format(&fmt, 48000, 2);
    return waveOutOpen(NULL, device, &fmt, 0, 0, WAVE_FORMAT_QUERY);
}

#ifdef I30_CE_WAVE_HAS_CAPTURE
MMRESULT i30_capture_query(UINT device)
{
    WAVEFORMATEX fmt;
    pcm_format(&fmt, 16000, 1);
    return waveInOpen(NULL, device, &fmt, 0, 0, WAVE_FORMAT_QUERY);
}
#endif

MMRESULT i30_playback_open(I30Playback *out, UINT device, BOOL stock_granted)
{
    WAVEFORMATEX fmt;
    MMRESULT result, cleanup;
    HWAVEOUT handle;
    UINT i;

    if (!stock_granted || out->handle)
        return MMSYSERR_ALLOCATED;
    pcm_format(&fmt, 48000, 2);
    result = waveOutOpen(&handle, device, &fmt, 0, 0, CALLBACK_NULL);
    if (result != MMSYSERR_NOERROR)
        return result;
    out->handle = handle;
    out->cursor = out->prepared = 0;
    out->closing = out->reset_done = 0;
    for (i = 0; i < I30_WAVE_SLOTS; ++i) {
        WAVEHDR *header = &out->slots[i];
        ZeroMemory(header, sizeof(*header));
        header->lpData = (LPSTR)out->data[i];
        header->dwBufferLength = I30_PLAYBACK_BYTES;
        result = waveOutPrepareHeader(out->handle, header, sizeof(*header));
        if (result != MMSYSERR_NOERROR) {
            cleanup = i30_playback_close(out);
            return cleanup == MMSYSERR_NOERROR ? result : cleanup;
        }
        out->prepared |= 1U << i;
    }
    return MMSYSERR_NOERROR;
}

#ifdef I30_CE_WAVE_HAS_CAPTURE
MMRESULT i30_capture_open(I30Capture *in, UINT device, BOOL stock_granted)
{
    WAVEFORMATEX fmt;
    MMRESULT result, cleanup;
    HWAVEIN handle;
    UINT i;

    if (!stock_granted || in->handle)
        return MMSYSERR_ALLOCATED;
    pcm_format(&fmt, 16000, 1);
    result = waveInOpen(&handle, device, &fmt, 0, 0, CALLBACK_NULL);
    if (result != MMSYSERR_NOERROR)
        return result;
    in->handle = handle;
    in->cursor = in->prepared = 0;
    in->closing = in->reset_done = 0;
    for (i = 0; i < I30_WAVE_SLOTS; ++i) {
        WAVEHDR *header = &in->slots[i];
        ZeroMemory(header, sizeof(*header));
        header->lpData = (LPSTR)in->data[i];
        header->dwBufferLength = I30_CAPTURE_BYTES;
        result = waveInPrepareHeader(in->handle, header, sizeof(*header));
        if (result == MMSYSERR_NOERROR) {
            in->prepared |= 1U << i;
            result = waveInAddBuffer(in->handle, header, sizeof(*header));
        }
        if (result != MMSYSERR_NOERROR)
            break;
    }
    if (result == MMSYSERR_NOERROR)
        result = waveInStart(in->handle);
    if (result != MMSYSERR_NOERROR) {
        cleanup = i30_capture_close(in);
        if (cleanup != MMSYSERR_NOERROR)
            return cleanup;
    }
    return result;
}
#endif

MMRESULT i30_playback_write(I30Playback *out, const BYTE *pcm, DWORD size)
{
    MMRESULT result;
    WAVEHDR *header = &out->slots[out->cursor];
    if (!out->handle || out->closing)
        return MMSYSERR_INVALHANDLE;
    if (!pcm || size != I30_PLAYBACK_BYTES)
        return MMSYSERR_INVALPARAM;
    if (header->dwFlags & WHDR_INQUEUE)
        return WAVERR_STILLPLAYING;
    CopyMemory(header->lpData, pcm, size);
    result = waveOutWrite(out->handle, header, sizeof(*header));
    if (result == MMSYSERR_NOERROR)
        out->cursor = (out->cursor + 1) % I30_WAVE_SLOTS;
    return result;
}

#ifdef I30_CE_WAVE_HAS_CAPTURE
MMRESULT i30_capture_read(I30Capture *in, BYTE *pcm, DWORD capacity, DWORD *size)
{
    DWORD recorded;
    MMRESULT result;
    WAVEHDR *header = &in->slots[in->cursor];
    if (!in->handle || in->closing)
        return MMSYSERR_INVALHANDLE;
    if (!size || !pcm || capacity < I30_CAPTURE_BYTES)
        return MMSYSERR_INVALPARAM;
    *size = 0;
    if (!(header->dwFlags & WHDR_DONE))
        return MMSYSERR_NOERROR;
    recorded = header->dwBytesRecorded;
    if (recorded > I30_CAPTURE_BYTES || (recorded & 1))
        return MMSYSERR_ERROR;
    CopyMemory(pcm, header->lpData, recorded);
    result = waveInAddBuffer(in->handle, header, sizeof(*header));
    if (result == MMSYSERR_NOERROR) {
        *size = recorded;
        in->cursor = (in->cursor + 1) % I30_WAVE_SLOTS;
    }
    return result;
}
#endif

MMRESULT i30_playback_close(I30Playback *out)
{
    MMRESULT result;
    UINT i;
    if (!out->handle)
        return MMSYSERR_NOERROR;
    out->closing = 1;
    if (!out->reset_done) {
        result = waveOutReset(out->handle);
        if (result != MMSYSERR_NOERROR)
            return result;
        out->reset_done = 1;
    }
    for (i = 0; i < I30_WAVE_SLOTS; ++i) {
        if (!(out->prepared & (1U << i)))
            continue;
        result = waveOutUnprepareHeader(out->handle, &out->slots[i], sizeof(WAVEHDR));
        if (result != MMSYSERR_NOERROR)
            return result;
        out->prepared &= ~(1U << i);
    }
    result = waveOutClose(out->handle);
    if (result == MMSYSERR_NOERROR)
        out->handle = NULL;
    return result;
}

I30Playback *i30_playback_acquire(void)
{
    if (InterlockedCompareExchange(&playback_lease, 1, 0) != 0)
        return NULL;
    if (retained_playback && i30_playback_close(retained_playback) != MMSYSERR_NOERROR) {
        InterlockedExchange(&playback_lease, 0);
        return NULL;
    }
    if (!retained_playback)
        retained_playback = LocalAlloc(LMEM_FIXED | LMEM_ZEROINIT, sizeof(*retained_playback));
    if (retained_playback && i30_playback_open(retained_playback, WAVE_MAPPER, 1) == MMSYSERR_NOERROR)
        return retained_playback;
    if (retained_playback && !retained_playback->handle) {
        LocalFree(retained_playback);
        retained_playback = NULL;
    }
    InterlockedExchange(&playback_lease, 0);
    return NULL;
}

MMRESULT i30_playback_release(I30Playback *out)
{
    MMRESULT result = i30_playback_close(out);
    if (result == MMSYSERR_NOERROR) {
        LocalFree(out);
        retained_playback = NULL;
    }
    InterlockedExchange(&playback_lease, 0);
    return result;
}

#ifdef I30_CE_WAVE_HAS_CAPTURE
MMRESULT i30_capture_close(I30Capture *in)
{
    MMRESULT result;
    UINT i;
    if (!in->handle)
        return MMSYSERR_NOERROR;
    in->closing = 1;
    if (!in->reset_done) {
        result = waveInReset(in->handle);
        if (result != MMSYSERR_NOERROR)
            return result;
        in->reset_done = 1;
    }
    for (i = 0; i < I30_WAVE_SLOTS; ++i) {
        if (!(in->prepared & (1U << i)))
            continue;
        result = waveInUnprepareHeader(in->handle, &in->slots[i], sizeof(WAVEHDR));
        if (result != MMSYSERR_NOERROR)
            return result;
        in->prepared &= ~(1U << i);
    }
    result = waveInClose(in->handle);
    if (result == MMSYSERR_NOERROR)
        in->handle = NULL;
    return result;
}

I30Capture *i30_capture_acquire(void)
{
    if (InterlockedCompareExchange(&capture_lease, 1, 0) != 0)
        return NULL;
    if (retained_capture && i30_capture_close(retained_capture) != MMSYSERR_NOERROR) {
        InterlockedExchange(&capture_lease, 0);
        return NULL;
    }
    if (!retained_capture)
        retained_capture = LocalAlloc(LMEM_FIXED | LMEM_ZEROINIT, sizeof(*retained_capture));
    if (retained_capture && i30_capture_open(retained_capture, WAVE_MAPPER, 1) == MMSYSERR_NOERROR)
        return retained_capture;
    if (retained_capture && !retained_capture->handle) {
        LocalFree(retained_capture);
        retained_capture = NULL;
    }
    InterlockedExchange(&capture_lease, 0);
    return NULL;
}

MMRESULT i30_capture_release(I30Capture *in)
{
    MMRESULT result = i30_capture_close(in);
    if (result == MMSYSERR_NOERROR) {
        LocalFree(in);
        retained_capture = NULL;
    }
    InterlockedExchange(&capture_lease, 0);
    return result;
}
#endif
