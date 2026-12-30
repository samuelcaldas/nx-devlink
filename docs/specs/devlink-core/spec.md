# devlink-core

**Status:** approved by the owner 2026-12-30. [Plan](plan.md) · [Phase 0 runbook](phase0-runbook.md) · [Decisions](../../adr/README.md)

## Why
Today every test on a console needs a person: close the game, enable MTP, copy logs and build, go to HOME, open the
homebrew menu with full memory, start the port. Tests are slow, hard to repeat and impossible to automate.

## Goal
`nxdev run build/game.nro` sends the build, starts it with full memory, shows the log live, notices end, crash or hang,
collects the evidence and leaves the console ready for the next run. It works for ports of any kind.

## Requirements
1. USB and TCP in the first version, with the same commands and the same contract tests.
2. Transfers are verified (SHA-256), resumable and atomic. The previous build is kept until the new one is complete.
3. The port runs with the same memory as when a person starts it with full memory.
4. The end of a run is reported as `exit`, `crash`, `hang` or `lost connection`.
5. After any end except a kernel hang, the launcher is back without a person (depends on S2).
6. A port that does not link the client library still gets send, start, end detection, crashes and its log files
   after the run. With it: live log, markers, frame times and hang detection.
7. Without an agent, every call of the client library does nothing.
8. Port details (paths, markers, symbols) live in the port's `nxdev.toml`.
9. Every command has `--json` and stable exit codes. Every run leaves a folder with log, events, crash, build hash and
   result.

## Safety
- Writes only inside the folders of registered apps. Extra reads: Atmosphère's crash, fatal and error report folders.
  Always refused: key files, `Nintendo/`, data of other apps, paths with `..`.
- TCP off by default, address list and token. No encryption, so only for trusted networks.
- A flag file on the SD card turns the agent off. One command gives USB back.
- Changes to Atmosphère settings are shown, backed up and confirmed first.

## Acceptance (on a console, with the sample game, over USB and over TCP)
1. 20 cycles of send, start, log and exit without touching the console.
2. 10 forced crashes and 10 forced hangs: evidence collected, launcher back.
3. Cable or network lost during a transfer and during a run: the old build is intact and the PC reconnects.
4. Available memory equals the manual full-memory start.
5. Pilot port: the live log matches the log file on the SD card.

## Later, in this order
Live metrics; remote input and screenshots; automatic tests; GDB through Atmosphère's stub.

## Out of scope
Consoles without custom firmware; distributing games, keys or firmware; changes to Atmosphère itself. Installation,
kernel hangs and a boot that needs RCM stay manual.

## Open until phase 0 ends
Requirement 5 (S2), requirement 3 (S1), the log after a crash (S3), both transports at once (S4).
