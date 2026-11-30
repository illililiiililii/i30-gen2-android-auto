#ifndef I30_CE_AA_WIRE_H
#define I30_CE_AA_WIRE_H

#include <stdint.h>

/* Plaintext AAP version response: 4-byte frame header plus an 8-byte body. */
#define I30_VERSION_FRAME_MIN 12U
#define I30_VERSION_OPTIONS_MAX 64U

enum I30WireResult {
    I30_WIRE_INVALID = -1,
    I30_WIRE_IO = -2,
    I30_WIRE_MORE = 0,
    I30_WIRE_OK = 1
};

typedef struct I30FrameHeader {
    uint8_t channel;
    uint8_t flags;
    uint16_t payload_bytes;
    uint32_t total_bytes;
    unsigned header_bytes;
} I30FrameHeader;

/* A read returns at most capacity bytes and retains any surplus for the next read.
 * A write returns bytes accepted. The adapter applies its own I/O deadlines. */
typedef int (*I30ReadPoll)(void *context);

typedef struct I30Link {
    void *context;
    int (*read)(void *context, uint8_t *buffer, unsigned capacity);
    int (*write)(void *context, const uint8_t *buffer, unsigned size);
    /* Only installed while awaiting a new encrypted frame header. */
    void (*poll_read)(void *context, I30ReadPoll poll, void *poll_context);
    /* Optional exact-read sizing for trailing plaintext version options. */
    void (*set_read_size)(void *context, unsigned size);
} I30Link;

enum I30WireResult i30_wire_header(const uint8_t *data, unsigned size, I30FrameHeader *header);
enum I30WireResult i30_aa_negotiate_version(const I30Link *link, uint16_t *peer_minor);

#endif
