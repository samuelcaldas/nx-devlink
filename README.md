# nx-devlink

<img src="spikes/phase0/launcher/icon.jpg" alt="nx-devlink icon: a terminal prompt wired to a handheld console" width="96">

[![CI](https://github.com/samuelcaldas/nx-devlink/actions/workflows/ci.yml/badge.svg)](https://github.com/samuelcaldas/nx-devlink/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Send a build to a Nintendo Switch, start it with full memory, follow its log live and collect its crashes, from the PC
and without touching the console. Made for any homebrew project, a port or your own program; no game code lives here.

**Status: phase 0.** Only an experimental kit exists. It answers four questions that decide the design
([spec](docs/specs/devlink-core/spec.md)). It has run on one console, over USB
([results](docs/specs/devlink-core/phase0-runbook.md#results)). There is no `nxdev` command yet.

## Try the experimental kit

Needs Python 3.12+, `gcc` and Docker; for USB also `pip install -r spikes/phase0/host/requirements.txt`.

```sh
python3 scripts/spikes/build_phase0.py   # tests, build, SD card folder in build/phase0-kit
```

Then follow the [console runbook](docs/specs/devlink-core/phase0-runbook.md). It needs a console with Atmosphère or a
fork of it. Use it only on a network you trust: the token crosses the network in clear text.

## Documentation

[docs/README.md](docs/README.md) lists everything. [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

## Legal

[MIT](LICENSE). Not affiliated with or endorsed by Nintendo; Nintendo Switch is a trademark of Nintendo. This repository holds
no games, keys or firmware. Custom firmware can damage a console or get it banned: use it at your own risk.
