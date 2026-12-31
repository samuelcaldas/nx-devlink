# Copy files with the FTP server of sphaira

Use it to send a new NRO and to read logs while the console stays where it is: no cable change, no MTP, nobody near it.
Tool: [`scripts/sphaira_ftp.py`](../scripts/sphaira_ftp.py). Test: `python3 scripts/check_sphaira_ftp.py`.

## Before you start
1. Hold the console turn: `scripts/console_turn.sh start NAME`. Another session may be in the middle of a test.
2. sphaira must be on the screen. **The FTP server stops when a game opens** and comes back with sphaira.
   Check with `.venv/bin/python spikes/phase0/host/spike.py --usb screenshot`.
3. FTP must be on in sphaira's network options (`ftp_enabled=1`). Port: 5000.
4. Address: in the console's Internet settings. The router may change it. Do not commit it: put it in the environment.

```sh
export NXDL_FTP_HOST=<console address> NXDL_PROJECTS=<folder of your project>
scripts/sphaira_ftp.py ls  /switch/PROJECT
scripts/sphaira_ftp.py put build/game.nro /switch/PROJECT/game.nro
scripts/sphaira_ftp.py get /switch/PROJECT/game.log
```

Results, what was read and the previous NRO go to `outputs/sphaira_ftp/<date>/`.

## One test, start to end
1. `put` the NRO. The tool saves the current one on the PC, sends the new one, reads it back and compares SHA-256.
   On a mismatch it sends the old one again. If the current file cannot be read it sends nothing. So the first
   copy of a new file goes over MTP: FTP cannot tell a missing file from a denied read.
2. Open the game with `spike.py --usb input ...`. Take a screenshot before pressing A: the selected item may be another game.
3. Close the game and go back to sphaira. Only then `get` the log.
4. `scripts/console_turn.sh done NAME "RESULT"`.

## Rules
- `put` accepts only `.nro` files in the folders named in `NXDL_PROJECTS` (names below `/switch`, with commas). Do not send settings, saves or game data.
- The tool never deletes or renames. Do not do it by hand with another FTP client either, unless the owner asks.
- FTP has no encryption, and without a login anyone on the network can write to the card. Use it only on a network you
  trust, and never open the port to the internet.

## When it fails
| Sign | Likely cause |
|---|---|
| connection refused | sphaira is not on the screen, or FTP is off |
| timeout | the console sleeps (about 10 minutes without a button press), is on another network or has a new address |
| `previous file restored: False` | the NRO on the card is damaged: send it again before opening the game. The old one is in the output folder |

## FTP or the agent?
FTP needs sphaira on the screen. The [agent's own copy commands](specs/devlink-core/phase0-runbook.md#files-and-agent-update-since-phase0-2)
go over USB and should also work with a game open, but only the listing has been tried on the console (phase0-3).

## What was tested
2026-12-30, on the owner's console, by two sessions with their own FTP commands: listing, reading logs, and writing one
NRO checked by reading it back. The same day `sphaira_ftp.py` sent an 83 MB NRO in about 27 s and read
a log; the SHA-256 matched.
