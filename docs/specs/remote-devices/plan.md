# Plan: devices attached to another computer

[Spec](spec.md)

## Design
| Part | File | Does |
|---|---|---|
| Laptop | `scripts/remote_usb/laptop_setup.ps1` | installs usbipd-win, one AutoBind policy per allowed id, firewall rule limited to the PC's VPN address, optional SSH, `-DryRun`, `-Undo` |
| PC | `scripts/remote_usb/remote_usb.py` | `status`, `attach`, `watch`, `detach`; reads the allowlist; runs `usbip` as root through `ssh root@localhost` |
| Allowlist | `scripts/remote_usb/allowed_devices.txt` | `VID:PID name`, one per line; public ids only |
| Test | `scripts/check_remote_usb.py` | parser and decisions with recorded output; `--virtual` runs the loopback test with a virtual device |
| Guide | `docs/remote-devices.md` | steps for the person at the laptop, faults, undo |

Environment of the PC: `NXDL_USB_HOST` (VPN name or address of the laptop).

## Decisions
- **USB/IP first**: both devices keep their normal tools; one mechanism instead of one per device. Decision record: [ADR 0005](../../adr/0005-remote-usb.md).
- **Policies by hardware id**, not `bind` by port: they hold on every USB port and after a replug.
- **`watch` is a loop** that compares the remote list with the attached ports every 5 seconds and attaches what is missing. USB/IP has no event for it.
- **Dead connections**: the kernel drops a port when the other side closes. After 6 rounds without an answer the PC gives its side up and attaches
  again later. usbipd-win goes on offering a device in use (seen on Windows Server 2019), so an offer says nothing about our connection.
- **Never `bind --force`** and no program of the laptop is ended: a device held by a Windows program is reported.
- **Fallback**: SSH to the laptop, then `adb` through a tunnel, and the agent over the network (mode Y) through a tunnel to the console.

## Tasks
1. Parser and allowlist with tests. 2. `attach`, `detach`, `status`, `watch`. 3. Loopback test with a virtual device. 4. Laptop script, dry run, undo, test with
simulated Windows commands (`scripts/check_laptop_setup.ps1`). 5. Guide, index, `CLAUDE.md`. Done 2026-12-31.
6. With the laptop: the acceptance criteria marked (L).

## Results, 2026-12-31
Windows Server 2019 virtual machine on this PC, usbipd-win 5.3.0, two emulated USB devices (serial, disk), no Tailscale (`-Interface`):
- Setup from the signed package, firewall rule, policies and undo work; the installer's rule was closed and restored, the program is gone after undo.
- Serial data arrives; 120 MB from the disk with the right checksum at 58 MB/s.
- Unplugged and plugged into another port: attached again by itself within seconds. Sudden loss of the connection: back 7 seconds after its return.
- With 50 ms of added delay (like a relayed VPN): 1.7 MB/s, and an attach takes up to 7 seconds. A package of 1 GB would need about 10 minutes.

- Tunnel for sphaira's FTP: with the limits that the script writes (`restrict,port-forwarding,command="exit"`) the key ran no command and opened no
  sftp; 60 MB went through `curl` and a SOCKS tunnel to a test FTP server and back, identical.

- With the real laptop (Windows 11, winget, Tailscale, direct connection of 50 ms): setup in one run; console and phone attached by themselves;
  `spike.py --usb status` works, a screenshot takes 0.6 s; echo 0.27 MB/s each way. sphaira's FTP through the laptop's own SSH server: about 3 MB/s.

Not proved: writing to the real card, replugs, a third computer that is refused, undo on the laptop, the installation of the Windows SSH server by the
script, two consoles with the agent at the same time (one USB id for both: only one is attached; use the network mode for the second).

## Review
Codex, 2026-12-31, 3 blockers, 10 important, 2 minor. Taken over: 1 and 2 (installer's rule closed first, own rule only for the PC on the Tailscale
interface, check before sharing), 3 (SSH off by default, key only, tunnels only, refused when a server exists), 4 to 9, 11, 13 to 15.
- 2, in part: rules of the tailnet itself are not changed; they belong to the owner.
- 10, in part: speed and time limits are measured with the laptop first; `spike.py` keeps its limits until numbers ask for a change.
- 12, not taken: `ssh root@localhost` is the owner's way to root on this PC. Names, bus ids and ports are checked and quoted.
