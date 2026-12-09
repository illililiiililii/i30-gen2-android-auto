/* Read the radio state on the stock AV application's dispatch thread. */
#include "gd13my_home_radio.h"
#include "ce_aa_native_win.h"

typedef unsigned (*ReadScalar)(void);
typedef const unsigned *(*ReadStatus)(void);
typedef struct {
    CE_HANDLE window;
    uint32_t tick, published, published_controls;
    CE_HANDLE mapping;
    CE_HANDLE listener;
    volatile HomeRadioState *snapshot;
    ReadScalar source, band, drive;
    ReadStatus status, presets;
    void (*previous)(void), (*next)(void), (*open)(unsigned);
    ReadScalar ipod_connection, aux_connection;
    void (*ipod_previous)(void), (*ipod_next)(void);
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
        if (av_bridge.snapshot && av_bridge.snapshot->window == owner)
            i30_home_publish_radio();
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
            bridge->ipod_previous = GetProcAddressW(ipod, L"lIPODPrev");
            bridge->ipod_next = GetProcAddressW(ipod, L"lIPODNext");
        }
        CE_HANDLE aux = GetModuleHandleW(L"LibAUX.dll");
        if (aux)
            bridge->aux_connection = (ReadScalar)GetProcAddressW(aux, L"lAuxGetFlagConnect");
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
    volatile HomeRadioState *snapshot = bridge->snapshot;
    if (snapshot) {
        unsigned controls = media_source(source);
        void (*previous)(void) = sample ? bridge->previous : 0;
        void (*next)(void) = sample ? bridge->next : 0;
        if (controls == HOME_AV_IPOD && bridge->ipod_connection) {
            if (bridge->ipod_connection() >= 2) {
                controls |= HOME_AV_MEDIA_READY;
                previous = bridge->ipod_previous;
                next = bridge->ipod_next;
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
                if (bridge->open)
                    controls |= HOME_AV_CAN_OPEN;
            }
        }
        snapshot->sample = sample;
        snapshot->controls = controls;
        if (snapshot->command) {
            const uint32_t tick = snapshot->request_tick;
            const uint32_t owner = snapshot->window;
            const int32_t command = InterlockedExchange(&snapshot->command, 0);
            if (command && panel && owner == (uint32_t)(uintptr_t)panel &&
                GetTickCount() - tick <= 1500 && i30_stock_display_safe()) {
                if (command == HOME_AV_PREVIOUS && (controls & HOME_AV_CAN_SEEK))
                    previous();
                else if (command == HOME_AV_NEXT && (controls & HOME_AV_CAN_SEEK))
                    next();
                else if (command == HOME_AV_OPEN && (controls & HOME_AV_CAN_OPEN))
                    bridge->open(3);
            }
        }
    }

    if (bridge->window != panel) {
        bridge->window = panel;
        bridge->published = UINT32_MAX;
        bridge->published_controls = UINT32_MAX;
    }
    const unsigned controls = snapshot ? snapshot->controls : 0;
    if (panel && snapshot && snapshot->window == (uint32_t)(uintptr_t)panel &&
        (sample != bridge->published || controls != bridge->published_controls) &&
        PostMessageW(panel, I30_HOME_RADIO_CHANGED, sample, (int32_t)controls)) {
        bridge->published = sample;
        bridge->published_controls = controls;
    }
}
