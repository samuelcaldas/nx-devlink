# Spec: devices attached to another computer

Status: approved 2026-12-31 by the session after a Codex review (15 findings, [answers](plan.md#review)), under the owner's standing rule. PC side and
laptop script built and tested without the laptop; the criteria marked (L) wait for it. [Plan](plan.md) · [Specs](../README.md)

## Problem
The console and the test phone are sometimes attached by USB to a Windows laptop, while the sessions, the build tools and `adb` run on the
Linux PC. Both computers are in one Tailscale network. The tests must go on without a person at the laptop.

## Requirements
1. After one setup on the laptop, the PC uses the console (`spike.py --usb`) and the phone (`adb`) as if they were attached to it. The tools of
   the ports need no change.
2. The PC attaches only models on an allowlist (USB vendor and product id), so keyboards, disks and cameras of the laptop are not taken. An id names
   a model, not one device: when two of a model are present, or one is attached to this PC already, none is attached and the log says so.
3. A device that disappears (replug, restart of the agent, lost VPN) is attached again by itself within 30 seconds after it is awake, runs the
   expected mode and the laptop answers. Nothing here wakes a sleeping console or starts its agent.
4. Only this PC, through the VPN interface of the laptop, can reach the shared devices. The laptop script stops before it shares anything when the
   port is open for others or the Windows Firewall is off.
5. The setup on the laptop is one script with a clear summary, safe to run twice, and an undo that takes back
   only what the script did (it keeps a journal).
6. A second way exists for the case that USB sharing fails: remote commands on the laptop (SSH), which also allow repairs from the PC.
7. No address, computer name, serial number or key is stored in Git.

## Acceptance criteria
- On the PC alone, with a virtual USB device shared over the loopback address: attach, use, loss, automatic attach again, detach.
- A device that is not on the allowlist is listed but not attached.
- The laptop script passes a syntax check and a dry run that prints every change without making it.
- (L) `spike.py --usb status` and a valid screenshot work; the phone is `device` in `adb devices` and runs a shell command; a 100 MB copy arrives with
  the right checksum, at 2 MB/s or more on a direct connection; three replugs, one into another port, come back within 30 seconds.
- (L) From a third computer in the same local network TCP 3240 of the laptop is closed.
- After undo: nothing of this feature is left on the laptop, and what was there before still is (simulated; (L) for real).

## Edge cases
Laptop asleep or offline; VPN through a relay (slow, about 50 ms); device used by a Windows program at the moment of the attach; the console in
MTP mode (another product id: not attached); two devices with the same id; the phone asks again whether it trusts the computer; the PC restarts.

## Out of scope
Sharing with more than one PC; other operating systems on the laptop; pictures from the devices' screens beyond the existing tools; an agent chat as
transport (it carries text, not USB; a Claude session on the laptop stays a manual fallback).

## Security
USB/IP has no login and no encryption: the VPN encrypts, and the laptop's firewall allows only the PC's VPN address. The SSH fallback is off by
default, uses a key made for this purpose, and that key can only tunnel connections (no commands, no files). The tunnel also reaches the local network of the laptop.
