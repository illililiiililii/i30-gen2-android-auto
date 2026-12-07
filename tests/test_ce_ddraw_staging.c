/* ARM fixture for sender-owned WM_COPYDATA staging. */
#define I30_CE_DDRAW_OUTPUT
#define I30_CE_DSP_VIDEO
#define I30_VIDEO_UYVY_STAGING
#define I30_VIRTUAL_LCD_BENCH
#include "../src/ce/ce_aa_projection.c"

static uint8_t buffers[2][64] = {{0}};
static unsigned allocated = 0, freed = 0, yielded = 0, submitted = 0;
static int allocation_fails = 0, reply = 1;
static uint32_t provider_attributes = UINT32_MAX;
static unsigned expected_size = 0;
static unsigned expected_tag = I30_DDRAW_FRAME_TAG;
static unsigned focus_messages = 0;
static const I30VideoGeometry small = {4, 2, 0, 0, 4, 2};
static const I30VideoGeometry large = {8, 2, 0, 0, 8, 2};
static const uint8_t frame[24] = {81};

CE_HANDLE FindWindowW(const CE_WCHAR *class_name, const CE_WCHAR *title)
{
    (void)class_name;
    (void)title;
    return (CE_HANDLE)1;
}

int IsWindowVisible(CE_HANDLE window)
{
    return window == (CE_HANDLE)1;
}

uint32_t GetFileAttributesW(const CE_WCHAR *path)
{
    if (__builtin_memcmp(path, I30_DDRAW_PROVIDER_PATH, sizeof(I30_DDRAW_PROVIDER_PATH)))
        ExitThread(14);
    return provider_attributes;
}

void *LocalAlloc(uint32_t flags, uint32_t bytes)
{
    if (flags || bytes != expected_size || allocated >= 2)
        ExitThread(1);
    return allocation_fails ? 0 : buffers[allocated++];
}

void *LocalFree(void *buffer)
{
    if (freed >= allocated || buffer != buffers[freed])
        ExitThread(2);
    ++freed;
    return 0;
}

int32_t SendMessageW(CE_HANDLE window, uint32_t msg, uint32_t wparam, int32_t lparam)
{
    const I30DdrawCopy *copy = (const I30DdrawCopy *)(uintptr_t)(uint32_t)lparam;
    if (window != (CE_HANDLE)1 || msg != I30_DDRAW_COPY_MESSAGE || wparam ||
        copy->tag != expected_tag || copy->size != expected_size ||
        copy->data != buffers[allocated - 1] ||
        __builtin_memcmp((const uint8_t *)copy->data + sizeof(small), frame,
                         copy->size - sizeof(small)))
        ExitThread(3);
    ++submitted;
    return reply;
}

int32_t SendMessageTimeout(CE_HANDLE window, unsigned message, uint32_t wparam, int32_t lparam,
                           unsigned flags, unsigned timeout, uint32_t *result)
{
    if (window == (CE_HANDLE)2) {
        if (!focus_messages || message != I30_DDRAW_YIELD_MESSAGE || timeout != 100)
            ExitThread(9);
        --focus_messages;
        return 0; /* The UI thread misses the release deadline. */
    }
    if (window != (CE_HANDLE)1 || message != I30_DDRAW_YIELD_MESSAGE || wparam || lparam ||
        flags || timeout != 100 || !result)
        ExitThread(4);
    ++yielded;
    return 1;
}

static int send_focus(void *context, unsigned channel, unsigned flags, const uint8_t *data, unsigned size)
{
    const uint8_t expected[] = {0x80, 8, 8, NATIVE, 16, 1};
    if (channel != VIDEO_CHANNEL || flags || size != sizeof(expected) ||
        __builtin_memcmp(data, expected, size))
        ExitThread(10);
    ++focus_messages;
    return *(int *)context;
}

void i30_ce_entry(void)
{
    Projection video = {.window = (CE_HANDLE)1};
    expected_size = sizeof(small) + 12;
    if (present_i420(&video, &small, frame) || !video.ddraw_disabled || allocated || submitted)
        ExitThread(15);
    video.ddraw_disabled = 0;
    provider_attributes = 0x80;
    if (!present_i420(&video, &small, frame) || !present_i420(&video, &small, frame) ||
        allocated != 1 || freed || submitted != 2)
        ExitThread(5);

    allocation_fails = 1;
    expected_size = sizeof(large) + 24;
    if (present_i420(&video, &large, frame) || yielded != 1 || freed || submitted != 2)
        ExitThread(6);
    allocation_fails = 0;
    if (!present_i420(&video, &large, frame) || allocated != 2 || freed != 1 || submitted != 3)
        ExitThread(7);

    reply = -1;
    expected_size = sizeof(small) + 12;
    if (present_i420(&video, &small, frame) || freed != 2 || yielded != 2 ||
        video.ddraw_frame || video.ddraw_capacity || !video.ddraw_disabled || submitted != 4 ||
        present_i420(&video, &small, frame) || submitted != 4)
        ExitThread(8);
    video.window = (CE_HANDLE)2;
    video.requested_focus = PROJECTED;
    video.granted_focus = PROJECTED;
    int accepted = 0;
    I30SecureChannel wire = {.context = &accepted, .send = send_focus};
    for (; accepted <= 1; ++accepted) {
        video.ddraw_attempted = 1;
        if (update_focus(&wire, &video, 1) != accepted || focus_messages || video.ddraw_attempted ||
            video.granted_focus != (accepted ? NATIVE : PROJECTED))
            ExitThread(11);
    }
    video = (Projection){.window = (CE_HANDLE)1};
    allocated = freed = submitted = 0;
    expected_tag = I30_DDRAW_UYVY_TAG;
    expected_size = sizeof(small) + 16;
    reply = 1;
    if (!present_uyvy(&video, &small, frame) || allocated != 1 || submitted != 1)
        ExitThread(12);
    free_ddraw_frame(&video);
    if (freed != 1)
        ExitThread(13);
    ExitThread(0);
}
