# ShootAll shortcut

Press **Alt + P** during a game to toggle TA's existing `+shootall` command. A
local `ShootAll: ON` / `ShootAll: OFF` notice shows the resulting setting.
Holding the keys does not toggle repeatedly. The shortcut also works while
viewing the megamap.

Plain **P** retains Patrol, and **F10** retains its existing Escalation function.
The shortcut is inactive in chat, options, whiteboard text entry, replays and
spectator mode. Adding Ctrl or Shift does not activate this shortcut.
It uses TA's command handler and does not send a chat message or new packet.

Modders select `SHOOTALL_HOTKEY_ENABLE` in their `config_*.h` header. The default
is `1` for Escalation and `0` for every other profile. Existing features remain
independently selectable.

An enabled build reads optional `ShootAllKey` under `[Preferences]` in its INI.
The value is a Windows virtual-key code in decimal: `80` is P, and `0` disables
the shortcut. Alt remains the required modifier. Invalid codes fall back to P.
Changes take effect after restarting TA; select an Alt combination that is free
in the mod and operating system.
