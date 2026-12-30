# Keep the test console awake

The console sleeps after about 10 minutes without a button press. USB, network and FTP then stop and only a person can wake it.
Tool: [`scripts/keep_awake.py`](../scripts/keep_awake.py). Test: `.venv/bin/python scripts/check_keep_awake.py`.

## Steps for the person at the console
1. Wake it. In System Settings > Sleep Mode set auto-sleep to **Never**, for handheld and for TV.
2. Check that the USB cable to the PC and the power are connected.
3. Leave sphaira on the screen. **Do not open I Am Fish**: it could overwrite a log that is still needed.
4. Stay until the PC side says that USB answers. If it does not: connect the USB cable again. Still nothing: open `launcher.nro` in sphaira, press X (USB), go back to sphaira.

## The keeper on the PC
Presses the left stick click for 100 ms every 4 minutes through the USB agent, whoever holds the console turn. It cannot wake
a sleeping console and does nothing without the agent. Start it as a user service, so that it outlives the session:

```sh
systemd-run --user --unit=nxdl-keep-awake -p Restart=always -p RestartSec=5 -E NXDL_FTP_HOST=<console address> \
    "$PWD/.venv/bin/python" "$PWD/scripts/keep_awake.py"
journalctl --user -u nxdl-keep-awake -f      # states: see the header of the script
systemctl --user stop nxdl-keep-awake
```

The service is transient: **start it again after the PC restarts.** Logs: `outputs/keep_awake/`.
`ftp-only` means that the console is awake but not protected: start the agent.

**Alerts.** Every state change goes to `outputs/keep_awake/events.log` and to a desktop notification. A session that uses or waits
for the console watches that file with its Monitor tool and arms it again when it expires:
`tail -n 1 -F <this repository>/outputs/keep_awake/events.log`. Any state but `awake` means: stop and do not trust
the running measurement. A silent agent is noticed at the next press, so up to 4 minutes late. `scripts/console_turn.sh status`
shows the last state and warns when the service is not running.

All USB users share one lock (`$XDG_RUNTIME_DIR/nxdl-usb.lock`, in `spike_link.py`), so a press never runs over another
session's command; a `spike.py --usb` call waits up to 60 s for its turn.

## What is proved
- On 2026-12-30 the last virtual press was at 13:55:14 and the console slept at 14:05:13, while screenshots and status calls
  went on until 14:00. So virtual presses very likely restart the timer, and the other calls do not.
- The first real press worked on 2026-12-30 at 16:37:58, right after the wake.
- Not proved: 25 minutes without a person, in sphaira and in a game. With auto-sleep on Never such a run says nothing about
  the keeper; it needs a short auto-sleep time and a person nearby.
- I Am Fish has no action on the stick click (its session read the button map), and no effect was seen in a 9 minute run or in
  sphaira. In Age of Empires II one press in a match changed neither the selection nor the camera. The Sims 2: read in its documentation only.
