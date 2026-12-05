# Queue production before a factory is finished

Select an owned factory while it is being built, then use its normal build
menu to queue units. The menu's ordinary quantities, Shift clicks, removals,
and Stop remain available. Production begins after the factory completes.
Both factions' factories use their existing menus and artwork; there is no
additional overlay or new key to learn. Normal-map and megamap click/rectangle
selection, selection counts and deselection include eligible unfinished labs.

When lab cycles are also compiled in, **Cycle On / Cycle Off** and **C** work
before completion. The setting survives construction finishing. Cycle refills
remain restricted to a completed factory's successful production completions.
This feature also compiles independently with lab cycling disabled.

`FACTORY_PREQUEUE_ENABLE` is explicitly defined in all seven mod headers.
Escalation enables it; the other six profiles disable it. A zero removes its
engine hooks and leaves the original selection and menu behavior in place.
Only a live, owned, stationary factory with a build menu is eligible. Mobile
constructors, other unfinished buildings, allied/enemy units and replay
playback retain the existing restrictions. Newly placed zero-health frames
become eligible after construction has actually begun.

## Native behavior

Six checked selection/menu gates allow an unfinished factory through TA's
normal cursor, click, rectangle, selection-retention and build-menu paths:
`0x48D34E`, `0x48C85E`, `0x48C4C7`, `0x48C9D2`, `0x48AE31`, and `0x41AD02`.
Preflight verifies the exact original branches, preceding remaining-build
comparisons and zero constants before installing any hook. Native ownership,
transfer-cooldown and transport guards stay in place. Hook installation fails
closed on incompatible code. Shutdown removes the hooks in reverse order.
The per-unit tick gate at `0x48AE31` keeps the selected flag set across ticks;
the native build-card handler at `0x41ABE5` otherwise rejects clicks even when
the cached factory menu remains visible.
The predicate inspects the remaining-build fraction as integer IEEE-754 bits,
so selection callbacks do not disturb the native x87 comparison state.

The feature does not write health, remaining construction, unit definitions,
production queues or script/wake fields. The native menu handler at `0x41AA00`
uses `AdjustBuildCount` at `0x43B0B0`, which appends ordinary production orders
behind the factory's existing **GetBuilt** order. Its native handler at
`0x402DA0` waits for construction to finish. `FinishConstruction` clears the
remaining fraction, and the native dispatcher removes GetBuilt before
executing the queued production. Normal quantity edits and Stop retain the
protected GetBuilt order. Queue prepending continues to reject unfinished
units; no full queue clear is introduced.

Existing DDraw and Recorder hook sites were checked. Recorder's build-menu
hooks at `0x41AB5D` and `0x41B7A4` and the lab-cycle completion/initializer
hooks at `0x402B3C` and `0x485A40` are separate. The changes introduce no new
packets or recording format. Native factory queues belong to the owning
client; later production sends ordinary creation/completion effects to peers.

## Validation limits

Adapter tests cover read-only eligibility, branch continuations, failed hook
preflight/installation, disabled builds, and cycle state surviving the
construction boundary without premature refill. Windows builds cover the
compile-time feature combinations and retain Windows 7 import compatibility.
Adapter tests use mocked native bridges. The separate Win32 native fixture
`test/factory_prequeue_native_test.py` executes the reviewed per-tick
selection and build-card checks through the real hook framework. Test-only
address relocation avoids Windows mappings at TA's retail addresses. It
reproduces the missing-tick-hook failure, verifies selection/card acceptance
after the fix, and checks fallback guards, registers, stack balance and
unchanged construction fields. It does not run TA. Actual selection, queue
persistence, construction timing, factory scripts and mixed-version
multiplayer still need in-game confirmation. The separate intermittent lab-cycle stall remains under
investigation; this feature does not claim to fix it.
