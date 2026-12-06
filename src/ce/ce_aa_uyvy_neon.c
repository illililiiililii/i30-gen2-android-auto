#define I30_PACK_NEON
#include "ce_aa_uyvy.h"

int i30_neon_pack_uyvy(const I30VideoGeometry *geometry, const unsigned char *i420,
                       unsigned char *surface, size_t size, size_t pitch)
{
    return i30_pack_uyvy(geometry, i420, surface, size, pitch);
}
