#include "ce_aa_native_win.h"
#include "ce_aa_ui.h"

extern "C" {
#include "ce_aa_usb.h"
#include "ce_aa_video.h"
}
#include "ce_aa_usb_session.h"
#include "ce_startup_pref.h"
#ifdef I30_CE_DDRAW_OUTPUT
#include "ce_aa_ddraw.h"
#ifdef I30_CE_NEON_UYVY
extern "C" int IsProcessorFeaturePresent(uint32_t feature);
extern "C" int i30_neon_pack_uyvy(const I30VideoGeometry *, const unsigned char *,
                                  unsigned char *, size_t, size_t);
#endif
#endif

namespace {

#define I30_WIDE_(text) L##text
#define I30_WIDE(text) I30_WIDE_(text)
constexpr CE_WCHAR safe_mode[] = I30_WIDE(I30_SAFE_MODE_PREF);
constexpr int32_t auto_failure_limit = 2;
constexpr uint32_t stopped_video_grace_ms = 8000;
using WindowProc = int32_t (*)(CE_HANDLE, uint32_t, uint32_t, int32_t);
struct WindowClass {
    uint32_t style;
    WindowProc proc;
    int class_extra, window_extra;
    CE_HANDLE instance, icon, cursor, background;
    const CE_WCHAR *menu, *name;
};

extern "C" {
uint16_t RegisterClassW(const WindowClass *);
int GetClassInfoW(CE_HANDLE, const CE_WCHAR *, WindowClass *);
CE_HANDLE CreateWindowExW(uint32_t, const CE_WCHAR *, const CE_WCHAR *, uint32_t,
                         int, int, int, int, CE_HANDLE, CE_HANDLE, CE_HANDLE, void *);
int32_t DefWindowProcW(CE_HANDLE, uint32_t, uint32_t, int32_t);
int DestroyWindow(CE_HANDLE);
int32_t SendMessageW(CE_HANDLE, uint32_t, uint32_t, int32_t);
CE_HANDLE GetStockObject(int);
uintptr_t SetTimer(CE_HANDLE, uintptr_t, unsigned, void *);
int KillTimer(CE_HANDLE, uintptr_t);
int32_t InterlockedIncrement(volatile int32_t *);
int32_t InterlockedDecrement(volatile int32_t *);
int32_t InterlockedExchange(volatile int32_t *, int32_t);
int32_t InterlockedCompareExchange(volatile int32_t *, int32_t, int32_t);
int InvalidateRect(CE_HANDLE, const CeRect *, int);
int ValidateRect(CE_HANDLE, const CeRect *);
CE_HANDLE GetDCEx(CE_HANDLE, CE_HANDLE, uint32_t);
int ReleaseDC(CE_HANDLE, CE_HANDLE);
int ScreenToClient(CE_HANDLE, CePoint *);
CE_HANDLE WindowFromPoint(CePoint);
int DeleteFileW(const CE_WCHAR *);
uint32_t GetTickCount(void);
#ifdef I30_CE_DDRAW_OUTPUT
CE_HANDLE LoadLibraryW(const CE_WCHAR *);
void (*GetProcAddressW(CE_HANDLE, const CE_WCHAR *))(void);
int FreeLibrary(CE_HANDLE);
int GetClipBox(CE_HANDLE, CeRect *);
#endif
}

constexpr uint32_t ws_child = 0x40000000, ws_popup = 0x80000000;
constexpr uint32_t ws_clip_siblings = 0x04000000;
constexpr uint32_t swp_nosize = 1, swp_nomove = 2, swp_nozorder = 4, swp_noactivate = 0x10;
constexpr uint32_t swp_show = 0x40, swp_hide = 0x80, swp_noownerzorder = 0x200;
constexpr uint32_t visibility_flags = swp_nosize | swp_nomove | swp_nozorder | swp_noactivate;
constexpr uint32_t wm_destroy = 2, wm_close = 0x10, wm_keydown = 0x100;
constexpr uint32_t wm_timer = 0x113, wm_mouseactivate = 0x21;
constexpr uint32_t wm_paint = 0xf, wm_erasebkgnd = 0x14, wm_lbuttondown = 0x201, wm_lbuttonup = 0x202;
constexpr uint32_t wm_mousemove = 0x200, wm_cancelmode = 0x1f, wm_capturechanged = 0x215;
constexpr uint32_t wm_stock_display_changed = 0x8001;
constexpr uintptr_t display_timer = 1;
constexpr int white_brush = 0, black_brush = 4;
constexpr CeRect map_button{300, 324, 500, 370};
constexpr CeRect cancel_button{150, 345, 390, 407}, help_button{410, 345, 650, 407};
constexpr CeRect previous_button{72, 377, 252, 439}, next_button{310, 377, 490, 439};
constexpr CeRect close_button{548, 377, 728, 439};

enum class Button { None, Cancel, Help, Previous, Next, Close };
struct GuidePage { const CE_WCHAR *title, *number; const CE_WCHAR *lines[5]; };
constexpr GuidePage guide[] = {
    {L"AARE 소개", L"1 / 4", {
        L"AARE는 내비 화면에 앱을 표시하는 오픈소스 앱입니다.",
        L"휴대폰에 설치하고 순정 Android Auto 대신 실행하세요.",
        L"AARE 1.6.0은 Android 6 이상에 설치할 수 있습니다.",
        L"USB 화면과 터치에 루팅이 필요하지 않습니다.",
        L"일부 앱의 화면 또는 오디오에는 추가 권한이 필요합니다."}},
    {L"AARE 설치", L"2 / 4", {
        L"공식 APK를 받아 휴대폰에 설치하세요.",
        L"차단되면 APK를 연 앱에 설치를 허용하세요.",
        L"AARE를 열어 Advanced에서",
        L"Phone certificates → Import from file을 누르고",
        L"수신기용 .p12 파일과 암호를 입력하세요."}},
    {L"USB 연결", L"3 / 4", {
        L"AARE를 열고 데이터 통신용 USB 케이블을 연결하세요.",
        L"USB 앱 선택에서 AARE를 고르고 접근을 허용하세요.",
        L"첫 연결에서는 휴대폰이 표시한 인증서 지문을 확인하세요.",
        L"지문이 일치하면 Trust를 누르고 USB를 다시 연결하세요.",
        L"연결되면 이 내비 화면을 터치해 AARE를 조작하세요."}},
    {L"연결 문제 해결", L"4 / 4", {
        L"충전만 되면 데이터 케이블과 USB 포트를 확인하세요.",
        L"AARE를 다시 열고 USB 앱 선택과 접근 권한을 확인하세요.",
        L"인증 오류가 나면 양쪽에 등록한 인증서와 지문을 확인하세요.",
        L"앱이 열리지 않으면 Android 버전과 공식 APK를 확인하세요.",
        L"화면이 나오지 않거나 연결이 끊기면 USB를 다시 연결하세요."}},
};
constexpr unsigned guide_pages = sizeof(guide) / sizeof(guide[0]);
// QR version 3-M for https://github.com/prototux/AARE/releases, with one 29-bit row per word.
constexpr uint32_t release_qr[] = {
    0x1fdbc87fU, 0x10454541U, 0x1757ac5dU, 0x1745ee5dU, 0x174ac45dU,
    0x10501c41U, 0x1fd5557fU, 0x00035600U, 0x14623225U, 0x0f2e77e3U,
    0x0c547b7dU, 0x14b66098U, 0x1aed2261U, 0x11283763U, 0x0c61aaf1U,
    0x16aa7760U, 0x1d6d11c1U, 0x01026e67U, 0x1d746e19U, 0x052e5150U,
    0x1ac6f5faU, 0x001c991dU, 0x1fdb3151U, 0x104ca712U, 0x174dabfaU,
    0x1749139dU, 0x1751ec93U, 0x10494538U, 0x1fda7919U,
};

enum ManualStream { NoFrame, Presented, Ended };

struct Projection {
    CE_HANDLE map, cancel, worker, video, render_pending, heading, body;
    CE_HANDLE out_pending, out_progress;
    CE_HANDLE video_stopped;
    uint32_t out_since, video_stopped_since, resume_since;
    volatile int32_t references, status, picture_ready, manual_stream;
    int32_t displayed, painted;
    bool closing, aare, automatic, out_waiting, video_stop_pending, worker_exited;
    bool resume_picture, resume_waiting;
    Button pressed;
    unsigned guide_page;
    bool touch_enabled, touch_pressed, touch_reset, failure_counted;
    unsigned touch_head, touch_count;
    uint32_t touch_position;
    uint32_t touches[32];
#ifdef I30_CE_DDRAW_OUTPUT
    CE_HANDLE ddraw_module;
    int (*ddraw_present)(CE_HANDLE, const I30VideoGeometry *, const uint8_t *, int (*)(void *), void *);
    int (*ddraw_status)(CE_HANDLE, const I30VideoGeometry *, const uint8_t *, int (*)(void *), void *, I30DdrawPack);
#if defined(I30_CE_DSP_VIDEO) || defined(I30_CE_NEON_UYVY)
    int (*ddraw_present_with_packer)(CE_HANDLE, const I30VideoGeometry *, const uint8_t *, int (*)(void *), void *,
                                     I30DdrawPack);
#endif
#ifdef I30_CE_NEON_UYVY
    bool ddraw_neon;
#endif
    void (*ddraw_yield)(CE_HANDLE);
    uint32_t ddraw_retry;
    bool ddraw_active, ddraw_rejected, ddraw_waiting;
#endif
};

CE_HANDLE module = reinterpret_cast<CE_HANDLE>(-1);
int32_t automatic_create = -1;
__attribute__((section(".data"))) volatile int32_t automatic_failures = 0;
__attribute__((section(".data"))) bool manual_hold = false;

bool automatic_failed()
{
    if (InterlockedIncrement(&automatic_failures) < auto_failure_limit)
        return false;
    OutputDebugStringW(L"i30 Android Auto automatic startup suspended after repeated failures.\r\n");
    return true;
}

Projection *state_for(CE_HANDLE window)
{
    return reinterpret_cast<Projection *>(static_cast<uint32_t>(GetWindowLongW(window, CE_GWL_USERDATA)));
}

#ifdef I30_CE_DDRAW_OUTPUT
void yield_ddraw(CE_HANDLE window, Projection *state)
{
    if (state && state->ddraw_active) {
        state->ddraw_yield(window);
        state->ddraw_active = false;
    }
}

struct OverlayOwner { CE_HANDLE window; Projection *state; };

int ddraw_display_safe(void *argument)
{
    auto *owner = static_cast<OverlayOwner *>(argument);
    const CE_HANDLE window = owner->window;
    auto *state = owner->state;
    if (state->closing || !IsWindowVisible(window) ||
        InterlockedCompareExchange(&state->status, 0, 0) != I30_USB_MEDIA ||
        !i30_projection_above_map(window, state->map) || !i30_stock_display_safe())
        return 0;
    constexpr uint32_t dcx_cache = 2, dcx_clipsiblings = 0x10;
    CE_HANDLE dc = GetDCEx(window, nullptr, dcx_cache | dcx_clipsiblings);
    if (!dc)
        return 0;
    CeRect box{};
    const int region = GetClipBox(dc, &box);
    ReleaseDC(window, dc);
    return region == 2 && box.left == 0 && box.top == 0 &&
           box.right == I30_VIDEO_WIDTH && box.bottom == I30_VIDEO_HEIGHT;
}

#ifdef I30_CE_DSP_VIDEO
int copy_packed_uyvy(const I30VideoGeometry *geometry, const unsigned char *source,
                     unsigned char *surface, size_t capacity, size_t stride)
{
    const unsigned bytes = i30_ddraw_packet_pixels(geometry, I30_DDRAW_UYVY_TAG);
    const size_t row = geometry->width * 2U;
    if (!bytes || !source || !surface || stride < row || capacity < row ||
        geometry->height - 1U > (capacity - row) / stride)
        return 0;
    for (unsigned y = 0; y < geometry->height; ++y)
        __builtin_memcpy(surface + y * stride, source + y * row, row);
    return 1;
}
#endif

int ddraw_frame(CE_HANDLE window, Projection *state, const I30DdrawCopy *copy)
{
    if (!copy || (copy->tag != I30_DDRAW_FRAME_TAG
#ifdef I30_CE_DSP_VIDEO
                  && copy->tag != I30_DDRAW_UYVY_TAG
#endif
        ))
        return 0;
    if (state->ddraw_rejected)
        return -1;
    if (state->ddraw_waiting && static_cast<int32_t>(GetTickCount() - state->ddraw_retry) < 0)
        return 0;
    state->ddraw_waiting = false;
    OverlayOwner owner{window, state};
    if (!copy->data || copy->size < sizeof(I30VideoGeometry) || !ddraw_display_safe(&owner)) {
        yield_ddraw(window, state);
        return 0;
    }
    I30VideoGeometry geometry;
    __builtin_memcpy(&geometry, copy->data, sizeof(geometry));
    const unsigned size = i30_ddraw_packet_pixels(&geometry, copy->tag);
    if (!size || copy->size != sizeof(geometry) + size) {
        yield_ddraw(window, state);
        return 0;
    }
    if (!state->ddraw_module) {
        state->ddraw_module = LoadLibraryW(I30_DDRAW_PROVIDER_PATH);
        if (state->ddraw_module) {
            state->ddraw_present = reinterpret_cast<decltype(state->ddraw_present)>(
                GetProcAddressW(state->ddraw_module, L"I30DdrawPresent"));
            state->ddraw_yield = reinterpret_cast<decltype(state->ddraw_yield)>(
                GetProcAddressW(state->ddraw_module, L"I30DdrawYield"));
            state->ddraw_status = reinterpret_cast<decltype(state->ddraw_status)>(
                GetProcAddressW(state->ddraw_module, L"I30DdrawPresentStatus"));
#if defined(I30_CE_DSP_VIDEO) || defined(I30_CE_NEON_UYVY)
            state->ddraw_present_with_packer = reinterpret_cast<decltype(state->ddraw_present_with_packer)>(
                GetProcAddressW(state->ddraw_module, L"I30DdrawPresentWithPacker"));
#endif
#ifdef I30_CE_NEON_UYVY
            state->ddraw_neon = IsProcessorFeaturePresent(I30_PF_ARM_NEON) != 0;
#endif
        }
        if (!state->ddraw_present || !state->ddraw_yield) {
            state->ddraw_rejected = true;
            OutputDebugStringW(L"i30 CE DirectDraw provider unavailable; using GDI.\r\n");
            return -1;
        }
    }
    const bool was_active = state->ddraw_active;
    const auto *pixels = static_cast<const uint8_t *>(copy->data) + sizeof(geometry);
    I30DdrawPack pack = nullptr;
#ifdef I30_CE_NEON_UYVY
    if (state->ddraw_neon)
        pack = i30_neon_pack_uyvy;
#endif
#ifdef I30_CE_DSP_VIDEO
    if (copy->tag == I30_DDRAW_UYVY_TAG) {
        if (!state->ddraw_status && !state->ddraw_present_with_packer)
            return 0;
        pack = copy_packed_uyvy;
    }
#endif
    int result;
    if (state->ddraw_status) {
        result = state->ddraw_status(window, &geometry, pixels, ddraw_display_safe, &owner, pack);
    }
#if defined(I30_CE_DSP_VIDEO) || defined(I30_CE_NEON_UYVY)
    else if (state->ddraw_present_with_packer && pack) {
        result = state->ddraw_present_with_packer(window, &geometry, pixels, ddraw_display_safe, &owner, pack)
                 == I30_DDRAW_PRESENTED ? I30_DDRAW_PRESENTED : I30_DDRAW_REJECTED;
    }
#endif
    else
        result = state->ddraw_present(window, &geometry, pixels, ddraw_display_safe, &owner)
                 == I30_DDRAW_PRESENTED ? I30_DDRAW_PRESENTED : I30_DDRAW_REJECTED;
    state->ddraw_active = result == I30_DDRAW_PRESENTED;
    if (!state->ddraw_active) {
        if (ddraw_display_safe(&owner)) {
            state->ddraw_rejected = result != I30_DDRAW_DEFERRED;
            if (!state->ddraw_rejected) {
                state->ddraw_retry = GetTickCount() + 60U;
                state->ddraw_waiting = true;
            }
        }
    } else if (!was_active) {
        OutputDebugStringW(L"i30 CE DirectDraw UYVY output presented.\r\n");
    }
    return state->ddraw_rejected ? -1 : state->ddraw_active;
}
#endif

void release(Projection *state)
{
    if (InterlockedDecrement(&state->references) == 0) {
        if (state->video)
            CloseHandle(state->video);
        if (state->render_pending)
            CloseHandle(state->render_pending);
        if (state->out_pending)
            CloseHandle(state->out_pending);
        if (state->out_progress)
            CloseHandle(state->out_progress);
        if (state->video_stopped)
            CloseHandle(state->video_stopped);
        if (state->heading)
            DeleteObject(state->heading);
        if (state->body)
            DeleteObject(state->body);
        CloseHandle(state->cancel);
        HeapFree(GetProcessHeap(), 0, state);
    }
}

void report_status(void *argument, I30UsbProjectionStatus status)
{
    auto *state = static_cast<Projection *>(argument);
    if (state->automatic) {
        const bool had_picture = InterlockedCompareExchange(&state->picture_ready, 0, 0) ||
                                 (state->video && WaitForSingleObject(state->video, 0) == CE_WAIT_OBJECT_0);
        if (had_picture)
            InterlockedExchange(&automatic_failures, 0);
        if (status == I30_USB_CONNECTING || status == I30_USB_AUTHENTICATING)
            state->failure_counted = false;
        if (!had_picture && !state->failure_counted && (status == I30_USB_VERSION_FAILED ||
                status == I30_USB_AUTH_FAILED || status == I30_USB_MEDIA_FAILED || status == I30_USB_UNAVAILABLE)) {
            state->failure_counted = true;
            if (automatic_failed())
                SetEvent(state->cancel);
        }
    }
    // Detach may end the transport without an AAP video STOP. Latch the
    // terminal result before a second attach can replace the reported status.
    // A camera-induced STOP alone never terminates the USB session.
    if ((status == I30_USB_RECONNECT || status == I30_USB_MEDIA_FAILED ||
         status == I30_USB_VERSION_FAILED || status == I30_USB_UNAVAILABLE) &&
        InterlockedCompareExchange(&state->manual_stream, Ended, Presented) == Presented)
        SetEvent(state->cancel);
    if (status != I30_USB_MEDIA)
        InterlockedExchange(&state->picture_ready, 0);
    InterlockedExchange(&state->status, status);
    if (state->automatic && state->render_pending && status != I30_USB_MEDIA) {
        EventModify(state->render_pending, 2U);
    }
}

uint32_t run_usb(void *argument)
{
    auto *state = static_cast<Projection *>(argument);
    if (i30_usb_file_exists(I30_AA_DRIVER_PATH))
        OutputDebugStringW(i30_usb_project(state->cancel, report_status, state));
    else
        OutputDebugStringW(L"i30 Android Auto USB driver is missing.");
    OutputDebugStringW(L"\r\n");
    if (WaitForSingleObject(state->cancel, 0) != CE_WAIT_OBJECT_0)
        report_status(state, I30_USB_UNAVAILABLE);
    release(state);
    return 0;
}

bool hide(CE_HANDLE window)
{
#ifdef I30_CE_DDRAW_OUTPUT
    yield_ddraw(window, state_for(window));
#endif
    return !IsWindowVisible(window) ||
           SetWindowPos(window, nullptr, 0, 0, 0, 0, visibility_flags | swp_hide);
}

struct ConnectionCopy {
    const CE_WCHAR *title;
    const CE_WCHAR *detail;
    bool warning;
};

ConnectionCopy status_text(int32_t status, bool aare)
{
    switch (status) {
    case I30_USB_CONNECTING: return {L"연결 중", L"스마트폰의 Android Auto가 시작되기를 기다리고 있습니다.", false};
    case I30_USB_AUTHENTICATING: return {L"연결 확인 중", L"스마트폰에 표시되는 안내를 확인해 주세요.", false};
    case I30_USB_AUTH_REQUIRED: return {L"연결 설정을 확인해 주세요",
        aare ? L"AARE 사용법에서 수신기 인증서 설정을 확인해 주세요." : L"USB 케이블을 분리한 뒤 다시 연결해 주세요.", true};
    case I30_USB_APPROVAL: return {L"스마트폰에서 연결을 확인해 주세요",
        aare ? L"AARE에서 수신기 정보를 확인한 뒤 USB를 다시 연결해 주세요." : L"스마트폰의 안내에 따라 연결을 확인해 주세요.", true};
    case I30_USB_AUTH_FAILED: return {L"연결을 확인할 수 없습니다", L"스마트폰을 확인한 뒤 USB를 다시 연결해 주세요.", true};
    case I30_USB_MEDIA: return {L"화면 준비 중", L"스마트폰에서 화면을 보내기를 기다리고 있습니다.", false};
    case I30_USB_MEDIA_FAILED: return {L"화면을 시작할 수 없습니다", L"USB 케이블을 분리한 뒤 다시 연결해 주세요.", true};
    case I30_USB_VERSION_FAILED: return {L"연결할 수 없습니다", L"스마트폰을 확인한 뒤 USB를 다시 연결해 주세요.", true};
    case I30_USB_RECONNECT: return {L"연결이 해제됐습니다", L"계속하려면 USB 케이블을 다시 연결해 주세요.", false};
    case I30_USB_UNAVAILABLE: return {L"연결을 시작할 수 없습니다", L"순정 메뉴에서 Android Auto를 다시 열어 주세요.", true};
    default: return {L"스마트폰 연결 대기 중",
        aare ? L"스마트폰에서 AARE를 열고 USB 케이블을 연결해 주세요." : L"스마트폰을 USB 케이블로 연결해 주세요.", false};
    }
}

int draw_text(CE_HANDLE dc, CE_HANDLE font, const CE_WCHAR *text, CeRect rect)
{
    return i30_ui_text(dc, font, text, rect, I30_UI_TEXT, I30_UI_CENTER);
}

void paint_button(CE_HANDLE dc, const Projection *state, const CE_WCHAR *label, const CeRect &rect, Button button)
{
    i30_ui_control(dc, state->body, label, rect, I30_UI_BACKGROUND,
                   false, state->pressed == button, false);
}

void paint_guide(CE_HANDLE dc, const Projection *state)
{
    const auto &page = guide[state->guide_page - 1];
    draw_text(dc, state->heading, page.title, {72, 35, 728, 100});
    draw_text(dc, state->body, page.number, {665, 48, 765, 88});
    int y = 120;
    const bool install = state->guide_page == 2;
    for (const auto *line : page.lines) {
        draw_text(dc, state->body, line, {24, y, install ? 550 : 776, y + 40});
        y += 46;
    }
    if (install) {
        constexpr int left = 578, top = 125, scale = 5, quiet = 4, modules = 29;
        constexpr CeRect paper{left, top, left + (modules + 2 * quiet) * scale,
                               top + (modules + 2 * quiet) * scale};
        FillRect(dc, &paper, GetStockObject(white_brush));
        CE_HANDLE ink = GetStockObject(black_brush);
        for (int row = 0; row < modules; ++row) {
            for (int col = 0; col < modules; ++col) {
                if (release_qr[row] & (1U << (modules - 1 - col))) {
                    int x = left + (quiet + col) * scale, y = top + (quiet + row) * scale;
                    const CeRect cell{x, y, x + scale, y + scale};
                    FillRect(dc, &cell, ink);
                }
            }
        }
        draw_text(dc, state->body, L"공식 다운로드", {555, 316, 784, 347});
        draw_text(dc, state->body, L"github.com/prototux/AARE/releases", {24, 342, 550, 374});
    }
    if (state->guide_page > 1)
        paint_button(dc, state, L"이전", previous_button, Button::Previous);
    if (state->guide_page < guide_pages)
        paint_button(dc, state, L"다음", next_button, Button::Next);
    paint_button(dc, state, L"닫기", close_button, Button::Close);
}

bool video_active(const Projection *state)
{
    return state->video && WaitForSingleObject(state->video, 0) == CE_WAIT_OBJECT_0;
}

void reset_touch(Projection *state)
{
    state->touch_head = state->touch_count = 0;
    state->touch_pressed = false;
    state->touch_reset = true;
}

bool touch_visible(CE_HANDLE window, const Projection *state)
{
    return !state->closing && IsWindowVisible(window) && video_active(state) &&
           i30_projection_above_map(window, state->map) && i30_stock_display_safe();
}

uint32_t read_touch(CE_HANDLE window, Projection *state, uint32_t request)
{
    constexpr unsigned capacity = sizeof(state->touches) / sizeof(state->touches[0]);
    if (request != I30_TOUCH_READ) {
        state->touch_enabled = request == I30_TOUCH_ENABLE;
        reset_touch(state);
        return 1;
    }
    if (!state->touch_enabled || !touch_visible(window, state))
        reset_touch(state);
    if (state->touch_reset) {
        state->touch_reset = false;
        return I30_TOUCH_RESET;
    }
    if (!state->touch_count)
        return I30_TOUCH_EMPTY;
    uint32_t sample = state->touches[state->touch_head];
    state->touch_head = (state->touch_head + 1) % capacity;
    --state->touch_count;
    return sample;
}

void queue_touch(Projection *state, uint32_t message, int32_t detail)
{
    constexpr unsigned capacity = sizeof(state->touches) / sizeof(state->touches[0]);
    int x = static_cast<int16_t>(detail);
    int y = static_cast<int16_t>(static_cast<uint32_t>(detail) >> 16);
    bool inside = x >= 0 && x < I30_VIDEO_WIDTH && y >= 0 && y < I30_VIDEO_HEIGHT;
    unsigned action = message == wm_lbuttondown ? I30_TOUCH_DOWN :
                      message == wm_lbuttonup ? I30_TOUCH_UP : I30_TOUCH_MOVE;
    if (action == I30_TOUCH_DOWN ? state->touch_pressed || !inside : !state->touch_pressed)
        return;
    if (!inside) {
        x = x < 0 ? 0 : x >= I30_VIDEO_WIDTH ? I30_VIDEO_WIDTH - 1 : x;
        y = y < 0 ? 0 : y >= I30_VIDEO_HEIGHT ? I30_VIDEO_HEIGHT - 1 : y;
    }
    uint32_t position = (static_cast<unsigned>(y) << 10) | static_cast<unsigned>(x);
    if (action == I30_TOUCH_MOVE && position == state->touch_position)
        return;
    state->touch_position = position;
    uint32_t sample = (action << 19) | position;
    unsigned tail = (state->touch_head + state->touch_count) % capacity;
    unsigned previous = (tail + capacity - 1) % capacity;
    if (action == I30_TOUCH_MOVE && state->touch_count && I30_TOUCH_ACTION(state->touches[previous]) == action) {
        state->touches[previous] = sample;
    } else if (state->touch_count == capacity) {
        reset_touch(state);
    } else {
        state->touches[tail] = sample;
        ++state->touch_count;
        state->touch_pressed = action != I30_TOUCH_UP;
    }
}

void paint_status(CE_HANDLE window, Projection *state)
{
    if (state->closing || video_active(state) || InterlockedCompareExchange(&state->picture_ready, 0, 0) ||
        !i30_stock_display_safe() ||
        !i30_projection_above_map(window, state->map))
        return;
    constexpr uint32_t cached_clipped_dc = 2U | 0x10U;
    CE_HANDLE dc = GetDCEx(window, nullptr, cached_clipped_dc);
    if (!dc)
        return;
    if (!video_active(state) && i30_stock_display_safe()) {
        const CeRect screen{0, 0, I30_VIDEO_WIDTH, I30_VIDEO_HEIGHT};
        i30_ui_fill(dc, screen, I30_UI_BACKGROUND);
        int painted = 0;
        if (state->guide_page) {
            paint_guide(dc, state);
        } else {
            const auto copy = status_text(state->displayed, state->aare);
            i30_ui_title(dc, state->heading, L"Android Auto");
            i30_ui_panel(dc, {64, 143, 736, 292});
            painted = i30_ui_text(dc, state->heading, copy.title, {48, 159, 752, 216},
                                  copy.warning ? I30_UI_WARNING : I30_UI_TEXT, I30_UI_CENTER);
            i30_ui_text(dc, state->body, copy.detail, {45, 220, 755, 275}, I30_UI_MUTED, I30_UI_CENTER);
            if (state->aare) {
                paint_button(dc, state, L"돌아가기", cancel_button, Button::Cancel);
                paint_button(dc, state, L"AARE 사용법", help_button, Button::Help);
            } else {
                paint_button(dc, state, L"돌아가기", map_button, Button::Cancel);
            }
        }
        if (painted && state->painted != state->displayed) {
            state->painted = state->displayed;
            if (state->painted == I30_USB_WAITING)
                OutputDebugStringW(L"i30 native USB waiting screen painted.\r\n");
            else if (state->painted == I30_USB_AUTH_REQUIRED)
                OutputDebugStringW(L"i30 native USB authentication screen painted.\r\n");
        }
    }
    ReleaseDC(window, dc);
}

bool inside(const CeRect &rect, int32_t point)
{
    auto x = static_cast<int16_t>(point);
    auto y = static_cast<int16_t>(static_cast<uint32_t>(point) >> 16);
    return x >= rect.left && x < rect.right && y >= rect.top && y < rect.bottom;
}

Button button_at(const Projection *state, int32_t point)
{
    if (state->guide_page) {
        if (state->guide_page > 1 && inside(previous_button, point))
            return Button::Previous;
        if (state->guide_page < guide_pages && inside(next_button, point))
            return Button::Next;
        if (inside(close_button, point))
            return Button::Close;
    } else {
        if (inside(state->aare ? cancel_button : map_button, point))
            return Button::Cancel;
        if (state->aare && inside(help_button, point))
            return Button::Help;
    }
    return Button::None;
}

bool panel_origin(CE_HANDLE map, CePoint &origin)
{
    CeRect rect;
    origin = {0, 0};
    return map && IsWindowVisible(map) && !(GetWindowLongW(map, CE_GWL_EXSTYLE) & CE_WS_TOPMOST) &&
           GetClientRect(map, &rect) &&
           rect.right - rect.left == I30_VIDEO_WIDTH && rect.bottom - rect.top == I30_VIDEO_HEIGHT &&
           ClientToScreen(map, &origin);
}

bool map_candidate(CE_HANDLE window, uint32_t process, CE_HANDLE projection)
{
    if (!window || window == projection || !IsWindowVisible(window) ||
        (GetWindowLongW(window, CE_GWL_EXSTYLE) & CE_WS_TOPMOST))
        return false;
    uint32_t owner = 0;
    if (!GetWindowThreadProcessId(window, &owner) || owner != process)
        return false;
    CePoint origin;
    return panel_origin(window, origin);
}

CE_HANDLE find_map_window(CE_HANDLE context)
{
    uint32_t process = 0;
    if (!context || !GetWindowThreadProcessId(context, &process) || !process)
        return nullptr;
    CE_HANDLE root = context;
    while ((GetWindowLongW(root, CE_GWL_STYLE) & ws_child) && GetParent(root))
        root = GetParent(root);
    CePoint origin;
    if (panel_origin(root, origin))
        return root;

    CE_HANDLE projection = FindWindowW(I30_NAVIGATION_PROJECTION_CLASS, nullptr);
    CE_HANDLE top = GetWindow(root, CE_GW_HWNDFIRST);
    for (unsigned i = 0; top && i < 64; ++i, top = GetWindow(top, CE_GW_NEXT)) {
        if (map_candidate(top, process, projection))
            return top;
        CE_HANDLE child = GetWindow(top, CE_GW_CHILD);
        for (unsigned j = 0; child && j < 64; ++j, child = GetWindow(child, CE_GW_NEXT))
            if (map_candidate(child, process, projection))
                return child;
    }
    return nullptr;
}

bool place(CE_HANDLE window, CE_HANDLE map)
{
    CePoint origin, current{0, 0};
    if (!panel_origin(map, origin) || (GetWindowLongW(window, CE_GWL_EXSTYLE) & CE_WS_TOPMOST))
        return false;
    if (i30_projection_above_map(window, map)) {
        if (!ClientToScreen(window, &current))
            return false;
        if (current.x == origin.x && current.y == origin.y)
            return true;
        return SetWindowPos(window, nullptr, origin.x, origin.y, I30_VIDEO_WIDTH, I30_VIDEO_HEIGHT,
                            swp_nozorder | swp_noactivate | swp_noownerzorder) &&
               i30_projection_above_map(window, map);
    }
    CE_HANDLE above = GetWindow(map, CE_GW_PREV);
    // Never insert at HWND_TOP across a topmost boundary. GW_OWNER may
    // already have placed the popup in the correct normal-band slot.
    if (above && (GetWindowLongW(above, CE_GWL_EXSTYLE) & CE_WS_TOPMOST))
        return false;
    return SetWindowPos(window, above, origin.x, origin.y, I30_VIDEO_WIDTH, I30_VIDEO_HEIGHT,
                        swp_noactivate | swp_noownerzorder) && i30_projection_above_map(window, map);
}

void close_projection(CE_HANDLE window, Projection *state)
{
    state->closing = true;
    reset_touch(state);
    hide(window);
    SetEvent(state->cancel);
    if (!state->worker || WaitForSingleObject(state->worker, 0) == CE_WAIT_OBJECT_0)
        DestroyWindow(window);
}

void refresh(CE_HANDLE window, Projection *state)
{
    if (state->closing || !IsWindow(state->map)) {
        close_projection(window, state);
        return;
    }
    if (InterlockedCompareExchange(&state->manual_stream, 0, 0) == Ended) {
        manual_hold = true;
        close_projection(window, state);
        return;
    }
    if (state->worker && WaitForSingleObject(state->worker, 0) == CE_WAIT_OBJECT_0) {
        if (state->automatic || WaitForSingleObject(state->cancel, 0) == CE_WAIT_OBJECT_0) {
            close_projection(window, state);
            return;
        }
        /* The manual screen can explain a startup failure without keeping a
         * thread or retrying initialization on each map timer tick. */
        CloseHandle(state->worker);
        state->worker = nullptr;
        state->worker_exited = true;
    }
    const bool out_pending = WaitForSingleObject(state->out_pending, 0) == CE_WAIT_OBJECT_0;
    const bool out_progress = WaitForSingleObject(state->out_progress, 0) == CE_WAIT_OBJECT_0;
    const uint32_t now = GetTickCount();
    const int32_t status = InterlockedCompareExchange(&state->status, 0, 0);
    const bool picture_ready = InterlockedCompareExchange(&state->picture_ready, 0, 0);
    const bool active = status == I30_USB_MEDIA && video_active(state);
    if (!state->automatic && active)
        InterlockedCompareExchange(&state->manual_stream, Presented, NoFrame);
    const bool media_ready = status == I30_USB_MEDIA &&
        (picture_ready || (!state->resume_picture && active));
    const bool stopped = WaitForSingleObject(state->video_stopped, 0) == CE_WAIT_OBJECT_0;
    const bool stock_display_safe = i30_stock_display_safe();
    const bool wait_for_video_restart = stopped && stock_display_safe;
    // A phone can stop its video while the stock camera has display priority.
    // Start the grace period when the stock display can accept projection again.
    if (wait_for_video_restart && !state->video_stop_pending)
        state->video_stopped_since = now;
    state->video_stop_pending = wait_for_video_restart;
    if (stopped && (status == I30_USB_RECONNECT ||
                    (wait_for_video_restart && now - state->video_stopped_since >= stopped_video_grace_ms))) {
        manual_hold = true;
        close_projection(window, state);
        if (!IsWindowVisible(window))
            OutputDebugStringW(L"I30_AA_DIAG event=projection_peer_ended_map_return\r\n");
        return;
    }
    if (out_pending && state->out_waiting && !out_progress && now - state->out_since >= I30_AA_OUT_STALL_MS) {
        OutputDebugStringW(L"I30_AA_DIAG event=projection_usb_out_stalled_returning_map\r\n");
        manual_hold = true;
        close_projection(window, state);
        if (!IsWindowVisible(window))
            OutputDebugStringW(L"I30_AA_DIAG event=projection_usb_out_stall_window_hidden\r\n");
        return;
    }
    if (!out_pending || !state->out_waiting || out_progress)
        state->out_since = now;
    state->out_waiting = out_pending;
    if (!stock_display_safe) {
        if (media_ready) {
            state->resume_picture = true;
            InterlockedExchange(&state->picture_ready, 0);
        }
        state->resume_waiting = false;
        state->pressed = Button::None;
        reset_touch(state);
        hide(window);
        return;
    }
#ifdef I30_CE_DDRAW_OUTPUT
    OverlayOwner owner{window, state};
    if (state->ddraw_active && !ddraw_display_safe(&owner))
        yield_ddraw(window, state);
#endif
    if (!i30_projection_above_map(window, state->map) && !hide(window))
        return;
    if (!place(window, state->map)) {
        hide(window);
        return;
    }
    /* On return from stock video, keep the map visible while the phone prepares its next frame. */
    const bool wait_for_picture = (state->automatic || state->resume_picture) && !media_ready;
    if (state->resume_picture && !media_ready) {
        if (!state->resume_waiting) {
            state->resume_waiting = true;
            state->resume_since = now;
        } else if (now - state->resume_since >= stopped_video_grace_ms) {
            OutputDebugStringW(L"I30_AA_DIAG event=projection_resume_frame_timeout_map_return\r\n");
            manual_hold = true;
            close_projection(window, state);
            return;
        }
    }
    if (state->render_pending)
        EventModify(state->render_pending, wait_for_picture && status == I30_USB_MEDIA ? 3U : 2U);
    if (wait_for_picture) {
        state->pressed = Button::None;
        reset_touch(state);
        hide(window);
    }
    const bool showing = !IsWindowVisible(window);
    if (showing && !wait_for_picture &&
        (!SetWindowPos(window, nullptr, 0, 0, 0, 0, visibility_flags | swp_show) ||
         !i30_projection_above_map(window, state->map))) {
        hide(window);
        return;
    }
    if (!state->worker && !state->worker_exited) {
        InterlockedIncrement(&state->references);
        state->worker = CreateThread(nullptr, 0, run_usb, state, 0, nullptr);
        if (!state->worker) {
            if (state->automatic)
                automatic_failed();
            release(state);
            close_projection(window, state);
            return;
        } else {
            OutputDebugStringW(L"i30 native projection placed immediately above the stock map.\r\n");
        }
    }
    if (video_active(state)) {
        state->guide_page = 0;
        state->pressed = Button::None;
    }
    if (showing || status != state->displayed) {
        state->displayed = status;
        InvalidateRect(window, nullptr, 0);
    }
}

void handle_touch(CE_HANDLE window, Projection *state, uint32_t message, int32_t detail)
{
    if (video_active(state)) {
        state->pressed = Button::None;
        if (state->touch_enabled && touch_visible(window, state))
            queue_touch(state, message, detail);
        else
            reset_touch(state);
    } else if (message == wm_lbuttondown) {
        state->pressed = button_at(state, detail);
        if (state->pressed != Button::None)
            InvalidateRect(window, nullptr, 0);
    } else if (message == wm_lbuttonup) {
        Button button = state->pressed;
        state->pressed = Button::None;
        if (button != Button::None)
            InvalidateRect(window, nullptr, 0);
        if (button == Button::None || button != button_at(state, detail))
            return;
        if (button == Button::Cancel) {
            manual_hold = true;
            close_projection(window, state);
            return;
        }
        switch (button) {
        case Button::Help:
            state->guide_page = 1;
            OutputDebugStringW(L"i30 native AARE guide opened.\r\n");
            break;
        case Button::Previous: --state->guide_page; break;
        case Button::Next: ++state->guide_page; break;
        case Button::Close: state->guide_page = 0; break;
        default: return;
        }
        InvalidateRect(window, nullptr, 0);
    }
}

int32_t window_proc(CE_HANDLE window, uint32_t message, uint32_t param, int32_t detail)
{
    Projection *state = state_for(window);
    if (state) {
#ifdef I30_CE_DDRAW_OUTPUT
        if (message == I30_DDRAW_COPY_MESSAGE)
            return ddraw_frame(window, state, reinterpret_cast<const I30DdrawCopy *>(detail));
        if (message == I30_DDRAW_YIELD_MESSAGE) {
            yield_ddraw(window, state);
            return 1;
        }
#endif
        if (message == I30_TOUCH_MESSAGE)
            return read_touch(window, state, param);
        if (message == I30_FIRST_PICTURE_MESSAGE) {
            if (state->closing || !(state->automatic || state->resume_picture) || !i30_stock_display_safe() ||
                InterlockedCompareExchange(&state->status, 0, 0) != I30_USB_MEDIA)
                return 0;
            InterlockedExchange(&state->picture_ready, 1);
            refresh(window, state);
            if (IsWindowVisible(window)) {
                state->resume_picture = false;
                state->resume_waiting = false;
            }
            return IsWindowVisible(window);
        }
        if (message == wm_cancelmode)
            state->pressed = Button::None;
        // CE may release pointer capture before delivering a button's ordinary up message.
        if (message == wm_cancelmode || (message == wm_capturechanged && detail))
            reset_touch(state);
        if (message == wm_paint) {
            ValidateRect(window, nullptr);
            paint_status(window, state);
            return 0;
        }
        if (message == wm_erasebkgnd)
            return 1;
        if (message == wm_lbuttondown || message == wm_lbuttonup || message == wm_mousemove) {
            handle_touch(window, state, message, detail);
            return 0;
        }
        if ((message == wm_timer && param == display_timer) || message == wm_stock_display_changed) {
            refresh(window, state);
            return 0;
        }
        if (message == wm_close || (message == wm_keydown && param == 27)) {
            manual_hold = true;
            close_projection(window, state);
            return 0;
        }
        if (message == wm_destroy) {
#ifdef I30_CE_DDRAW_OUTPUT
            yield_ddraw(window, state);
            if (state->ddraw_module)
                FreeLibrary(state->ddraw_module);
#endif
            SetWindowLongW(window, CE_GWL_USERDATA, 0);
            KillTimer(window, display_timer);
            if (state->closing && InterlockedCompareExchange(&state->manual_stream, 0, 0) == Ended)
                OutputDebugStringW(L"I30_AA_DIAG event=manual_session_ended_window_destroyed\r\n");
            SetEvent(state->cancel);
            if (state->worker)
                CloseHandle(state->worker);
            release(state);
        }
    }
    if (message == wm_mouseactivate)
        return 3; // MA_NOACTIVATE.
    return DefWindowProcW(window, message, param, detail);
}

} // namespace

extern "C" int I30RouteProjectionTouch(CE_HANDLE source, uint32_t message, int32_t detail)
{
    CE_HANDLE window = FindWindowW(I30_NAVIGATION_PROJECTION_CLASS, nullptr);
    if (!source || !window || message < wm_mousemove || message > wm_lbuttonup)
        return 0;
    auto *state = state_for(window);
    if (!state || state->closing || !IsWindowVisible(window) || !i30_stock_display_safe() ||
        !i30_projection_above_map(window, state->map))
        return 0;
    if (source != window) {
        CE_HANDLE root = source;
        while (root && (GetWindowLongW(root, CE_GWL_STYLE) & ws_child))
            root = GetParent(root);
        if (root != state->map)
            return 0;
        CePoint point{static_cast<int16_t>(detail), static_cast<int16_t>(static_cast<uint32_t>(detail) >> 16)};
        if (!ClientToScreen(source, &point))
            return 0;
        CE_HANDLE hit = WindowFromPoint(point);
        if ((hit != window && hit != source && hit != state->map) || !ScreenToClient(window, &point)) {
            state->pressed = Button::None;
            reset_touch(state);
            return 0;
        }
        detail = static_cast<int32_t>((static_cast<uint32_t>(point.y) << 16) | (static_cast<uint32_t>(point.x) & 0xffffU));
    }
    handle_touch(window, state, message, detail);
    return 1;
}

extern "C" int i30_ce_entry(CE_HANDLE instance, uint32_t reason, void *)
{
    if (reason == 1) // DLL_PROCESS_ATTACH
        module = instance;
    return 1;
}

extern "C" int I30ToggleProjection(CE_HANDLE menu)
{
    if (i30_usb_file_exists(safe_mode))
        return 0;
    CE_HANDLE map = find_map_window(menu);
    CePoint origin;
    if (!panel_origin(map, origin)) {
        if (automatic_create != 1)
            OutputDebugStringW(L"i30 native projection found no visible 800x480 stock map owner.\r\n");
        return 0;
    }
    if (automatic_create == 1 && !i30_usb_file_exists(I30_AA_DRIVER_PATH)) {
        OutputDebugStringW(L"i30 native projection could not find the CE USB module.\r\n");
        return 0;
    }
    if (CE_HANDLE existing = FindWindowW(I30_NAVIGATION_PROJECTION_CLASS, nullptr)) {
        Projection *state = state_for(existing);
        if (!state || state->closing || state->map != map)
            return 0;
        if (state->automatic) {
            state->automatic = false;
            state->guide_page = 0;
            refresh(existing, state);
            return 1;
        }
        manual_hold = true;
        close_projection(existing, state);
        return 1;
    }
    WindowClass klass = {0, window_proc, 0, 0, module, nullptr, nullptr, GetStockObject(black_brush),
                         nullptr, I30_NAVIGATION_PROJECTION_CLASS};
    WindowClass installed;
    if (!RegisterClassW(&klass) &&
        (!GetClassInfoW(module, klass.name, &installed) || installed.proc != window_proc))
        return 0;
    auto *state = static_cast<Projection *>(HeapAlloc(GetProcessHeap(), 0, sizeof(Projection)));
    if (!state)
        return 0;
    *state = {};
    state->map = map;
    state->automatic = automatic_create == 1;
    state->aare = i30_usb_file_exists(I30_AA_AARE_MODE);
    state->cancel = CreateEventW(nullptr, 1, 0, nullptr);
    state->references = 1;
    state->status = state->displayed = I30_USB_STARTING;
    state->painted = -1;
    if (!state->cancel) {
        HeapFree(GetProcessHeap(), 0, state);
        return 0;
    }
    state->video = CreateEventW(nullptr, 1, 0, I30_AA_VIDEO_ACTIVE);
    if (!state->video) {
        release(state);
        return 0;
    }
    state->render_pending = CreateEventW(nullptr, 1, 0, I30_AA_RENDER_PENDING);
    if (!state->render_pending) {
        release(state);
        return 0;
    }
    state->out_pending = CreateEventW(nullptr, 1, 0, I30_AA_OUT_PENDING);
    state->out_progress = CreateEventW(nullptr, 0, 0, I30_AA_OUT_PROGRESS);
    state->video_stopped = CreateEventW(nullptr, 1, 0, I30_AA_VIDEO_STOPPED);
    if (!state->out_pending || !state->out_progress || !state->video_stopped) {
        release(state);
        return 0;
    }
    state->heading = i30_ui_font(true);
    state->body = i30_ui_font(false);
    CE_HANDLE window = CreateWindowExW(0, klass.name, L"Android Auto · i30", ws_popup | ws_clip_siblings,
                                      origin.x, origin.y, I30_VIDEO_WIDTH, I30_VIDEO_HEIGHT,
                                      map, nullptr, module, nullptr);
    uint32_t map_process = 0, window_process = 0;
    uint32_t map_thread = GetWindowThreadProcessId(map, &map_process);
    if (!window || !map_thread || GetWindowThreadProcessId(window, &window_process) != map_thread ||
        map_process != window_process) {
        if (window)
            DestroyWindow(window);
        release(state);
        return 0;
    }
    SetWindowLongW(window, CE_GWL_USERDATA, static_cast<int32_t>(reinterpret_cast<uintptr_t>(state)));
    if (state_for(window) != state) {
        DestroyWindow(window);
        release(state);
        return 0;
    }
    if (!SetTimer(window, display_timer, 50, nullptr)) {
        DestroyWindow(window);
        return 0;
    }
    if (!i30_stock_display_safe())
        OutputDebugStringW(L"i30 native projection waiting for stock display permission.\r\n");
    refresh(window, state);
    return 1;
}

extern "C" int I30AutoStartProjection(CE_HANDLE menu)
{
    static const CE_WCHAR boot_auto[] = L"\\DiskA\\i30boot.opt";
    static const CE_WCHAR usb_auto[] = L"\\DiskA\\i30auto.opt";
    static const CE_WCHAR pending[] = L"\\DiskA\\i30-aa-usb-pending.opt";
    static uint32_t last_check = 0xffffffffU;
    uint32_t now = GetTickCount();
    if (now - last_check < 1000U)
        return 0;
    last_check = now;
    if (manual_hold || InterlockedCompareExchange(&automatic_failures, 0, 0) >= auto_failure_limit ||
        i30_usb_file_exists(safe_mode))
        return 0;
    if (!i30_usb_file_exists(boot_auto) && (!i30_usb_file_exists(usb_auto) ||
        (i30_usb_file_exists(I30_AA_AARE_MODE) && !i30_usb_file_exists(pending))))
        return 0;
    CE_HANDLE map = find_map_window(menu);
    CePoint origin;
    if (!panel_origin(map, origin))
        return 0;
    if (CE_HANDLE existing = FindWindowW(I30_NAVIGATION_PROJECTION_CLASS, nullptr)) {
        Projection *state = state_for(existing);
        return state && state->map == map;
    }
    automatic_create = 1;
    int started = I30ToggleProjection(menu);
    automatic_create = -1;
    if (!started) {
        automatic_failed();
        return 0;
    }
    CE_HANDLE window = FindWindowW(I30_NAVIGATION_PROJECTION_CLASS, nullptr);
    Projection *state = window ? state_for(window) : nullptr;
    if (!state || state->map != map) {
        if (window && state)
            close_projection(window, state);
        return 0;
    }
    hide(window);
    if (i30_usb_file_exists(pending))
        DeleteFileW(pending);
    refresh(window, state);
    OutputDebugStringW(L"i30 automatic guest projection started; stock map remains visible until video media is ready.\r\n");
    return 1;
}

extern "C" void I30StockDisplayChanged(void)
{
    if (CE_HANDLE window = FindWindowW(I30_NAVIGATION_PROJECTION_CLASS, nullptr))
        SendMessageW(window, wm_stock_display_changed, 0, 0);
}
