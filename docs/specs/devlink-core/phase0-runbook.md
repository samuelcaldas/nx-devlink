# Phase 0 runbook

Answers S1 to S4 of the [plan](plan.md). First console run: 2026-12-30, see [Results](#results).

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

## Sticks (version phase0-3)
`spike.py --usb input 'LS(0.5,-0.3):400:200' 'A+RS(0,1)'`: x to the right, y up, from -1 to 1. Everything is released after the hold
time. An older agent refuses such a step with 0x1759; steps with buttons only work with every version.

**Input fails with 0x1c24ca** (seen twice on 2026-12-30): the game accepts one controller and ours was player 2, so the system dropped
it. An agent that is stopped while its virtual controller is attached leaves that controller behind as player 1. A game that accepts
several controllers was not affected. `spike.py` attaches the controller again once, which does not help while such a game runs. To repair:
end the game (`spike.py --usb terminate`), then on the HOME menu open Controllers, "Change Grip/Order", send `L+R`, then `A`. Only our
controller is left, with one light. The icon at the bottom left of the HOME menu shows the player number.

**Stopping the agent.** Since phase0-4 the launcher first asks the agent to take its controller off (`-` and ZL do this; `STOP prepared=1` in
`agent.log`). A running input step gets 2 seconds to end. Built and unit-tested only, not yet tried on a console. With an older agent, and
before the update from phase0-3 to phase0-4, run `spike.py --usb input-off` first.

## Files and agent update (since phase0-2)
- `spike.py --usb push build/game.nro /switch/mygame/mygame.nro`, `pull /switch/mygame/logs/x.log`, `ls /switch/mygame/logs`.
- Writes: only `.nro` files in the project folders, plus the kit's own three programs. The SHA-256 is
  checked by reading the file back from the card; the old file stays as `<name>.nxdl-previous`. An interrupted upload
  leaves at most a `<name>.nxdl-part`. No resume yet.
- Reads: `.log .txt .ini .json .csv` in those folders, the kit's logs and Atmosphère's reports. Lists: `common/file_policy.c`.
- Project folders (since phase0-5): `/switch/nx-devlink-spike/projects.txt`, one folder name below `/switch` per line, at most 16. Without it no project folder
  is open. The agent reads it at its start and never lets the PC write it: copy it with the kit (`NXDL_PROJECTS=mygame,other` for the build) or over FTP.
  Agents up to phase0-4 have a fixed list.
- Update of the agent: push the new `exefs.nsp` and `launcher.nro`, open the launcher and press ZL. It restarts the agent
  with the same transport; if the new one is not running after 4 s, the previous file comes back
  (the refused one stays as `exefs.nsp.nxdl-refused`). An agent that runs but does not answer is not detected.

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
2026-12-30: kit installed over MTP, every file compared. First run the same day, over USB, firmware 20.5.0:

| Spike | Result | Evidence and what is missing |
|---|---|---|
| S1 | Not concluded | victim `return` ended and the same process stayed alive; the memory totals in `launcher.log` were not read, and no forwarder was made |
| S2 | c2 passed once | after `run crash`: `input A`, `A+R` on the title, `A+R` on the user screen; the title came back as pid 227 (before: 223) in sphaira. Not proven: 5 times in a row, the launcher itself reopening, cases a, b, d, c1, and after sleep |
| S3 | Passed | after the crash the ring still ended with `line=50 of 50`; `RING_AFTER_END` in `agent.log` was not read |
| S4 | USB only | echo 5.77 MB/s each way with the launcher open, 6.53 MB/s one minute into a game's start; agent 1.9 MB; about 5.3 MB free in the system pool. TCP and both at once not run; effect on the game's speed not measured |

**Auto-sleep ends a remote session.** On 2026-12-30 the console slept about 10 minutes after the last button press, with a
game open. USB, network and FTP all went away and a person has to wake it. During a remote session run the
[keeper](../../keep-awake.md) and turn auto-sleep off in the console's settings. The agent survived
2.5 hours of sleep: after a person woke the console and connected it again, USB answered and the ring position was unchanged
(1391), so the agent had not restarted. Seen once; whether the cable must be connected again is not known. A later agent should hold auto-sleep off while a session is open.

One `input` step can hold and then wait for at most 10000 ms each; the agent refuses more (0x1759) and `spike.py` says so first.

Files can also travel over [sphaira's FTP](../../sphaira-ftp.md) while sphaira is on the screen.

phase0-3 was installed over MTP on 2026-12-30. Seen on the console: USB, screenshots, the left stick moving sphaira's selection,
`ls` of a port's folder, and one `status` over TCP while USB was in use (started with Y, both). Not tried yet: `push`, `pull`, ZL restart, right
stick, the stick inside a game.

Screenshots worked in the launcher, the HOME menu, sphaira and the game. The agent stayed up through the crash.
