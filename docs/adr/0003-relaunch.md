# 0003 Starting and restarting the game

**Status:** proposed, 2026-12-30. Spikes S1 and S2 confirm or change it.

**Context.** A game needs the memory of an application, not of an applet. After it ends, the console must be ready for
the next run. Some ports must end with `svcExitProcess`, and any port can crash or hang.

**Decision.**
- *Start:* a launcher NRO runs inside an application title (a forwarder) and chains the game with `envSetNextLoad`.
- *Clean end:* the game chains the launcher, or asks the system to open the same title again with
  `appletRequestLaunchApplication(0)`. Only an application or library applet may make that request, so not the agent.
- *Crash or hang:* the agent ends the process if needed and reopens the title. Candidates, in test order:
  `pmshellLaunchProgram` (may start a process without a screen, because the applet manager does not know it), then a
  virtual controller that presses the buttons on the HOME menu.

**Consequences.** The virtual controller depends on the screen: crash message, user selection, cursor position and
sleep. If neither candidate works, a person must reopen the launcher after a crash and the PC tool says so.
