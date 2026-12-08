#include "ce_aa_usb.h"
#include "ce_aa_usb_session.h"
#include "ce_startup_pref.h"

#define WIDE_STRING_(text) L##text
#define WIDE_STRING(text) WIDE_STRING_(text)

int32_t RegCreateKeyExW(CE_HANDLE, const CE_WCHAR *, uint32_t, CE_WCHAR *, uint32_t,
                       uint32_t, void *, CE_HANDLE *, uint32_t *);
int32_t RegSetValueExW(CE_HANDLE, const CE_WCHAR *, uint32_t, uint32_t, const void *, uint32_t);
int32_t RegCloseKey(CE_HANDLE);
int32_t RegDeleteKeyW(CE_HANDLE, const CE_WCHAR *);
uint32_t GetLastError(void);
uint32_t GetFileAttributesW(const CE_WCHAR *);
uint32_t WaitForMultipleObjects(uint32_t, const CE_HANDLE *, int, uint32_t);

enum { WIN_FILE_NOT_FOUND = 2, WIN_PATH_NOT_FOUND = 3, WIN_ACCESS_DENIED = 5,
       WIN_ALREADY_EXISTS = 183, WIN_WAIT_TIMEOUT = 258, REG_CREATED_NEW_KEY = 1, REG_SZ = 1 };
#define HKLM ((CE_HANDLE)0x80000002U)

static const CE_WCHAR autostart[] = WIDE_STRING(I30_USB_STARTUP_PREF);
int i30_usb_file_exists(const CE_WCHAR *path)
{
    uint32_t attrs = GetFileAttributesW(path);
    return attrs != 0xffffffffU && !(attrs & 0x10U);
}
/* GD13MY .061 USB host groups are decimal VID_PID, device class, interface class. */
#define LOAD_CLIENTS L"Drivers\\USB\\LoadClients\\"
static const CE_WCHAR *const client_keys[] = {
    L"Drivers\\USB\\ClientDrivers\\" I30_AA_DRIVER_ID,
    LOAD_CLIENTS L"6353_11520\\Default\\255\\" I30_AA_DRIVER_ID,
    LOAD_CLIENTS L"6353_11521\\Default\\255\\" I30_AA_DRIVER_ID,
    LOAD_CLIENTS L"6353_11524\\Default\\255\\" I30_AA_DRIVER_ID,
    LOAD_CLIENTS L"6353_11525\\Default\\255\\" I30_AA_DRIVER_ID,
    LOAD_CLIENTS L"1256_26720\\Default\\Default\\" I30_AA_DRIVER_ID,
};

static CE_HANDLE new_event(const CE_WCHAR *name)
{
    CE_HANDLE event = CreateEventW(0, 1, 0, name);
    if (event && GetLastError() == WIN_ALREADY_EXISTS) {
        CloseHandle(event);
        return 0;
    }
    return event;
}

static int register_clients(uint32_t *created)
{
    for (unsigned i = 0; i < sizeof(client_keys) / sizeof(client_keys[0]); ++i) {
        CE_HANDLE key;
        uint32_t disposition;
        int status = RegCreateKeyExW(HKLM, client_keys[i], 0, 0, 0, 0, 0, &key, &disposition);
        if (status)
            return 0;
        /* A listener that exited abnormally can leave our keys behind. Reuse
         * them instead of refusing every later attach. Remember exactly which
         * keys this run created; a count cannot express a gap in the list. */
        if (disposition == REG_CREATED_NEW_KEY)
            *created |= 1U << i;
        if (i)
            status = RegSetValueExW(key, L"DLL", 0, REG_SZ, I30_AA_DRIVER_PATH,
                                    sizeof(I30_AA_DRIVER_PATH));
        RegCloseKey(key);
        if (status)
            return 0;
    }
    return 1;
}

static int unregister_client(const CE_WCHAR *path)
{
    for (unsigned attempt = 0; attempt < 4; ++attempt) {
        int32_t result = RegDeleteKeyW(HKLM, path);
        if (!result || result == WIN_FILE_NOT_FOUND || result == WIN_PATH_NOT_FOUND)
            return 1;
        if (result != WIN_ACCESS_DENIED || attempt == 3)
            return 0;
        /* A client that is detaching can briefly retain the temporary key. */
        Sleep(50);
    }
    return 0;
}

enum { PROJECTION_CANCEL, PROJECTION_SWITCH, PROJECTION_VERSION, PROJECTION_MEDIA,
       PROJECTION_AUTH, PROJECTION_APPROVAL, PROJECTION_AUTH_FAILED, PROJECTION_MEDIA_FAILED,
       PROJECTION_FAILURE, PROJECTION_READY, PROJECTION_SIGNAL_COUNT };

static void wait_for_projection(const CE_HANDLE *events, I30UsbStatus report, void *context)
{
    static const enum I30UsbProjectionStatus states[] = {
        I30_USB_UNAVAILABLE, I30_USB_CONNECTING, I30_USB_AUTHENTICATING, I30_USB_MEDIA,
        I30_USB_AUTH_REQUIRED, I30_USB_APPROVAL, I30_USB_AUTH_FAILED, I30_USB_MEDIA_FAILED,
        I30_USB_VERSION_FAILED, I30_USB_RECONNECT
    };
    enum I30UsbProjectionStatus status = I30_USB_WAITING;
    report(context, status);
    for (;;) {
        unsigned result = WaitForMultipleObjects(PROJECTION_SIGNAL_COUNT, events, 0, 0xffffffffU);
        if (result == PROJECTION_CANCEL)
            return;
        if (result >= PROJECTION_SIGNAL_COUNT || !EventModify(events[result], 2U)) { /* EVENT_RESET */
            report(context, I30_USB_UNAVAILABLE);
            return;
        }
        /* The legacy USB test reports READY after any successful version exchange. */
        if (result == PROJECTION_READY && (status == I30_USB_AUTH_REQUIRED || status == I30_USB_APPROVAL ||
            status == I30_USB_AUTH_FAILED || status == I30_USB_MEDIA_FAILED))
            continue;
        status = states[result];
        report(context, status);
    }
}

static const CE_WCHAR *listen(enum I30UsbListenMode mode, CE_HANDLE cancel,
                             I30UsbStatus report, void *context)
{
    static const CE_WCHAR *const phase_names[] = {I30_AA_VERSION, I30_AA_MEDIA, I30_AA_AUTH_REQUIRED,
        I30_AA_APPROVAL, I30_AA_AUTH_FAILED, I30_AA_MEDIA_FAILED};
    CE_HANDLE gate, switching, signals[3];
    CE_HANDLE events[PROJECTION_SIGNAL_COUNT];
    unsigned opened = 0;
    const CE_WCHAR *message = L"Could not create the USB test session.";
    const int automatic = mode == I30_USB_AUTOSTART;
    const uint32_t wait_ms = automatic ? 1000 : 35000;
    uint32_t created = 0;
    int clean = 1;
    gate = new_event(I30_AA_GATE);
    if (!gate)
        return L"A USB connection test is already running.";
    switching = new_event(I30_AA_SWITCH);
    signals[0] = new_event(I30_AA_READY);
    signals[1] = new_event(I30_AA_FAILURE);
    signals[2] = cancel;
    if (report) {
        events[PROJECTION_CANCEL] = cancel;
        events[PROJECTION_SWITCH] = switching;
        events[PROJECTION_FAILURE] = signals[1];
        events[PROJECTION_READY] = signals[0];
        for (; opened < sizeof(phase_names) / sizeof(phase_names[0]); ++opened) {
            events[PROJECTION_VERSION + opened] = new_event(phase_names[opened]);
            if (!events[PROJECTION_VERSION + opened])
                break;
        }
    }
    if (switching && signals[0] && signals[1] &&
        (!report || (cancel && opened == sizeof(phase_names) / sizeof(phase_names[0])))) {
        message = L"Could not register the USB test driver.";
        if (register_clients(&created)) {
            OutputDebugStringW(L"i30 USB attach ready. Connect Samsung phone.\r\n");
            if (report) {
                wait_for_projection(events, report, context);
                message = L"Android Auto projection listener stopped.";
            } else do {
                uint32_t result = WaitForMultipleObjects(cancel ? 3 : 2, signals, 0, wait_ms);
                if (cancel && result == 2) {
                    message = L"Android Auto projection closed.";
                    break;
                }
                if (result <= 1U) {
                    message = result == 0U ?
                        L"Phone answered the Android Auto version request.\r\nProjection setup is pending." :
                        L"USB accessory found, but the version request failed.";
                    if (automatic) {
                        if (!EventModify(signals[result], 2U)) { /* EVENT_RESET */
                            message = L"The Android Auto USB status event could not be reset.";
                            break;
                        }
                        OutputDebugStringW(message);
                        OutputDebugStringW(L"\r\n");
                        if (automatic && result == 0U)
                            break; /* Hand off only after the listener has released its temporary USB driver. */
                    }
                } else if (result != WIN_WAIT_TIMEOUT) {
                    message = L"The USB connection test could not wait for the phone.";
                    break;
                } else if (!automatic) {
                    message = WaitForSingleObject(switching, 0) == 0U ?
                        L"The phone did not reappear in USB accessory mode." :
                        L"No supported phone attached. Unplug and connect after starting the test.";
                }
            } while (automatic && i30_usb_file_exists(autostart));
            if (automatic && !i30_usb_file_exists(autostart))
                message = L"Android Auto auto-connect stopped.";
        }
    }
    SetEvent(gate);
    for (unsigned i = sizeof(client_keys) / sizeof(client_keys[0]); i; ) {
        --i;
        if (created & (1U << i))
            clean = unregister_client(client_keys[i]) && clean;
    }
    if (!clean)
        message = L"USB test ended, but the temporary driver registration could not be removed.";
    while (opened)
        CloseHandle(events[PROJECTION_VERSION + --opened]);
    if (signals[1])
        CloseHandle(signals[1]);
    if (signals[0])
        CloseHandle(signals[0]);
    if (switching)
        CloseHandle(switching);
    CloseHandle(gate);
    return message;
}

const CE_WCHAR *i30_usb_listen(enum I30UsbListenMode mode, CE_HANDLE cancel)
{
    return listen(mode, cancel, 0, 0);
}

const CE_WCHAR *i30_usb_project(CE_HANDLE cancel, I30UsbStatus report, void *context)
{
    return listen(I30_USB_PROJECTION, cancel, report, context);
}

