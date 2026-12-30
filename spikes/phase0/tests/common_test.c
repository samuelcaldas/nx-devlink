/* Native tests of the spike frame codec and ring. With an argument it prints the C vector for the Python test. */
#include "frame.h"
#include "ring.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(condition) do { if (!(condition)) { printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #condition); exit(1); } } while (0)

static void encode_vector(uint8_t raw[FRAME_HEADER_BYTES])
{
    struct frame_header header = {.channel = 3, .type = 0x1234, .sequence = 0xA1B2C3D4u, .length = 5};
    frame_encode_header(raw, &header, "hello");
}

static void test_frame(void)
{
    uint8_t raw[FRAME_HEADER_BYTES];
    struct frame_header header;
    encode_vector(raw);
    CHECK(frame_decode_header(raw, &header));
    CHECK(header.type == 0x1234 && header.sequence == 0xA1B2C3D4u && header.length == 5 && header.channel == 3);
    CHECK(frame_check(raw, &header, "hello"));
    CHECK(!frame_check(raw, &header, "hellp"));
    raw[0] ^= 1;
    CHECK(!frame_decode_header(raw, &header));
}

static void test_ring(void)
{
    enum { CAPACITY = 8 };
    _Alignas(struct ring) uint8_t memory[sizeof(struct ring) + CAPACITY];
    struct ring *ring = (struct ring *)memory;
    char out[CAPACITY + 1] = {0};
    ring_reset(ring, CAPACITY);
    CHECK(ring_tail(ring, CAPACITY, out, CAPACITY) == 0);
    ring_write(ring, "abc", 3);
    CHECK(ring_tail(ring, CAPACITY, out, CAPACITY) == 3 && memcmp(out, "abc", 3) == 0);
    ring_write(ring, "defghij", 7);
    CHECK(ring_tail(ring, CAPACITY, out, CAPACITY) == 8 && memcmp(out, "cdefghij", 8) == 0);
    CHECK(ring_tail(ring, CAPACITY, out, 2) == 2 && memcmp(out, "ij", 2) == 0);
    ring_write(ring, "0123456789AB", 12);
    CHECK(ring_tail(ring, CAPACITY, out, CAPACITY) == 8);
    ring->capacity = 0xFFFFFFFFu;
    CHECK(ring_tail(ring, CAPACITY, out, CAPACITY) == 0);
}

int main(int argc, char **argv)
{
    (void)argv;
    if (argc > 1) {
        uint8_t raw[FRAME_HEADER_BYTES];
        encode_vector(raw);
        for (size_t index = 0; index < sizeof raw; index++)
            printf("%02x", raw[index]);
        printf("\n");
        return 0;
    }
    test_frame();
    test_ring();
    printf("common_test: ok\n");
    return 0;
}
