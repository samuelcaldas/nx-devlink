---
name: device-testing
description: Use when a build must be tested, installed, watched or measured on a real console (Nintendo Switch with the nx-devlink agent) or Android phone that several agent sessions share, or when somebody asks which devices are free, whose turn it is, or for a picture of a device.
---

# Testing on shared devices

Use the tools of the MCP server `devices`. Do not use `adb`, `curl`, `spike.py` or addresses by hand: the server knows how to reach each device, and refuses what
could harm it. Its texts say what to do next; follow them.

## Order
1. Prepare everything first: build, files, steps, what you want to learn. A device you hold keeps others waiting.
2. `devices`: see who tests what. Several devices may be yours at the same time.
3. `turn` with `start`. Not first? `turn` with `join`, then do other work.
4. `picture`. Know what is on the screen before you touch anything.
5. Test: `send_file` or `install_app`, then `job` until it is done; `press` or `touch`; `app` with `log`; `fetch_file` for logs of a console game.
6. Leave the device ready for the next one: game closed, console on the homebrew menu, no test arguments left behind.
7. `turn` with `done` and one line: what was tested, the build's hash, the result, what is not proved.

## Shortcut on the home menu of a console
Always make one for your game on each console where it has none: later tests start it in one step, without sphaira. The program's path must stay the same; new
builds then need no new shortcut, only a changed icon or name does.
0. **Look first if it exists, never make a second one**: go through all tiles of the home menu, also "all software" at its end. A tile that shows its icon and starts
   the game: done. sphaira numbers a shortcut by the program's path: another folder or file name makes a second tile, so keep the
   path. Do not make a shortcut again over an existing one either: seen once, the tile stayed broken (`docs/home-menu-icon.md` in the nx-devlink repository).
   Tell the owner, who deletes the old tile first; do not delete it yourself.
1. sphaira on the screen, select your game, X (options), go down to the entry for a forwarder shortcut. **Take a picture before A: "delete" is right beside it.**
2. HOME: the tile must show its icon and start the game. A loading icon that never ends: the shortcut is broken (`docs/home-menu-icon.md`
   in the nx-devlink repository).
3. Files (not programs) still need sphaira on the screen. No shortcut to it? Open a title with R held: the picture must show the title that the owner uses for this.

## Rules that the server cannot check
- **Look before you confirm.** Before A, OK or a tap on a button, read the latest picture. The menus hold the owner's games and saves. Never confirm a dialog that
  deletes, formats, updates the system, uninstalls or overwrites a save.
- Stay in your own game. Do not open the shop, settings, accounts or other people's apps.
- A console game must be closed before its files are replaced, and data files need sphaira on the screen.
- Report what you saw, with the picture's path. A copy is done when `job` says `done`, not when `send_file` returns.
- Speed on a warm phone is not the game's speed: note `battery_celsius` from `facts`, start at 35 or less.

## When something fails
| The tool says | Do |
|---|---|
| (a phone app closed by itself) | `app` with `ends` gives Android's reason and the memory; then `app` with `log` |
| does not hold the turn | `turn` start or join; nothing was sent |
| agent does not answer, 0 consoles, adb not found | wait a minute, try once more; then tell the owner which device is away and work on something else |
| INCOMPLETE FILES | send that file again before the game is opened |
| the APK is refused (signature, version) | stop and ask the owner; removing an app deletes its data |
| not on the list of files | the owner adds the name to the private configuration; do not look for a way around it |
| the connection broke during input | `picture` first; the last step may have arrived |
