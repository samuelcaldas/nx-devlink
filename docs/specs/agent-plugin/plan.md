# Plan: plugin for agents

[Spec](spec.md) · [Decision](../../adr/0006-agent-plugin.md)

## Design
- `.claude-plugin/marketplace.json` (repository root) → `plugin/` with `.claude-plugin/plugin.json`, `.mcp.json`, `skills/`, `server/`.
- `plugin/server/`: locked Python project, started with `uv run --locked --project "${CLAUDE_PLUGIN_ROOT}/server"`, which keeps the folder of the client.
  Modules: `configuration`, `guard` (turn, lock, paths, journal), `console`, `phone`, `jobs`, `server`.
- Private configuration `~/.config/nx-devlink/devices.toml` (mode 600): repository path, devices, sessions (project folders, ports), ports (console folder,
  Android package, build folders, writable names). Example: `plugin/server/devices.example.toml`.
- Queue: the files of `scripts/console_turn.sh`. **Operation lock**: `operation.lock` beside each queue. The server takes it before it reads the turn and holds it to
  the end of the action, a job until its last check. `console_turn.sh done` needs the same lock and refuses while an action runs. Order: operation, then queue.
- Turn number: the count of START lines in the history. A job stores it and stops when it is not the present one.
- Console: protocol code of `spikes/phase0/host`; the USB device must be the only one of its kind. Programs: agent upload. Data: `curl` with proxy, after a
  comparison of one folder listing over USB and FTP shows that both are the same console. Input is repeated only after 0x1c24ca (nothing was pressed).
- Phone: `adb` with explicit server port and serial. Files go to a second name and are swapped after the checksum. APK: package name read from the file; `install -r` only.
- Text answers pass through a filter for the configured addresses and serial numbers and for any IPv4 address.

## Tasks
1. Configuration and guard with real queues in a temporary folder. 2. Console and phone with fake transports on the level of commands. 3. Jobs with a killed
worker. 4. Tools, start from another folder. 5. Skill, README, marketplace, validation. 6. Real devices (A6), a fresh agent (A7). 7. Tell the sessions; documents.

## Review
Codex, 2026-12-31: 4 critical, 7 high, 4 medium. Taken over: 1 to 4, 6, 8 to 14, 15 (order of the tasks).
- 5, in part: pictures and the skill, not a filter of buttons; tests need HOME and confirmations. Residual risk is in the spec.
- 7, in part: package name and Android's own checks of signer and version; no separate policy for signers.
- 13, in part: the protocol code is read from the configured repository instead of a copy; the start fails with a clear text when it is missing.
