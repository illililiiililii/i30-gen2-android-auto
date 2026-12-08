#ifndef I30_CE_AA_UI_H
#define I30_CE_AA_UI_H

#include "ce_aa_native_win.h"

#ifdef __cplusplus
extern "C" {
#endif
CE_HANDLE CreateSolidBrush(uint32_t);
CE_HANDLE CreateFontIndirectW(const void *);
CE_HANDLE SelectObject(CE_HANDLE, CE_HANDLE);
int DeleteObject(CE_HANDLE);
int FillRect(CE_HANDLE, const CeRect *, CE_HANDLE);
int DrawTextW(CE_HANDLE, const CE_WCHAR *, int, CeRect *, uint32_t);
int SetBkMode(CE_HANDLE, int);
uint32_t SetTextColor(CE_HANDLE, uint32_t);
#ifdef __cplusplus
}
#endif

enum {
    I30_UI_BACKGROUND = 0x251b16, I30_UI_HEADER = 0x352921, I30_UI_RULE = 0x53463d,
    I30_UI_CONTROL = 0x4a413b, I30_UI_BORDER = 0x71655e,
    I30_UI_ACTIVE = 0x7c6653, I30_UI_PRESSED = 0x2b2420, I30_UI_FOCUS = 0xc4b4a3,
    I30_UI_TEXT = 0xf6f3ee, I30_UI_MUTED = 0xc8bfb7, I30_UI_WARNING = 0xa5d0ff,
    I30_UI_CENTER = 1, I30_UI_SINGLE_LINE = 0x24
};

static inline CE_HANDLE i30_ui_font(int heading)
{
    static const struct {
        int32_t height, width, escapement, orientation, weight;
        uint8_t charset_flags[8];
        CE_WCHAR face[32];
    } fonts[] = {
        {-22, 0, 0, 0, 400, {0, 0, 0, 129}, {0}},
        {-29, 0, 0, 0, 700, {0, 0, 0, 129}, {0}}
    };
    return CreateFontIndirectW(&fonts[!!heading]);
}

static inline void i30_ui_fill(CE_HANDLE dc, CeRect rect, uint32_t color)
{
    CE_HANDLE brush = CreateSolidBrush(color);
    if (brush) {
        FillRect(dc, &rect, brush);
        DeleteObject(brush);
    }
}

static inline int i30_ui_text(CE_HANDLE dc, CE_HANDLE font, const CE_WCHAR *text,
                              CeRect rect, uint32_t color, uint32_t align)
{
    CE_HANDLE previous = font ? SelectObject(dc, font) : 0;
    SetBkMode(dc, 1);
    SetTextColor(dc, color);
    int height = DrawTextW(dc, text, -1, &rect, I30_UI_SINGLE_LINE | align);
    if (previous)
        SelectObject(dc, previous);
    return height;
}

static inline void i30_ui_control(CE_HANDLE dc, CE_HANDLE font, const CE_WCHAR *label,
                                  CeRect rect, int selected, int pressed, int focused)
{
    i30_ui_fill(dc, rect, selected || focused ? I30_UI_FOCUS : I30_UI_BORDER);
    CeRect face = {rect.left + 1, rect.top + 1, rect.right - 1, rect.bottom - 1};
    i30_ui_fill(dc, face, pressed ? I30_UI_PRESSED : selected ? I30_UI_ACTIVE : I30_UI_CONTROL);
    i30_ui_text(dc, font, label, face, I30_UI_TEXT, I30_UI_CENTER);
}

#endif
