# Devices attached to another computer

The console and the test phone hang on a Windows laptop; this PC uses them through Tailscale as if they were attached here (USB/IP).
[Spec](specs/remote-devices/spec.md) · [Decision](adr/0005-remote-usb.md) · [Index](README.md)

## At the laptop, once (about 5 minutes)
1. Tailscale is connected, in the same network as the PC.
2. On the PC: `scripts/remote_usb/remote_usb.py setup-command --tunnel` (without `--tunnel`: USB only, no way to send large files to the card). Copy the line into PowerShell on the laptop. Windows asks for administrator rights.
   To see first what it would change, add `-DryRun`.
3. It installs usbipd-win, closes the installer's opening for the local network, opens TCP 3240 only for the PC, and allows two USB models: the console
   with the agent, and the phone. The last line names the laptop and the user.
4. Close programs that hold the devices: Android Studio, `adb` (`adb kill-server` on the laptop), phone or console file managers.

## At the devices, each time
1. Laptop: plugged in, lid open. When the PC may log in by SSH, `scripts/remote_usb/laptop_awake.ps1` keeps it awake without changing a setting (usage in its
   header); otherwise turn sleep off while the tests run.
2. Console: cable to the laptop, open the nx-devlink launcher, press X (USB) or Y (USB and network), then open sphaira.
3. Phone: cable, unlock the screen. It may ask again whether it trusts this computer: allow it.

## On the PC
```
export NXDL_USB_HOST=<name of the laptop>
systemd-run --user --unit=nxdl-remote-usb -p Restart=always -E NXDL_USB_HOST="$NXDL_USB_HOST" "$PWD/scripts/remote_usb/remote_usb.py" watch
scripts/remote_usb/remote_usb.py status
```
Then everything works as usual: `spike.py --usb`, `adb`, the [keeper](keep-awake.md) (start it again; it does not survive a restart of the PC).

### Files for the console's card
- One `.nro` of a registered port: `spike.py --usb push` goes over USB.
- Everything else goes to sphaira's FTP, through a tunnel over the laptop. Laptop and console must be in the same local network:
```
ssh -N -D 127.0.0.1:1080 -i ~/.ssh/nxdl_laptop -o IdentitiesOnly=yes USER@$NXDL_USB_HOST &
ALL_PROXY=socks5h://127.0.0.1:1080 curl --speed-limit 1 --speed-time 120 -T FILE "ftp://<console address>:5000/PATH"
```
  `sphaira_ftp.py` does not use the tunnel; use `curl`, read the file back and compare. The laptop's key allows tunnels only: no commands, no files. A tunnel
  reaches what the laptop reaches, its local network included.
- Without the tunnel: sphaira's MTP mode and the Windows Explorer, by the person at the laptop.

## Faults
| Sign | Do |
|---|---|
| `no answer` | laptop asleep, Tailscale off, or the setup did not end with READY |
| `adb push` hangs | phone attached over USB/IP: see [phones](#phones-use-the-laptops-adb) |
| `attach failed` | a Windows program holds the device: step 4 above, then replug |
| `more than one is present` | unplug one of the two, or the one attached to this PC |
| console not offered | the agent does not run, or the console is in MTP mode |
| attached, but commands time out | slow connection: `tailscale ping <laptop>`; "via DERP" is a relay. Same Wi-Fi or a direct connection helps. Measured with 50 ms: 1.7 MB/s |

## Undo
PC: `systemctl --user stop nxdl-remote-usb; scripts/remote_usb/remote_usb.py detach`. Laptop, in PowerShell:
`powershell -ExecutionPolicy Bypass -File $env:TEMP\laptop_setup.ps1 -Undo`. It takes back only what the script did.

## Phones: use the laptop's adb
Over USB/IP `adb devices` and short commands work, but a 20 MB `adb push` stalled and dropped the phone (Moto G30, 50 ms). Leave phones on the laptop
and use its adb server through SSH:
```
ssh -L 127.0.0.1:5038:127.0.0.1:5037 USER@$NXDL_USB_HOST 'adb nodaemon server'      # as a user service; give adb's full path if needed
ANDROID_ADB_SERVER_PORT=5038 adb devices
```
The phone asks once to trust the laptop. Measured: 40 MB in 3.4 s, same checksum. Start `remote_usb.py watch` with `--allow FILE`, a list that holds only
the console, or the PC takes the phone away from the laptop. This needs a login on the laptop that may run commands, not the tunnel key.
For a console over the network (agent started with Y): `-L 28280:CONSOLE:28280` and `spike.py --tcp 127.0.0.1`. Not tried yet.
