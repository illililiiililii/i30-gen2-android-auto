#define I30_NATIVE_TLS 1
#include "../src/ce/ce_aa_usb_client.c"

static unsigned elapsed, sleeps, checks, closes, cancel, polls;

void OutputDebugStringW(const CE_WCHAR *text) { (void)text; }
uint32_t WaitForSingleObject(CE_HANDLE h, uint32_t ms) { return cancel && sleeps ? 0 : WAIT_TIMEOUT; }
uint32_t GetTickCount(void) { return elapsed; }
void Sleep(uint32_t ms) { elapsed += ms; ++sleeps; }

static int complete(CE_HANDLE h) { return ++checks == 3; }
static int status(CE_HANDLE h, uint32_t *length, uint32_t *error)
{
    *length = 512;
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

int exercise(void)
{
#ifdef I30_VIDEO_FAST_POLL
    const unsigned first = 1;
#else
    const unsigned first = 10;
#endif
    return !verify(USB_STAGE_VERSION, 1, 10, 0) || !verify(USB_STAGE_TLS, 1, 10, 0) ||
           !verify(USB_STAGE_VIDEO, 0, 10, 0) || !verify(USB_STAGE_VIDEO, 1, first, 0) ||
           !verify(USB_STAGE_VIDEO, 1, first, 1);
}
