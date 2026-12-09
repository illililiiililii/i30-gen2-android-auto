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
    I30_UI_BACKGROUND = 0x25140a, I30_UI_HEADER = 0x522e19, I30_UI_RULE = 0x825a36,
    I30_UI_PANEL = 0x4a2d1a, I30_UI_CONTROL = 0xfcf9f7, I30_UI_BORDER = 0xd3beaa,
    I30_UI_CONTROL_LOW = 0xeee4dc, I30_UI_ACTIVE = 0xfeeeda, I30_UI_ACTIVE_LOW = 0xf2d3b1,
    I30_UI_PRESSED = 0xefdac4, I30_UI_PRESSED_LOW = 0xe0c5ab, I30_UI_FOCUS = 0xe1a560,
    I30_UI_EDGE = 0xfffcf9, I30_UI_TEXT = 0xfff6ef, I30_UI_MUTED = 0xd9bfa8,
    I30_UI_BUTTON_TEXT = 0x472b12, I30_UI_SELECTION_LINE = 0xb77c39,
    I30_UI_WARNING = 0xa5d0ff,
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
        {-32, 0, 0, 0, 700, {0, 0, 0, 129}, {0}}
    };
    return CreateFontIndirectW(&fonts[!!heading]);
}

static const int i30_ui_corner_inset[] = {8, 5, 3, 2, 1};

static inline void i30_ui_rounded(CE_HANDLE dc, CeRect rect, uint32_t color)
{
    CE_HANDLE brush = CreateSolidBrush(color);
    if (!brush)
        return;
    CeRect body = {rect.left, rect.top + 5, rect.right, rect.bottom - 5};
    FillRect(dc, &body, brush);
    for (int row = 0; row < 5; ++row) {
        CeRect edge = {rect.left + i30_ui_corner_inset[row], rect.top + row,
                       rect.right - i30_ui_corner_inset[row], rect.top + row + 1};
        FillRect(dc, &edge, brush);
        edge.top = rect.bottom - row - 1;
        edge.bottom = edge.top + 1;
        FillRect(dc, &edge, brush);
    }
    DeleteObject(brush);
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

static inline void i30_ui_title(CE_HANDLE dc, CE_HANDLE font, const CE_WCHAR *title)
{
    const CeRect head = {0, 0, 800, 73}, rule = {0, 72, 800, 73};
    const CeRect accent = {21, 22, 24, 51}, label = {36, 0, 764, 72};
    i30_ui_fill(dc, head, I30_UI_HEADER);
    i30_ui_fill(dc, rule, I30_UI_RULE);
    i30_ui_fill(dc, accent, I30_UI_FOCUS);
    i30_ui_text(dc, font, title, label, I30_UI_TEXT, 0);
}

static inline void i30_ui_panel(CE_HANDLE dc, CeRect rect)
{
    const CeRect face = {rect.left + 1, rect.top + 1, rect.right - 1, rect.bottom - 1};
    i30_ui_rounded(dc, rect, I30_UI_RULE);
    i30_ui_rounded(dc, face, I30_UI_PANEL);
}

static inline void i30_ui_shade_face(CE_HANDLE dc, CeRect face, uint32_t top, uint32_t bottom)
{
    enum { BANDS = 8 };
    const int height = face.bottom - face.top - 10;
    i30_ui_rounded(dc, face, bottom);
    if (height <= 0)
        return;
    CE_HANDLE cap = CreateSolidBrush(top);
    if (cap) {
        for (int row = 0; row < 5; ++row) {
            const int inset = i30_ui_corner_inset[row];
            const CeRect edge = {face.left + inset, face.top + row,
                                 face.right - inset, face.top + row + 1};
            FillRect(dc, &edge, cap);
        }
        DeleteObject(cap);
    }
    for (unsigned band = 0; band < BANDS; ++band) {
        uint32_t color = 0;
        for (unsigned shift = 0; shift <= 16; shift += 8) {
            const unsigned upper = (top >> shift) & 255U, lower = (bottom >> shift) & 255U;
            color |= ((upper * (BANDS - band) + lower * band) / BANDS) << shift;
        }
        const CeRect row = {face.left, face.top + 5 + height * (int)band / BANDS, face.right,
                            face.top + 5 + height * (int)(band + 1) / BANDS};
        i30_ui_fill(dc, row, color);
    }
}

static inline void i30_ui_control(CE_HANDLE dc, CE_HANDLE font, const CE_WCHAR *label,
                                  CeRect rect, uint32_t surround, int selected, int pressed, int focused)
{
    i30_ui_fill(dc, rect, surround);
    i30_ui_rounded(dc, rect, selected || focused ? I30_UI_FOCUS : I30_UI_BORDER);
    CeRect face = {rect.left + 1, rect.top + 1, rect.right - 1, rect.bottom - 1};
    i30_ui_shade_face(dc, face,
                      pressed ? I30_UI_PRESSED : selected ? I30_UI_ACTIVE : I30_UI_CONTROL,
                      pressed ? I30_UI_PRESSED_LOW : selected ? I30_UI_ACTIVE_LOW : I30_UI_CONTROL_LOW);
    const CeRect edge = {face.left + 10, face.top, face.right - 10, face.top + 1};
    i30_ui_fill(dc, edge, selected || focused ? I30_UI_FOCUS : I30_UI_EDGE);
    if (selected) {
        const CeRect selection = {face.left + 10, face.bottom - 4, face.right - 10, face.bottom - 2};
        i30_ui_fill(dc, selection, I30_UI_SELECTION_LINE);
    }
    i30_ui_text(dc, font, label, face, I30_UI_BUTTON_TEXT, I30_UI_CENTER);
}

#endif
