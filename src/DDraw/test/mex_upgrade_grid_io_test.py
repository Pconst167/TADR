#!/usr/bin/env python3
"""Exercise the real grid commit and prepared-build native call wrappers.

Only the native preview/left-click boundary and mex planner are doubled. The
production slot loop, ClickBuilding and call-site wrappers are extracted each
run. Existing geometry/gesture tests retain Alt and wheel coverage. Planner safety and order transactions are
covered by mex_upgrade_test.py; this test catches routing/coordinate mistakes
between grid slots and that planner, including CTAHook's short message buffer.
"""

import itertools
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from build_rectangle_input_test import extract_method


DDRAW = Path(__file__).resolve().parent.parent


HARNESS = r'''
#include <algorithm>
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <map>
#include <string>
#include <utility>
#include <vector>

#define __stdcall
using BYTE = unsigned char;
using DWORD = std::uint32_t;
static DWORD preparedCaller=0x00498F9Du;
void* _AddressOfReturnAddress(){return &preparedCaller;}
using Point = std::pair<int, int>;
static bool mexEnabled = true;
namespace ordertype { constexpr int STOP = 1, BUILD = 14; }
struct MOUSEEVENT { int x, y; unsigned fwKeys; int flags; unsigned Msg; };
struct Position { unsigned short X = 0, Y = 0, Z = 0; };
struct PlayerStruct;
struct UnitDefStruct { int FootX = 4, FootY = 4; };
struct PlayerStruct {};
struct TAdynmemStruct {
    int LocalHumanPlayer_PlayerID = 0, BuildUnitID = 1, PrepareOrder_Type = ordertype::BUILD;
    unsigned BuildSpotState = 6;
    Position MouseMapPos;
    UnitDefStruct UnitDef[3];
    PlayerStruct Players[10];
    // The mega cursor deliberately points elsewhere. Prepared grid APIs must
    // use the temporary planned site, never a hover/physical-pointer lookup.
    bool megamap = false;
    Point physicalPointer = {12000, 15000};
};
static TAdynmemStruct* world = nullptr;
TAdynmemStruct** TAmainStruct_PtrPtr = &world;
namespace PrependOrders {
    static bool active = false;
    bool ModifierForMouse(unsigned keys) { return (keys & 12) == 12; }
    struct Batch {
        bool previous;
        Batch(bool enabled, bool reuse) : previous(active) {
            if (!(reuse && active)) active = enabled;
        }
        ~Batch() { active = previous; }
    };
}
struct Decision {
    bool eligible = false, valid = true, stockValid = true;
    int anchor = 0;
};
struct Event {
    std::string route;
    Point point;
    unsigned keys;
    int type, anchor;
    bool prepend;
};
static std::map<Point, Decision> sites;
static std::vector<Event> events;
static std::vector<Point> probes;
static unsigned fallbackProbes = 0;
static int Floor16(int x) { return x >= 0 ? x / 16 : -((15 - x) / 16); }
static unsigned PackedCell(const Position& point, const UnitDefStruct& def) {
    const int x = Floor16(static_cast<int>(point.X) + 8 - def.FootX * 8);
    const int y = Floor16(static_cast<int>(point.Y) + 8 - def.FootY * 8);
    return static_cast<unsigned short>(x) | (static_cast<unsigned>(static_cast<unsigned short>(y)) << 16);
}
static Point Site(unsigned packed, const UnitDefStruct& def) {
    return {static_cast<short>(packed & 0xffff) * 16 + def.FootX * 8,
        static_cast<short>(packed >> 16) * 16 + def.FootY * 8};
}
static Point CurrentSite() {
    const auto& def = world->UnitDef[world->BuildUnitID];
    return Site(PackedCell(world->MouseMapPos, def), def);
}
namespace MexUpgrade {
    bool ProbePreparedBuild(TAdynmemStruct* ta, UnitDefStruct* def, unsigned packed,
        int ignored, PlayerStruct* owner, bool& valid) {
        assert(ta == world && def == &ta->UnitDef[ta->BuildUnitID] && ignored == 0);
        assert(owner == &ta->Players[ta->LocalHumanPlayer_PlayerID]);
        const Point at = Site(packed, *def);
        assert(at != ta->physicalPointer);
        const auto found = sites.find(at);
        assert(found != sites.end());
        if (!mexEnabled || !found->second.eligible) return false;
        valid = found->second.valid;
        return true;
    }
    bool TryPreparedBuild(TAdynmemStruct* ta, unsigned keys, bool* applied) {
        *applied=false;
        assert(ta == world && ta->PrepareOrder_Type == ordertype::BUILD);
        const Point at = CurrentSite();
        assert(at != ta->physicalPointer);
        const auto found = sites.find(at);
        assert(found != sites.end());
        if (!mexEnabled || !found->second.eligible) return false;
        assert(found->second.valid);
        events.push_back({"upgrade", at, keys, ta->BuildUnitID, found->second.anchor,
            PrependOrders::active});
        *applied=true;
        return true;
    }
}
static int NativeCanBuildAt(UnitDefStruct* def, unsigned packed, int ignored, PlayerStruct* owner) {
    assert(def == &world->UnitDef[world->BuildUnitID] && ignored == 0);
    assert(owner == &world->Players[world->LocalHumanPlayer_PlayerID]);
    ++fallbackProbes;
    return sites.at(Site(packed, *def)).stockValid ? 1 : 0;
}
static void NativeIssueBuild(const void* message) {
    unsigned keys = 0;
    std::memcpy(&keys, static_cast<const BYTE*>(message) + 8, sizeof(keys));
    const Point at = CurrentSite();
    assert(sites.at(at).stockValid);
    events.push_back({"native", at, keys, world->BuildUnitID, 0, PrependOrders::active});
}

// PRODUCTION_WRAPPERS

// Native TestBuildSpot supplies these exact four arguments. Its rest of the
// renderer is outside this test; the returned validity gates HandleLeftClick.
static void NativeTestBuildSpot() {
    UnitDefStruct* def = &world->UnitDef[world->BuildUnitID];
    const unsigned packed = PackedCell(world->MouseMapPos, *def);
    probes.push_back(Site(packed, *def));
    auto* owner = &world->Players[world->LocalHumanPlayer_PlayerID];
#if MEX_UPGRADE_ENABLE
    const int valid = ProbePreparedExtractorBuild(def, packed, 0, owner);
#else
    const int valid = NativeCanBuildAt(def, packed, 0, owner);
#endif
    world->BuildSpotState = valid ? 70 : 6;
}
static void NativeMapClick(void* message) {
    assert(world->PrepareOrder_Type == ordertype::BUILD);
    if (!(world->BuildSpotState & 0x40)) return;
#if MEX_UPGRADE_ENABLE
    DispatchPreparedExtractorBuild(message);
#else
    NativeIssueBuild(message);
#endif
}
class CTAHook {
public:
    TAdynmemStruct state;
    TAdynmemStruct* TAdynmem = &state;
    int FootPrintX = 4, FootPrintY = 4;
    bool WriteLine = true, RectangleLineMode = false, OptimizeRows = false;
    int optimized = 0;
    short XMatrix[1000], YMatrix[1000];
    struct msgstruct { int xpos, ypos, shiftstatus; };
    void (*TestBuildSpot)() = NativeTestBuildSpot;
    void (*TAMapClick)(void*) = NativeMapClick;
    CTAHook() {
        std::fill(XMatrix, XMatrix + 1000, -1);
        std::fill(YMatrix, YMatrix + 1000, -1);
        state.MouseMapPos.X = 777;
        state.MouseMapPos.Y = 999;
        state.MouseMapPos.Z = 42;
    }
    void WriteDTLine();
    void ClickBuilding(int x, int y, bool shiftBuild = true);
    void OptimizeDTRows() { ++optimized; }
    void Load(const std::vector<Point>& plan) {
        assert(plan.size() < 1000);
        for (std::size_t i = 0; i < plan.size(); ++i) {
            XMatrix[i] = static_cast<short>(plan[i].first);
            YMatrix[i] = static_cast<short>(plan[i].second);
        }
        XMatrix[plan.size()] = YMatrix[plan.size()] = -1;
    }
};

// PRODUCTION_GRID

static std::vector<Point> Snapshot(const CTAHook& hook) {
    std::vector<Point> result;
    for (int i = 0; i < 1000; ++i) {
        if (hook.XMatrix[i] == -1 || hook.YMatrix[i] == -1) return result;
        result.emplace_back(static_cast<unsigned short>(hook.XMatrix[i]),
            static_cast<unsigned short>(hook.YMatrix[i]));
    }
    assert(false && "Missing grid plan sentinel");
    return result;
}
static void Seed(const std::vector<Point>& plan) {
    sites.clear(); events.clear(); probes.clear(); fallbackProbes = 0;
    for (std::size_t i = 0; i < plan.size(); ++i) {
        Decision decision;
        if (i % 5 == 0 || i % 5 == 3) {
            decision.eligible = true; decision.stockValid = false;
            decision.anchor = 17; // Different slots deliberately share one old mex.
        } else if (i % 5 == 2) {
            decision.eligible = true; decision.valid = false; decision.stockValid = false;
            decision.anchor = 18;
        } else if (i % 5 == 4) {
            // Native yardmap-open tiles may already be green: dispatch still
            // needs the explicit replacement check, not a prior red-state latch.
            decision.eligible = true; decision.stockValid = true; decision.anchor = 19;
        }
        sites[plan[i]] = decision;
    }
}
static void CheckDispatch(CTAHook& hook, const std::vector<Point>& plan, bool enabled,
    bool prepend = false, bool shift = true) {
    world = &hook.state;
    mexEnabled = enabled;
    Seed(plan);
    const Position saved = world->MouseMapPos;
    const int savedType = world->BuildUnitID;
    if (prepend) {
#if PREPEND_ORDERS_ENABLE
        PrependOrders::Batch outer(true, false);
        hook.WriteDTLine();
#else
        hook.WriteDTLine();
#endif
    } else if (!shift) {
        assert(plan.size() == 1);
        hook.ClickBuilding(plan[0].first, plan[0].second, false);
    } else {
        hook.WriteDTLine();
    }
    assert(!PrependOrders::active);
    assert(world->MouseMapPos.X == saved.X && world->MouseMapPos.Y == saved.Y
        && world->MouseMapPos.Z == saved.Z && world->BuildUnitID == savedType);
    assert(probes == plan && Snapshot(hook) == plan);
    std::size_t dispatched = 0;
    unsigned expectedFallbackProbes = 0;
    for (const auto& at : plan) {
        const auto decision = sites.at(at);
        const bool upgrade = MEX_UPGRADE_ENABLE && enabled && decision.eligible;
        if (!upgrade) ++expectedFallbackProbes;
        const bool valid = upgrade ? decision.valid : decision.stockValid;
        if (!valid) continue;
        assert(dispatched < events.size());
        const auto& event = events[dispatched++];
        assert(event.point == at && event.type == savedType);
        assert(event.keys == (shift ? 5u : 0u));
        assert(event.route == (upgrade ? "upgrade" : "native"));
        assert(event.anchor == (upgrade ? decision.anchor : 0));
        assert(event.prepend == (PREPEND_ORDERS_ENABLE && prepend));
    }
    assert(events.size() == dispatched && fallbackProbes == expectedFallbackProbes);
}
static void TestMixedPlans() {
    const std::vector<std::vector<Point>> plans = {
        {{160,320}, {224,320}, {288,320}, {352,320}, {416,320}},
        {{160,320}, {160,384}, {160,448}, {160,512}, {160,576}},
        {{160,320}, {224,384}, {288,448}, {352,512}, {416,576}}, // Alt row.
        {{160,320}, {256,320}, {352,320}, {448,320}, {544,320}}, // Wheel spacing.
        {{160,320}, {224,320}, {224,384}, {160,384}}, // Ring.
        {{160,320}, {224,320}, {288,320}, {288,384}, {224,384}, {160,384}},
        {{34016,320}, {34080,320}, {34144,320}, {34144,384}, {34080,384}, {34016,384}}
    };
    for (const auto& plan : plans) for (bool mega : {false, true})
    for (bool enabled : {false, true}) for (int type : {1, 2}) for (bool prepend : {false, true}) {
        CTAHook hook; hook.state.megamap = mega; hook.state.BuildUnitID = type;
        hook.Load(plan);
        CheckDispatch(hook, plan, enabled, prepend);
    }
    for (bool mega : {false, true}) {
        CTAHook hook; hook.state.megamap = mega;
        const std::vector<Point> single = {{160,320}}; hook.Load(single);
        CheckDispatch(hook, single, true, false, false);
    }
}
int main() {
    TestMixedPlans();
    std::cout << "Prepared mex/grid native routing passed: mex=" << MEX_UPGRADE_ENABLE
        << " grid=" << GRID_BUILDING_ENABLE << " prepend=" << PREPEND_ORDERS_ENABLE << '\n';
}
'''


def main():
    source = (DDRAW / "tahook.cpp").read_text()
    hooks = (DDRAW / "TABugFix.cpp").read_text()
    wrappers = "\n\n".join(extract_method(hooks, signature) for signature in (
        "int __stdcall ProbePreparedExtractorBuild(",
        "void __stdcall DispatchPreparedExtractorBuild(",
    ))
    for bridge, mock in (
        ("reinterpret_cast<int (__stdcall*)(UnitDefStruct*, unsigned, int, PlayerStruct*)>(\n"
         "            0x0047D2E0u)", "NativeCanBuildAt"),
        ("reinterpret_cast<void (__stdcall*)(const void*)>(0x00419670u)", "NativeIssueBuild"),
    ):
        if wrappers.count(bridge) != 1:
            raise RuntimeError("Expected one prepared native boundary: " + bridge)
        wrappers = wrappers.replace(bridge, mock)
    grid = "\n\n".join(extract_method(source, signature) for signature in (
        "void CTAHook::WriteDTLine()", "void CTAHook::ClickBuilding(",
    ))
    harness = HARNESS.replace("// PRODUCTION_WRAPPERS", "#if MEX_UPGRADE_ENABLE\n" + wrappers + "\n#endif")
    harness = harness.replace("// PRODUCTION_GRID", grid)
    env = os.environ.copy()
    env["ASAN_OPTIONS"] = env.get("ASAN_OPTIONS", "") + ":detect_leaks=0"
    cxx = shlex.split(os.environ.get("CXX", "g++"))
    with tempfile.TemporaryDirectory(prefix="mex-grid-io-test-") as temp:
        cpp = Path(temp) / "mex_grid_io_test.cpp"
        cpp.write_text(harness)
        for mex, grid, prepend in itertools.product((0, 1), repeat=3):
            binary = Path(temp) / f"mex_grid_{mex}{grid}{prepend}"
            subprocess.run(cxx + [
                "-std=c++11", "-Wall", "-Wextra", "-Werror", "-g",
                "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                f"-DMEX_UPGRADE_ENABLE={mex}", f"-DGRID_BUILDING_ENABLE={grid}",
                f"-DPREPEND_ORDERS_ENABLE={prepend}",
                "-I", str(DDRAW), str(cpp), "-o", str(binary),
            ], check=True)
            subprocess.run([str(binary)], check=True, env=env)


if __name__ == "__main__":
    main()
