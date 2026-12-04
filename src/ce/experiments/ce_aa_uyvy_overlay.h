#ifndef I30_CE_AA_UYVY_OVERLAY_H
#define I30_CE_AA_UYVY_OVERLAY_H

#include "../ce_aa_video.h"
#include <stddef.h>

enum { I30_OVERLAY_ERROR, I30_OVERLAY_OK, I30_OVERLAY_LOST };

typedef struct I30UyvyLock {
    uint8_t *pixels;
    size_t capacity;
    int32_t pitch;
} I30UyvyLock;

/* All callbacks are required and synchronous DirectDraw-style operations. Open owns any partial allocations
 * until it returns OK. Close releases everything even after an operation fails.
 * Present publishes the unlocked frame (including Flip if the provider uses a
 * flip chain). Check ownership on the display thread, with unknown denied. */
typedef struct I30UyvyOps {
    int (*owns_display)(void *context);
    int (*open)(void *context, unsigned width, unsigned height);
    int (*lock)(void *context, I30UyvyLock *surface);
    int (*unlock)(void *context);
    int (*restore)(void *context);
    int (*present)(void *context);
    void (*hide)(void *context);
    void (*close)(void *context);
} I30UyvyOps;

typedef struct I30UyvyOverlay {
    const I30UyvyOps *ops;
    void *context;
    unsigned width, height;
} I30UyvyOverlay;

int i30_uyvy_overlay_present(I30UyvyOverlay *overlay, const I30VideoGeometry *geometry,
                             const uint8_t *i420);
void i30_uyvy_overlay_yield(I30UyvyOverlay *overlay);

#endif
