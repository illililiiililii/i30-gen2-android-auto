#ifndef I30_CE_AA_OVERLAY_MOCK_H
#define I30_CE_AA_OVERLAY_MOCK_H

#include "ce_aa_uyvy_overlay.h"

enum { I30_MOCK_PADDING = 32 };
enum { I30_MOCK_OPEN = 1, I30_MOCK_LOCK, I30_MOCK_RESTORE, I30_MOCK_PITCH,
       I30_MOCK_UNLOCK, I30_MOCK_PRESENT, I30_MOCK_PREEMPT, I30_MOCK_SHORT };

typedef struct I30OverlayMock {
    uint8_t *pixels;
    size_t capacity, pitch;
    unsigned fault, denied, lost_once;
    unsigned opens, locks, unlocks, restores, presents, hides, closes, errors;
    int locked;
} I30OverlayMock;

extern const I30UyvyOps i30_overlay_mock_ops;

#endif
