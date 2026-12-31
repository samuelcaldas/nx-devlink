# Devices attached to another computer

The console and the test phone hang on a Windows laptop; this PC uses them through Tailscale as if they were attached here (USB/IP).
[Spec](specs/remote-devices/spec.md) · [Decision](adr/0005-remote-usb.md) · [Index](README.md)

## At the laptop, once (about 5 minutes)
1. Tailscale is connected, in the same network as the PC.
2. On the PC: `scripts/remote_usb/remote_usb.py setup-command`. Copy the line into PowerShell on the laptop. Windows asks for administrator rights.
   To see first what it would change, add `-DryRun`.
3. It installs usbipd-win, closes the installer's opening for the local network, opens TCP 3240 only for the PC, and allows two USB models: the console
   with the agent, and the phone. The last line names the laptop.
4. Close programs that hold the devices: Android Studio, `adb` (`adb kill-server` on the laptop), phone or console file managers.

## At the devices, each time
1. Laptop: plugged in, sleep off while the tests run.
2. Console: cable to the laptop, open the nx-devlink launcher, press X (USB) or Y (USB and network), then open sphaira.
3. Phone: cable, unlock the screen. It may ask again whether it trusts this computer: allow it.

## On the PC
```
export NXDL_USB_HOST=<name of the laptop>
systemd-run --user --unit=nxdl-remote-usb -p Restart=always -E NXDL_USB_HOST="$NXDL_USB_HOST" "$PWD/scripts/remote_usb/remote_usb.py" watch
scripts/remote_usb/remote_usb.py status
```
Then everything works as usual: `spike.py --usb`, `adb`, the [keeper](keep-awake.md) (start it again; it does not survive a restart of the PC).
sphaira's FTP needs the console's own network, not the laptop: it works only when the PC reaches that network.

## Faults
| Sign | Do |
|---|---|
| `no answer` | laptop asleep, Tailscale off, or the setup did not end with READY |
| `attach failed` | a Windows program holds the device: step 4 above, then replug |
| `more than one is present` | unplug one of the two, or the one attached to this PC |
| console not offered | the agent does not run, or the console is in MTP mode |
| attached, but commands time out | slow connection: `tailscale ping <laptop>`; "via DERP" is a relay. Same Wi-Fi or a direct connection helps. Measured with 50 ms: 1.7 MB/s |

## Undo
PC: `systemctl --user stop nxdl-remote-usb; scripts/remote_usb/remote_usb.py detach`. Laptop, in PowerShell:
`powershell -ExecutionPolicy Bypass -File $env:TEMP\laptop_setup.ps1 -Undo`. It takes back only what the script did.

## Second way
If USB sharing fails, `-Ssh "<public key>"` in the setup line also installs an SSH server that only this PC reaches, with that key only. **It gives the PC
administrator rights on the laptop.** Then: `ssh -L 5038:127.0.0.1:5037 USER@LAPTOP` and `adb -H 127.0.0.1 -P 5038 devices` for the phone;
`ssh -L 28280:CONSOLE:28280 USER@LAPTOP` and `spike.py --tcp 127.0.0.1` for the console (agent started with Y). Not tried yet.
