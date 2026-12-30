/* Spike wire format, little-endian, 20-byte header:
 *   magic "NXDL" | version u8 | channel u8 | type u16 | sequence u32 | length u32 | crc32 u32
 * The CRC covers the first 16 header bytes and then the payload. Header and payload are separate transfers. */
#ifndef NXDL_FRAME_H
#define NXDL_FRAME_H

#include <stddef.h>
#include <stdint.h>

#define FRAME_HEADER_BYTES 20u
#define FRAME_CRC_OFFSET 16u
#define FRAME_VERSION 0u

struct frame_header {
    uint8_t version;
    uint8_t channel;
    uint16_t type;
    uint32_t sequence;
    uint32_t length;
    uint32_t crc;
};

/* Writes the header for `payload` and returns nothing; `header->version` and `header->crc` are filled in. */
void frame_encode_header(uint8_t out[FRAME_HEADER_BYTES], struct frame_header *header, const void *payload);
/* Returns 1 when magic and version are right, else 0. */
int frame_decode_header(const uint8_t in[FRAME_HEADER_BYTES], struct frame_header *header);
/* Returns 1 when the CRC of the raw header and payload matches, else 0. */
int frame_check(const uint8_t raw[FRAME_HEADER_BYTES], const struct frame_header *header, const void *payload);

#endif
