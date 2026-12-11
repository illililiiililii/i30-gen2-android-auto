/* Desktop diagnostic home in the .061 navigation process. Called on its UI thread. */
#include "ce_aa_ui.h"
#include "gd13my_home_clock.h"
#include "gd13my_home_radio.h"

CE_HANDLE GetModuleHandleW(const CE_WCHAR *);
CE_HANDLE GetForegroundWindow(void);
int DestroyWindow(CE_HANDLE);
int InvalidateRect(CE_HANDLE, const CeRect *, int);
typedef struct {
    CE_HANDLE dc;
    int erase;
    CeRect dirty;
    int restore, incremental;
    uint8_t reserved[32];
} HomePaint;
CE_HANDLE BeginPaint(CE_HANDLE, HomePaint *);
int EndPaint(CE_HANDLE, const HomePaint *);
int32_t DispatchMessageW(void *);
CE_HANDLE GetParent(CE_HANDLE);
CE_HANDLE CreateRectRgn(int,int,int,int);
int CombineRgn(CE_HANDLE,CE_HANDLE,CE_HANDLE,int);
int SetWindowRgn(CE_HANDLE,CE_HANDLE,int);
int GetTextExtentExPointW(CE_HANDLE, const CE_WCHAR *, int, int, int *, int *, CePoint *);
int StretchDIBits(CE_HANDLE,int,int,int,int,int,int,int,int,const void *,const void *,unsigned,uint32_t);
void OutputDebugStringW(const CE_WCHAR *);
int32_t RegOpenKeyExW(CE_HANDLE, const CE_WCHAR *, uint32_t, uint32_t, CE_HANDLE *);
int32_t RegCreateKeyExW(CE_HANDLE, const CE_WCHAR *, uint32_t, CE_WCHAR *, uint32_t,
                       uint32_t, void *, CE_HANDLE *, uint32_t *);
int32_t RegQueryValueExW(CE_HANDLE, const CE_WCHAR *, uint32_t *, uint32_t *, void *, uint32_t *);
int32_t RegSetValueExW(CE_HANDLE, const CE_WCHAR *, uint32_t, uint32_t, const void *, uint32_t);
int32_t RegCloseKey(CE_HANDLE);

enum {
    WM_DESTROY = 2, WM_PAINT = 15, WM_CANCELMODE = 31, WM_MOUSEACTIVATE = 33,
    WM_MOUSEMOVE = 0x200, WM_DOWN = 0x201, WM_UP = 0x202, WM_CAPTURECHANGED = 0x215,
    MAP_WIDTH = 400, HOME_HEIGHT = 480, SCREEN_WIDTH = 800, MAP_TAP_SLOP = 20,
    PREVIEW_TOP = 60, PREVIEW_BOTTOM = 394,
    OWNER_NONE = 0, OWNER_PANEL, OWNER_ENTRY, OWNER_BLOCK,
    ENTRY_X = 104, ENTRY_Y = 7, ENTRY_WIDTH = 76, ENTRY_HEIGHT = 54,
    QUICK_ACTION = 7, STARTUP_ACTION = 8, PLAY_ACTION = 9, FIRST_PRESET_ACTION = 10,
    QUICK_POINT = (32 << 16) | 53,
    REG_DWORD = 4, TEXT_END_ELLIPSIS = 0x8000
};
#define HOME_QUICK_TOUCH 0x80000000U
#define HOME_USER_REGISTRY ((CE_HANDLE)0x80000001U)

typedef struct {
    uint32_t active; /* Also read by the viewport trampoline. */
    CE_HANDLE map, panel, body, heading;
    unsigned gesture, radio;
    int pressed;
    CE_HANDLE map_input;
    uint32_t check_tick;
    CE_HANDLE frequency_font, radio_mapping;
    volatile HomeRadioState *radio_state;
    unsigned radio_controls;
    int down_x, down_y;
    CE_HANDLE restore_map;
    CE_HANDLE restore_input, entry, entry_owner, quick_input;
    uint32_t entry_tick, quick_tick;
    int entry_pressed, reopen_home;
    int32_t title_version;
    unsigned startup_checked, prefer_home;
    CE_HANDLE clock_listener, clock_settings, clock_owner, clock_body;
    uint32_t clock_update_tick, clock_request_tick;
    unsigned clock_checked, clock_home, clock_requested, clock_map_requested, clock_page_open;
    int clock_pressed, clock_save_failed;
    uint32_t av_connect_tick;
} HomeState;
_Static_assert(sizeof(HomeState) <= 192, "Home state exceeds the PE reservation");
extern HomeState home_state;

static const CE_WCHAR home_class[] = I30_HOME_PANEL_CLASS;
static const CE_WCHAR entry_class[] = L"I30.GD13MY.Home.Entry.1";
static const CE_WCHAR startup_key[] = L"Software\\I30\\GD13MY\\Home";
static const CE_WCHAR startup_value[] = L"StartOnHome";
static const CE_WCHAR projection_class[] = I30_HOME_PROJECTION_CLASS;
void stock_home_navigation(unsigned action);
CE_HANDLE stock_home_map_window(void);
CE_HANDLE stock_home_current_window(void);
int stock_home_tpeg_visible(void);
void stock_home_refresh_map(void);
unsigned stock_home_active_shot(void);
static const CeRect shortcuts[] = {
    {0, PREVIEW_TOP, MAP_WIDTH, HOME_HEIGHT},
    {424, 374, 536, 456},
    {544, 374, 656, 456},
    {516, 287, 592, 343},
    {608, 287, 684, 343},
    {414, 78, 788, 280},
    {664, 374, 776, 456},
    {601, 8, 776, 52},
    {562, 287, 638, 343},
    {432, 234, 482, 278}, {489, 234, 539, 278}, {546, 234, 596, 278},
    {603, 234, 653, 278}, {660, 234, 710, 278}, {717, 234, 767, 278},
};
static const CeRect media_seek[] = {{470,287,546,343},{654,287,730,343}};
static const CeRect radio_info = {414, 78, 788, 231};
static const CeRect av_status = {428, 98, 778, 269};
static const CeRect tuner_status = {428, 98, 778, 231};
static const CE_WCHAR *const shortcut_labels[] = {
    L"전체 메뉴", L"목적지",
};
static const uint16_t icons[][12] = {
    {0x000,0x777,0x777,0x777,0x000,0x777,0x777,0x777,0x000,0x777,0x777,0x777}, /* Menu */
    {0x3e0,0x630,0xc18,0x808,0x808,0x808,0xc18,0x630,0x3f8,0x01c,0x00e,0x003}, /* Search */
    {0x000,0x080,0x300,0x600,0xc00,0xff0,0xff0,0xc00,0x600,0x300,0x080,0x000}, /* Previous */
    {0x000,0x010,0x00c,0x006,0x003,0x0ff,0x0ff,0x003,0x006,0x00c,0x010,0x000}, /* Next */
    {0x000,0x03e,0x00e,0x01a,0x732,0x460,0x4c0,0x402,0x402,0x402,0x7fe,0x000}, /* Open */
    {0x000,0x080,0x0c0,0x060,0x030,0x018,0x018,0x030,0x060,0x0c0,0x080,0x000}, /* Expand */
    {0x000,0x3fc,0x204,0x204,0x204,0x204,0x204,0x264,0x2f4,0x39c,0x30c,0x000}, /* Favourites */
    {0x000,0x060,0x0f0,0x198,0x30c,0x606,0xe07,0x25c,0x254,0x254,0x3fc,0x000}, /* Home */
    {0x000,0x300,0x380,0x3e0,0x3f8,0x3fe,0x3fe,0x3f8,0x3e0,0x380,0x300,0x000}, /* Play */
    {0x000,0x000,0x30c,0x30c,0x30c,0x30c,0x30c,0x30c,0x30c,0x30c,0x000,0x000}, /* Pause */
};
static const CeRect header = {0, 0, SCREEN_WIDTH, PREVIEW_TOP};
static const CeRect radio_rect = {414, 78, 788, 361};
static const CeRect map_footer = {0, PREVIEW_BOTTOM, MAP_WIDTH, HOME_HEIGHT};

static int selected_startup(void)
{
    CE_HANDLE key;
    if (RegOpenKeyExW(HOME_USER_REGISTRY, startup_key, 0, 0, &key))
        return 0;
    uint32_t value = 0, type = 0, size = sizeof(value);
    const int ok = !RegQueryValueExW(key,startup_value,0,&type,&value,&size) &&
                   type == REG_DWORD && size == sizeof(value);
    RegCloseKey(key);
    return ok && value == 1;
}

static void toggle_startup(void)
{
    CE_HANDLE key;
    uint32_t disposition;
    if (RegCreateKeyExW(HOME_USER_REGISTRY,startup_key,0,0,0,0,0,&key,&disposition))
        return;
    const uint32_t next = !home_state.prefer_home;
    if (!RegSetValueExW(key,startup_value,0,REG_DWORD,&next,sizeof(next))) {
        home_state.prefer_home = next;
        InvalidateRect(home_state.panel,&shortcuts[STARTUP_ACTION-1],0);
    }
    RegCloseKey(key);
}

static int radio_active(void)
{
    return (home_state.radio & 0x00ff0000U) != 0;
}

static const CeRect *button_bounds(unsigned button)
{
    if ((home_state.radio_controls & HOME_AV_CAN_PLAY_PAUSE) && (button == 3 || button == 4))
        return &media_seek[button-3];
    if (button == 5 && radio_active())
        return &radio_info;
    return &shortcuts[button];
}

static const CeRect *button_paint_bounds(unsigned button)
{
    return button == 0 ? &map_footer : button_bounds(button);
}

static int enabled(unsigned button)
{
    if (button >= FIRST_PRESET_ACTION-1)
        return radio_active() &&
               (home_state.radio_controls & (1U << (HOME_AV_PRESET_SHIFT + button - FIRST_PRESET_ACTION + 1)));
    if (button < 3 || button == QUICK_ACTION - 1 || button == STARTUP_ACTION - 1)
        return 1;
    if (button == PLAY_ACTION - 1)
        return !!(home_state.radio_controls & HOME_AV_CAN_PLAY_PAUSE);
    if (button < 5)
        return !!(home_state.radio_controls & HOME_AV_CAN_SEEK);
    return !!(home_state.radio_controls & HOME_AV_CAN_OPEN);
}

static int inside(CeRect box, int x, int y)
{
    return x >= box.left && x < box.right && y >= box.top && y < box.bottom;
}

static int overlaps(CeRect a, CeRect b)
{
    return a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
}

static int encloses(CeRect a, CeRect b)
{
    return b.left >= a.left && b.top >= a.top && b.right <= a.right && b.bottom <= a.bottom;
}

static unsigned valid_radio(unsigned sample)
{
    const unsigned band = (sample >> 16) & 255U;
    const unsigned frequency = sample & 0xffffU;
    if ((band == 0x71 && frequency >= 500 && frequency <= 1800) ||
        ((band == 0x81 || band == 0x82) && frequency >= 8750 && frequency <= 10800))
        return sample & 0x3fffffffU;
    return 0;
}

static void paint_icon(CE_HANDLE dc, unsigned kind, int x, int y, uint32_t color)
{
    CE_HANDLE brush = CreateSolidBrush(color);
    if (!brush)
        return;
    for (int row = 0; row < 12; ++row) {
        unsigned bits = icons[kind][row];
        int right = x;
        while (bits) {
            if ((bits & 1U) == 0) {
                bits >>= 1;
                right -= 2;
                continue;
            }
            int left = right;
            do {
                left -= 2;
                bits >>= 1;
            } while (bits & 1U);
            const CeRect span = {left,y+row*2,right,y+row*2+2};
            FillRect(dc,&span,brush);
            right = left;
        }
    }
    DeleteObject(brush);
}

static void read_media_title(CE_WCHAR *title)
{
    const volatile HomeRadioState *shared = home_state.radio_state;
    title[0] = 0;
    if (!shared || shared->controls != home_state.radio_controls)
        return;
    const uint32_t version = (uint32_t)shared->title_version;
    if (version & 1U)
        return;
    unsigned i = 0;
    for (; i < HOME_AV_TITLE_CAPACITY-1; ++i)
        if (!(title[i] = shared->title[i]))
            break;
    title[i] = 0;
    if ((uint32_t)shared->title_version != version || shared->controls != home_state.radio_controls)
        title[0] = 0;
}

static void paint_av(CE_HANDLE dc)
{
    const unsigned band = (home_state.radio >> 16) & 255U;
    const unsigned frequency = home_state.radio & 0xffff;
    if (!band) {
        static const CE_WCHAR *const source_names[] = {0,L"DMB",L"USB",L"iPod",L"AUX",L"Bluetooth"};
        unsigned source = (home_state.radio_controls & HOME_AV_SOURCE_MASK) >> 8;
        if (source && source < sizeof(source_names)/sizeof(*source_names)) {
            const unsigned controls = home_state.radio_controls;
            const int dmb = (controls & HOME_AV_SOURCE_MASK) == HOME_AV_DMB;
            CE_WCHAR title[HOME_AV_TITLE_CAPACITY];
            read_media_title(title);
            const CE_WCHAR *status = controls & HOME_AV_PLAYING ? L"재생 중" :
                                     controls & HOME_AV_PAUSED ? L"일시 정지" :
                                     controls & HOME_AV_STOPPED ? L"정지" :
                                     controls & HOME_AV_MEDIA_LOADING ? L"읽는 중" :
                                     controls & HOME_AV_MEDIA_EMPTY ? L"재생 가능한 파일 없음" :
                                     controls & HOME_AV_MEDIA_ERROR ? L"장치를 읽을 수 없음" :
                                     controls & HOME_AV_MEDIA_READY ? (dmb ? L"수신 신호 있음" : L"연결됨") :
                                     controls & HOME_AV_MEDIA_WAITING ? (dmb ? L"수신 대기" : L"연결 대기") : 0;
            if (title[0] || status) {
                i30_ui_text(dc,home_state.body,source_names[source],(CeRect){432,105,758,146},I30_UI_MUTED,0);
                i30_ui_text(dc,home_state.heading,title[0] ? title : status,
                            (CeRect){432,151,770,221},I30_UI_TEXT,TEXT_END_ELLIPSIS);
                if (title[0] && status)
                    i30_ui_text(dc,home_state.body,status,(CeRect){432,231,758,266},I30_UI_MUTED,0);
            } else {
                i30_ui_text(dc,home_state.heading,source_names[source],
                            (CeRect){432,149,770,220},I30_UI_TEXT,TEXT_END_ELLIPSIS);
            }
        } else {
            i30_ui_text(dc, home_state.body, L"AV 상태를 확인할 수 없습니다",
                        (CeRect){432, 129, 766, 190}, I30_UI_MUTED, 0);
        }
        return;
    }
    const CE_WCHAR *name = band == 0x71 ? L"AM" : band == 0x81 ? L"FM 1" : L"FM 2";
    CE_WCHAR text[8];
    unsigned len = 0;
    if (band == 0x71) {
        if (frequency >= 1000)
            text[len++] = L'0' + frequency / 1000;
        text[len++] = L'0' + (frequency / 100) % 10;
        text[len++] = L'0' + (frequency / 10) % 10;
        text[len++] = L'0' + frequency % 10;
    } else {
        if (frequency >= 10000)
            text[len++] = L'1';
        text[len++] = L'0' + (frequency / 1000) % 10;
        text[len++] = L'0' + (frequency / 100) % 10;
        text[len++] = L'.';
        text[len++] = L'0' + (frequency / 10) % 10;
        if (frequency % 10)
            text[len++] = L'0' + frequency % 10;
    }
    text[len] = 0;
    i30_ui_text(dc, home_state.body, name, (CeRect){432, 105, 776, 148}, I30_UI_MUTED, 0);
    i30_ui_text(dc, home_state.frequency_font, text, (CeRect){432, 148, 672, 231}, I30_UI_TEXT, 0);
    CePoint extent = {176,0};
    if (home_state.frequency_font) {
        CE_HANDLE previous = SelectObject(dc,home_state.frequency_font);
        GetTextExtentExPointW(dc,text,(int)len,800,0,0,&extent);
        if (previous)
            SelectObject(dc,previous);
    }
    i30_ui_text(dc, home_state.body, band == 0x71 ? L"kHz" : L"MHz",
                (CeRect){444+extent.x, 178, 776, 228}, I30_UI_MUTED, 0);
}

static void paint_header(CE_HANDLE dc)
{
    i30_ui_fill(dc, header, I30_UI_HEADER);
    i30_ui_fill(dc, (CeRect){0, PREVIEW_TOP - 1, SCREEN_WIDTH, PREVIEW_TOP}, I30_UI_RULE);
    i30_ui_text(dc, home_state.heading, L"홈", (CeRect){24, 0, 200, PREVIEW_TOP}, I30_UI_TEXT, 0);
}

enum { GRADIENT_ROWS = 32 };

/* Pre-rendered bottom-up RGB565 ramp in DWORD-aligned one-pixel rows. */
static const uint32_t action_ramps[][GRADIENT_ROWS] = {
    {
        0x1107, 0x1107, 0x1127, 0x1127, 0x1127, 0x1127, 0x1148, 0x1148,
        0x1148, 0x1148, 0x1168, 0x1169, 0x1969, 0x1969, 0x1989, 0x1989,
        0x198a, 0x198a, 0x198a, 0x19aa, 0x19aa, 0x19aa, 0x19ab, 0x19cb,
        0x19cb, 0x19cb, 0x19cb, 0x19ec, 0x19ec, 0x21ec, 0x21ec, 0x220c,
    },
    {
        0x118a, 0x11ab, 0x19ab, 0x19ab, 0x19ab, 0x19cc, 0x19cc, 0x19cc,
        0x19ec, 0x19ed, 0x19ed, 0x1a0d, 0x1a0d, 0x220e, 0x220e, 0x222e,
        0x222e, 0x222e, 0x224f, 0x224f, 0x224f, 0x226f, 0x2270, 0x2270,
        0x2a70, 0x2a90, 0x2a91, 0x2a91, 0x2ab1, 0x2ab1, 0x2ab2, 0x2ad2,
    },
    {
        0x1947, 0x1947, 0x1947, 0x1947, 0x1947, 0x1947, 0x1968, 0x1968,
        0x1968, 0x1968, 0x1968, 0x1968, 0x1989, 0x1989, 0x1989, 0x1989,
        0x1989, 0x198a, 0x19aa, 0x21aa, 0x21aa, 0x21aa, 0x21aa, 0x21ab,
        0x21cb, 0x21cb, 0x21cb, 0x21cb, 0x21cc, 0x21cc, 0x21ec, 0x21ec,
    },
};

static void paint_action_cap(CE_HANDLE dc, CeRect rect, CE_HANDLE brush, int bottom)
{
    static const int bounds[] = {0,1,3,5};
    static const int insets[] = {8,4,1};
    for (unsigned i = 0; i < sizeof(insets)/sizeof(*insets); ++i) {
        const CeRect band = {rect.left+insets[i],bottom ? rect.bottom-bounds[i+1] : rect.top+bounds[i],
                             rect.right-insets[i],bottom ? rect.bottom-bounds[i] : rect.top+bounds[i+1]};
        FillRect(dc,&band,brush);
    }
}

static void paint_action_surface(CE_HANDLE dc, CeRect rect, int pressed, int primary)
{
    enum { FACE_PRESSED_TOP = 0x674021, FACE_PRESSED_BOTTOM = 0x382313,
           FACE_PRIMARY_TOP = 0x93582d, FACE_PRIMARY_BOTTOM = 0x573317, FACE_PRIMARY_EDGE = 0xcd8d52,
           FACE_SECONDARY_TOP = 0x653d25, FACE_SECONDARY_BOTTOM = 0x382819 };
    const uint32_t top = pressed ? FACE_PRESSED_TOP : primary ? FACE_PRIMARY_TOP : FACE_SECONDARY_TOP;
    const uint32_t bottom = pressed ? FACE_PRESSED_BOTTOM :
                            primary ? FACE_PRIMARY_BOTTOM : FACE_SECONDARY_BOTTOM;
    const CeRect face = {rect.left+1,rect.top+1,rect.right-1,rect.bottom-1};
    const uint32_t rim_color = pressed ? I30_UI_FOCUS : primary ? FACE_PRIMARY_EDGE : I30_UI_RULE;
    CE_HANDLE rim = CreateSolidBrush(rim_color);
    CE_HANDLE upper = CreateSolidBrush(top);
    CE_HANDLE lower = CreateSolidBrush(bottom);
    if (rim && upper && lower) {
        const CeRect left = {rect.left,rect.top+5,face.left,rect.bottom-5};
        const CeRect right = {face.right,rect.top+5,rect.right,rect.bottom-5};
        FillRect(dc,&left,rim);
        FillRect(dc,&right,rim);
        paint_action_cap(dc,rect,rim,0);
        paint_action_cap(dc,rect,rim,1);
        paint_action_cap(dc,face,upper,0);
        paint_action_cap(dc,face,lower,1);
    } else {
        i30_ui_rounded(dc,rect,rim_color);
        i30_ui_rounded(dc,face,top);
    }
    if (rim)
        DeleteObject(rim);
    if (upper)
        DeleteObject(upper);
    if (lower)
        DeleteObject(lower);
    static const uint32_t dib[] = {40,1,GRADIENT_ROWS,0x00100001,3,4*GRADIENT_ROWS,0,0,0,0,
                                   0xf800,0x07e0,0x001f};
    const uint32_t *pixels = action_ramps[pressed ? 0 : primary ? 1 : 2];
    const int rows = face.bottom - face.top - 10;
    if (StretchDIBits(dc,face.left,face.top+5,face.right-face.left,rows,0,0,1,GRADIENT_ROWS,
                      pixels,dib,0,0x00cc0020U) <= 0)
        i30_ui_fill(dc,(CeRect){face.left,face.top+5,face.right,face.bottom-5},top);
}

extern const uint16_t home_raster_directory[8];
extern const uint8_t home_raster_spans[];

static void paint_raster_icon(CE_HANDLE dc, unsigned symbol, int x, int y)
{
    static const unsigned indexes[] = {0,1,2,3,0,0,4,5,6,7};
    static const uint32_t colors[] = {0xb48b5b,0xe2c7a5,I30_UI_TEXT};
    const uint8_t *spans = home_raster_spans + home_raster_directory[indexes[symbol]];
    for (unsigned tone = 0; tone < sizeof(colors)/sizeof(*colors); ++tone) {
        const unsigned count = *spans++;
        if (!count)
            continue;
        CE_HANDLE brush = CreateSolidBrush(colors[tone]);
        if (!brush) {
            paint_icon(dc,symbol,x+12,y-12,I30_UI_TEXT);
            return;
        }
        for (unsigned i = 0; i < count; ++i, spans += 4) {
            const int left = x-14+spans[0], top = y-14+spans[1];
            const CeRect rect = {left,top,left+spans[2],top+spans[3]};
            FillRect(dc,&rect,brush);
        }
        DeleteObject(brush);
    }
}

static void paint_shortcut(CE_HANDLE dc, unsigned button, unsigned symbol, const CE_WCHAR *label)
{
    const CeRect rect = *button_bounds(button);
    const int pressed = home_state.pressed == (int)button + 1;
    paint_action_surface(dc,rect,pressed,label != 0);
    paint_raster_icon(dc,symbol,(rect.left+rect.right)/2,
                      label ? rect.top+26 : (rect.top+rect.bottom)/2);
    if (label) {
        const CeRect box = {rect.left,rect.top+43,rect.right,rect.bottom-6};
        i30_ui_text(dc,home_state.body,label,box,I30_UI_TEXT,I30_UI_CENTER);
    }
}

static void paint_presets(CE_HANDLE dc, CeRect dirty)
{
    if (!radio_active())
        return;
    for (unsigned i = 0; i < HOME_AV_PRESET_COUNT; ++i) {
        const unsigned button = FIRST_PRESET_ACTION-1+i;
        const CeRect rect = shortcuts[button];
        if (!overlaps(rect,dirty))
            continue;
        const int active = !!(home_state.radio & (1U << (24+i)));
        const int pressed = home_state.pressed == (int)(button+1);
        const int available = enabled(button);
        CE_WCHAR number[] = {(CE_WCHAR)(L'1'+i),0};
        if (available) {
            paint_action_surface(dc,rect,pressed,active);
            if (active)
                i30_ui_fill(dc,(CeRect){rect.left+15,rect.bottom-5,rect.right-15,rect.bottom-3},I30_UI_FOCUS);
        } else {
            i30_ui_rounded(dc,rect,I30_UI_RULE);
            i30_ui_rounded(dc,(CeRect){rect.left+1,rect.top+1,rect.right-1,rect.bottom-1},I30_UI_BACKGROUND);
        }
        i30_ui_text(dc,home_state.body,number,rect,available ? I30_UI_TEXT : I30_UI_MUTED,I30_UI_CENTER);
    }
}

static void paint(CE_HANDLE window)
{
    HomePaint ps;
    CE_HANDLE dc = BeginPaint(window, &ps);
    if (!dc)
        return;

    const CeRect full = {0,0,SCREEN_WIDTH,HOME_HEIGHT};
    const CeRect dirty = ps.dirty.right > ps.dirty.left && ps.dirty.bottom > ps.dirty.top ? ps.dirty : full;
    const CeRect divider = {MAP_WIDTH,PREVIEW_TOP,MAP_WIDTH+1,HOME_HEIGHT};
    const CeRect media_fill = {425,90,778,344};
    const int tuner = radio_active();
    const int media_only = home_state.pressed != 6 && encloses(media_fill,dirty);
    i30_ui_fill(dc,dirty,media_only ? 0x311e10 : I30_UI_BACKGROUND);
    if (overlaps(divider,dirty))
        i30_ui_fill(dc,divider,I30_UI_RULE);
    if (overlaps(header,dirty)) {
        paint_header(dc);
        const CeRect startup = shortcuts[STARTUP_ACTION-1];
        if (overlaps(startup,dirty)) {
            paint_action_surface(dc,startup,home_state.pressed == STARTUP_ACTION,0);
            i30_ui_text(dc,home_state.body,home_state.prefer_home ? L"시작 화면  홈" : L"시작 화면  지도",
                        startup,I30_UI_TEXT,I30_UI_CENTER);
        }
    }
    if (overlaps(map_footer,dirty)) {
        i30_ui_fill(dc, (CeRect){0, PREVIEW_BOTTOM, MAP_WIDTH, PREVIEW_BOTTOM+1}, I30_UI_RULE);
        if (home_state.pressed == 1)
            i30_ui_fill(dc, map_footer, I30_UI_PANEL);
        i30_ui_text(dc, home_state.body, L"전체 지도", (CeRect){24, PREVIEW_BOTTOM, MAP_WIDTH-20, HOME_HEIGHT},
                    I30_UI_TEXT, 0);
        paint_icon(dc,5,373,(PREVIEW_BOTTOM+HOME_HEIGHT)/2-12,I30_UI_MUTED);
    }
    if (overlaps(radio_rect,dirty)) {
        if (!media_only) {
            i30_ui_rounded(dc,(CeRect){416,78,784,356},I30_UI_RULE);
            i30_ui_rounded(dc,(CeRect){417,79,783,355},0x311e10);
            if (home_state.pressed == 6)
                i30_ui_rounded(dc,(CeRect){419,81,781,tuner ? 231 : 280},I30_UI_PANEL);
        }
        if (overlaps(tuner ? tuner_status : av_status,dirty)) {
            paint_av(dc);
            if (enabled(5))
                paint_icon(dc,4,764,100,I30_UI_MUTED);
        }
        paint_presets(dc,dirty);
    }
    const CeRect media_divider = {424,360,776,361};
    if (overlaps(media_divider,dirty))
        i30_ui_fill(dc,media_divider,I30_UI_RULE);
    for (unsigned i = 1; i <= 2; ++i)
        if (overlaps(shortcuts[i],dirty))
            paint_shortcut(dc,i,i-1,shortcut_labels[i-1]);
    if (overlaps(shortcuts[QUICK_ACTION-1],dirty))
        paint_shortcut(dc,QUICK_ACTION-1,6,L"마이 메뉴");
    for (unsigned i = 3; i <= 4; ++i)
        if (enabled(i) && overlaps(*button_bounds(i),dirty))
            paint_shortcut(dc,i,i-1,0);
    if (enabled(PLAY_ACTION-1) && overlaps(shortcuts[PLAY_ACTION-1],dirty))
        paint_shortcut(dc,PLAY_ACTION-1,home_state.radio_controls & HOME_AV_PLAYING ? 9 : 8,0);
    EndPaint(window, &ps);
}

static void refresh_map_view(void)
{
    CE_HANDLE render = stock_home_map_window();
    if (render)
        InvalidateRect(render, 0, 0);
    if (home_state.map_input && render != home_state.map_input)
        InvalidateRect(home_state.map_input, 0, 0);
    if (i30_stock_display_safe())
        stock_home_refresh_map();
}
static void close_home(int refresh_map)
{
    HomeState *state = &home_state;
    int released = 1;
    state->active = 0;
    state->radio = 0;
    state->radio_controls = 0;
    state->title_version = 0;
    if (state->radio_state) {
        InterlockedExchange(&state->radio_state->command,0);
        state->radio_state->window = 0;
        released &= !!UnmapViewOfFile((const void *)state->radio_state);
        state->radio_state = 0;
    }
    if (state->radio_mapping) {
        released &= !!CloseHandle(state->radio_mapping);
        state->radio_mapping = 0;
    }
    state->gesture = OWNER_NONE;
    state->pressed = 0;
    CE_HANDLE window = state->panel;
    state->panel = 0;
    if (window)
        released &= !!DestroyWindow(window);
    if (state->body)
        released &= !!DeleteObject(state->body);
    if (state->heading)
        released &= !!DeleteObject(state->heading);
    if (state->frequency_font)
        released &= !!DeleteObject(state->frequency_font);
    state->body = state->heading = state->frequency_font = 0;
    if (refresh_map && state->map)
        refresh_map_view();
    state->map = 0;
    state->map_input = 0;
    OutputDebugStringW(released ? L"I30_HOME leave\r\n" : L"I30_HOME release failed\r\n");
}

static int32_t panel_proc(CE_HANDLE window, uint32_t msg, uint32_t wparam, int32_t lparam)
{
    if (msg == I30_HOME_RADIO_CHANGED && home_state.panel == window) {
        const unsigned sample = valid_radio(wparam);
        const unsigned controls = (unsigned)lparam & (HOME_AV_CAN_SEEK | HOME_AV_CAN_OPEN |
                                  HOME_AV_CAN_PLAY_PAUSE | HOME_AV_STATUS_MASK |
                                  HOME_AV_SOURCE_MASK | HOME_AV_PRESET_MASK);
        const int32_t version = home_state.radio_state ? home_state.radio_state->title_version : 0;
        if (home_state.radio != sample || home_state.radio_controls != controls ||
            home_state.title_version != version) {
            const unsigned difference = sample ^ home_state.radio;
            const unsigned changes = controls ^ home_state.radio_controls;
            const int layout_changed = home_source_context(home_state.radio, home_state.radio_controls) !=
                                       home_source_context(sample, controls) ||
                                       (changes & (HOME_AV_CAN_SEEK | HOME_AV_CAN_OPEN | HOME_AV_CAN_PLAY_PAUSE));
            const unsigned changed_presets = (difference >> 24) |
                                             ((changes & HOME_AV_PRESET_MASK) >> HOME_AV_PRESET_SHIFT);
            const unsigned status_changes = changes & HOME_AV_STATUS_MASK;
            if (home_state.pressed >= 4 && home_state.pressed != QUICK_ACTION &&
                home_state.pressed != STARTUP_ACTION && layout_changed) {
                home_state.pressed = 0;
                home_state.gesture = OWNER_NONE;
            } else if (home_state.pressed >= FIRST_PRESET_ACTION &&
                       !(controls & (1U << (HOME_AV_PRESET_SHIFT +
                                            (unsigned)home_state.pressed - FIRST_PRESET_ACTION)))) {
                home_state.pressed = 0;
                home_state.gesture = OWNER_NONE;
            }
            const int title_changed = home_state.title_version != version;
            home_state.radio_controls = controls;
            home_state.radio = sample;
            home_state.title_version = version;
            if (sample)
                OutputDebugStringW(L"I30_HOME radio snapshot received\r\n");
            if (layout_changed) {
                InvalidateRect(window,&radio_rect,0);
            } else {
                const int tuner = radio_active();
                if ((difference & 0xffffU) || (!tuner && (status_changes || title_changed)))
                    InvalidateRect(window,tuner ? &tuner_status : &av_status,0);
                if ((controls & HOME_AV_CAN_PLAY_PAUSE) && (changes & HOME_AV_PLAYING))
                    InvalidateRect(window,&shortcuts[PLAY_ACTION-1],0);
                if (tuner)
                    for (unsigned i = 0; i < HOME_AV_PRESET_COUNT; ++i)
                        if (changed_presets & (1U << i))
                            InvalidateRect(window,&shortcuts[FIRST_PRESET_ACTION-1+i],0);
            }
        }
        return 0;
    }
    if (msg == WM_PAINT) {
        paint(window);
        return 0;
    }
    if (msg == WM_MOUSEACTIVATE)
        return 3; /* MA_NOACTIVATE */
    if (msg == WM_DESTROY && home_state.panel == window) {
        home_state.panel = 0;
        close_home(0);
        return 0;
    }
    return DefWindowProcW(window, msg, wparam, lparam);
}

static int display_allowed(CE_HANDLE map)
{
    CE_HANDLE foreground = GetForegroundWindow();
    return map && (foreground == map || (home_state.panel && foreground == home_state.panel)) &&
           !stock_home_tpeg_visible() &&
           i30_stock_display_safe() &&
           !FindWindowW(projection_class, 0);
}

static int stock_camera_active(void)
{
    CE_HANDLE event = CreateEventW(0, 1, 0, I30_STOCK_CAMERA_ACTIVE);
    if (!event)
        return 0;
    const int active = GetLastError() == CE_ERROR_ALREADY_EXISTS &&
                       WaitForSingleObject(event, 0) == CE_WAIT_OBJECT_0;
    CloseHandle(event);
    return active;
}

static CE_HANDLE map_owner(CE_HANDLE input)
{
    CE_HANDLE foreground = GetForegroundWindow();
    if (!input || !foreground)
        return 0;
    CE_HANDLE window = input;
    for (unsigned depth = 0; window && depth < 6; ++depth) {
        if (window == foreground)
            return window;
        window = GetParent(window);
    }
    uint32_t input_process, front_process;
    if (GetWindowThreadProcessId(input, &input_process) &&
        GetWindowThreadProcessId(foreground, &front_process) &&
        input_process && input_process == front_process)
        return foreground;
    return 0;
}

static void connect_radio(HomeState *state)
{
    state->av_connect_tick = GetTickCount();
    CE_HANDLE mapping = CreateFileMappingW((CE_HANDLE)-1, 0, 4, 0, sizeof(HomeRadioState),
                                           I30_HOME_RADIO_MAPPING);
    if (!mapping)
        return;
    if (GetLastError() != CE_ERROR_ALREADY_EXISTS) {
        CloseHandle(mapping);
        return;
    }
    volatile HomeRadioState *shared = MapViewOfFile(mapping, 2, 0, 0, sizeof(HomeRadioState));
    if (!shared) {
        CloseHandle(mapping);
        return;
    }
    state->radio_mapping = mapping;
    state->radio_state = shared;
    shared->window = (uint32_t)(uintptr_t)state->panel;
    if (shared->listener)
        PostMessageW((CE_HANDLE)(uintptr_t)shared->listener, I30_HOME_RADIO_REQUEST, shared->window, 0);
}

static void radio_command(unsigned button)
{
    volatile HomeRadioState *shared = home_state.radio_state;
    if (!shared || !shared->listener || shared->window != (uint32_t)(uintptr_t)home_state.panel ||
        !enabled(button) || shared->command)
        return;
    shared->request_tick = GetTickCount();
    shared->request_context = home_source_context(home_state.radio, home_state.radio_controls);
    int32_t command = (int32_t)button - 2;
    if (button >= FIRST_PRESET_ACTION-1)
        command = HOME_AV_PRESET_FIRST + (int32_t)button - FIRST_PRESET_ACTION + 1;
    else if (button == PLAY_ACTION-1)
        command = HOME_AV_PLAY_PAUSE;
    if (!InterlockedCompareExchange(&shared->command, command, 0) &&
        !PostMessageW((CE_HANDLE)(uintptr_t)shared->listener, I30_HOME_RADIO_REQUEST, shared->window, 0))
        InterlockedExchange(&shared->command, 0);
}

/* One window covers the AV column and both bars. The map remains on its own surface. */
static int clip_home(CE_HANDLE window)
{
    CE_HANDLE region = CreateRectRgn(MAP_WIDTH, 0, SCREEN_WIDTH, HOME_HEIGHT);
    CE_HANDLE top = CreateRectRgn(0, 0, MAP_WIDTH, PREVIEW_TOP);
    CE_HANDLE bottom = CreateRectRgn(0, PREVIEW_BOTTOM, MAP_WIDTH, HOME_HEIGHT);
    const int ok = region && top && bottom && CombineRgn(region,region,top,2) &&
                   CombineRgn(region,region,bottom,2) && SetWindowRgn(window,region,0);
    if (top)
        DeleteObject(top);
    if (bottom)
        DeleteObject(bottom);
    // WinCE takes ownership of the region when applying it to a window succeeds.
    if (region && !ok)
        DeleteObject(region);
    return ok;
}
static void close_entry(void)
{
    CE_HANDLE entry = home_state.entry;
    home_state.entry = 0;
    home_state.entry_pressed = 0;
    if (entry)
        DestroyWindow(entry);
}

static int full_map_client(CeRect bounds)
{
    return bounds.left == 0 && bounds.top == 0 && bounds.right == SCREEN_WIDTH &&
           bounds.bottom == HOME_HEIGHT;
}

static int home_origin(CE_HANDLE map, CePoint *origin, CE_HANDLE *input)
{
    CeRect bounds;
    *origin = (CePoint){0,0};
    if (!GetClientRect(map,&bounds))
        return 0;
    if (full_map_client(bounds))
        return ClientToScreen(map,origin);
    if (bounds.left || bounds.top || bounds.right || bounds.bottom || stock_home_active_shot() != 12 ||
        stock_home_current_window() != map)
        return 0;
    /* The active shot anchors the LCD. Its separate stock renderer supplies the viewport size. */
    CE_HANDLE render = stock_home_map_window();
    if (!render || render == map || map_owner(render) != map ||
        !GetClientRect(render,&bounds) || !full_map_client(bounds) ||
        !ClientToScreen(map,origin) || origin->x || origin->y)
        return 0;
    *input = render;
    return 1;
}

static void create_home(CE_HANDLE input, CE_HANDLE map, CePoint origin)
{
    CE_HANDLE module = GetModuleHandleW(0);
    HomeWindowClass cls = {0, panel_proc, 0, 0, module, 0, 0, 0, 0, home_class};
    if (!RegisterClassW(&cls) && GetLastError() != 1410U) {
        OutputDebugStringW(L"I30_HOME register failed\r\n");
        return;
    }

    HomeState *state = &home_state;
    close_entry();
    state->map = map;
    state->map_input = input;
    state->restore_map = 0;
    state->body = i30_ui_font(0);
    state->heading = i30_ui_font(1);
    static const struct {
        int32_t height, width, escapement, orientation, weight;
        uint8_t charset_flags[8];
        CE_WCHAR face[32];
    } font = {-58, 0, 0, 0, 700, {0, 0, 0, 129}, {0}};
    state->frequency_font = CreateFontIndirectW(&font);
    state->panel = CreateWindowExW(0x08000000U, home_class, L"", 0x84000000U,
                                   origin.x, origin.y, SCREEN_WIDTH,
                                   HOME_HEIGHT, map, 0, module, 0);
    if (!state->panel || !clip_home(state->panel) ||
        !SetWindowPos(state->panel, 0, origin.x, origin.y, SCREEN_WIDTH, HOME_HEIGHT, 0x250U)) {
        OutputDebugStringW(L"I30_HOME create failed\r\n");
        close_home(0);
        return;
    }
    connect_radio(state);
    state->active = 1;
    refresh_map_view();
    InvalidateRect(state->panel, 0, 0);
    OutputDebugStringW(L"I30_HOME enter\r\n");
}

static void open_home(CE_HANDLE input)
{
    CE_HANDLE map = map_owner(input);
    CePoint origin;
    if (!display_allowed(map)) {
        OutputDebugStringW(L"I30_HOME display unavailable\r\n");
        return;
    }
    if (!home_origin(map,&origin,&input)) {
        OutputDebugStringW(L"I30_HOME map bounds unavailable\r\n");
        return;
    }
    create_home(input,map,origin);
}

static int32_t entry_proc(CE_HANDLE window, uint32_t msg, uint32_t wparam, int32_t lparam)
{
    HomeState *state = &home_state;
    const CeRect local = {0, 0, ENTRY_WIDTH, ENTRY_HEIGHT};
    switch (msg) {
    case WM_PAINT: {
        HomePaint ps;
        CE_HANDLE dc = BeginPaint(window, &ps);
        if (dc) {
            i30_ui_fill(dc, local, I30_UI_BACKGROUND);
            paint_action_surface(dc,local,state->entry_pressed,1);
            paint_raster_icon(dc,7,ENTRY_WIDTH/2,ENTRY_HEIGHT/2);
            EndPaint(window, &ps);
        }
        return 0;
    }
    case WM_MOUSEACTIVATE:
        return 3;
    case WM_DOWN:
        state->entry_pressed = display_allowed(state->entry_owner);
        InvalidateRect(window, 0, 0);
        return 0;
    case WM_UP: {
        const int pressed = state->entry_pressed;
        state->entry_pressed = 0;
        InvalidateRect(window, 0, 0);
        if (pressed && inside(local,(int16_t)lparam,(int16_t)((uint32_t)lparam >> 16)) &&
            stock_home_active_shot() == 12)
            open_home(state->entry_owner);
        return 0;
    }
    case WM_DESTROY:
        if (state->entry == window)
            state->entry = 0;
        /* fall through */
    case WM_CANCELMODE:
    case WM_CAPTURECHANGED:
        state->entry_pressed = 0;
        break;
    }
    return DefWindowProcW(window, msg, wparam, lparam);
}

static void update_entry(CE_HANDLE message_window)
{
    HomeState *state = &home_state;
    const int selected = stock_home_active_shot() == 12;
    if (state->entry) {
        if (!selected || !display_allowed(state->entry_owner))
            close_entry();
        return;
    }
    CE_HANDLE owner = selected ? map_owner(message_window) : 0;
    if (selected && !owner)
        owner = map_owner(stock_home_map_window());
    if (!display_allowed(owner))
        return;
    CePoint origin;
    CE_HANDLE input = owner;
    if (!home_origin(owner,&origin,&input))
        return;
    if (!state->startup_checked) {
        state->startup_checked = 1;
        state->prefer_home = selected_startup();
        if (state->prefer_home) {
            create_home(input,owner,origin);
            if (state->active)
                return;
        }
    }
    CE_HANDLE module = GetModuleHandleW(0);
    HomeWindowClass cls = {0, entry_proc, 0, 0, module, 0, 0, 0, 0, entry_class};
    if (!RegisterClassW(&cls) && GetLastError() != 1410U)
        return;
    state->entry_owner = owner;
    state->entry = CreateWindowExW(0x08000000U, entry_class, L"홈", 0x84000000U,
        origin.x + ENTRY_X, origin.y + ENTRY_Y, ENTRY_WIDTH, ENTRY_HEIGHT, owner, 0, module, 0);
    if (state->entry && !SetWindowPos(state->entry, 0, origin.x+ENTRY_X, origin.y+ENTRY_Y,
                                    ENTRY_WIDTH, ENTRY_HEIGHT, 0x250U))
        close_entry();
}

static void open_stock_favourites(CE_HANDLE input)
{
    HomeState *state = &home_state;
    state->quick_input = input;
    state->quick_tick = GetTickCount();
    if (!PostMessageW(input, WM_DOWN, HOME_QUICK_TOUCH | 1, QUICK_POINT) ||
        !PostMessageW(input, WM_UP, HOME_QUICK_TOUCH, QUICK_POINT))
        state->quick_input = 0;
}

enum {
    CLOCK_SETTINGS_SHOT = 101 /* SHOT_NMN09 */
};
#ifndef I30_NATIVE_CLOCK
enum {
    CLOCK_SETTINGS_X = 657, CLOCK_SETTINGS_Y = 324,
    CLOCK_SETTINGS_WIDTH = 132, CLOCK_SETTINGS_HEIGHT = 82
};
static const CE_WCHAR clock_settings_class[] = L"I30.GD13MY.Home.ClockSettings.1";
static const CeRect clock_choices[] = {{2,34,64,78},{68,34,130,78}};
#endif

static int32_t clock_listener_proc(CE_HANDLE window, uint32_t msg, uint32_t wparam, int32_t lparam)
{
    HomeState *state = &home_state;
    if (msg == I30_HOME_CLOCK_REQUEST && state->clock_listener == window) {
        if (state->clock_home && !state->clock_requested &&
            (!state->active || !display_allowed(state->map)) &&
            GetTickCount() - wparam <= I30_HOME_CLOCK_REQUEST_MS && i30_stock_display_safe() &&
            !FindWindowW(projection_class,0)) {
            state->clock_requested = 1;
            state->clock_map_requested = 0;
            state->clock_request_tick = wparam;
            OutputDebugStringW(L"I30_HOME CLOCK request accepted\r\n");
        }
        return 0;
    }
    return DefWindowProcW(window,msg,wparam,lparam);
}

static void update_clock_listener(void)
{
    HomeState *state = &home_state;
    if (!state->clock_home) {
        state->clock_requested = 0;
        if (state->clock_listener) {
            CE_HANDLE listener = state->clock_listener;
            state->clock_listener = 0;
            DestroyWindow(listener);
        }
    } else if (!state->clock_listener) {
        CE_HANDLE module = GetModuleHandleW(0);
        HomeWindowClass cls = {0,clock_listener_proc,0,0,module,0,0,0,0,I30_HOME_CLOCK_CLASS};
        if (RegisterClassW(&cls) || GetLastError() == 1410U)
            state->clock_listener = CreateWindowExW(0,I30_HOME_CLOCK_CLASS,L"",0x80000000U,
                                                   0,0,0,0,0,0,module,0);
    }
}

static void clock_change(unsigned use_home)
{
    HomeState *state = &home_state;
    state->clock_save_failed = !i30_home_save_clock_preference(use_home);
    if (!state->clock_save_failed) {
        state->clock_home = use_home;
        update_clock_listener();
        OutputDebugStringW(use_home ? L"I30_HOME CLOCK mode home\r\n" :
                                     L"I30_HOME CLOCK mode stock\r\n");
    }
}

#ifdef I30_NATIVE_CLOCK
enum {
    OTHER_PAGE_TYPE = 3,
    ROW_CAPTION = 32, ROW_VALUE = 33,
    STOCK_PAGE_TYPE = 0x40/4, STOCK_SCENE = 0x10/4, STOCK_CONTROLLER = 4/4,
    STOCK_ROW_POOL = 0xd28/4, STOCK_ROW_COUNT = 0xeb8/4, STOCK_ROW_LIMIT = 100,
    STOCK_ROW_ITEMS = 18, CLOCK_ROW_OFFSET = 0x2e80/4,
    STOCK_COMMAND_END = 0x320/4, STOCK_COMMAND_WORDS = 8,
    STOCK_ITEM_SELECTED = 0x20, STOCK_ITEM_ENABLED = 2
};

void stock_clock_set_caption(uint32_t *config, unsigned item, unsigned mode, const CE_WCHAR *text);
void stock_clock_set_state(uint32_t controller, unsigned item, unsigned state, unsigned scene);

void i30_home_append_clock_row(uint32_t *config)
{
    const uint32_t count = config[STOCK_ROW_COUNT];
    if (config[STOCK_PAGE_TYPE] != OTHER_PAGE_TYPE ||
        stock_home_active_shot() != CLOCK_SETTINGS_SHOT || !count || count >= STOCK_ROW_LIMIT)
        return;
    uint32_t *const row = config + CLOCK_ROW_OFFSET;
    const uint32_t pointer = (uint32_t)(uintptr_t)row;
    if (config[STOCK_ROW_POOL+count-1] == pointer)
        return;
    const uint32_t *previous = (const uint32_t *)(uintptr_t)config[STOCK_ROW_POOL+count-1];
    if (previous < config || previous > config+STOCK_ROW_POOL-STOCK_ROW_ITEMS)
        return;
    unsigned hits = 0;
    for (unsigned i = 0; i < STOCK_ROW_ITEMS; ++i) {
        const uint32_t item = previous[i];
        row[i] = item == 30 ? ROW_CAPTION : item == 29 ? ROW_VALUE : UINT32_MAX;
        hits += item == 29 || item == 30;
    }
    if (hits != 2)
        return;
    config[STOCK_ROW_POOL+count] = pointer;
    config[STOCK_ROW_COUNT] = count+1;
    OutputDebugStringW(L"I30_HOME CLOCK native row registered\r\n");
}

static int has_clock_row(const uint32_t *config)
{
    const uint32_t count = config[STOCK_ROW_COUNT];
    return config[STOCK_PAGE_TYPE] == OTHER_PAGE_TYPE && count && count <= STOCK_ROW_LIMIT &&
           config[STOCK_ROW_POOL+count-1] == (uint32_t)(uintptr_t)(config+CLOCK_ROW_OFFSET);
}

void i30_home_paint_clock_row(uint32_t *config)
{
    HomeState *state = &home_state;
    if (!has_clock_row(config))
        return;
    if (!state->clock_checked) {
        state->clock_checked = 1;
        state->clock_home = i30_home_clock_preference();
    }
    stock_clock_set_caption(config,ROW_CAPTION,1,
                            state->clock_save_failed ? L"시계 버튼 기능  저장 실패" : L"시계 버튼 기능");
    stock_clock_set_caption(config,ROW_VALUE,1,state->clock_home ? L"홈 화면" : L"시계");
    stock_clock_set_state(config[STOCK_CONTROLLER],ROW_VALUE,
                          state->clock_home ? STOCK_ITEM_SELECTED : STOCK_ITEM_ENABLED,config[STOCK_SCENE]);
}

static int clock_command(const uint32_t *window)
{
    uint32_t *const config = (uint32_t *)(uintptr_t)window[0x2c/4];
    if (!config || config[STOCK_SCENE] != CLOCK_SETTINGS_SHOT ||
        stock_home_active_shot() != CLOCK_SETTINGS_SHOT || !has_clock_row(config))
        return 0;
    CE_HANDLE owner = map_owner(stock_home_current_window());
    if (!owner)
        owner = map_owner(stock_home_map_window());
    if (display_allowed(owner)) {
        clock_change(!home_state.clock_home);
        i30_home_paint_clock_row(config);
    }
    return 0;
}

extern const uint32_t stock_clock_other_map[2], stock_clock_other_commands[];
extern uint32_t clock_command_map[2], clock_command_entries[];

const uint32_t *i30_home_clock_message_map(void)
{
    if (clock_command_map[1])
        return clock_command_map;
    // The OEM fills the member function pointers in this table at process startup.
    const uint32_t *const stock_checkbox = stock_clock_other_commands+0x220/4;
    if (stock_checkbox[0] != 0x111 || stock_checkbox[1] != 0x41f ||
        stock_checkbox[2] != 29 || stock_checkbox[3] != 7 || stock_checkbox[4] != 0xf6a4c ||
        stock_clock_other_commands[STOCK_COMMAND_END] != 0)
        return stock_clock_other_map;
    for (unsigned i = 0; i < STOCK_COMMAND_END; ++i)
        clock_command_entries[i] = stock_clock_other_commands[i];
    uint32_t *const command = clock_command_entries+STOCK_COMMAND_END;
    for (unsigned i = 0; i < STOCK_COMMAND_WORDS; ++i) {
        command[i] = stock_checkbox[i];
        command[i+STOCK_COMMAND_WORDS] = stock_clock_other_commands[STOCK_COMMAND_END+i];
    }
    command[2] = ROW_VALUE;
    command[4] = (uint32_t)(uintptr_t)clock_command;
    clock_command_map[0] = stock_clock_other_map[0];
    clock_command_map[1] = (uint32_t)(uintptr_t)clock_command_entries;
    return clock_command_map;
}
#else
static int clock_choice(int32_t position)
{
    const int x = (int16_t)position, y = (int16_t)((uint32_t)position >> 16);
    if (inside(clock_choices[0],x,y))
        return 1;
    return inside(clock_choices[1],x,y) ? 2 : 0;
}

static int32_t clock_settings_proc(CE_HANDLE window, uint32_t msg, uint32_t wparam, int32_t lparam)
{
    HomeState *state = &home_state;
    switch (msg) {
    case WM_PAINT: {
        HomePaint ps;
        CE_HANDLE dc = BeginPaint(window,&ps);
        if (dc) {
            const CeRect area = {0,0,CLOCK_SETTINGS_WIDTH,CLOCK_SETTINGS_HEIGHT};
            i30_ui_fill(dc,area,I30_UI_BACKGROUND);
            i30_ui_panel(dc,area);
            i30_ui_text(dc,state->clock_body,state->clock_save_failed ? L"저장 실패" : L"시계 버튼 기능",
                        (CeRect){3,2,CLOCK_SETTINGS_WIDTH-3,34},
                        state->clock_save_failed ? I30_UI_WARNING : I30_UI_TEXT,I30_UI_CENTER);
            i30_ui_control(dc,state->clock_body,L"시계",clock_choices[0],I30_UI_PANEL,
                           !state->clock_home,state->clock_pressed == 1,0);
            i30_ui_control(dc,state->clock_body,L"홈 화면",clock_choices[1],I30_UI_PANEL,
                           state->clock_home,state->clock_pressed == 2,0);
            EndPaint(window,&ps);
        }
        return 0;
    }
    case WM_MOUSEACTIVATE:
        return 3;
    case WM_DOWN:
        state->clock_pressed = display_allowed(state->clock_owner) ? clock_choice(lparam) : 0;
        InvalidateRect(window,0,0);
        return 0;
    case WM_UP: {
        const int choice = clock_choice(lparam);
        if (choice && choice == state->clock_pressed && display_allowed(state->clock_owner) &&
            stock_home_active_shot() == CLOCK_SETTINGS_SHOT) {
            const unsigned use_home = choice == 2;
            if (use_home != state->clock_home)
                clock_change(use_home);
        }
        state->clock_pressed = 0;
        InvalidateRect(window,0,0);
        return 0;
    }
    case WM_CANCELMODE:
    case WM_CAPTURECHANGED:
        state->clock_pressed = 0;
        InvalidateRect(window,0,0);
        break;
    case WM_DESTROY:
        if (state->clock_settings == window) {
            state->clock_settings = 0;
            if (state->clock_body)
                DeleteObject(state->clock_body);
            state->clock_body = 0;
        }
        break;
    }
    return DefWindowProcW(window,msg,wparam,lparam);
}

static void update_clock_settings(CE_HANDLE owner)
{
    HomeState *state = &home_state;
    if (owner && !display_allowed(owner))
        owner = 0;
    if (state->clock_settings && state->clock_owner != owner) {
        CE_HANDLE settings = state->clock_settings;
        state->clock_pressed = 0;
        DestroyWindow(settings);
    }
    if (!owner || state->clock_settings)
        return;
    static const struct {
        int32_t height,width,escapement,orientation,weight;
        uint8_t charset_flags[8];
        CE_WCHAR face[32];
    } font = {-17,0,0,0,400,{0,0,0,129},{0}};
    CE_HANDLE module = GetModuleHandleW(0);
    HomeWindowClass cls = {0,clock_settings_proc,0,0,module,0,0,0,0,clock_settings_class};
    if (!RegisterClassW(&cls) && GetLastError() != 1410U)
        return;
    if (!state->clock_body)
        state->clock_body = CreateFontIndirectW(&font);
    if (!state->clock_body)
        return;
    state->clock_owner = owner;
    state->clock_settings = CreateWindowExW(0x08000000U,clock_settings_class,L"",0x84000000U,
        CLOCK_SETTINGS_X,CLOCK_SETTINGS_Y,CLOCK_SETTINGS_WIDTH,CLOCK_SETTINGS_HEIGHT,owner,0,module,0);
    if (state->clock_settings) {
        if (SetWindowPos(state->clock_settings,0,CLOCK_SETTINGS_X,CLOCK_SETTINGS_Y,
                         CLOCK_SETTINGS_WIDTH,CLOCK_SETTINGS_HEIGHT,0x250U))
            return;
        DestroyWindow(state->clock_settings);
    }
    if (state->clock_body)
        DeleteObject(state->clock_body);
    state->clock_body = 0;
}
#endif

static void poll_clock(CE_HANDLE input, uint32_t tick)
{
    HomeState *state = &home_state;
    const unsigned shot = stock_home_active_shot();
    if (shot == CLOCK_SETTINGS_SHOT && !state->clock_page_open) {
        state->clock_page_open = 1;
        OutputDebugStringW(L"I30_HOME CLOCK Other shot active\r\n");
    } else if (shot != CLOCK_SETTINGS_SHOT) {
        state->clock_page_open = 0;
    }
    if (state->clock_checked && shot != CLOCK_SETTINGS_SHOT && !state->clock_settings &&
        !state->clock_requested && (!state->clock_home || state->clock_listener))
        return;
    CE_HANDLE owner = map_owner(input);
    if (!owner)
        owner = map_owner(stock_home_map_window());
    const int owns_display = display_allowed(owner);
#ifndef I30_NATIVE_CLOCK
    CE_HANDLE settings_owner = shot == CLOCK_SETTINGS_SHOT ? map_owner(stock_home_current_window()) : 0;
    update_clock_settings(shot == CLOCK_SETTINGS_SHOT && !settings_owner ? owner : settings_owner);
#endif
    if (!state->clock_checked && owns_display && (shot == 12 || shot == CLOCK_SETTINGS_SHOT)) {
        state->clock_checked = 1;
        state->clock_home = i30_home_clock_preference();
    }
    if (state->clock_home && !state->clock_listener)
        update_clock_listener();
    if (!state->clock_requested)
        return;
    if (tick - state->clock_request_tick > I30_HOME_CLOCK_REQUEST_MS || stock_camera_active() ||
        FindWindowW(projection_class,0)) {
        state->clock_requested = 0;
        return;
    }
    if (!owns_display)
        return;
    if (shot == 12) {
        CePoint origin;
        CE_HANDLE home_input = map_owner(input) == owner ? input : owner;
        /* The first stock map can paint before its WinCE client is ready. */
        if (!state->active && !home_origin(owner,&origin,&home_input))
            return;
        state->clock_requested = 0;
        if (!state->active)
            create_home(home_input,owner,origin);
    } else if (!state->clock_map_requested) {
        state->clock_map_requested = 1;
        stock_home_navigation(4);
    }
}

static int hit_shortcut(int x, int y)
{
    for (unsigned i = 0; i < sizeof(shortcuts) / sizeof(*shortcuts); ++i)
        if (enabled(i) && inside(*button_bounds(i), x, y))
            return (int)i + 1;
    return 0;
}

int i30_home_message(CE_HANDLE window, uint32_t msg, uint32_t position, uint32_t shot)
{
    HomeState *state = &home_state;
    if (msg == WM_CANCELMODE || msg == WM_CAPTURECHANGED) {
        if (state->pressed)
            InvalidateRect(state->panel, button_paint_bounds((unsigned)state->pressed - 1), 0);
        state->gesture = OWNER_NONE;
        state->pressed = 0;
        return 0;
    }
    if (msg < WM_MOUSEMOVE || msg > WM_UP)
        return 0;
    const int x = (int16_t)position, y = (int16_t)(position >> 16);

    if (!state->active) {
        const int inside_clock = shot == 12 && !state->entry &&
                                 inside((CeRect){8,64,94,108},x,y);
        if (msg == WM_DOWN && inside_clock && display_allowed(map_owner(window)))
            state->gesture = OWNER_ENTRY;
        const int consume = state->gesture == OWNER_ENTRY || state->gesture == OWNER_BLOCK;
        if (msg == WM_MOUSEMOVE && consume && !inside_clock)
            state->gesture = OWNER_BLOCK;
        if (msg == WM_UP && consume) {
            const int enter = inside_clock && state->gesture == OWNER_ENTRY;
            state->gesture = OWNER_NONE;
            if (enter)
                open_home(window);
        }
        return consume;
    }

    if (window != state->map_input && window != state->map && window != state->panel)
        return 0;
    if (msg == WM_DOWN) {
        state->gesture = OWNER_PANEL;
        state->pressed = hit_shortcut(x,y);
        state->down_x = x;
        state->down_y = y;
        if (state->pressed)
            InvalidateRect(state->panel, button_paint_bounds((unsigned)state->pressed - 1), 0);
    } else if (state->gesture == OWNER_PANEL) {
        const int action = state->pressed;
        const int dx = x - state->down_x, dy = y - state->down_y;
        const int tap = dx >= -MAP_TAP_SLOP && dx <= MAP_TAP_SLOP &&
                        dy >= -MAP_TAP_SLOP && dy <= MAP_TAP_SLOP;
        const int within = action && (action != 1 || tap) && hit_shortcut(x,y) == action;
        const int closes_panel = msg == WM_UP && within && (action <= 3 || action == QUICK_ACTION);
        if (msg == WM_UP || !within) {
            state->pressed = 0;
            if (action && !closes_panel)
                InvalidateRect(state->panel, button_paint_bounds((unsigned)action - 1), 0);
        }
        if (msg == WM_UP) {
            state->gesture = OWNER_NONE;
            if (within && action == STARTUP_ACTION) {
                toggle_startup();
            } else if (within && action == QUICK_ACTION) {
                CE_HANDLE input = state->map_input;
                close_home(1);
                if (input && stock_home_active_shot() == 12 && display_allowed(map_owner(input)))
                    open_stock_favourites(input);
            } else if (within && action >= 4) {
                radio_command((unsigned)action-1);
            } else if (within) {
                close_home(1);
                if (action != 1)
                    stock_home_navigation((unsigned)action);
            }
        }
    }
    return 1;
}

/* Run before the stock preprocessor caches a down event for later map dragging. */
int i30_home_preprocess(uint32_t *message)
{
    HomeState *state = &home_state;
    const CE_HANDLE window = (CE_HANDLE)(uintptr_t)message[0];
    const uint32_t msg = message[1];
    const int touch = msg >= WM_MOUSEMOVE && msg <= WM_UP;
    if (window && (window == state->clock_listener || window == state->clock_settings)) {
        DispatchMessageW(message);
        return 1;
    }
    if (!state->active) {
        if ((msg == WM_DOWN || msg == WM_UP) && (message[2] & HOME_QUICK_TOUCH) &&
            message[3] == QUICK_POINT) {
            const int valid = state->quick_input == window && GetTickCount() - state->quick_tick <= 1000 &&
                              stock_home_active_shot() == 12 && display_allowed(map_owner(window));
            if (!valid || msg == WM_UP)
                state->quick_input = 0;
            message[2] &= ~HOME_QUICK_TOUCH;
            return !valid;
        }
        const uint32_t tick = GetTickCount();
        if ((state->clock_checked || tick >= 4000) && tick - state->clock_update_tick >= 250) {
            state->clock_update_tick = tick;
            poll_clock(window,tick);
        }
        if (state->restore_map && tick - state->check_tick >= 100) {
            state->check_tick = tick;
            if (!state->reopen_home)
                state->reopen_home = stock_camera_active() || !!FindWindowW(projection_class, 0);
            CE_HANDLE map = stock_home_active_shot() == 12 ? map_owner(state->restore_map) : 0;
            if (!map && state->reopen_home && stock_home_active_shot() == 12)
                map = map_owner(stock_home_map_window());
            if (display_allowed(map)) {
                CE_HANDLE input = state->restore_input;
                const int reopen = state->reopen_home;
                state->restore_map = 0;
                state->restore_input = 0;
                state->reopen_home = 0;
                if (reopen)
                    open_home(map_owner(input) == map ? input : map);
                if (!state->active)
                    refresh_map_view();
            }
        }
        if (state->entry && window == state->entry) {
            DispatchMessageW(message);
            return 1;
        }
        if (!state->active && tick - state->entry_tick >= 300) {
            state->entry_tick = tick;
            update_entry(window);
        }
        if (state->active && touch)
            return 1;
        return 0;
    }
    const uint32_t tick = GetTickCount();
    const unsigned shot = stock_home_active_shot();
    const int panel_target = window == state->panel;
    if (shot != 12 || msg == WM_DOWN || msg == WM_UP || tick - state->check_tick >= 100) {
        state->check_tick = tick;
        if (shot != 12 || !display_allowed(state->map)) {
            const int home_touch = touch && (window == state->map || window == state->map_input);
            OutputDebugStringW(L"I30_HOME stock display preemption\r\n");
            state->restore_map = state->map;
            state->restore_input = state->map_input;
            state->reopen_home = stock_camera_active() || !!FindWindowW(projection_class, 0);
            close_home(0);
            return panel_target || home_touch;
        }
    }
    if (!state->radio_state && tick - state->av_connect_tick >= 500)
        connect_radio(state);
    if (touch || msg == WM_CANCELMODE || msg == WM_CAPTURECHANGED) {
        const int result = i30_home_message(window, msg, message[3], shot);
        return panel_target || result;
    }
    if (panel_target)
        DispatchMessageW(message);
    return panel_target;
}
