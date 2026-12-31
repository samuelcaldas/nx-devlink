# Spec: plugin for agents

Status: approved 2026-12-31 by the session after a Codex review (15 findings, [answers](plan.md#review)), under the owner's standing rule. [Plan](plan.md) · [Specs](../README.md)

## Problem
Agents that test projects must know queues, tunnels, proxies, adb ports, USB locks, safe folders and a dozen rules. They make mistakes with real devices: a write
after a refused turn, an old address, a proxy set for the whole shell. The owner asked for a plugin with skills and MCP servers.

## Requirements
1. **One plugin** for Claude Code, installed from this repository, with one MCP server and skills. The server also works in other MCP clients (Codex).
2. **An agent names a device and an action**, never an address, port, serial number, proxy or token. Those come from one private configuration file.
3. **Tools**: list devices with queue and connection; take, end and join a turn; picture; input (buttons and sticks for consoles; tap, swipe, key, text for
   phones); list, send and fetch files; for phones install, start, stop, log, reason of the last ends; device facts, only those that the device reports (console: firmware, memory, application; phone: version, temperature, free space, app in front).
4. **The server enforces the turn**: every action that changes a device, or shows its screen, needs the turn of the calling session on that device.
   Listing devices and queues never does, and asks no device.
   The session is known from the project folder in which the server starts; a tool call cannot name another one.
5. **The server enforces the safety rules for its own commands**: writes only for a project that the session owns, and only to names that the private configuration
   lists for that project (programs and game data, never saves or settings); no delete, uninstall, clearing of app data, settings or restart. Every write is compared
   by checksum. A console program goes through the agent, which checks it before the swap and keeps the old one. A game-data file on a console cannot be
   replaced in one step: a broken copy is marked, and the mark stays until the file has been sent completely.
   **Residual risk**: buttons and taps can do anything a person can do on the screen. The tools return a picture after each input; the skill demands one before a confirmation.
6. **Long copies** do not block the client: they run as jobs. The call returns a job number; another tool shows its progress and result,
   also after the client was started again. A job belongs to one turn, holds the device until it ends, and the turn cannot be given back before.
7. **Every action is written to a log** with time, session, device, action and result, without secrets.
8. **Honest errors**: what failed, what was not done, what to do next. Nothing is reported as done that was not checked.
9. The skills are short: when to use the tools, the order of a test, what to do when a device is away. No facts that the server can tell itself.

## Out of scope
Starting the agent on a console (a person must), waking a sleeping console, publishing builds, decisions that belong to the owner, builds.

## Edge cases
Device away or asleep, laptop away, two calls at once on one device, turn lost during a copy, card full, same name twice, big files, file names with spaces or
`..`, session name missing, configuration missing, phone unauthorised, game in front while FTP is needed.

## Acceptance
| Id | Check |
|---|---|
| A1 | `claude plugin validate` passes; the plugin installs from the repository; its server starts and lists the tools |
| A2 | Without the turn, picture, input and writes are refused and the device receives nothing (fake devices) |
| A3 | Paths with `..`, other projects' folders, unlisted names, sources outside the build folders and links out of them are refused; no tool sends a command that deletes, uninstalls or clears |
| A4 | A copy that breaks or arrives changed is reported as failed; an earlier console program and an earlier phone file are still there; a broken console data file is marked |
| A5 | No configured address, serial number or token appears in a tool's text, in the journal or in Git. Pictures may show an address; they stay in the private outputs folder |
| A6 | On the real devices: list, turn, picture, input on the console; picture, tap, install, start, log on a phone; one file sent and compared on each |
| A7 | An agent that knows only the plugin takes a picture of a named device and ends its turn, without reading other documents (start: free queue, session known, device awake) |
