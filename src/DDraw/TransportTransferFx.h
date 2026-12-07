#pragma once

struct TAdynmemStruct;

// The COB signal is deliberately separate from recorder extension IDs. This
// module implements it even when the installed recorder only supports its
// older getter API. It never changes unit positions, cargo or orders.
namespace TransportTransferFx
{
    constexpr unsigned kCobProperty = 0x5458u;
    constexpr int kDurationTicks = 90;
    // SET kCobProperty: 1 starts loading, 2 starts unloading, 0 stops.
    // Presentation uses additive blue/white bloom inside native 100/150-unit
    // circular footprints, followed by a gathering flash during the last 9 ticks.

    void Install();
    void Shutdown();
    // Draw into the existing locked 8-bit battlefield buffer. The caller owns
    // the surface lock; the module creates no windows, surfaces or network data.
    void Render(char* pixels, int width, int height, int pitch, const TAdynmemStruct& ta);
}
