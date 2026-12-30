# 0001 Wire protocol

**Status:** accepted, 2026-12-30

**Context.** The same messages must cross USB and TCP, and be read by C on the console and Python on the PC.

**Decision.** Binary frames, little-endian: magic, version, channel, type, sequence, length, CRC-32, then the payload.
The CRC covers header and payload. Header and payload are separate transfers, so a USB read always knows its size.
Channels: control, file, log, metric, event. Both sides announce their capabilities when they connect. One set of test
vectors checks the C and Python codecs.

**Consequences.** No serialization library on the console. Components can have their own versions, because the protocol
version decides compatibility. The spike uses version 0 of this format, without capabilities.

**Rejected.** JSON (large for logs and files, parser on the console); Protobuf (one more dependency in a sysmodule).
