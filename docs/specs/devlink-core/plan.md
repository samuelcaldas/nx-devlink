# devlink-core: plan

Implements the [spec](spec.md).

## Phase 0: questions first
Kit in `spikes/phase0/`: agent, launcher, a test game that ends in five ways, and a PC script.

| Spike | Question | If it fails |
|---|---|---|
| S1 | Does a forwarder open the launcher with full memory, and does the chained NRO keep it? | Use a title with R held |
| S2 | After a clean end, a crash and a hang, can the title be opened again without a person? | A person reopens it, and the tool says so |
| S3 | Can the agent read the ring after the game died? | The agent copies the ring all the time |
| S4 | Do USB and TCP fit in one sysmodule, also with a heavy game running? | One transport at a time |

- [x] Kit, PC tests, reproducible build
- [ ] Launcher and test game once in an emulator, without the agent (needs emulator keys; not done)
- [ ] Run the [runbook](phase0-runbook.md) on the console
- [ ] Update ADRs 0002 to 0004 and the spec with the results. **Gate: the owner sees them before phase 1.**

## Phase 1: basic cycle
Tests first in every task.
- [ ] `protocol/`: format, vectors, C++ and Python codecs, fake transport
- [ ] TCP and USB on both sides, one contract test suite, udev rule
- [ ] File transfer: resume, hash, path rules
- [ ] Launcher, run state machine, `run`, `stop`, restart
- [ ] `client/`, `logs -f`, hang detection, crash collection
- [ ] `doctor`, `install`, first-steps guide, sample game
- [ ] Acceptance on the console, then the pilot port

## Phases 2 to 5
Each gets its own spec before work starts: metrics, input and capture, automatic tests, GDB.

## Structure
Components `protocol/`, `agent/` (C++20), `launcher/` (C++20), `client/` (C11) and `host/` (Python), each with its own
version and changelog. Patterns only where something varies: Strategy (transport, restart), Command (messages),
Observer (events), State (run), Adapter (Horizon services, so logic is tested on the PC).
