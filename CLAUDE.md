# nx-devlink

Remote development and debugging of Nintendo Switch homebrew ports: PC tool, sysmodule, launcher NRO, client library.

- [README](README.md): read when you need the status and the quick start.
- `local/handoff-2026-12-30.md` (owner's PC only, not in Git): read at the start: open tasks, sessions, shared resources, the owner's rules.
- [CONTRIBUTING](CONTRIBUTING.md) and [SECURITY](SECURITY.md): read before changing the rules for contributors or the CI (`.github/workflows/ci.yml`).
- [docs/README.md](docs/README.md): read when looking for a spec, plan, decision or runbook.

## Commands
- Test, build and stage the phase 0 kit (never touches a console): `python3 scripts/spikes/build_phase0.py`
  (`build/phase0-kit/`, log and hashes in `outputs/build_phase0/`).
- Copy the kit to a console over MTP (owner OK needed): `scripts/spikes/install_phase0.sh "mtp://<device>/SD Card"`
  (log in `outputs/install_phase0/`).
- Tests only: `python3 -m unittest discover -s spikes/phase0/tests`
- Share the test devices between sessions, one queue per console and phone: `scripts/device_turn.sh all`,
  `scripts/device_turn.sh DEVICE status|start NAME|done NAME "RESULT"|add NAME`; only the holder of the turn uses that device. `v2` is the first console
  (same queue as `scripts/console_turn.sh`; state in `outputs/device_turn/`, `outputs/console_turn/`; tests: `scripts/check_{device,console}_turn.sh`).
- Send an NRO or read a log over sphaira's FTP: `scripts/sphaira_ftp.py ls|get|put` with `NXDL_FTP_HOST`
  ([guide](docs/sphaira-ftp.md); results in `outputs/sphaira_ftp/`; test: `scripts/check_sphaira_ftp.py`).
- Keep the console awake: `scripts/keep_awake.py`, as a user service; start it again after a PC restart
  ([guide](docs/keep-awake.md); logs in `outputs/keep_awake/`; test: `.venv/bin/python scripts/check_keep_awake.py`).
- Use the console and the phone while they hang on a Windows laptop: `scripts/remote_usb/remote_usb.py watch` with `NXDL_USB_HOST`
  ([guide](docs/remote-devices.md); logs in `outputs/remote_usb/`; tests: `scripts/check_remote_usb.py --virtual`,
  `pwsh -NoProfile -File scripts/check_laptop_setup.ps1`).
- Plugin for agents (MCP tools and a skill for shared devices): [plugin/README.md](plugin/README.md); private configuration `~/.config/nx-devlink/devices.toml`;
  tests: `cd plugin/server && uv run --locked python -m unittest discover -s tests`.
- Drive the spike agent: `python3 spikes/phase0/host/spike.py --tcp HOST status` (results in `outputs/phase0_spike/`).

## Environment
- `NXDL_DOCKER_CONTEXT` (default `docker-dev`), `NXDL_TOKEN_FILE` (token for TCP).
- `NXDL_USB_HOST`: VPN name of the computer that shares its USB devices.
- `NXDL_PROJECTS`: folder names below `/switch`, with commas, for `sphaira_ftp.py put` and for the kit's `projects.txt`.
- `NXDL_FTP_HOST`, `NXDL_FTP_PORT` (default 5000), `NXDL_FTP_USER`, `NXDL_FTP_PASSWORD`: sphaira's FTP server.

## Rules
- Generate, adjust, edit and convert images and icons with Codex and its image tool, as bitmaps, never by hand or as drawn shapes. The launcher icon is `spikes/phase0/launcher/icon.jpg`; the build checks that the NROs hold it.
- The tool serves any developer and any project (owner, 2026-12-31): no name, path or marker of a concrete game or project anywhere in this repository,
  tests, examples and docs included. Use `mygame`. Projects are named in private configuration: `NXDL_PROJECTS`, `projects.txt` on the card, `devices.toml`.
- This repository is public (`samuelcaldas/nx-devlink`): notes about the owner's PC, sessions or network go to `local/`.
- Never publish builds, or copy anything to a console, without the owner's OK.
- Never commit tokens, keys, firmware, `.nro`, console serial numbers or LAN addresses.
- New code is MIT and uses libnx only (ISC) on the console. Check the license before copying from sphaira,
  sys-botbase, libstratosphere or others: several are GPL.
- `spikes/` is throwaway. Phase 1 code goes to `protocol/`, `agent/`, `launcher/`, `client/` and `host/`.

## Gotchas
- `smGetService` waits for ever for a name that nobody registered: look for the agent's process first.
- A sysmodule must call `hosversionSet` in `__appInit`; libnx picks `hiddbg` and `usbDs` calls by that version.
- `std::random_device` in devkitA64 (GCC 15.2.0) has no entropy: the same first number on every console and at every start. Use libnx `randomGet`.
- Do not take `pmshellGetProcessEventHandle`: it belongs to the system. Poll `pmdmntGetApplicationProcessId`.
- No `boot2.flag` until the agent has proved stable: a bad boot module can stop the console from starting.
