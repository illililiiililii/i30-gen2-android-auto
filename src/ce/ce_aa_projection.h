#ifndef I30_CE_AA_PROJECTION_H
#define I30_CE_AA_PROJECTION_H

#include "ce_minimal.h"
#include "aa_wire.h"

#define I30_PROJECTION_WINDOW_TITLE L"Android Auto · i30"
#define I30_PROJECTION_VIDEO_CHANNEL 3U
#define I30_PROJECTION_INPUT_CHANNEL 1U
#define I30_PROJECTION_SENSOR_CHANNEL 2U
#define I30_PROJECTION_NIGHT_MODE 10U
#define I30_PROJECTION_AUDIO_CHANNEL 4U
#define I30_PROJECTION_MIC_CHANNEL 5U

typedef struct I30SecureChannel {
    void *context;
    int (*send)(void *context, unsigned channel, unsigned flags, const uint8_t *data, unsigned size);
    /* Complete control messages use receiver-owned storage so partial video stays in video_buffer. */
    int (*receive)(void *context, unsigned *channel, unsigned *flags, uint8_t *video_buffer,
                   unsigned capacity, uint8_t **message, I30ReadPoll poll, void *poll_context);
    void (*presented)(void *context);
} I30SecureChannel;
struct I30FieldDiag;

/* Returns a verified projection target while the stock display permits drawing. */
CE_HANDLE i30_projection_surface(void);
/* Service discovery can bind the native window during a temporary stock overlay. */
CE_HANDLE i30_projection_target(void);
int i30_projection_has_input(CE_HANDLE window);
int i30_projection_video(const I30SecureChannel *transport, CE_HANDLE window, int input,
                         int playback, int microphone, int stock_focus, struct I30FieldDiag *diag);

#endif
