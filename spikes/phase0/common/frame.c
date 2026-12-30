#include "frame.h"

#include <string.h>

static const uint8_t MAGIC[4] = {'N', 'X', 'D', 'L'};

/* CRC-32 (IEEE, reflected), the same as zlib.crc32. */
static uint32_t crc32_update(uint32_t crc, const uint8_t *bytes, size_t size)
{
    crc = ~crc;
    for (size_t index = 0; index < size; index++) {
        crc ^= bytes[index];
        for (int bit = 0; bit < 8; bit++)
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    return ~crc;
}

static void put_u32(uint8_t *out, uint32_t value)
{
    for (int index = 0; index < 4; index++)
        out[index] = (uint8_t)(value >> (8 * index));
}

static uint32_t get_u32(const uint8_t *in)
{
    return (uint32_t)in[0] | (uint32_t)in[1] << 8 | (uint32_t)in[2] << 16 | (uint32_t)in[3] << 24;
}

static uint32_t frame_crc(const uint8_t *raw, const void *payload, uint32_t length)
{
    uint32_t crc = crc32_update(0, raw, FRAME_CRC_OFFSET);
    return length == 0 ? crc : crc32_update(crc, payload, length);
}

void frame_encode_header(uint8_t out[FRAME_HEADER_BYTES], struct frame_header *header, const void *payload)
{
    header->version = FRAME_VERSION;
    memcpy(out, MAGIC, sizeof MAGIC);
    out[4] = header->version;
    out[5] = header->channel;
    out[6] = (uint8_t)header->type;
    out[7] = (uint8_t)(header->type >> 8);
    put_u32(out + 8, header->sequence);
    put_u32(out + 12, header->length);
    header->crc = frame_crc(out, payload, header->length);
    put_u32(out + FRAME_CRC_OFFSET, header->crc);
}

int frame_decode_header(const uint8_t in[FRAME_HEADER_BYTES], struct frame_header *header)
{
    if (memcmp(in, MAGIC, sizeof MAGIC) != 0 || in[4] != FRAME_VERSION)
        return 0;
    header->version = in[4];
    header->channel = in[5];
    header->type = (uint16_t)(in[6] | in[7] << 8);
    header->sequence = get_u32(in + 8);
    header->length = get_u32(in + 12);
    header->crc = get_u32(in + FRAME_CRC_OFFSET);
    return 1;
}

int frame_check(const uint8_t raw[FRAME_HEADER_BYTES], const struct frame_header *header, const void *payload)
{
    return frame_crc(raw, payload, header->length) == header->crc;
}
