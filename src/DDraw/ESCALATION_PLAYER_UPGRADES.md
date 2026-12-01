# Escalation player upgrades

Each feature is selected independently in the mod's `config_*.h` before
compiling. Escalation sets the following seven switches to `1`. ProTA and
the other five profiles explicitly set all seven to `0`.

| Define | Player behavior |
| --- | --- |
| `DRAWN_MOVE_FORMATIONS_ENABLE` | Hold Alt and draw a movement line or curve; Shift+Alt queues it. Green footprints preview destinations. |
| `MEX_UPGRADE_ENABLE` | Hover an owned extractor, position its nanoframe with the mouse, and click once. Highest buildable tier includes T1 → T3; own blocking buildings are cleared. |
| `GRID_BUILDING_ENABLE` | Hold the configured Autoclick Key and click–move–click, or drag and release, to place a filled grid. Wheel adjusts spacing; Alt restores arbitrary-angle rows. |
| `PREPEND_ORDERS_ENABLE` | Hold Ctrl+Shift while issuing an order to interrupt now and resume the previous queue afterward. Idle units accept a normal queued order. |
| `ALLIED_CURSORS_ENABLE` | Show compatible allies' cursor positions as smoothed, translucent spots with names on the battlefield and megamap. |
| `UNIT_STATS_PANEL_ENABLE` | Append unit statistics to TA's native bottom bar and always show the selected-unit count. |
| `LAB_BUILD_CYCLES_ENABLE` | Use the native Cycle Off/On factory button, or C, to repeat the production queue in order. |

Set any switch to `0` to exclude that feature, then rebuild the selected mod.
There are no MSBuild feature overrides or inferred per-mod defaults. The first
three input features require `TA_HOOK_ENABLE=1`; missing or invalid switches
are compile errors. The remaining features do not require those input features.

```bat
msbuild src\DDraw\ddraw.vcxproj /p:Configuration=ReleasePublic /p:Platform=Win32 /p:TDRAW_CONFIG=TDRAW_CONFIG_ESCALATION
```

Formations, grid placement and extractor interactions work on both the normal
map and megamap. Extractor upgrades cover ARM and CORE land/underwater
T1 → T2 → T3 and direct T1 → T3, using each constructor's actual build menu
and its own faction even after gifting/capture. A nanoframe and green/red
footprint preview the replacement. The nanoframe follows the pointer on the
normal build grid. Only the exact chosen footprint is checked and cleared, allowing partial overlap and multiple
extractor positions around large metal patches. Only the player's own blocking
buildings inside that footprint are reclaimed.
Selecting an extractor from the build menu also permits placement over owned
lower-tier extractors. Grid building and Alt rows use the same reclaim/build
sequence for each occupied slot and ordinary construction for empty slots.
These placements use the exact extractor type selected in the build menu.
Your mobile units can occupy the chosen footprint and move aside through the
normal construction behavior; they are never added to the reclaim queue.
Construction, movement, production and queued orders use TA's native commands.

Cursor sharing negotiates capability before sending the unchanged 65-byte
CHAT05 subpacket with reserved ID `0x61`. Each update uses a native unsequenced
packet and best-effort sending through TA's existing DirectPlay/recorder
interface, separately from the sequenced outbound game queue. Displayed movement
eases toward received positions over 70 milliseconds without extrapolation.
Drawing reuses the battlefield and megamap overlay passes; a cursor-only
megamap pass skips a busy surface instead of waiting. The recorder's synchronous
Send lock remains, and elimination of internet-game lag is not yet established.
Older peers need no update to continue playing. Existing packet sizes, meanings
and the recording format are unchanged.

The information panel only reads loaded definitions and visible native
selection/build-menu state; it preserves the original faction square, health
bar, order and resource display.

Feature details, hook locations, limitations and tests are documented in
[OPTIONAL_UNIT_CONTROLS.md](OPTIONAL_UNIT_CONTROLS.md),
[PREPEND_ORDERS.md](PREPEND_ORDERS.md), [ALLIED_CURSORS.md](ALLIED_CURSORS.md),
[UNIT_STATISTICS.md](UNIT_STATISTICS.md) and
[LAB_BUILD_CYCLES.md](LAB_BUILD_CYCLES.md).

Validation checks cover all 128 configuration combinations, production
adapters and portable calculations. Fork CI builds cover all seven profiles,
Escalation with everything excluded, each feature by itself, and all features
except cursors. Each resulting DLL is checked for its selected feature markers
and Windows 7 imports. The build workflow stays on the fork validation branch;
it is not part of the upstream patch.
