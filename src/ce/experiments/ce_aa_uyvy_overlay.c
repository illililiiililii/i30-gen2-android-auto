#include "ce_aa_uyvy_overlay.h"
#include "../ce_aa_uyvy.h"

void i30_uyvy_overlay_yield(I30UyvyOverlay *overlay)
{
    if (!overlay || !overlay->width)
        return;
    overlay->ops->hide(overlay->context);
    overlay->ops->close(overlay->context);
    overlay->width = overlay->height = 0;
}

int i30_uyvy_overlay_present(I30UyvyOverlay *overlay, const I30VideoGeometry *geometry,
                             const uint8_t *i420)
{
    if (!overlay || !overlay->ops)
        return 0;
    const I30UyvyOps *ops = overlay->ops;
    void *context = overlay->context;
    if (!geometry || !i420 || ops->owns_display(context) != I30_OVERLAY_OK ||
        !geometry->width || !geometry->height ||
        geometry->width > I30_VIDEO_WIDTH || geometry->height > I30_VIDEO_HEIGHT ||
        (geometry->width & 1U))
        goto fallback;

    if (overlay->width != geometry->width || overlay->height != geometry->height) {
        i30_uyvy_overlay_yield(overlay);
        if (ops->open(context, geometry->width, geometry->height) != I30_OVERLAY_OK)
            return 0;
        overlay->width = geometry->width;
        overlay->height = geometry->height;
    }

    I30UyvyLock surface = {0};
    int locked = ops->lock(context, &surface);
    if (locked == I30_OVERLAY_LOST && ops->restore(context) == I30_OVERLAY_OK)
        locked = ops->lock(context, &surface);
    if (locked != I30_OVERLAY_OK)
        goto fallback;

    int packed = surface.pitch > 0 &&
                 i30_pack_uyvy(geometry, i420, surface.pixels, surface.capacity, (size_t)surface.pitch);
    int unlocked = ops->unlock(context);
    if (packed && unlocked == I30_OVERLAY_OK && ops->owns_display(context) == I30_OVERLAY_OK &&
        ops->present(context) == I30_OVERLAY_OK)
        return 1;

fallback:
    i30_uyvy_overlay_yield(overlay);
    return 0;
}
