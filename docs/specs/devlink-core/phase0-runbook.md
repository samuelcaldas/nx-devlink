# Phase 0 runbook

Answers S1 to S4 of the [plan](plan.md). The kit has never run on a console: expect surprises.

## Safety
- The agent does not start with the console. If something goes wrong, restart the console: nothing of the kit runs.
- With the agent on USB, MTP does not work. Stop the agent (`-` in the launcher) or restart the console to get it back.
- TCP accepts button presses from whoever has the token. Use a trusted network.

## Install (once, about four files)
1. `python3 scripts/spikes/build_phase0.py`
2. Show the SD card over MTP and run `scripts/spikes/install_phase0.sh "mtp://<device>/SD Card"` (it compares every file),
   or copy the content of `build/phase0-kit/` to the root of the card by hand. It adds only
   `atmosphere/contents/00FF00004E58444C/` and `switch/nx-devlink-spike/`.
3. For USB on Linux: `pip install -r spikes/phase0/host/requirements.txt`; as root, copy
   `spikes/phase0/host/70-nx-devlink.rules` to `/etc/udev/rules.d/` and run `udevadm control --reload`.
4. In sphaira, make a forwarder of `launcher.nro` (it installs a title on the HOME menu).

Logs: `switch/nx-devlink-spike/logs/{agent,launcher,victim}.log`. `SPIKE` below is
`python3 spikes/phase0/host/spike.py --tcp <console address>`.

## S1: memory
1. Open the launcher the way games are opened today (R held on a title). Press ZR (mode `return`). The launcher returns.
2. Do the same from the forwarder.

**Pass:** the `PROCESS ... total=` values of launcher and victim in step 2 equal those of step 1, `applet=0`,
`next_load=1`, and `END mode=1` is followed by a new `START` in `launcher.log`.

## S4: transports
1. From the forwarder press A (network). `SPIKE status`, then `SPIKE echo`.
2. Press `-`, then X (USB). Same commands with `--usb` in place of `--tcp ...`.
3. Press `-`, then Y (both). Same commands on both.
4. With the agent on, start the heaviest port and repeat `status` and `echo`.

**Pass:** every `rc=` is `00000000`, echo ends without error, the game runs as before. Record `agent_used`,
`system_pool_*` and the speeds.

## S3: log after death
With the launcher open: `SPIKE run crash`, wait for the crash message, `SPIKE ring`.

**Pass:** the ring ends with `line=50 of 50`, and `agent.log` has `RING_AFTER_END` with the same line.

## S2: restart
The agent must be running. A request waits 3 s for the launcher and is then dropped, so send `run` only while the
launcher is open. Take a `SPIKE screenshot` before each step to see what the console shows.

**A restart counts only with this proof:** `agent.log` shows `APPLICATION end pid=X`, then `APPLICATION start pid=Y` with
another pid and the same program, and `launcher.log` has a new `START` after that.

| Case | Start with | Then |
|---|---|---|
| a. Game asks | `SPIKE run relaunch` | nothing: the system must reopen the title |
| b. Exit | `SPIKE run exit-process` | try c1, then c2 |
| c. Crash | `SPIKE run crash` | try c1, then c2 |
| d. Hang | `SPIKE run hang`, wait 10 s, `SPIKE terminate` | try c1, then c2 |

- **c1, process manager:** `SPIKE launch-pm <forwarder id>`; the id is `program=` in `launcher.log`. Pass only when the
  launcher is visible and takes buttons. If a process runs without a screen, use `SPIKE terminate`.
- **c2, virtual controller:** for example `SPIKE input A:100:2000 HOME:100:2000 A:100:3000`. Adjust with screenshots.
  Then `SPIKE input-off`.

**Pass:** the same steps bring the launcher back 5 times in a row. Also try once after the console slept.

## Uninstall
Stop the agent, then delete the two folders of step 2 and the forwarder.

## Results
2026-12-30: kit installed over MTP, every file compared. S1 to S4 not run yet.
