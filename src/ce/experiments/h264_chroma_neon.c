#include <arm_neon.h>

/* Interior 8-wide chroma partitions. Both planes have one extra input
 * column and row. The decoder handles edges and smaller partitions. */
void i30_h264_chroma8_neon(const uint8_t *ref, uint8_t *dst, unsigned stride,
                          unsigned plane_size, unsigned rows, unsigned fx, unsigned fy)
{
    const uint8x8_t a = vdup_n_u8((8 - fx) * (8 - fy));
    const uint8x8_t b = vdup_n_u8(fx * (8 - fy));
    const uint8x8_t c = vdup_n_u8((8 - fx) * fy);
    const uint8x8_t d = vdup_n_u8(fx * fy);
    for (unsigned plane = 0; plane < 2; ++plane) {
        const uint8_t *top = ref + plane * plane_size;
        uint8_t *out = dst + plane * 64;
        uint8x8_t left = vld1_u8(top);
        uint8x8_t right = vld1_u8(top + 1);
        for (unsigned row = 0; row < rows; ++row) {
            top += stride;
            const uint8x8_t next_left = vld1_u8(top);
            const uint8x8_t next_right = vld1_u8(top + 1);
            uint16x8_t sum = vmull_u8(left, a);
            sum = vmlal_u8(sum, right, b);
            sum = vmlal_u8(sum, next_left, c);
            sum = vmlal_u8(sum, next_right, d);
            /* Weights sum to 64, so the largest sum fits in 16 bits. */
            vst1_u8(out, vrshrn_n_u16(sum, 6));
            out += 8;
            left = next_left;
            right = next_right;
        }
    }
}
