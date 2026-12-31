# device-testing: plugin for agents

Agents name a device and an action; the MCP server finds the device, checks the turn and refuses what could harm it.
[Spec](../docs/specs/agent-plugin/spec.md) · [Decision](../docs/adr/0006-agent-plugin.md) · [Repository](../README.md)

## Set up once
1. Needs `uv`, `curl`, `adb`, and `aapt2` from the Android build tools (only to install APKs).
2. Copy [`server/devices.example.toml`](server/devices.example.toml) to `~/.config/nx-devlink/devices.toml`, `chmod 600`, fill it in. It holds addresses and serial
   numbers: never commit it. `NXDL_DEVICES` names another file.
3. Claude Code: `claude plugin marketplace add samuelcaldas/nx-devlink`, `claude plugin install device-testing@nx-devlink`, then start the session again.
4. Codex: `codex mcp add devices -- uv run --quiet --locked --project <repository>/plugin/server nxdl-devices`, and start Codex in the project's folder.

The session is known by the folder in which the client starts (`[sessions.*] folders`).

## Tools
`devices`, `turn`, `picture`, `facts`, `press` (console), `touch` (phone), `list_files`, `send_file`, `fetch_file`, `install_app`, `app`, `job`.
Queues are the same as in `scripts/device_turn.sh`. Results: `outputs/device_tools/` (pictures, files, `journal.jsonl`), `outputs/device_jobs/`.

## Change
Raise `version` in `.claude-plugin/plugin.json` with every change: clients keep a copy per version. Then `claude plugin update device-testing@nx-devlink`
and `/reload-plugins` in each session.

## Limits
- It prevents mistakes, not malice: a session can still run commands by hand. Buttons and taps can do anything a person can do.
- Game data on a console is replaced in place; a broken copy is marked until it is sent again.
- The agent must be started by a person after a restart of the console.

## Tests
`cd plugin/server && uv run --locked python -m unittest discover -s tests` (no device needed); `claude plugin validate plugin`.
