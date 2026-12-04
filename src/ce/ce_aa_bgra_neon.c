#include <arm_neon.h>

static int16x8_t chroma_pairs(const uint8_t *samples)
{
    /* Load exactly four bytes: the last group can end at a plane boundary. */
    uint32_t word = (uint32_t)samples[0] | (uint32_t)samples[1] << 8 |
                    (uint32_t)samples[2] << 16 | (uint32_t)samples[3] << 24;
    uint8x8_t packed = vcreate_u8(word);
    uint8x8_t doubled = vzip_u8(packed, packed).val[0];
    return vreinterpretq_s16_u16(vsubl_u8(doubled, vdup_n_u8(128)));
}

static uint8x8_t pixels(int32x4_t low, int32x4_t high)
{
    /* The signed rounding shift followed by saturation matches h264bsd. */
    return vqmovn_u16(vcombine_u16(vqrshrun_n_s32(low, 8), vqrshrun_n_s32(high, 8)));
}

/* Tight planar I420, even height, and coded width divisible by eight. */
void i30_yuv420_bgra_neon(unsigned width, unsigned height, const uint8_t *data, uint8_t *out)
{
    const uint8_t *cb = data + width * height;
    const uint8_t *cr = cb + width * height / 4;
    for (unsigned row = 0; row < height; ++row) {
        const uint8_t *u = cb + (row / 2) * (width / 2);
        const uint8_t *v = cr + (row / 2) * (width / 2);
        for (unsigned col = 0; col < width; col += 8) {
            int16x8_t y = vreinterpretq_s16_u16(vsubl_u8(vld1_u8(data), vdup_n_u8(16)));
            int16x8_t d = chroma_pairs(u + col / 2);
            int16x8_t e = chroma_pairs(v + col / 2);
            int32x4_t lo = vmull_n_s16(vget_low_s16(y), 298);
            int32x4_t hi = vmull_n_s16(vget_high_s16(y), 298);
            uint8x8x4_t dst;
            dst.val[0] = pixels(vmlal_n_s16(lo, vget_low_s16(d), 516), vmlal_n_s16(hi, vget_high_s16(d), 516));
            dst.val[1] = pixels(vmlsl_n_s16(vmlsl_n_s16(lo, vget_low_s16(d), 100), vget_low_s16(e), 208),
                                vmlsl_n_s16(vmlsl_n_s16(hi, vget_high_s16(d), 100), vget_high_s16(e), 208));
            dst.val[2] = pixels(vmlal_n_s16(lo, vget_low_s16(e), 409), vmlal_n_s16(hi, vget_high_s16(e), 409));
            dst.val[3] = vdup_n_u8(255);
            vst4_u8(out, dst);
            data += 8;
            out += 32;
        }
    }
}
