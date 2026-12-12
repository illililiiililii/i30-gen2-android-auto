#define I30_NATIVE_TLS 1
#include "../src/ce/ce_aa_usb_client.c"

static unsigned elapsed, sleeps, checks, closes, cancel, polls;
static unsigned received = 512;

void OutputDebugStringW(const CE_WCHAR *text) { (void)text; }
uint32_t WaitForSingleObject(CE_HANDLE h, uint32_t ms) { return cancel && sleeps ? 0 : WAIT_TIMEOUT; }
uint32_t GetTickCount(void) { return elapsed; }
void Sleep(uint32_t ms) { elapsed += ms; ++sleeps; }

static int complete(CE_HANDLE h) { return ++checks == 3; }
static int status(CE_HANDLE h, uint32_t *length, uint32_t *error)
{
    *length = received;
    *error = 0;
    return 1;
}
static int close_transfer(CE_HANDLE h) { ++closes; return 1; }
static int poll_input(void *ctx) { ++polls; return 1; }

static int verify(unsigned stage, int reading, unsigned first, int abort)
{
    static const UsbFunctions api = {.complete = complete, .status = status, .close_transfer = close_transfer};
    UsbLink link = {.api = &api, .stage = stage, .timeout = 100, .poll = poll_input};
    elapsed = sleeps = checks = closes = polls = 0;
    cancel = abort;
    int got = finish(&link, (CE_HANDLE)1, 512, reading, reading ? USB_TRANSFER_BULK_IN : USB_TRANSFER_BULK_OUT);
    return got == (abort ? -1 : 512) && closes == 1 && sleeps == (abort ? 1 : 2) &&
           polls == (reading ? sleeps : 0) && elapsed == first + (abort ? 0 : 10);
}

#ifdef I30_VIDEO_BATCH_READ
static uint8_t batch[4096], data[8192];
static unsigned requested;
static CE_HANDLE bulk(CE_HANDLE h, UsbNotify n, void *ctx, uint32_t flags, uint32_t size,
                      void *dst, uint32_t pa)
{
    requested = size;
    if (!(flags & USB_SHORT_TRANSFER_OK))
        return 0;
    for (unsigned i = 0; i < size; ++i)
        ((uint8_t *)dst)[i] = (uint8_t)(i + 1);
    return (CE_HANDLE)1;
}

static int batch_case(unsigned stage, int available, unsigned capacity, unsigned request, unsigned actual)
{
    static const UsbFunctions api = {.complete = complete, .status = status,
                                     .close_transfer = close_transfer, .bulk_transfer = bulk};
    UsbLink link = {.api = &api, .stage = stage, .timeout = 100, .read_size = 512};
    link.batch = available ? batch : 0;
    cancel = elapsed = sleeps = checks = closes = requested = 0;
    received = actual;
    data[capacity] = 0x55;
    int got = read_link(&link, data, capacity);
    if (requested != request || closes != 1 || data[capacity] != 0x55)
        return 0;
    if (actual > request)
        return got == -1;
    if (got != (int)(actual > capacity ? capacity : actual))
        return 0;
    for (int i = 0; i < got; ++i)
        if (data[i] != (uint8_t)(i + 1))
            return 0;
    if (actual > capacity && (read_link(&link, data, 1) != 1 ||
                              data[0] != (uint8_t)(capacity + 1) || closes != 1))
        return 0;
    return 1;
}
#endif

int exercise(void)
{
#ifdef I30_VIDEO_FAST_POLL
    const unsigned first = 1;
#else
    const unsigned first = 10;
#endif
#ifdef I30_VIDEO_BATCH_READ
    if (!batch_case(USB_STAGE_TLS, 1, 4096, 512, 512) ||
        !batch_case(USB_STAGE_VIDEO, 0, 4096, 512, 512) ||
        !batch_case(USB_STAGE_VIDEO, 1, 4, 512, 512) ||
        !batch_case(USB_STAGE_VIDEO, 1, 1023, 512, 512) ||
        !batch_case(USB_STAGE_VIDEO, 1, 1535, 1024, 987) ||
        !batch_case(USB_STAGE_VIDEO, 1, 4096, 4096, 4097) ||
        !batch_case(USB_STAGE_VIDEO, 1, 8191, 4096, 4096))
        return 1;
    received = 512;
#endif
    return !verify(USB_STAGE_VERSION, 1, 10, 0) || !verify(USB_STAGE_TLS, 1, 10, 0) ||
           !verify(USB_STAGE_VIDEO, 0, 10, 0) || !verify(USB_STAGE_VIDEO, 1, first, 0) ||
           !verify(USB_STAGE_VIDEO, 1, first, 1);
}
