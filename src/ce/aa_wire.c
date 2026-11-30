#include "aa_wire.h"

#define FIRST 1U
#define LAST 2U
#define MAX_FRAME 0x4200U
#define MAX_MESSAGE (2U * 1024U * 1024U)
#define VERSION_MAJOR 1U
#define VERSION_MINOR_MIN 6U
#define VERSION_MINOR_MAX 7U

static unsigned read16(const uint8_t *bytes)
{
    return ((unsigned)bytes[0] << 8) | bytes[1];
}

enum I30WireResult i30_wire_header(const uint8_t *data, unsigned size, I30FrameHeader *header)
{
    if (size < 4U)
        return I30_WIRE_MORE;
    header->channel = data[0];
    header->flags = data[1];
    header->payload_bytes = (uint16_t)read16(data + 2);
    if ((header->flags & 0xf0U) || !header->payload_bytes || header->payload_bytes > MAX_FRAME)
        return I30_WIRE_INVALID;
    header->header_bytes = (header->flags & (FIRST | LAST)) == FIRST ? 8U : 4U;
    header->total_bytes = 0;
    if (size < header->header_bytes + header->payload_bytes)
        return I30_WIRE_MORE;
    if (header->header_bytes == 8U) {
        header->total_bytes = ((uint32_t)read16(data + 4) << 16) | read16(data + 6);
        if (header->total_bytes < 2U || header->total_bytes > MAX_MESSAGE)
            return I30_WIRE_INVALID;
    }
    return I30_WIRE_OK;
}

/* The version frame starts with one bounded bulk read. Do not resize that
 * transfer: the stable AARE attach path requests the whole 12-byte frame and
 * lets the link adapter retain surplus bytes for subsequent reads. */
static int read_buffered(const I30Link *link, uint8_t *data, unsigned size)
{
    unsigned used = 0;
    while (used < size) {
        int count = link->read(link->context, data + used, size - used);
        if (count <= 0 || (unsigned)count > size - used)
            return 0;
        used += (unsigned)count;
    }
    return 1;
}

/* Trailing protobuf options are read exactly so no partial bytes remain in the
 * staged buffer before TLS starts. */
static int read_exact(const I30Link *link, uint8_t *data, unsigned size)
{
    unsigned used = 0;
    while (used < size) {
        unsigned remaining = size - used;
        int count;
        if (link->set_read_size)
            link->set_read_size(link->context, remaining);
        count = link->read(link->context, data + used, remaining);
        if (count <= 0 || (unsigned)count > remaining)
            return 0;
        used += (unsigned)count;
    }
    return 1;
}

/* Bounded protobuf validation for the public VersionResponseOptions fields:
 * options.connection_configuration.{ping_configuration,wireless_tcp_configuration}.
 * Unknown trailing bytes are rejected instead of being left on the bulk pipe. */
static int read_varint(const uint8_t *data, unsigned size, unsigned *offset, uint32_t *value)
{
    uint64_t result = 0;
    unsigned shift = 0;
    while (*offset < size && shift < 35U) {
        uint8_t byte = data[(*offset)++];
        result |= (uint64_t)(byte & 0x7fU) << shift;
        if (!(byte & 0x80U)) {
            if (result > 0xffffffffU)
                return 0;
            *value = (uint32_t)result;
            return 1;
        }
        shift += 7U;
    }
    return 0;
}

typedef int (*VersionFieldCheck)(const uint8_t *, unsigned);

static int scan_varint_fields(const uint8_t *data, unsigned size, unsigned max_field)
{
    unsigned offset = 0;
    while (offset < size) {
        uint32_t tag, value;
        unsigned field;
        if (!read_varint(data, size, &offset, &tag) || !tag)
            return 0;
        field = (unsigned)(tag >> 3);
        if (!field || field > max_field || (tag & 7U) != 0U)
            return 0;
        if (!read_varint(data, size, &offset, &value))
            return 0;
    }
    return 1;
}

static int scan_message_fields(const uint8_t *data, unsigned size, unsigned max_field,
                               const VersionFieldCheck *checks)
{
    unsigned offset = 0;
    while (offset < size) {
        uint32_t tag, length;
        unsigned field;
        if (!read_varint(data, size, &offset, &tag) || !tag)
            return 0;
        field = (unsigned)(tag >> 3);
        if (!field || field > max_field || (tag & 7U) != 2U || !checks[field])
            return 0;
        if (!read_varint(data, size, &offset, &length) || length > size - offset)
            return 0;
        if (!checks[field](data + offset, (unsigned)length))
            return 0;
        offset += (unsigned)length;
    }
    return 1;
}

static int valid_ping(const uint8_t *data, unsigned size)
{
    return scan_varint_fields(data, size, 4U);
}

static int valid_wireless(const uint8_t *data, unsigned size)
{
    return scan_varint_fields(data, size, 3U);
}

static int valid_connection(const uint8_t *data, unsigned size)
{
    static const VersionFieldCheck checks[] = {0, valid_ping, valid_wireless};
    return scan_message_fields(data, size, 2U, checks);
}

static int valid_options(const uint8_t *data, unsigned size)
{
    static const VersionFieldCheck checks[] = {0, valid_connection};
    return scan_message_fields(data, size, 1U, checks);
}

enum I30WireResult i30_aa_negotiate_version(const I30Link *link, uint16_t *peer_minor)
{
    /* Same request bytes as src/i30_receiver/protocol.py: major 1, minor 6. */
    static const uint8_t request[] = {0, FIRST | LAST, 0, 6, 0, 1, 0, 1, 0, 6};
    uint8_t frame[I30_VERSION_FRAME_MIN], options[I30_VERSION_OPTIONS_MAX];
    unsigned payload, options_len;
    uint16_t minor;

    if (link->write(link->context, request, sizeof(request)) != (int)sizeof(request))
        return I30_WIRE_IO;
    if (!read_buffered(link, frame, sizeof(frame)))
        return I30_WIRE_IO;
    if (frame[0] != 0U || frame[1] != (FIRST | LAST))
        return I30_WIRE_INVALID;
    payload = read16(frame + 2);
    if (payload < 8U || payload > 8U + I30_VERSION_OPTIONS_MAX)
        return I30_WIRE_INVALID;
    if (read16(frame + 4) != 2U || read16(frame + 6) != VERSION_MAJOR)
        return I30_WIRE_INVALID;
    minor = (uint16_t)read16(frame + 8);
    if (read16(frame + 10) != 0U || minor < VERSION_MINOR_MIN || minor > VERSION_MINOR_MAX)
        return I30_WIRE_INVALID;
    options_len = payload - 8U;
    if (options_len) {
        if (!read_exact(link, options, options_len))
            return I30_WIRE_IO;
        if (!valid_options(options, options_len))
            return I30_WIRE_INVALID;
    }
    *peer_minor = minor;
    return I30_WIRE_OK;
}
