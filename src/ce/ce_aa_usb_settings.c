#include "ce_aa_usb.h"
#include "ce_aa_usb_session.h"
#include "ce_aa_projection.h"
#include "ce_aa_acceleration.h"
#include "ce_aa_ui.h"
#include "ce_startup_pref.h"

#define WIDE_STRING_(text) L##text
#define WIDE_STRING(text) WIDE_STRING_(text)

int DeleteFileW(const CE_WCHAR *);
CE_HANDLE GetModuleHandleW(const CE_WCHAR *);
CE_HANDLE GetDlgItem(CE_HANDLE, int);
int32_t SendMessageW(CE_HANDLE, uint32_t, uint32_t, int32_t);
int PostMessageW(CE_HANDLE, uint32_t, uint32_t, int32_t);
int SetWindowPos(CE_HANDLE, CE_HANDLE, int, int, int, int, uint32_t);
int EndDialog(CE_HANDLE, int);
int InvalidateRect(CE_HANDLE, const CeRect *, int);
int ValidateRect(CE_HANDLE, const CeRect *);
CE_HANDLE GetDCEx(CE_HANDLE, CE_HANDLE, uint32_t);
int ReleaseDC(CE_HANDLE, CE_HANDLE);
CE_HANDLE GetForegroundWindow(void);
CE_HANDLE FindWindowW(const CE_WCHAR *, const CE_WCHAR *);
int32_t GetWindowLongW(CE_HANDLE, int);
int32_t SetWindowLongW(CE_HANDLE, int, int32_t);
uintptr_t SetTimer(CE_HANDLE, uintptr_t, unsigned, void *);
const CE_WCHAR *GetCommandLineW(void);
int SetSystemTime(const uint16_t *time);
typedef int (*DialogProc)(CE_HANDLE, uint32_t, uint32_t, int32_t);
int DialogBoxIndirectParamW(CE_HANDLE, const void *, CE_HANDLE, DialogProc, int32_t);

enum { WIN_WAIT_TIMEOUT = 258 };
static const CE_WCHAR autostart[] = WIDE_STRING(I30_USB_STARTUP_PREF);
static const CE_WCHAR boot_auto[] = WIDE_STRING(I30_BOOT_AUTO_PREF);
static const CE_WCHAR safe_mode[] = WIDE_STRING(I30_SAFE_MODE_PREF);
static const CE_WCHAR boot_wake_gate[] = L"I30.GD13MY.BootWake.1";
static const CE_WCHAR projection_class[] = L"I30.GD13MY.NavigationProjection.1";

enum { SAVE = 1, CANCEL = 2, AUTO_CHECK = 1003, BOOT_CHECK, STOCK_AUDIO, USB_AUDIO,
       ACCEL_SOFTWARE, ACCEL_NEON, ACCEL_DDRAW, ACCEL_DSP };
/* Keep this title in sync with the stock menu's foreground-existing lookup. */
#define SETTINGS_TITLE L"Android Auto"
#define STARTUP_LABEL L"USB 연결 시"
#define BOOT_LABEL L"부팅 시"
#define STOCK_AUDIO_LABEL L"순정 블루투스 우선"
#define USB_AUDIO_LABEL L"USB 오디오"
#ifdef I30_RUNTIME_ACCELERATION
static const enum I30Acceleration acceleration_choices[] = {
    I30_ACCEL_SOFTWARE, I30_ACCEL_NEON, I30_ACCEL_DDRAW, I30_ACCEL_DSP
};
#define SOFTWARE_LABEL L"기본"
#define NEON_LABEL L"CPU 가속"
#define DDRAW_LABEL L"표시 가속"
#define DSP_LABEL L"영상 가속 (시험)"
#endif
/* WinCE lays out the template in dialog units. Move the buttons to the same
 * 800×480 pixel grid used by the projection window before the first paint. */
#define CONTROL_TEMPLATE(caption) struct __attribute__((packed, aligned(4))) { \
    uint32_t style, extended; uint16_t x, y, w, h, id, kind, class_id; \
    CE_WCHAR label[sizeof(caption) / sizeof(CE_WCHAR)]; uint16_t extra; \
}
static const struct __attribute__((packed, aligned(4))) {
    uint32_t style, extended;
    uint16_t count, x, y, w, h, menu, class_id;
    CE_WCHAR text[sizeof(SETTINGS_TITLE) / sizeof(CE_WCHAR)];
    CONTROL_TEMPLATE(STARTUP_LABEL) auto_checkbox __attribute__((aligned(4)));
    CONTROL_TEMPLATE(BOOT_LABEL) boot_checkbox __attribute__((aligned(4)));
    CONTROL_TEMPLATE(STOCK_AUDIO_LABEL) stock_audio;
    CONTROL_TEMPLATE(USB_AUDIO_LABEL) usb_audio;
#ifdef I30_RUNTIME_ACCELERATION
    CONTROL_TEMPLATE(SOFTWARE_LABEL) software;
    CONTROL_TEMPLATE(NEON_LABEL) neon;
    CONTROL_TEMPLATE(DDRAW_LABEL) ddraw;
    CONTROL_TEMPLATE(DSP_LABEL) dsp;
#endif
    CONTROL_TEMPLATE(L"저장") save;
    CONTROL_TEMPLATE(L"닫기") cancel;
} settings = {
#ifdef I30_RUNTIME_ACCELERATION
    0x86000000, 0, 10, 0, 0, 220, 170, 0, 0, SETTINGS_TITLE,
#else
    0x86000000, 0, 6, 0, 0, 220, 143, 0, 0, SETTINGS_TITLE,
#endif
#define BUTTON(id, label) {0x5001000b, 0, 0, 0, 1, 1, id, 0xffff, 0x80, label, 0}
    BUTTON(AUTO_CHECK, STARTUP_LABEL),
    BUTTON(BOOT_CHECK, BOOT_LABEL),
    BUTTON(STOCK_AUDIO, STOCK_AUDIO_LABEL),
    BUTTON(USB_AUDIO, USB_AUDIO_LABEL),
#ifdef I30_RUNTIME_ACCELERATION
    BUTTON(ACCEL_SOFTWARE, SOFTWARE_LABEL), BUTTON(ACCEL_NEON, NEON_LABEL),
    BUTTON(ACCEL_DDRAW, DDRAW_LABEL), BUTTON(ACCEL_DSP, DSP_LABEL),
#endif
    BUTTON(SAVE, L"저장"), BUTTON(CANCEL, L"닫기"),
#undef BUTTON
};
#undef CONTROL_TEMPLATE

typedef struct {
    CE_HANDLE body;
    int usb_auto, boot_auto_enabled, usb_audio, save_failed;
    enum I30Acceleration acceleration;
} SettingsView;

static const struct {
    unsigned id;
    const CE_WCHAR *caption;
    CeRect rect;
} controls[] = {
    {AUTO_CHECK, STARTUP_LABEL, {225, 111, 482, 167}},
    {BOOT_CHECK, BOOT_LABEL, {494, 111, 752, 167}},
    {STOCK_AUDIO, STOCK_AUDIO_LABEL, {225, 201, 482, 257}},
    {USB_AUDIO, USB_AUDIO_LABEL, {494, 201, 752, 257}},
#ifdef I30_RUNTIME_ACCELERATION
    {ACCEL_SOFTWARE, SOFTWARE_LABEL, {225, 291, 326, 347}},
    {ACCEL_NEON, NEON_LABEL, {338, 291, 454, 347}},
    {ACCEL_DDRAW, DDRAW_LABEL, {466, 291, 583, 347}},
    {ACCEL_DSP, DSP_LABEL, {595, 291, 752, 347}},
#endif
    {CANCEL, L"닫기", {508, 403, 626, 457}},
    {SAVE, L"저장", {638, 403, 756, 457}},
};

static int save_preference(const CE_WCHAR *path, int value)
{
    if (value) {
        CE_HANDLE file = CreateFileW(path, 0x40000000, 0, 0, 2, 0x80, 0);
        return file != (CE_HANDLE)-1 && CloseHandle(file);
    }
    if (DeleteFileW(path))
        return 1;
    uint32_t error = GetLastError();
    return error == 2 || error == 3;
}

static int save_settings(const SettingsView *view)
{
    if (view->usb_audio != i30_usb_file_exists(I30_AA_USB_AUDIO_PREF) &&
        !save_preference(I30_AA_USB_AUDIO_PREF, view->usb_audio))
        return 0;
#ifdef I30_RUNTIME_ACCELERATION
    int WriteFile(CE_HANDLE, const void *, uint32_t, uint32_t *, void *);
    int FlushFileBuffers(CE_HANDLE);
    if (view->acceleration != i30_acceleration_preference()) {
        const uint8_t value = (uint8_t)view->acceleration;
        uint32_t count;
        CE_HANDLE file = CreateFileW(I30_ACCELERATION_PATH, 0x40000000U, 0, 0, 2, 0x80, 0);
        if (file == (CE_HANDLE)-1)
            return 0;
        int complete = WriteFile(file, &value, sizeof(value), &count, 0) && count == sizeof(value);
        if (complete)
            complete = FlushFileBuffers(file);
        if (!CloseHandle(file) || !complete)
            return 0;
        /* A failed read must not be mistaken for the software default. */
        file = CreateFileW(I30_ACCELERATION_PATH, 0x80000000U, 1, 0, 3, 0x80, 0);
        if (file == (CE_HANDLE)-1)
            return 0;
        uint8_t stored[2];
        complete = ReadFile(file, stored, sizeof(stored), &count, 0) &&
                   count == sizeof(value) && stored[0] == value;
        if (!CloseHandle(file) || !complete)
            return 0;
    }
#endif
    /* Do not enable an automatic launch if saving the media settings failed. */
    if (view->usb_auto != i30_usb_file_exists(autostart) && !save_preference(autostart, view->usb_auto))
        return 0;
    if (view->boot_auto_enabled != i30_usb_file_exists(boot_auto) && !save_preference(boot_auto, view->boot_auto_enabled))
        return 0;
    OutputDebugStringW(L"i30 Android Auto settings saved.\r\n");
    return 1;
}

static const CE_WCHAR *test_usb(int automatic)
{
    if (i30_usb_file_exists(safe_mode))
        return L"Android Auto is disabled in safe mode.";
    if (automatic)
        DeleteFileW(WIDE_STRING(I30_USB_AUTO_PENDING_PREF));
    const CE_WCHAR *result = i30_usb_file_exists(I30_AA_DRIVER_PATH) ?
        i30_usb_listen(automatic ? I30_USB_AUTOSTART : I30_USB_TEST, 0) : L"The USB client DLL is missing.";
    if (automatic && result && result[0] == L'P') {
        /* The automatic listener exits and releases its USB gate before publishing this handoff. */
        static const CE_WCHAR ready[] = L"Phone answered the Android Auto version request.\r\nProjection setup is pending.";
        unsigned i = 0;
        while (ready[i] && result[i] == ready[i]) ++i;
        if (!ready[i] && !result[i])
            save_preference(WIDE_STRING(I30_USB_AUTO_PENDING_PREF), 1);
    }
    OutputDebugStringW(result);
    OutputDebugStringW(L"\r\n");
    return result;
}

static void wake_projection(void)
{
    for (unsigned elapsed = 0; elapsed < 600000U; elapsed += 500U) {
        if (FindWindowW(projection_class, 0) ||
            i30_usb_file_exists(safe_mode) ||
            (!i30_usb_file_exists(autostart) && !i30_usb_file_exists(boot_auto)))
            return;
        CE_HANDLE foreground = GetForegroundWindow();
        if (foreground)
            PostMessageW(foreground, 0x0200U, 0, (479 << 16) | 790);
        Sleep(500U);
    }
}

typedef struct ProjectionDialog {
    CE_HANDLE cancel, worker;
    uint32_t open_tick;
} ProjectionDialog;

static uint32_t projection_usb(void *argument)
{
    ProjectionDialog *state = argument;
    OutputDebugStringW(i30_usb_listen(I30_USB_TEST, state->cancel));
    OutputDebugStringW(L"\r\n");
    return 0;
}

static int projection_window(CE_HANDLE window, uint32_t message, uint32_t parameter, int32_t detail)
{
    enum { USER_DATA = 8, INIT = 0x110, TIMER = 0x113, CLOSE = 0x10, KEY_DOWN = 0x100, ESCAPE = 27 };
    if (message == INIT) {
        ProjectionDialog *state = (ProjectionDialog *)(uintptr_t)(uint32_t)detail;
        SetWindowLongW(window, USER_DATA, detail);
        SetWindowPos(window, 0, 0, 0, 800, 480, 0x0044U);
        state->open_tick = GetTickCount();
        if (!SetTimer(window, 1, 100, 0))
            EndDialog(window, 1);
        return 1;
    }
    if (message != CLOSE && message != TIMER && (message != KEY_DOWN || parameter != ESCAPE))
        return 0;
    ProjectionDialog *state = (ProjectionDialog *)(uintptr_t)(uint32_t)GetWindowLongW(window, USER_DATA);
    if (state) {
        if (message != TIMER) {
            SetEvent(state->cancel);
            EndDialog(window, 0);
        } else if (state->worker) {
            if (WaitForSingleObject(state->worker, 0) != WIN_WAIT_TIMEOUT)
                EndDialog(window, 0);
        } else if (GetForegroundWindow() == window) {
            state->worker = CreateThread(0, 0, projection_usb, state, 0, 0);
            if (!state->worker)
                EndDialog(window, 1);
        } else if (GetTickCount() - state->open_tick >= 2000U) {
            OutputDebugStringW(L"i30 CE projection window did not receive foreground.\r\n");
            EndDialog(window, 1);
        }
    }
    return 1;
}

static void show_projection(CE_HANDLE owner)
{
    static const struct __attribute__((packed, aligned(4))) {
        uint32_t style, extended;
        uint16_t count, x, y, w, h, menu, window_class;
        CE_WCHAR title[sizeof(I30_PROJECTION_WINDOW_TITLE) / sizeof(CE_WCHAR)];
    } surface = {0x90000080U, 0, 0, 0, 0, 212, 97, 0, 0, I30_PROJECTION_WINDOW_TITLE};
    ProjectionDialog state = {CreateEventW(0, 1, 0, 0), 0, 0};
    if (!state.cancel)
        return;
    if (GetForegroundWindow() == owner)
        DialogBoxIndirectParamW(GetModuleHandleW(0), &surface, owner, projection_window, (int32_t)(uintptr_t)&state);
    SetEvent(state.cancel);
    if (state.worker) {
        WaitForSingleObject(state.worker, 0xffffffffU);
        CloseHandle(state.worker);
    }
    CloseHandle(state.cancel);
}

typedef struct {
    uint32_t type, id, item, action, state;
    CE_HANDLE control, dc;
    CeRect rect;
    uint32_t data;
} SettingsDrawItem;

static void paint_settings(CE_HANDLE dc, const SettingsView *view)
{
    i30_ui_fill(dc, (CeRect){0, 0, 800, 480}, I30_UI_BACKGROUND);
    i30_ui_title(dc, view->body, L"Android Auto 설정");
#ifdef I30_RUNTIME_ACCELERATION
    const int content_bottom = 365;
#else
    const int content_bottom = 275;
#endif
    i30_ui_panel(dc, (CeRect){28, 94, 772, content_bottom});
    i30_ui_fill(dc, (CeRect){47, 183, 752, 184}, I30_UI_RULE);
    i30_ui_text(dc, view->body, L"자동 실행", (CeRect){48, 111, 206, 167}, I30_UI_TEXT, 0);
    i30_ui_text(dc, view->body, L"소리 출력", (CeRect){48, 201, 206, 257}, I30_UI_TEXT, 0);
#ifdef I30_RUNTIME_ACCELERATION
    i30_ui_fill(dc, (CeRect){47, 273, 752, 274}, I30_UI_RULE);
    i30_ui_text(dc, view->body, L"영상 설정", (CeRect){48, 291, 206, 347}, I30_UI_TEXT, 0);
#endif
    i30_ui_text(dc, view->body, view->save_failed ? L"설정을 저장하지 못했습니다." :
                L"다시 연결하면 새 설정이 적용됩니다.",
                (CeRect){36, 403, 490, 457}, view->save_failed ? I30_UI_WARNING : I30_UI_MUTED, 0);
}

static int settings_dialog(CE_HANDLE window, uint32_t msg, uint32_t command, int32_t detail)
{
    SettingsView *view = (SettingsView *)(uintptr_t)GetWindowLongW(window, CE_GWL_USERDATA);
    if (msg == 0x110) { /* WM_INITDIALOG */
        view = (SettingsView *)(uintptr_t)detail;
        SetWindowLongW(window, CE_GWL_USERDATA, detail);
        view->body = i30_ui_font(0);
        view->usb_auto = i30_usb_file_exists(autostart);
        view->boot_auto_enabled = i30_usb_file_exists(boot_auto);
        view->usb_audio = i30_usb_file_exists(I30_AA_USB_AUDIO_PREF);
#ifdef I30_RUNTIME_ACCELERATION
        view->acceleration = i30_acceleration_preference();
#endif
        SetWindowPos(window, 0, 0, 0, 800, 480, 4);
        for (unsigned i = 0; i < sizeof(controls) / sizeof(*controls); ++i) {
            const CeRect rect = controls[i].rect;
            CE_HANDLE child = GetDlgItem(window, controls[i].id);
            if (!child)
                continue;
            SetWindowPos(child, 0, rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top, 4);
            InvalidateRect(child, 0, 1);
        }
        InvalidateRect(window, 0, 1);
        OutputDebugStringW(L"i30 Android Auto settings opened.\r\n");
        return 1;
    }
    if (!view)
        return 0;
    if (msg == 0xf) { /* WM_PAINT */
        CE_HANDLE dc = GetDCEx(window, 0, 2U | 8U);
        if (dc) {
            paint_settings(dc, view);
            ReleaseDC(window, dc);
        }
        ValidateRect(window, 0);
        return 1;
    }
    if (msg == 0x14) { /* WM_ERASEBKGND */
        if (command)
            i30_ui_fill((CE_HANDLE)(uintptr_t)command, (CeRect){0, 0, 800, 480}, I30_UI_BACKGROUND);
        return 1;
    }
    if (msg == 0x2b) { /* WM_DRAWITEM */
        const SettingsDrawItem *item = (const SettingsDrawItem *)(uintptr_t)detail;
        for (unsigned i = 0; i < sizeof(controls) / sizeof(*controls); ++i) {
            unsigned id = controls[i].id;
            if (item->id != id)
                continue;
            int selected = id == SAVE || (id == AUTO_CHECK && view->usb_auto) ||
                (id == BOOT_CHECK && view->boot_auto_enabled) ||
                (id == STOCK_AUDIO && !view->usb_audio) || (id == USB_AUDIO && view->usb_audio);
#ifdef I30_RUNTIME_ACCELERATION
            if (id >= ACCEL_SOFTWARE && id <= ACCEL_DSP)
                selected = view->acceleration == acceleration_choices[id - ACCEL_SOFTWARE];
#endif
            const CE_WCHAR *caption = controls[i].caption;
            if (id == AUTO_CHECK)
                caption = view->usb_auto ? L"USB 연결 시 · 켜짐" : L"USB 연결 시 · 꺼짐";
            else if (id == BOOT_CHECK)
                caption = view->boot_auto_enabled ? L"부팅 시 · 켜짐" : L"부팅 시 · 꺼짐";
            uint32_t surround = (id == SAVE || id == CANCEL) ? I30_UI_BACKGROUND : I30_UI_PANEL;
            i30_ui_control(item->dc, view->body, caption, item->rect, surround, selected,
                           item->state & 1U, item->state & 16U);
            return 1;
        }
    }
    if (msg == 0x111) { /* WM_COMMAND */
        unsigned id = command & 0xffffU;
        if (command >> 16)
            return 0;
        if (id == SAVE && !save_settings(view)) {
            view->save_failed = 1;
            InvalidateRect(window, 0, 0);
            return 1;
        }
        if (id == SAVE || id == CANCEL) {
            EndDialog(window, id);
            return 1;
        }
        if (id == AUTO_CHECK)
            view->usb_auto = !view->usb_auto;
        else if (id == BOOT_CHECK)
            view->boot_auto_enabled = !view->boot_auto_enabled;
        else if (id == STOCK_AUDIO || id == USB_AUDIO)
            view->usb_audio = id == USB_AUDIO;
#ifdef I30_RUNTIME_ACCELERATION
        else if (id >= ACCEL_SOFTWARE && id <= ACCEL_DSP)
            view->acceleration = acceleration_choices[id - ACCEL_SOFTWARE];
#endif
        else
            return 0;
        for (unsigned i = 0; i < sizeof(controls) / sizeof(*controls); ++i)
            InvalidateRect(GetDlgItem(window, controls[i].id), 0, 0);
        return 1;
    }
    return 0;
}

static int has_command(const CE_WCHAR *suffix, unsigned size)
{
    const CE_WCHAR *line = GetCommandLineW();
    unsigned length = 0;
    if (!line)
        return 0;
    while (line[length])
        ++length;
    if (length < size || (length > size && line[length - size - 1] != L' '))
        return 0;
    for (unsigned i = 0; i < size; ++i)
        if (line[length - size + i] != suffix[i])
            return 0;
    return 1;
}

static CE_HANDLE projection_owner(void)
{
    static const CE_WCHAR prefix[] = WIDE_STRING(I30_PROJECTION_COMMAND);
    const CE_WCHAR *line = GetCommandLineW();
    unsigned length = 0, count = sizeof(prefix) / sizeof(*prefix) - 1U;
    if (!line)
        return 0;
    while (line[length])
        ++length;
    if (length < count + 8U)
        return 0;
    unsigned start = length - count - 8U;
    if (start && line[start - 1] != L' ')
        return 0;
    for (unsigned i = 0; i < count; ++i) {
        if (line[start + i] != prefix[i])
            return 0;
    }
    uintptr_t value = 0;
    for (unsigned i = length - 8U; i < length; ++i) {
        unsigned digit = line[i];
        if (digit >= '0' && digit <= '9')
            digit -= '0';
        else if (digit >= 'a' && digit <= 'f')
            digit -= 'a' - 10U;
        else
            return 0;
        value = (value << 4U) | digit;
    }
    return (CE_HANDLE)value;
}

#ifndef I30_DEVICE_BUILD
static void sync_emulator_clock(void)
{
    static const uint8_t expected[] = "I30UTC01";
    struct {
        uint8_t magic[8];
        uint16_t system_time[8];
    } clock;
    uint32_t length = 0;
    CE_HANDLE file = CreateFileW(WIDE_STRING(I30_EMULATOR_UTC_FILE), 0x80000000U, 1, 0, 3, 0x80, 0);
    if (file == (CE_HANDLE)-1)
        return;
    int ok = ReadFile(file, &clock, sizeof(clock), &length, 0);
    CloseHandle(file);
    if (!ok || length != sizeof(clock))
        return;
    for (unsigned i = 0; i < sizeof(clock.magic); ++i) {
        if (clock.magic[i] != expected[i])
            return;
    }
    OutputDebugStringW(SetSystemTime(clock.system_time) ? L"i30 CE clock set from emulator UTC.\r\n" :
                                                        L"i30 CE failed to set emulator UTC.\r\n");
}
#endif

void i30_ce_entry(void)
{
    static const CE_WCHAR start[] = WIDE_STRING(I30_STARTUP_COMMAND);
    static const CE_WCHAR launch[] = WIDE_STRING(I30_MANUAL_COMMAND);
    static const CE_WCHAR wake[] = L"-i30wake";
    CE_HANDLE owner = projection_owner();
#ifndef I30_DEVICE_BUILD
    static const CE_WCHAR clock[] = WIDE_STRING(I30_EMULATOR_CLOCK_COMMAND);
    if (has_command(clock, sizeof(clock) / sizeof(*clock) - 1)) {
        sync_emulator_clock();
    } else
#endif
    if (has_command(start, sizeof(start) / sizeof(*start) - 1)) {
        if (i30_usb_file_exists(autostart)) {
            OutputDebugStringW(L"i30 USB startup requested.\r\n");
            const int aare = i30_usb_file_exists(I30_AA_AARE_MODE);
            if (aare)
                test_usb(1);
            /* The native Android Auto listener owns the whole session, including Discovery. */
            if (!aare || i30_usb_file_exists(WIDE_STRING(I30_USB_AUTO_PENDING_PREF)))
                wake_projection();
        }
    } else if (has_command(wake, sizeof(wake) / sizeof(*wake) - 1)) {
        CE_HANDLE gate = CreateEventW(0, 1, 0, boot_wake_gate);
        if (gate && GetLastError() != 183U)
            wake_projection();
        if (gate)
            CloseHandle(gate);
    } else if (owner || has_command(launch, sizeof(launch) / sizeof(*launch) - 1)) {
        if (i30_usb_file_exists(safe_mode))
            ExitThread(0);
        OutputDebugStringW(L"i30 Android Auto requested from stock navigation menu.\r\n");
        if (owner && i30_usb_file_exists(I30_AA_DRIVER_PATH) &&
            (i30_usb_file_exists(L"\\DiskA\\Application\\NAVI\\i30-aare-ca.der") ||
             i30_usb_file_exists(L"\\DiskA\\Application\\NAVI\\i30-aare-ca.pem")))
            show_projection(owner);
        else
            test_usb(0);
    } else {
        CE_HANDLE gate = CreateEventW(0, 1, 0, L"I30.GD13MY.Settings.1");
        if (gate && GetLastError() != 183U) {
            SettingsView view;
            view.body = 0;
            view.save_failed = 0;
            DialogBoxIndirectParamW(GetModuleHandleW(0), &settings, 0, settings_dialog, (int32_t)(uintptr_t)&view);
            if (view.body)
                DeleteObject(view.body);
        }
        if (gate)
            CloseHandle(gate);
    }
    ExitThread(0);
}
