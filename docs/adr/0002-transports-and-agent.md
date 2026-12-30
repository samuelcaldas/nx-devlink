# 0002 Transports and the agent

**Status:** proposed, 2026-12-30. Spike S4 confirms or changes it.

**Context.** The owner wants USB and network in the first version. An NRO dies with the game, and USB device mode has
one owner at a time, so MTP, SysDVR over USB and this project cannot share it.

**Decision.** A sysmodule (the agent) is the only owner of the connection. The game opens no socket and no USB. USB is
claimed and released on command. TCP is off by default and needs a token created at installation; it is plain text, so
only for trusted networks. Built on libnx alone.

**Consequences.** The agent spends system memory all the time: S4 measures it. If both transports do not fit together,
only one is active at a time.
