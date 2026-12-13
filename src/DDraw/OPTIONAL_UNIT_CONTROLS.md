# Optional unit controls

These three input features have independent compile-time switches. Each mod
selects every switch explicitly in its own `config_*.h`; `OptionalUnitControls.h`
only validates those values and the shared `TA_HOOK_ENABLE=1` dependency.

| Define | Feature | Behavior when excluded |
| --- | --- | --- |
| `DRAWN_MOVE_FORMATIONS_ENABLE` | Alt-drag movement formations on the battlefield and megamap; Shift+Alt queues them | Original movement and selection controls |
| `MEX_UPGRADE_ENABLE` | Extractor upgrades with nanoframe previews, footprint clearance and Shift queue/cancel | Original extractor click behavior and cursors |
| `GRID_BUILDING_ENABLE` | Hold the configured Autoclick Key to place grids; add Alt for arbitrary-angle rows; wheel adjusts spacing | Original row building and spacing controls |

## Mod selection

Escalation enables all three switches. ProTA, OTA, TA:Zero, BTA, Mayhem and
Twilight set all three to zero. Modders change these values in their profile
headers, then rebuild that profile. There are no inferred defaults or MSBuild
feature-property overrides. A disabled feature cannot be enabled through an
INI preference.

For example, compile the Escalation profile after editing its header:

```bat
msbuild src\DDraw\ddraw.vcxproj /p:Configuration=ReleasePublic /p:Platform=Win32 /p:TDRAW_CONFIG=TDRAW_CONFIG_ESCALATION
```

## Player controls

Hold Alt and draw with the usual movement mouse button to place selected mobile
units along a line or curve. Green squares preview the individual destinations.
Shift+Alt appends formations; Alt alone replaces current movement orders.
Ordinary Shift selection and queued movement retain their original controls.
This feature does not draw temporary movement lines or arrows after an order.

Hover an owned extractor with a compatible constructor to activate the new
extractor's nanoframe and footprint. Move the pointer around the nearby extractor
area to choose an exact snapped position, then click once to issue it. The
preview follows the pointer instead of moving itself to a centered/free site. The
highest stronger tier in the constructor's actual human build menu is used,
including direct T1 → T3 upgrades. ARM and CORE land/underwater families are
supported. A gifted or captured constructor uses its own unit definition's
faction, so a CORE constructor upgrades an ARM extractor into a CORE extractor,
and vice versa. Vehicle, kbot, air, hover and naval constructors are eligible
when their menus contain the replacement; the owner's faction and separate AI
construction list do not decide what it can build.

The footprint under the pointer is the footprint that will be built. It may
cover only part of an old extractor or several closely packed extractors on a
large metal patch. This allows separate, non-overlapping replacement positions
around the same patch. While the preview overlaps an eligible owned extractor,
it stays active when the pointer leaves that extractor's visible model; moving
away from the extractor area restores normal controls.

Alternatively, select the replacement extractor in the native build menu and
place it over lower-tier extractors. This also works for each building in a
grid or Alt row: occupied slots queue reclaiming the old extractors before
building, and empty slots retain ordinary construction. The selected building
type and exact footprint are preserved. Equal or stronger extractors prevent
placement rather than being reclaimed for a downgrade.
With grid building enabled, extractor grids take priority over rings around
existing buildings. Alt still selects a freeform row.

Only owned, reclaimable stationary buildings intersecting the chosen footprint
are cleared. No building outside that footprint is reclaimed just because it
originally activated the preview. Clearance runs first, then the anchor
extractor, then the new build. Owned mobile units can move aside through the
existing construction behavior and are never reclaimed. Enemy/allied units,
invalid terrain, slope and water-depth failures still prevent placement. A green
footprint means the plan is possible; a red footprint means it is not.
The stock pointer is retained, without custom arrow/X icons. Nanoframe styling
uses the existing NanoframePreview preference; disabling models still leaves
the footprint visible.

Shift adds an upgrade or removes its remaining queued clearance/reclaim/build
group. Clicking without Shift replaces previous orders. Native reclaim/build
orders and refund rules perform all work; no unit definitions or resource
amounts are changed. With queue prepending enabled, Ctrl+Shift uses its prepend
behavior instead of Shift queue/cancel.
After loading a saved game, use Stop to cancel a restored clearance group;
its native orders do not retain the local grouping metadata. Ordinary two-order
upgrades and groups queued during the current match retain Shift cancellation.

Hold the configured Autoclick Key and click–move–click to place a filled grid.
Dragging and releasing the mouse also commits it. Both gestures work on the
battlefield and megamap. Wheel input changes spacing. Add Alt for the original
row tool, including diagonals and its row optimizer; pressing or releasing Alt
during a preview changes the planned shape. The first click sets the first
build site. The grid follows the drag across the first horizontal row and
reverses direction on each subsequent row. The native engine
still decides building legality, reachability and pathfinding.

An included formation feature can be disabled locally with
`DrawnMoveFormations=FALSE` under `[Preferences]` in the active mod INI.
Extractor upgrades similarly honor `MexUpgrade=FALSE`. Restart TA after changing
those preferences.

## Validation

Portable geometry and production-adapter tests cover formation input and
previews, grid gesture ownership, row/grid queue ordering, wheel spacing,
diagonal fallback, constructor menu lookup, extractor tiers and footprint
placement. Disabled variants check that native input remains available.
The shared configuration checks cover every mod and independent feature mix;
Windows builds verify enabled and excluded modules and Windows 7 imports.

Actual in-game testing remains necessary for terrain/pathfinding, both mouse
interfaces and maps, restarting matches, multiplayer and replay behavior.
A successful automated test or build does not establish those properties.
