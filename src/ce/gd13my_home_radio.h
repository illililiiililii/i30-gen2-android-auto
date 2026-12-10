#ifndef GD13MY_HOME_RADIO_H
#define GD13MY_HOME_RADIO_H

#include "ce_minimal.h"

#define I30_HOME_RADIO_CHANGED 0x8051U
#define I30_HOME_RADIO_REQUEST 0x8052U
#define I30_HOME_RADIO_MAPPING L"I30.GD13MY.Home.Media.1"
#define I30_HOME_PANEL_CLASS L"I30.GD13MY.Home.1"

enum {
    HOME_AV_PREVIOUS = 1, HOME_AV_NEXT = 2, HOME_AV_OPEN = 3, HOME_AV_PLAY_PAUSE = 4,
    HOME_AV_PRESET_FIRST = 5, HOME_AV_PRESET_COUNT = 6,
    HOME_AV_CAN_SEEK = 1, HOME_AV_CAN_OPEN = 2, HOME_AV_MEDIA_READY = 4, HOME_AV_MEDIA_WAITING = 8,
    HOME_AV_CAN_PLAY_PAUSE = 16, HOME_AV_PLAYING = 32, HOME_AV_PAUSED = 64, HOME_AV_STOPPED = 128,
    HOME_AV_DMB = 0x100, HOME_AV_USB = 0x200,
    HOME_AV_IPOD = 0x300, HOME_AV_AUX = 0x400, HOME_AV_BT = 0x500,
    HOME_AV_SOURCE_MASK = 0x700, HOME_AV_TITLE_CAPACITY = 64,
    HOME_AV_PRESET_SHIFT = 11, HOME_AV_PRESET_MASK = 0x1f800,
    HOME_AV_MEDIA_EMPTY = 1U << 17, HOME_AV_MEDIA_LOADING = 1U << 18, HOME_AV_MEDIA_ERROR = 1U << 19,
    HOME_AV_STATUS_MASK = HOME_AV_MEDIA_READY | HOME_AV_MEDIA_WAITING | HOME_AV_PLAYING |
                          HOME_AV_PAUSED | HOME_AV_STOPPED | HOME_AV_MEDIA_EMPTY |
                          HOME_AV_MEDIA_LOADING | HOME_AV_MEDIA_ERROR
};
typedef struct {
    uint32_t sample, controls;
    uint32_t window, request_tick;
    int32_t command;
    uint32_t listener;
    int32_t title_version;
    CE_WCHAR title[HOME_AV_TITLE_CAPACITY];
    uint32_t request_context;
} HomeRadioState;

static inline uint32_t home_source_context(unsigned sample, unsigned controls)
{
    return (sample & 0x00ff0000U) | (controls & HOME_AV_SOURCE_MASK);
}

typedef int32_t (*HomeWindowProc)(CE_HANDLE, uint32_t, uint32_t, int32_t);
typedef struct {
    uint32_t style;
    HomeWindowProc proc;
    int class_extra, window_extra;
    CE_HANDLE instance, icon, cursor, background;
    const CE_WCHAR *menu, *name;
} HomeWindowClass;

uint16_t RegisterClassW(const HomeWindowClass *);
CE_HANDLE CreateWindowExW(uint32_t, const CE_WCHAR *, const CE_WCHAR *, uint32_t,
                          int, int, int, int, CE_HANDLE, CE_HANDLE, CE_HANDLE, void *);
int32_t DefWindowProcW(CE_HANDLE, uint32_t, uint32_t, int32_t);
int PostMessageW(CE_HANDLE, uint32_t, uint32_t, int32_t);
int32_t InterlockedExchange(volatile int32_t *, int32_t);
int32_t InterlockedCompareExchange(volatile int32_t *, int32_t, int32_t);

CE_HANDLE CreateFileMappingW(CE_HANDLE file, void *security, uint32_t protection,
                             uint32_t size_high, uint32_t size_low, const CE_WCHAR *name);
void *MapViewOfFile(CE_HANDLE map, uint32_t access, uint32_t offset_high,
                    uint32_t offset_low, uint32_t size);
int UnmapViewOfFile(const void *address);

#endif
