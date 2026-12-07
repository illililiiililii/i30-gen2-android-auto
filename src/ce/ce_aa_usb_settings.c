#include "ce_aa_usb.h"
#include "ce_aa_usb_session.h"
#include "ce_aa_projection.h"
#include "ce_aa_acceleration.h"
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
int SetDlgItemTextW(CE_HANDLE, int, const CE_WCHAR *);
int UpdateWindow(CE_HANDLE);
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

/* Standard CE dialog template. */
enum { USB_TEST = 1002, AUTO_CHECK = 1003, BOOT_CHECK = 1005, STATUS = 1004,
       STOCK_AUDIO = 1006, USB_AUDIO = 1007, SAVE = 1, CANCEL = 2 };
/* Keep this title in sync with the stock menu's foreground-existing lookup. */
#define SETTINGS_TITLE L"Android Auto"
#define STARTUP_LABEL L"USB 연결 시 Android Auto 자동 실행"
#define BOOT_LABEL L"부팅 시 Android Auto 자동 실행"
#define STOCK_AUDIO_LABEL L"순정 블루투스 우선"
#define USB_AUDIO_LABEL L"Android Auto USB 오디오"
#ifdef I30_RUNTIME_ACCELERATION
enum { ACCEL_SOFTWARE = 1008, ACCEL_NEON, ACCEL_DDRAW, ACCEL_DSP };
static const enum I30Acceleration acceleration_choices[] = {
    I30_ACCEL_SOFTWARE, I30_ACCEL_NEON, I30_ACCEL_DDRAW, I30_ACCEL_DSP
};
#define SOFTWARE_LABEL L"소프트웨어 (기본)"
#define NEON_LABEL L"NEON"
#define DDRAW_LABEL L"DirectDraw"
#define DSP_LABEL L"DSP (실험용)"
#define STATUS_LABEL L"오디오·가속 변경은 Android Auto를 닫고 다시 열면 적용됩니다."
#else
#define STATUS_LABEL L"자동 실행은 다음 부팅, 오디오는 AA 재연결 후 적용됩니다."
#endif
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
    CONTROL_TEMPLATE(STATUS_LABEL) status;
    CONTROL_TEMPLATE(L"저장") save;
    CONTROL_TEMPLATE(L"닫기") cancel;
    CONTROL_TEMPLATE(L"USB 연결 시험") usb;
} settings = {
#ifdef I30_RUNTIME_ACCELERATION
    0x80c80080, 0, 12, 0, 0, 220, 170, 0, 0, SETTINGS_TITLE,
#else
    0x80c80080, 0, 8, 0, 0, 220, 143, 0, 0, SETTINGS_TITLE,
#endif
    {0x50010003, 0, 12, 12, 196, 16, AUTO_CHECK, 0xffff, 0x80, STARTUP_LABEL, 0},
    {0x50010003, 0, 12, 31, 196, 16, BOOT_CHECK, 0xffff, 0x80, BOOT_LABEL, 0},
    {0x50030009, 0, 12, 51, 196, 16, STOCK_AUDIO, 0xffff, 0x80, STOCK_AUDIO_LABEL, 0},
    {0x50000009, 0, 12, 69, 196, 16, USB_AUDIO, 0xffff, 0x80, USB_AUDIO_LABEL, 0},
#ifdef I30_RUNTIME_ACCELERATION
    {0x50030009, 0, 12, 89, 104, 16, ACCEL_SOFTWARE, 0xffff, 0x80, SOFTWARE_LABEL, 0},
    {0x50000009, 0, 116, 89, 91, 16, ACCEL_NEON, 0xffff, 0x80, NEON_LABEL, 0},
    {0x50000009, 0, 12, 107, 104, 16, ACCEL_DDRAW, 0xffff, 0x80, DDRAW_LABEL, 0},
    {0x50000009, 0, 116, 107, 91, 16, ACCEL_DSP, 0xffff, 0x80, DSP_LABEL, 0},
    {0x50020000, 0, 12, 126, 196, 17, STATUS, 0xffff, 0x82, STATUS_LABEL, 0},
    {0x50010001, 0, 12, 145, 42, 17, SAVE, 0xffff, 0x80, L"저장", 0},
    {0x50010000, 0, 60, 145, 42, 17, CANCEL, 0xffff, 0x80, L"닫기", 0},
    {0x50010000, 0, 115, 145, 85, 17, USB_TEST, 0xffff, 0x80, L"USB 연결 시험", 0},
#else
    {0x50020000, 0, 12, 90, 196, 25, STATUS, 0xffff, 0x82, STATUS_LABEL, 0},
    {0x50010001, 0, 12, 118, 42, 17, SAVE, 0xffff, 0x80, L"저장", 0},
    {0x50010000, 0, 60, 118, 42, 17, CANCEL, 0xffff, 0x80, L"닫기", 0},
    {0x50010000, 0, 115, 118, 85, 17, USB_TEST, 0xffff, 0x80, L"USB 연결 시험", 0},
#endif
};
#undef CONTROL_TEMPLATE
#undef SETTINGS_TITLE
#undef STARTUP_LABEL
#undef BOOT_LABEL
#undef STOCK_AUDIO_LABEL
#undef USB_AUDIO_LABEL
#undef STATUS_LABEL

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

static int save_settings(CE_HANDLE window)
{
    int usb_auto = SendMessageW(GetDlgItem(window, AUTO_CHECK), 0xf0, 0, 0) == 1;
    int boot_auto_enabled = SendMessageW(GetDlgItem(window, BOOT_CHECK), 0xf0, 0, 0) == 1;
    int usb_audio = SendMessageW(GetDlgItem(window, USB_AUDIO), 0xf0, 0, 0) == 1;
    if (usb_auto != i30_usb_file_exists(autostart) && !save_preference(autostart, usb_auto))
        return 0;
    if (boot_auto_enabled != i30_usb_file_exists(boot_auto) && !save_preference(boot_auto, boot_auto_enabled))
        return 0;
    if (usb_audio != i30_usb_file_exists(I30_AA_USB_AUDIO_PREF) &&
        !save_preference(I30_AA_USB_AUDIO_PREF, usb_audio))
        return 0;
#ifdef I30_RUNTIME_ACCELERATION
    int WriteFile(CE_HANDLE, const void *, uint32_t, uint32_t *, void *);
    enum I30Acceleration selected = I30_ACCEL_SOFTWARE;
    for (unsigned i = 0; i < sizeof(acceleration_choices) / sizeof(*acceleration_choices); ++i) {
        if (SendMessageW(GetDlgItem(window, ACCEL_SOFTWARE + i), 0xf0, 0, 0) == 1)
            selected = acceleration_choices[i];
    }
    if (selected != i30_acceleration_preference()) {
        const uint8_t value = (uint8_t)selected;
        uint32_t count;
        CE_HANDLE file = CreateFileW(I30_ACCELERATION_PATH, 0x40000000U, 0, 0, 2, 0x80, 0);
        if (file == (CE_HANDLE)-1)
            return 0;
        int complete = WriteFile(file, &value, sizeof(value), &count, 0) && count == sizeof(value);
        if (!CloseHandle(file) || !complete)
            return 0;
    }
#endif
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

static int settings_dialog(CE_HANDLE window, uint32_t msg, uint32_t command, int32_t unused)
{
    (void)unused;
    if (msg == 0x110) { /* WM_INITDIALOG */
        SendMessageW(GetDlgItem(window, AUTO_CHECK), 0xf1, i30_usb_file_exists(autostart), 0);
        SendMessageW(GetDlgItem(window, BOOT_CHECK), 0xf1, i30_usb_file_exists(boot_auto), 0);
        unsigned usb_audio = i30_usb_file_exists(I30_AA_USB_AUDIO_PREF);
        SendMessageW(GetDlgItem(window, STOCK_AUDIO), 0xf1, !usb_audio, 0);
        SendMessageW(GetDlgItem(window, USB_AUDIO), 0xf1, usb_audio, 0);
#ifdef I30_RUNTIME_ACCELERATION
        enum I30Acceleration selected = i30_acceleration_preference();
        for (unsigned i = 0; i < sizeof(acceleration_choices) / sizeof(*acceleration_choices); ++i)
            SendMessageW(GetDlgItem(window, ACCEL_SOFTWARE + i), 0xf1, selected == acceleration_choices[i], 0);
        SetWindowPos(window, 0, 194, 12, 0, 0, 0x15);
#else
        SetWindowPos(window, 0, 194, 84, 0, 0, 0x15);
#endif
        OutputDebugStringW(L"i30 Android Auto settings opened.\r\n");
        return 1;
    }
    if (msg == 0x111) { /* WM_COMMAND */
        unsigned id = command & 0xffffU;
        if (id == SAVE && !save_settings(window)) {
            SetDlgItemTextW(window, STATUS, L"설정을 저장할 수 없습니다.");
            return 1;
        }
        if (id == USB_TEST) {
            SetDlgItemTextW(window, STATUS, i30_usb_file_exists(I30_AA_AARE_MODE) ?
                L"휴대폰에서 AARE를 열고 35초 안에 USB로 연결하세요." :
                L"35초 안에 스마트폰을 USB로 연결하세요.");
            UpdateWindow(window);
            SetDlgItemTextW(window, STATUS, test_usb(0));
            return 1;
        }
        if (id == SAVE || id == CANCEL) {
            EndDialog(window, id);
            return 1;
        }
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

void i30_ce_entry(void)
{
    static const CE_WCHAR start[] = WIDE_STRING(I30_STARTUP_COMMAND);
    static const CE_WCHAR launch[] = WIDE_STRING(I30_MANUAL_COMMAND);
    static const CE_WCHAR clock[] = WIDE_STRING(I30_EMULATOR_CLOCK_COMMAND);
    static const CE_WCHAR wake[] = L"-i30wake";
    CE_HANDLE owner = projection_owner();
    if (has_command(clock, sizeof(clock) / sizeof(*clock) - 1)) {
        sync_emulator_clock();
    } else if (has_command(start, sizeof(start) / sizeof(*start) - 1)) {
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
        if (gate && GetLastError() != 183U)
            DialogBoxIndirectParamW(GetModuleHandleW(0), &settings, 0, settings_dialog, 0);
        if (gate)
            CloseHandle(gate);
    }
    ExitThread(0);
}
