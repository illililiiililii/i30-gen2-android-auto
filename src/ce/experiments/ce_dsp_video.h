#ifndef I30_CE_DSP_VIDEO_H
#define I30_CE_DSP_VIDEO_H

#include "../ce_aa_video_frame.h"
#include <stdint.h>

typedef struct I30DspVideo I30DspVideo;
typedef int (*I30DspSoftwareDecode)(void *context, uint8_t *bytes, unsigned size, int display);
typedef int (*I30DspPresentUyvy)(void *context, const I30VideoGeometry *geometry, const uint8_t *uyvy);

I30DspVideo *i30_dsp_video_open(void);
#ifdef I30_FIELD_DIAGNOSTICS
struct I30FieldDiag;
void i30_dsp_video_measure(I30DspVideo *video, struct I30FieldDiag *diag);
#endif
void i30_dsp_video_close(I30DspVideo *video);
int i30_dsp_video_push(I30DspVideo *video, uint8_t *bytes, unsigned size, void *context,
                       I30DspSoftwareDecode software, I30DspPresentUyvy present);

#endif
