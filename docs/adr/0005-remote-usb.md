# ADR 0005: USB/IP for devices attached to another computer

Status: accepted (2026-12-31) · [Spec](../specs/remote-devices/spec.md)

**Context.** The console and the phone may hang on a Windows laptop in the same VPN, while all tools run on the Linux PC.

**Decision.** The laptop shares the two devices with usbipd-win; the PC attaches them with the kernel's USB/IP client.

**Alternatives.**
- An agent (Claude) on the laptop: needs copies of the tools, the token and the builds there, and a second set of drivers. Kept as a manual fallback.
- SSH or remote PowerShell alone: good for commands, but the console needs a libusb driver and Python on Windows. Kept as the fallback and for repairs.
- A chat between agents: carries text, not USB.
- `adb` over the network and the agent over TCP: two different mechanisms, and TCP needs a person at the console for the start.

**Consequences.** Every byte crosses the VPN: a relayed connection is slow for large copies. USB/IP has no login, so the laptop's firewall must allow only
the PC. usbipd-win installs drivers on the laptop; the undo removes the sharing, and the uninstall removes the drivers.
