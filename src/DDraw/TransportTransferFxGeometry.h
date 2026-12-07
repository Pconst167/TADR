#pragma once

#include "AlliedCursorGeometry.h"
#include <array>
#include <cstdint>
#include <limits>

// Portable, bounded indexed-color rasterizer. It has no dependency on the
// allied-cursor feature switch, input sampling or its network transport.
namespace TransportTransferFxGeometry
{
    constexpr int kDurationTicks = 90;
    struct Beam
    {
        int x, topY, groundY, radius, ticks;
    };

    using BloomTable = std::array<std::array<std::uint8_t, 256>, 32>;

    inline BloomTable MakeBloomTable(const AlliedCursorGeometry::Palette& palette)
    {
        BloomTable table = {};
        for (int background = 0; background < 256; ++background)
        {
            table[0][background] = static_cast<std::uint8_t>(background);
            const auto base = palette[background];
            int previous = background;
            for (int level = 1; level < 32; ++level)
            {
                const int blue = level < 16 ? level : 16;
                const int white = level > 16 ? level - 16 : 0;
                const int redTarget = base.red + blue * 20 / 16 + white * 235 / 15;
                const int greenTarget = base.green + blue * 110 / 16 + white * 145 / 15;
                const int blueTarget = base.blue + blue * 245 / 16 + white * 10 / 15;
                const int red = redTarget > 255 ? 255 : redTarget;
                const int green = greenTarget > 255 ? 255 : greenTarget;
                const int targetBlue = blueTarget > 255 ? 255 : blueTarget;
                const auto floor = palette[previous];
                const int minimumLight = floor.red * 3 + floor.green * 6 + floor.blue;
                int best = (std::numeric_limits<int>::max)(), chosen = previous;
                for (int index = 0; index < 256; ++index)
                {
                    const auto candidate = palette[index];
                    // Palette quantization must never turn additive light into
                    // a darker colour or remove blue added by a lower level.
                    if (candidate.blue < floor.blue
                        || candidate.red * 3 + candidate.green * 6 + candidate.blue < minimumLight) continue;
                    const int dr = candidate.red - red, dg = candidate.green - green,
                        db = candidate.blue - targetBlue;
                    const int distance = dr * dr + dg * dg + db * db;
                    if (distance < best) { best = distance; chosen = index; }
                }
                table[level][background] = static_cast<std::uint8_t>(chosen);
                previous = chosen;
            }
        }
        return table;
    }

    inline int BloomMargin(int radius)
    {
        const int margin = radius / 8 + 8;
        return margin < 24 ? margin : 24;
    }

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
        const BloomTable& bloom)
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
        // TA projects world X/depth without foreshortening; only altitude is
        // halved. The native 100/150-unit ground rings are circles on screen,
        // so both cap axes use the full radius, without footprint padding.
        const int margin = BloomMargin(radius), outer = radius + margin;
        const int left = SmallMapViewport::Bounded(static_cast<std::int64_t>(beam.x) - outer, clip.left, clip.right);
        const int right = SmallMapViewport::Bounded(static_cast<std::int64_t>(beam.x) + outer + 1, clip.left, clip.right);
        const int top = SmallMapViewport::Bounded(static_cast<std::int64_t>(beam.topY) - outer, clip.top, clip.bottom);
        const int bottom = SmallMapViewport::Bounded(static_cast<std::int64_t>(groundY) + outer + 1, clip.top, clip.bottom);
        // Radius is bounded to 512: all light weights fit in 32 bits. Keep
        // world-coordinate subtraction wide, but avoid software 64-bit divide
        // in this Win32 renderer's per-pixel lighting path.
        const int radiusSquared = radius * radius;
        const int outerSquared = outer * outer;
        const int core = radius / 6 + 3;
        const int coreSquared = core * core;
        const int phase = beam.ticks % 18;
        const int pulse = (phase < 9 ? phase : 18 - phase) / 2;
        const int flashTick = beam.ticks - 81;
        const int flash = flashTick >= 0 ? 8 + (flashTick < 4 ? flashTick + 1 : 9 - flashTick) * 2 : 0;
        const int flashRadius = radius + margin * 2 / 3;
        const int flashSquared = flashRadius * flashRadius;
        for (int y = top; y < bottom; ++y)
        {
            const std::int64_t dy = y < beam.topY ? static_cast<std::int64_t>(beam.topY) - y
                : (y > groundY ? static_cast<std::int64_t>(y) - groundY : 0);
            const auto frontY = static_cast<std::int64_t>(y) - groundY;
            for (int x = left; x < right; ++x)
            {
                if (!G::Writable(surface, x, y)) continue;
                const auto dx = static_cast<std::int64_t>(x) - beam.x;
                const auto distanceWide = dx * dx + dy * dy;
                if (distanceWide >= outerSquared) continue;
                const int distanceSquared = static_cast<int>(distanceWide);
                int level = 0;
                if (distanceSquared <= radiusSquared)
                {
                    const int radial = (radiusSquared - distanceSquared) * 256 / radiusSquared;
                    level = 6 + (6 + pulse) * radial / 256;
                    // A soft blue-white axis lights the whole column, rather
                    // than outlining an otherwise transparent wire cylinder.
                    if (distanceSquared < coreSquared)
                        level += (coreSquared - distanceSquared) * 8 / coreSquared;
                    const auto frontDistance = dx * dx + frontY * frontY;
                    if (frontDistance < radiusSquared)
                        level += (radiusSquared - static_cast<int>(frontDistance)) * 3 / radiusSquared;
                }
                else
                {
                    // Additive bloom falls smoothly to zero in a small margin
                    // around the exact native footprint. Nothing beyond it is painted.
                    level = (outerSquared - distanceSquared) * 6 / (outerSquared - radiusSquared);
                }
                if (flash && distanceSquared < flashSquared)
                    level += (flashSquared - distanceSquared) * flash / flashSquared;
                if (level > 31) level = 31;
                if (!level) continue;
                auto& pixel = surface.pixels[static_cast<std::size_t>(y) * surface.pitch + x];
                pixel = bloom[level][pixel];
            }
        }
    }
}
