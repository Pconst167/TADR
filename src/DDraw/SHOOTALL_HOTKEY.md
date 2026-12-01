# ShootAll shortcut

Press **F10** during a game to toggle TA's existing `+shootall` command. A local
`ShootAll: ON` / `ShootAll: OFF` notice shows the resulting setting. Holding F10
does not toggle repeatedly. The shortcut also works while viewing the megamap.

The shortcut is inactive in chat, options, whiteboard text entry, replays and
spectator mode. Ctrl, Shift and Alt combinations retain their normal behavior.
It uses TA's command handler and does not send a chat message or new packet.

Modders select `SHOOTALL_HOTKEY_ENABLE` in their `config_*.h` header. The default
is `1` for Escalation and `0` for every other profile. Existing features remain
independently selectable.

An enabled build reads optional `ShootAllKey` under `[Preferences]` in its INI.
The value is a Windows virtual-key code in decimal: `121` is F10, and `0`
disables the shortcut. Invalid codes fall back to F10. Changes take effect after
restarting TA; select a key that is free in the mod and operating system.
