# Contributing

The project is in phase 0, so the design can still change. Open an issue before a large change.

1. Behaviour changes start in the [spec](docs/specs/README.md); decisions go to [docs/adr](docs/adr/README.md).
2. Run the tests below. None of them needs a console. The file tests need the OpenSSL headers (`libssl-dev`).
3. Update the documentation in the same change.

```sh
python3 -m venv .venv && .venv/bin/pip install -r spikes/phase0/host/requirements.txt
.venv/bin/python -m unittest discover -s spikes/phase0/tests
.venv/bin/python scripts/check_sphaira_ftp.py
.venv/bin/python scripts/check_keep_awake.py
scripts/check_console_turn.sh
```

- Never add game files, keys, firmware, builds (`.nro`, `.nsp`), tokens, serial numbers or network addresses.
- New code is MIT. On the console it uses only libnx. Do not copy from GPL projects.
- Say what you tested on a console and what you did not.
