/* Read the radio state on the stock AV application's dispatch thread. */
#include "gd13my_home_radio.h"
#include "ce_aa_native_win.h"

typedef unsigned (*ReadScalar)(void);
typedef const unsigned *(*ReadStatus)(void);
typedef const CE_WCHAR *(*ReadTitle)(void);
typedef struct {
    CE_HANDLE window;
    uint32_t tick, published, published_controls;
    CE_HANDLE mapping;
    CE_HANDLE listener;
    volatile HomeRadioState *snapshot;
    ReadScalar source, band, drive;
    ReadStatus status, presets;
    void (*previous)(void), (*next)(void), (*open)(unsigned);
    ReadScalar ipod_connection, ipod_received, ipod_playback, aux_connection, usb_playback;
    ReadTitle ipod_title;
    void (*ipod_previous)(void), (*ipod_next)(void), (*ipod_toggle)(void);
    void (*usb_toggle)(void);
    int32_t published_title;
} AvBridge;
_Static_assert(sizeof(AvBridge) <= 128, "AV state exceeds the PE reservation");
extern AvBridge av_bridge;

CE_HANDLE GetModuleHandleW(const CE_WCHAR *);
void (*GetProcAddressW(CE_HANDLE, const CE_WCHAR *))(void);
CE_HANDLE FindWindowW(const CE_WCHAR *, const CE_WCHAR *);
uint32_t GetTickCount(void);
void i30_home_publish_radio(void);

static int32_t request_proc(CE_HANDLE window, uint32_t msg, uint32_t owner, int32_t value)
{
    if (msg == I30_HOME_RADIO_REQUEST && window == av_bridge.listener) {
        if (av_bridge.snapshot && av_bridge.snapshot->window == owner) {
            if (!av_bridge.snapshot->command)
                av_bridge.window = 0;
            i30_home_publish_radio();
        }
        return 0;
    }
    return DefWindowProcW(window, msg, owner, value);
}

static CE_HANDLE create_listener(void)
{
    static const CE_WCHAR name[] = L"I30.GD13MY.Home.Av.1";
    CE_HANDLE module = GetModuleHandleW(0);
    HomeWindowClass cls = {0, request_proc, 0, 0, module, 0, 0, 0, 0, name};
    if (!RegisterClassW(&cls) && GetLastError() != 1410U)
        return 0;
    return CreateWindowExW(0, name, L"", 0x80000000U, 0, 0, 0, 0, 0, 0, module, 0);
}

static unsigned media_source(unsigned source)
{
    /* Device IDs from LibSystem's native mode dispatch. The radio sample has its own band. */
    if (source >= 0xb8 && source <= 0xbb)
        return HOME_AV_DMB;
    if (source == 0xa1 || source == 0xa2)
        return HOME_AV_USB;
    if (source == 0xa5)
        return HOME_AV_IPOD;
    if (source >= 0xc0 && source <= 0xc3)
        return HOME_AV_AUX;
    if (source == 0xad)
        return HOME_AV_BT;
    return 0;
}

static int32_t publish_title(volatile HomeRadioState *snapshot, const CE_WCHAR *title)
{
    CE_WCHAR bounded[HOME_AV_TITLE_CAPACITY];
    unsigned len = 0;
    while (title && len < HOME_AV_TITLE_CAPACITY-1) {
        CE_WCHAR ch = title[len];
        if (!ch)
            break;
        bounded[len++] = ch >= 32 ? ch : L' ';
    }
    if (len && bounded[len-1] >= 0xd800 && bounded[len-1] <= 0xdbff)
        --len;
    bounded[len] = 0;
    unsigned i = 0;
    while (snapshot->title[i] == bounded[i]) {
        if (!bounded[i])
            return snapshot->title_version;
        ++i;
    }
    const int32_t writing = (int32_t)((uint32_t)snapshot->title_version + 1U);
    InterlockedExchange(&snapshot->title_version, writing);
    for (i = 0; i <= len; ++i)
        snapshot->title[i] = bounded[i];
    const int32_t ready = (int32_t)((uint32_t)writing + 1U);
    InterlockedExchange(&snapshot->title_version, ready);
    return ready;
}

void i30_home_publish_radio(void)
{
    AvBridge *bridge = &av_bridge;
    if (!bridge->snapshot) {
        const uint32_t now = GetTickCount();
        if (now - bridge->tick < 250)
            return;
        bridge->tick = now;
        bridge->mapping = CreateFileMappingW((CE_HANDLE)-1, 0, 4, 0, sizeof(HomeRadioState),
                                             I30_HOME_RADIO_MAPPING);
        if (bridge->mapping) {
            bridge->snapshot = MapViewOfFile(bridge->mapping, 2, 0, 0, sizeof(HomeRadioState));
            if (!bridge->snapshot) {
                CloseHandle(bridge->mapping);
                bridge->mapping = 0;
            } else {
                bridge->listener = create_listener();
                bridge->snapshot->listener = (uint32_t)(uintptr_t)bridge->listener;
            }
        }
    }
    volatile HomeRadioState *snapshot = bridge->snapshot;
    if (!snapshot || !snapshot->window) {
        bridge->window = 0;
        return;
    }
    if (!bridge->source || !bridge->status || !bridge->band) {
        CE_HANDLE system = GetModuleHandleW(L"LibSystem.dll");
        CE_HANDLE radio = GetModuleHandleW(L"LibRadio.dll");
        if (!system || !radio)
            return;
        bridge->source = (ReadScalar)GetProcAddressW(system, L"lSystemGetCurDevID");
        bridge->band = (ReadScalar)GetProcAddressW(radio, L"lRadioGetBand");
        bridge->status = (ReadStatus)GetProcAddressW(radio, L"lRadioGetRadioStatusData");
        bridge->presets = (ReadStatus)GetProcAddressW(radio, L"lRadioGetPresetPointer");
        bridge->previous = GetProcAddressW(radio, L"lRadioSeekDown");
        bridge->next = GetProcAddressW(radio, L"lRadioSeekUp");
        bridge->open = (void (*)(unsigned))GetProcAddressW(system, L"lSystemRequestDispChange");
        bridge->drive = (ReadScalar)GetProcAddressW(system, L"lSystemGetDriveState");
        CE_HANDLE ipod = GetModuleHandleW(L"LibIPOD.dll");
        if (ipod) {
            bridge->ipod_connection = (ReadScalar)GetProcAddressW(ipod, L"lIPODGetConnectStatus");
            bridge->ipod_received = (ReadScalar)GetProcAddressW(ipod, L"lIPODGetIsStatusReceived");
            bridge->ipod_playback = (ReadScalar)GetProcAddressW(ipod, L"lIPODGetPlayStatus");
            bridge->ipod_title = (ReadTitle)GetProcAddressW(ipod, L"lIPODGetTitle");
            bridge->ipod_previous = GetProcAddressW(ipod, L"lIPODPrev");
            bridge->ipod_next = GetProcAddressW(ipod, L"lIPODNext");
            bridge->ipod_toggle = GetProcAddressW(ipod, L"lIPODPlay");
        }
        CE_HANDLE aux = GetModuleHandleW(L"LibAUX.dll");
        if (aux)
            bridge->aux_connection = (ReadScalar)GetProcAddressW(aux, L"lAuxGetFlagConnect");
        CE_HANDLE usb = GetModuleHandleW(L"LibUSB.dll");
        if (usb) {
            bridge->usb_playback = (ReadScalar)GetProcAddressW(usb, L"lUSBmmGetPlayStatus");
            bridge->usb_toggle = GetProcAddressW(usb, L"lUSBmmPause");
        }
        if (!bridge->source || !bridge->status || !bridge->band)
            return;
    }
    const unsigned source = bridge->source();
    unsigned sample = 0;
    if (source == 1 || source == 0x71 || source == 0x81 || source == 0x82) {
        const unsigned band = bridge->band();
        const unsigned *status = bridge->status();
        const unsigned frequency = status ? status[0] : 0;
        if ((band == 0x71 && frequency >= 500 && frequency <= 1800) ||
            ((band == 0x81 || band == 0x82) && frequency >= 8750 && frequency <= 10800))
        {
            sample = (band << 16) | frequency;
            const unsigned *presets = bridge->presets ? bridge->presets() : 0;
            for (unsigned i = 0; presets && i < 6; ++i)
                if (presets[i] == frequency)
                    sample |= 1U << (24 + i);
        }
    }
    CE_HANDLE panel = FindWindowW(I30_HOME_PANEL_CLASS, 0);
    if (panel && snapshot->window == (uint32_t)(uintptr_t)panel) {
        unsigned controls = media_source(source);
        void (*previous)(void) = sample ? bridge->previous : 0;
        void (*next)(void) = sample ? bridge->next : 0;
        const CE_WCHAR *title = 0;
        void (*toggle)(void) = 0;
        if (controls == HOME_AV_USB && bridge->usb_playback) {
            /* .061 LibUSB maps codec playback and pause to 2 and 3.
             * Its Pause export switches between the two stock states. */
            const unsigned playback = bridge->usb_playback();
            if (playback == 2 || playback == 3) {
                controls |= HOME_AV_MEDIA_READY | (playback == 2 ? HOME_AV_PLAYING : HOME_AV_PAUSED);
                toggle = bridge->usb_toggle;
            }
        } else if (controls == HOME_AV_IPOD && bridge->ipod_connection) {
            if (bridge->ipod_connection() >= 2) {
                controls |= HOME_AV_MEDIA_READY;
                previous = bridge->ipod_previous;
                next = bridge->ipod_next;
                if (bridge->ipod_received && bridge->ipod_received()) {
                    if (bridge->ipod_title)
                        title = bridge->ipod_title();
                    const unsigned playback = bridge->ipod_playback ? bridge->ipod_playback() : 3;
                    if (playback <= 2) {
                        controls |= playback == 1 ? HOME_AV_PLAYING :
                                    playback == 2 ? HOME_AV_PAUSED : HOME_AV_STOPPED;
                        toggle = bridge->ipod_toggle;
                    }
                }
            } else {
                controls |= HOME_AV_MEDIA_WAITING;
            }
        } else if (controls == HOME_AV_AUX && bridge->aux_connection) {
            const unsigned connected = bridge->aux_connection();
            if (connected <= 1)
                controls |= connected ? HOME_AV_MEDIA_READY : HOME_AV_MEDIA_WAITING;
        }
        if (bridge->drive && bridge->drive() == 0) {
            if ((sample || controls) && bridge->listener) {
                if (previous && next)
                    controls |= HOME_AV_CAN_SEEK;
                if (toggle)
                    controls |= HOME_AV_CAN_PLAY_PAUSE;
                if (bridge->open)
                    controls |= HOME_AV_CAN_OPEN;
            }
        }
        snapshot->sample = sample;
        snapshot->controls = controls;
        const int32_t title_version = publish_title(snapshot, title);
        if (snapshot->command) {
            const uint32_t tick = snapshot->request_tick;
            const uint32_t owner = snapshot->window;
            const uint32_t context = snapshot->request_context;
            const int32_t command = InterlockedExchange(&snapshot->command, 0);
            if (command && panel && owner == (uint32_t)(uintptr_t)panel &&
                context == home_source_context(sample, controls) &&
                GetTickCount() - tick <= 1500 && i30_stock_display_safe()) {
                if (command == HOME_AV_PREVIOUS && (controls & HOME_AV_CAN_SEEK))
                    previous();
                else if (command == HOME_AV_NEXT && (controls & HOME_AV_CAN_SEEK))
                    next();
                else if (command == HOME_AV_OPEN && (controls & HOME_AV_CAN_OPEN))
                    bridge->open(3);
                else if (command == HOME_AV_PLAY_PAUSE && (controls & HOME_AV_CAN_PLAY_PAUSE))
                    toggle();
            }
        }
        if ((bridge->window != panel || sample != bridge->published || controls != bridge->published_controls ||
             title_version != bridge->published_title) &&
            PostMessageW(panel, I30_HOME_RADIO_CHANGED, sample, (int32_t)controls)) {
            bridge->window = panel;
            bridge->published = sample;
            bridge->published_controls = controls;
            bridge->published_title = title_version;
        }
    }
}
