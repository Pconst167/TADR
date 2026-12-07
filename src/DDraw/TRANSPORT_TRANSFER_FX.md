# Blue transport group light

The matching Escalation scripts start one blue cylinder effect for a complete
loading or unloading group. The bright additive blue light reaches the native loading-circle plane and narrows over three
seconds (90 simulation ticks); the scripts transfer cargo only after that wait.
Aircraft altitude and the existing ferry controls, capacities and transfer ranges
remain unchanged.

This is a prototype consisting of a DLL and four matching unit-script overrides:
ARM Atlas/CORE Valkyrie and ARM Sky Crane/CORE Emissary. The script package and its
reproducible patcher are separate mod assets; installing the DLL alone does not add
the delay or signal the light.

`TRANSPORT_TRANSFER_FX_ENABLE` explicitly enables the DLL component in Escalation
and disables it in all six other profiles. The DLL consumes visual-only COB SET
property `0x5458`: 1 starts loading, 2 starts unloading, 0 stops the effect. The
installed recorder's older extension API is sufficient; no unsupported height,
raw-health or order getters are required.

The checked native setter splice at `0x480B20` accepts only the private property.
Every other SET keeps its original native behavior. It neither changes cargo nor
issues orders. The matching scripts own the simulation delay and transfer logic.

For this first test the light is drawn for locally controlled transports on the
battlefield. It follows the aircraft, uses game ticks and the existing 8-bit
palette, clips to the map, and adds no cursor, window or network traffic. The
megamap and remote players' visual effects are outside this prototype.

Validation includes native setter ABI and fallback checks, portable raster
clipping/animation checks, independent execution of the actual patched COB
callers, and Windows builds with the feature enabled and disabled. Gameplay and
multiplayer still need testing.

The initial light footprint matches the native a2 mesh exactly: radius 100 for
Atlas/Valkyrie and 150 for Sky Crane/Emissary. TA projects ground X/depth circles
as round; only altitude is halved. The native ring is 100 world units below the
aircraft, and the light uses that same moving plane. A bounded soft halo surrounds
the footprint, with a blue-white core, pulsing light and a final gathering flash.
