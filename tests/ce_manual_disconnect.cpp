/* Exercise the production manual-session status callback and map timer on ARM. */
#include "../src/ce/ce_aa_native_display.cpp"

static CE_HANDLE map = (CE_HANDLE)1, popup = (CE_HANDLE)2, worker = (CE_HANDLE)3;
static CE_HANDLE cancel = (CE_HANDLE)4, video = (CE_HANDLE)5, stopped = (CE_HANDLE)6;
static bool visible, cancelled, destroyed, active, camera, exited, video_stop;
static uint32_t tick;

extern "C" {
uint32_t GetTickCount() { return tick; }
int32_t InterlockedExchange(volatile int32_t *p, int32_t v)
{
    int32_t old = *p;
    *p = v;
    return old;
}
int32_t InterlockedCompareExchange(volatile int32_t *p, int32_t v, int32_t expected)
{
    return *p == expected ? InterlockedExchange(p, v) : *p;
}
int32_t InterlockedIncrement(volatile int32_t *p) { return ++*p; }
int32_t InterlockedDecrement(volatile int32_t *p) { return --*p; }
void OutputDebugStringW(const CE_WCHAR *) {}
int IsWindow(CE_HANDLE w) { return w == map || (w == popup && !destroyed); }
int IsWindowVisible(CE_HANDLE w) { return w == map || (w == popup && visible); }
CE_HANDLE GetWindow(CE_HANDLE w, unsigned flag)
{
    return w == popup && (flag == CE_GW_OWNER || flag == CE_GW_NEXT) ? map : nullptr;
}
int32_t GetWindowLongW(CE_HANDLE, int) { return 0; }
int GetClientRect(CE_HANDLE w, CeRect *r) { *r = {0, 0, 800, 480}; return w == map; }
int ClientToScreen(CE_HANDLE, CePoint *) { return 1; }
int SetWindowPos(CE_HANDLE w, CE_HANDLE, int, int, int, int, uint32_t flags)
{
    if (w != popup) return 0;
    if (flags & swp_show) visible = true;
    if (flags & swp_hide) visible = false;
    return 1;
}
int DestroyWindow(CE_HANDLE w) { destroyed = w == popup && !visible && cancelled && exited; return destroyed; }
int InvalidateRect(CE_HANDLE, const CeRect *, int) { return 1; }
int DeleteObject(CE_HANDLE) { return 1; }
int CloseHandle(CE_HANDLE) { return 1; }
CE_HANDLE GetProcessHeap() { return nullptr; }
int HeapFree(CE_HANDLE, uint32_t, void *) { return 1; }
CE_HANDLE CreateThread(void *, uint32_t, CE_THREAD, void *, uint32_t, uint32_t *) { return nullptr; }
CE_HANDLE CreateEventW(void *, int, int, const CE_WCHAR *name)
{
    const CE_WCHAR *safe = I30_STOCK_DISPLAY_SAFE;
    while (*safe && *safe == *name) { ++safe; ++name; }
    return !*safe && !*name ? (CE_HANDLE)7 : (CE_HANDLE)8;
}
uint32_t GetLastError() { return CE_ERROR_ALREADY_EXISTS; }
uint32_t WaitForSingleObject(CE_HANDLE event, uint32_t)
{
    return ((event == worker && exited) || (event == cancel && cancelled) ||
            (event == video && active) || (event == stopped && video_stop) ||
            event == (CE_HANDLE)7 || (event == (CE_HANDLE)8 && camera)) ? 0 : 258;
}
int EventModify(CE_HANDLE event, uint32_t op)
{
    if (event == cancel && op == 3) cancelled = true;
    return 1;
}
int i30_usb_file_exists(const CE_WCHAR *) { return 0; }
const CE_WCHAR *i30_usb_project(CE_HANDLE, I30UsbStatus, void *) { return nullptr; }
}

static Projection state;
static void start(bool automatic, bool frame)
{
    visible = true;
    tick = 10;
    cancelled = destroyed = camera = exited = video_stop = manual_hold = false;
    state = {};
    state.worker = worker;
    state.map = map;
    state.cancel = cancel;
    state.video = video;
    state.video_stopped = stopped;
    state.automatic = automatic;
    active = frame;
    report_status(&state, I30_USB_MEDIA);
    refresh(popup, &state);
}

extern "C" int exercise()
{
    const I30UsbProjectionStatus terminal[] = {
        I30_USB_VERSION_FAILED, I30_USB_MEDIA_FAILED, I30_USB_RECONNECT, I30_USB_UNAVAILABLE
    };
    for (auto status : terminal) {
        start(false, false);
        report_status(&state, status);
        refresh(popup, &state);
        if (state.closing || cancelled || !visible) return 1;
        start(false, true);
        active = false; // The driver cleared VideoActive before the listener reported failure.
        report_status(&state, status);
        refresh(popup, &state);
        if (!cancelled || visible || !state.closing || destroyed || !manual_hold) return 2;
        exited = true;
        refresh(popup, &state);
        if (!destroyed) return 3;
    }
    start(false, true);
    active = false;
    report_status(&state, I30_USB_MEDIA_FAILED);
    report_status(&state, I30_USB_CONNECTING);
    refresh(popup, &state);
    if (!cancelled || visible || !state.closing) return 4;
    start(true, true);
    active = false;
    report_status(&state, I30_USB_RECONNECT);
    refresh(popup, &state);
    if (cancelled || state.closing || visible) return 5;
    start(false, true);
    camera = video_stop = true;
    refresh(popup, &state);
    tick += 45000;
    refresh(popup, &state);
    if (state.closing || visible || cancelled || !state.resume_picture) return 6;
    camera = false;
    refresh(popup, &state);
    tick += stopped_video_grace_ms - 1;
    refresh(popup, &state);
    if (state.closing || visible || cancelled) return 7;
    video_stop = false;
    state.picture_ready = 1;
    refresh(popup, &state);
    if (state.closing || !visible || cancelled) return 8;
    start(false, true);
    camera = true;
    refresh(popup, &state);
    active = false;
    report_status(&state, I30_USB_VERSION_FAILED);
    refresh(popup, &state);
    if (!cancelled || visible || !state.closing) return 9;
    return 0;
}
