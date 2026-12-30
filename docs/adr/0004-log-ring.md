# 0004 Log ring owned by the agent

**Status:** proposed, 2026-12-30. Spike S3 confirms or changes it.

**Context.** The last lines before a crash matter most, and logging must cost little per frame.

**Decision.** The agent creates shared memory with a byte ring and hands it to the game over IPC. The game maps it and
writes; the agent reads. The agent checks the ring with its own capacity, because a crashing game can corrupt it.

**Consequences.** One IPC call per run instead of one per line. The lines should survive the game's death (S3).

**Rejected.** A buffer inside the game, which was in the approved plan: its life is tied to the game, and memory of an
NRO is mapped by the loader, where sharing can fail.
