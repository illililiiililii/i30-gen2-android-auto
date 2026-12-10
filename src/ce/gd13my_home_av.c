/* Read the radio state on the stock AV application's dispatch thread. */
#include "gd13my_home_radio.h"
#include "gd13my_home_clock.h"
#include "ce_aa_native_win.h"

typedef unsigned (*ReadScalar)(void);
typedef const unsigned *(*ReadStatus)(void);
typedef const CE_WCHAR *(*ReadTitle)(void);
typedef struct {
    uint32_t duration;
    const CE_WCHAR *title;
    uint32_t remaining[4];
} UsbFileInfo;
_Static_assert(sizeof(UsbFileInfo) == 24, "Unexpected .061 USB file info size");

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
    int (*usb_file)(UsbFileInfo *);
    void (*usb_previous)(unsigned, unsigned), (*usb_next)(unsigned, unsigned);
    void (*preset_read)(unsigned);
    int32_t published_title;
    uint32_t clock_tick;
    uint32_t usb_load_sample;
    ReadScalar dmb_signal;
} AvBridge;
_Static_assert(sizeof(AvBridge) <= 132, "AV state exceeds the PE reservation");
extern AvBridge av_bridge;

CE_HANDLE GetModuleHandleW(const CE_WCHAR *);
void (*GetProcAddressW(CE_HANDLE, const CE_WCHAR *))(void);
CE_HANDLE FindWindowW(const CE_WCHAR *, const CE_WCHAR *);
CE_HANDLE GetForegroundWindow(void);
uint32_t GetWindowThreadProcessId(CE_HANDLE, uint32_t *);
uint32_t GetTickCount(void);
void i30_home_publish_radio(void);

void i30_home_usb_load(unsigned status)
{
    /* Cache the result already obtained by the stock USB status screen.
     * Calling lUSBGetLoadStatus here again can open the storage driver. */
    av_bridge.usb_load_sample = status <= 15 ? (GetTickCount() << 4) | status : 0;
}

static unsigned usb_load_flags(uint32_t sample)
{
    if (!sample || ((GetTickCount() - (sample >> 4)) & 0x0fffffffU) > 2000)
        return 0;
    switch (sample & 15U) {
    case 0: return HOME_AV_MEDIA_WAITING;
    case 2: return HOME_AV_MEDIA_EMPTY;
    case 3: return HOME_AV_MEDIA_LOADING;
    case 4: case 5: case 6: case 7: case 15: return HOME_AV_MEDIA_ERROR;
    default: return 0;
    }
}

int i30_home_clock_key(const uint8_t *packet)
{
    /* The V850 sends E0 02 75 01 for the short CLOCK action and 02
     * for the held action. This hook runs only in the stock short branch. */
    if (!packet || packet[0] != 0xe0 || packet[1] != 2 || packet[2] != 0x75 || packet[3] != 1)
        return 0;
    CE_HANDLE listener = FindWindowW(I30_HOME_CLOCK_CLASS,0);
    if (!listener)
        return 0;
    if (!i30_stock_display_safe() || FindWindowW(I30_HOME_PROJECTION_CLASS,0))
        return 1;
    if (FindWindowW(I30_HOME_PANEL_CLASS,0)) {
        /* AV can already own the display while the nav thread is closing its Home window. */
        CE_HANDLE foreground = GetForegroundWindow();
        uint32_t foreground_pid = 0, av_pid = 0;
        if (!foreground || !av_bridge.listener ||
            !GetWindowThreadProcessId(foreground,&foreground_pid) ||
            !GetWindowThreadProcessId(av_bridge.listener,&av_pid) || !av_pid || foreground_pid != av_pid)
            return 1;
    }
    const uint32_t now = GetTickCount();
    if (av_bridge.clock_tick && now - av_bridge.clock_tick < 400)
        return 1;
    CE_HANDLE system = GetModuleHandleW(L"LibSystem.dll");
    if (!system)
        return 0;
    void (*change_display)(unsigned) =
        (void (*)(unsigned))GetProcAddressW(system,L"lSystemRequestDispChange");
    if (!change_display || !PostMessageW(listener,I30_HOME_CLOCK_REQUEST,now,0))
        return 0;
    av_bridge.clock_tick = now;
    change_display(2);
    return 1;
}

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

static int valid_frequency(unsigned band, unsigned frequency)
{
    return (band == 0x71 && frequency >= 500 && frequency <= 1800) ||
           ((band == 0x81 || band == 0x82) && frequency >= 8750 && frequency <= 10800);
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
        bridge->preset_read = (void (*)(unsigned))GetProcAddressW(radio, L"lRadioPresetRead");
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
        CE_HANDLE dmb = GetModuleHandleW(L"LibDMB.dll");
        if (dmb)
            bridge->dmb_signal = (ReadScalar)GetProcAddressW(dmb, L"lTDMBGetSignalStatus");
        CE_HANDLE usb = GetModuleHandleW(L"LibUSB.dll");
        if (usb) {
            bridge->usb_playback = (ReadScalar)GetProcAddressW(usb, L"lUSBmmGetPlayStatus");
            bridge->usb_toggle = GetProcAddressW(usb, L"lUSBmmPause");
            bridge->usb_file = (int (*)(UsbFileInfo *))GetProcAddressW(usb, L"lUSBmmGetCurFileInfo");
            bridge->usb_previous = (void (*)(unsigned,unsigned))GetProcAddressW(usb, L"lUSBmmPrev");
            bridge->usb_next = (void (*)(unsigned,unsigned))GetProcAddressW(usb, L"lUSBmmNext");
        }
        if (!bridge->source || !bridge->status || !bridge->band)
            return;
    }
    const unsigned source = bridge->source();
    const unsigned source_flags = media_source(source);
    if (source_flags != HOME_AV_USB)
        bridge->usb_load_sample = 0;
    unsigned sample = 0;
    unsigned available_presets = 0;
    if (source == 1 || source == 0x71 || source == 0x81 || source == 0x82) {
        const unsigned band = bridge->band();
        const unsigned *status = bridge->status();
        const unsigned frequency = status ? status[0] : 0;
        if (valid_frequency(band, frequency)) {
            sample = (band << 16) | frequency;
            const unsigned *presets = bridge->presets ? bridge->presets() : 0;
            for (unsigned i = 0; presets && i < HOME_AV_PRESET_COUNT; ++i) {
                if (valid_frequency(band, presets[i]))
                    available_presets |= 1U << (HOME_AV_PRESET_SHIFT + i);
                if (presets[i] == frequency)
                    sample |= 1U << (24 + i);
            }
        }
    }
    CE_HANDLE panel = FindWindowW(I30_HOME_PANEL_CLASS, 0);
    if (panel && snapshot->window == (uint32_t)(uintptr_t)panel) {
        unsigned controls = source_flags;
        void (*previous)(void) = sample ? bridge->previous : 0;
        void (*next)(void) = sample ? bridge->next : 0;
        const CE_WCHAR *title = 0;
        void (*toggle)(void) = 0;
        int usb_seek = 0;
        if (controls == HOME_AV_USB && bridge->usb_playback) {
            /* .061 LibUSB maps codec playback and pause to 2 and 3.
             * Its Pause export switches between the two stock states. */
            const unsigned playback = bridge->usb_playback();
            if (playback == 2 || playback == 3) {
                controls |= HOME_AV_MEDIA_READY | (playback == 2 ? HOME_AV_PLAYING : HOME_AV_PAUSED);
                toggle = bridge->usb_toggle;
                usb_seek = bridge->usb_previous && bridge->usb_next;
                UsbFileInfo file;
                file.title = 0;
                if (bridge->usb_file && bridge->usb_file(&file) == 0)
                    title = file.title;
            } else {
                controls |= usb_load_flags(bridge->usb_load_sample);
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
        } else if (controls == HOME_AV_DMB && bridge->dmb_signal) {
            /* The .061 AV indicators map 0 and 3 to no bars, 1 and 2 to signal bars. */
            const unsigned signal = bridge->dmb_signal();
            if (signal <= 3)
                controls |= signal == 1 || signal == 2 ? HOME_AV_MEDIA_READY : HOME_AV_MEDIA_WAITING;
        }
        if (bridge->drive && bridge->drive() == 0) {
            if ((sample || controls) && bridge->listener) {
                if ((previous && next) || usb_seek)
                    controls |= HOME_AV_CAN_SEEK;
                if (sample && bridge->preset_read)
                    controls |= available_presets;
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
                if ((command == HOME_AV_PREVIOUS || command == HOME_AV_NEXT) &&
                    (controls & HOME_AV_CAN_SEEK)) {
                    if (usb_seek)
                        (command == HOME_AV_PREVIOUS ? bridge->usb_previous : bridge->usb_next)(1, 0);
                    else
                        (command == HOME_AV_PREVIOUS ? previous : next)();
                } else if (command >= HOME_AV_PRESET_FIRST &&
                           command < HOME_AV_PRESET_FIRST + HOME_AV_PRESET_COUNT) {
                    const unsigned index = (unsigned)command - HOME_AV_PRESET_FIRST;
                    if (controls & (1U << (HOME_AV_PRESET_SHIFT + index)))
                        bridge->preset_read(index);
                } else if (command == HOME_AV_OPEN && (controls & HOME_AV_CAN_OPEN))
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
