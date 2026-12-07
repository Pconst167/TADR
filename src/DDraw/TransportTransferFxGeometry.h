#pragma once

#include "AlliedCursorGeometry.h"
#include <cmath>
#include <cstdint>

// Portable, bounded indexed-color rasterizer. It has no dependency on the
// allied-cursor feature switch, input sampling or its network transport.
namespace TransportTransferFxGeometry
{
    constexpr int kDurationTicks = 90;
    struct Beam
    {
        int x, topY, groundY, radius, ticks;
    };

    inline int Radius(const Beam& beam)
    {
        if (beam.ticks < 0 || beam.ticks >= kDurationTicks || beam.radius <= 0 || beam.radius > 512)
            return 0;
        // The first third extends the full group-width column to the ground;
        // the remaining two thirds gather it into the narrow transfer core.
        if (beam.ticks < 30) return beam.radius;
        const int end = beam.radius < 14 ? beam.radius : 14;
        const std::int64_t t = beam.ticks - 30, duration = kDurationTicks - 31;
        const std::int64_t smooth = t * t * (3 * duration - 2 * t);
        return beam.radius - static_cast<int>((beam.radius - end) * smooth / (duration * duration * duration));
    }

    inline void Cylinder(const AlliedCursorGeometry::Surface& surface, const Beam& beam,
        const AlliedCursorGeometry::BlendTable& blends)
    {
        namespace G = AlliedCursorGeometry;
        if (!G::Valid(surface)) return;
        const int radius = Radius(beam);
        if (!radius || beam.groundY < beam.topY
            || static_cast<std::int64_t>(beam.groundY) - beam.topY > 4096) return;
        const auto clip = SmallMapViewport::Intersect(surface.clip, {0, 0, surface.width, surface.height});
        if (SmallMapViewport::Empty(clip)) return;
        const int frontTick = beam.ticks < 30 ? beam.ticks : 30;
        const int groundY = beam.topY + (beam.groundY - beam.topY) * frontTick / 30;
        const int cap = radius / 3 + 2;
        const int left = SmallMapViewport::Bounded(static_cast<std::int64_t>(beam.x) - radius, clip.left, clip.right);
        const int right = SmallMapViewport::Bounded(static_cast<std::int64_t>(beam.x) + radius + 1, clip.left, clip.right);
        const int top = SmallMapViewport::Bounded(static_cast<std::int64_t>(beam.topY) - cap, clip.top, clip.bottom);
        const int bottom = SmallMapViewport::Bounded(static_cast<std::int64_t>(groundY) + cap + 1, clip.top, clip.bottom);
        const int sweep = beam.topY + (groundY - beam.topY) * (beam.ticks % 30) / 29;
        const std::int64_t radiusSquared = static_cast<std::int64_t>(radius) * radius;
        for (int x = left; x < right; ++x)
        {
            const auto dx = static_cast<std::int64_t>(x) - beam.x;
            const auto inside = radiusSquared - dx * dx;
            if (inside < 0) continue;
            const int capAtX = static_cast<int>(cap * std::sqrt(static_cast<double>(inside) / radiusSquared));
            for (int y = top; y < bottom; ++y)
            {
                if (!G::Writable(surface, x, y)
                    || static_cast<std::int64_t>(y) < static_cast<std::int64_t>(beam.topY) - capAtX
                    || static_cast<std::int64_t>(y) > static_cast<std::int64_t>(groundY) + capAtX) continue;
                const int edge = radius - static_cast<int>(dx < 0 ? -dx : dx);
                int alpha = edge < 3 ? 5 : 2;
                // Two luminous elliptical rims describe the cylinder, while a
                // descending light front and sparse filaments keep its body soft.
                const auto upper = static_cast<std::int64_t>(y) - beam.topY;
                const auto lower = static_cast<std::int64_t>(y) - groundY;
                const auto upperAbs = upper < 0 ? -upper : upper;
                const auto lowerAbs = lower < 0 ? -lower : lower;
                if ((upperAbs <= capAtX && upperAbs + 2 >= capAtX)
                    || (lowerAbs <= capAtX && lowerAbs + 2 >= capAtX)) alpha = 7;
                if (y >= sweep - 2 && y <= sweep + 2) alpha += 2;
                if ((x - left + beam.ticks / 3) % 19 < 2) ++alpha;
                if (alpha > 8) alpha = 8;
                auto& pixel = surface.pixels[static_cast<std::size_t>(y) * surface.pitch + x];
                pixel = blends[alpha][pixel];
            }
        }
    }
}
