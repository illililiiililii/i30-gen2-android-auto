#include "ce_aa_overlay_mock.h"

static int owns_display(void *context)
{
    I30OverlayMock *mock = context;
    if (mock->fault == I30_MOCK_PREEMPT && mock->unlocks)
        return I30_OVERLAY_ERROR;
    return mock->denied ? I30_OVERLAY_ERROR : I30_OVERLAY_OK;
}

static int open_surface(void *context, unsigned width, unsigned height)
{
    I30OverlayMock *mock = context;
    if (mock->pixels)
        ++mock->errors;
    if (mock->fault == I30_MOCK_OPEN || mock->pixels)
        return I30_OVERLAY_ERROR;
    mock->pitch = width * 2U + I30_MOCK_PADDING;
    mock->capacity = mock->pitch * height;
    mock->pixels = HeapAlloc(GetProcessHeap(), 0, (uint32_t)mock->capacity);
    if (!mock->pixels)
        return I30_OVERLAY_ERROR;
    ++mock->opens;
    return I30_OVERLAY_OK;
}

static int lock_surface(void *context, I30UyvyLock *surface)
{
    I30OverlayMock *mock = context;
    if (!mock->pixels || mock->locked) {
        ++mock->errors;
        return I30_OVERLAY_ERROR;
    }
    if (!mock->lost_once && (mock->fault == I30_MOCK_LOCK || mock->fault == I30_MOCK_RESTORE)) {
        ++mock->lost_once;
        return I30_OVERLAY_LOST;
    }
    ++mock->locks;
    mock->locked = 1;
    surface->pixels = mock->pixels;
    surface->capacity = mock->fault == I30_MOCK_SHORT ? 1U : mock->capacity;
    surface->pitch = mock->fault == I30_MOCK_PITCH ? -1 : (int32_t)mock->pitch;
    return I30_OVERLAY_OK;
}

static int unlock_surface(void *context)
{
    I30OverlayMock *mock = context;
    if (!mock->locked)
        ++mock->errors;
    ++mock->unlocks;
    mock->locked = 0;
    return mock->fault == I30_MOCK_UNLOCK ? I30_OVERLAY_ERROR : I30_OVERLAY_OK;
}

static int restore_surface(void *context)
{
    I30OverlayMock *mock = context;
    ++mock->restores;
    return mock->fault == I30_MOCK_RESTORE ? I30_OVERLAY_ERROR : I30_OVERLAY_OK;
}

static int present_surface(void *context)
{
    I30OverlayMock *mock = context;
    if (!mock->pixels || mock->locked)
        ++mock->errors;
    if (mock->fault == I30_MOCK_PRESENT)
        return I30_OVERLAY_ERROR;
    ++mock->presents;
    return I30_OVERLAY_OK;
}

static void hide_surface(void *context)
{
    I30OverlayMock *mock = context;
    if (!mock->pixels || mock->locked)
        ++mock->errors;
    ++mock->hides;
}

static void close_surface(void *context)
{
    I30OverlayMock *mock = context;
    if (!mock->pixels || mock->hides != mock->closes + 1U)
        ++mock->errors;
    HeapFree(GetProcessHeap(), 0, mock->pixels);
    mock->pixels = 0;
    ++mock->closes;
}

const I30UyvyOps i30_overlay_mock_ops = {
    owns_display, open_surface, lock_surface, unlock_surface, restore_surface,
    present_surface, hide_surface, close_surface
};
