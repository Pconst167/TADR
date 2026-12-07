#include "config.h"
#include "TransportTransferFx.h"

#if TRANSPORT_TRANSFER_FX_ENABLE

#include "oddraw.h"
#include "iddrawsurface.h"
#include "tamem.h"
#include "tafunctions.h"
#include "hook/hook.h"
#include "TransportTransferFxGeometry.h"
#if USEMEGAMAP
#include "GUIExpand.h"
#include "fullscreenminimap.h"
#endif
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <memory>
#include <mutex>
#include <vector>

extern PALETTEENTRY TAPalette[];

namespace
{
    constexpr DWORD kSetValueAddress = 0x00480B20u;
    // Native __thiscall UnitScript::SetUnitValue(int property, int value).
    // ECX is the script; [ESP] return; [ESP+4] property; [ESP+8] value.
    // The complete prefix pins both the entry and script -> model -> unit ABI.
    const BYTE kSetValuePrefix[] = {
        0x8B, 0x81, 0x40, 0x05, 0x00, 0x00,
        0x8B, 0x4C, 0x24, 0x04, 0x56, 0x8B, 0x70, 0x0C
    };
    struct ScriptInstance
    {
        BYTE interpreter[0x540];
        Object3doStruct* model;
    };
    static_assert(offsetof(ScriptInstance, model) == 0x540, "COB model pointer");
    static_assert(offsetof(Object3doStruct, ThisUnit) == 0x0C, "COB model owner");
    static_assert(offsetof(UnitStruct, UnkPTR2) == 0x9A, "Unit COB pointer");
    static_assert(TransportTransferFx::kDurationTicks == TransportTransferFxGeometry::kDurationTicks,
        "COB transfer and raster durations must agree");

    struct ActiveEffect
    {
        UnitStruct* unit;
        UnitDefStruct* definition;
        void* script;
        Object3doStruct* model;
        unsigned short slot;
        unsigned short type;
        int started;
        int radius;
    };
    std::unique_ptr<InlineSingleHook> g_setHook;
    std::mutex g_mutex;
    std::vector<ActiveEffect> g_effects;
    const TAdynmemStruct* g_world = nullptr;
    const UnitStruct* g_bank = nullptr;
    const UnitDefStruct* g_definitions = nullptr;
    int g_lastTick = -1;

    bool Bytes(DWORD address, const BYTE* expected, std::size_t length)
    {
        BYTE actual[sizeof(kSetValuePrefix)] = {};
        SIZE_T read = 0;
        return length <= sizeof(actual) && ReadProcessMemory(GetCurrentProcess(),
            reinterpret_cast<const void*>(address), actual, length, &read) && read == length
            && std::memcmp(actual, expected, length) == 0;
    }

    bool SameName(const char (&actual)[32], const char* expected)
    {
        unsigned i = 0;
        for (; expected[i] && i < 31; ++i)
        {
            char c = actual[i];
            if (c >= 'A' && c <= 'Z') c = static_cast<char>(c + ('a' - 'A'));
            if (c != expected[i]) return false;
        }
        return !expected[i] && actual[i] == '\0';
    }

    int GroupRadius(const UnitDefStruct& definition)
    {
        if (SameName(definition.UnitName, "armatlas") || SameName(definition.UnitName, "corvalk")) return 100;
        if (SameName(definition.UnitName, "armmuat") || SameName(definition.UnitName, "cormuat")) return 150;
        return 0;
    }

    bool Context(const TAdynmemStruct& ta)
    {
        return DataShare && DataShare->TAProgress == TAInGame && ta.GameTime >= 0
            && ta.BeginUnitsArray_p && ta.EndOfUnitsArray_p && ta.UnitDef
            && ta.UNITINFOCount > 1 && ta.UNITINFOCount <= 65535;
    }

    bool LocalTransport(const TAdynmemStruct& ta, const UnitStruct* unit)
    {
        if (!unit || !Context(ta)) return false;
        const auto first = reinterpret_cast<std::uintptr_t>(ta.BeginUnitsArray_p);
        const auto last = reinterpret_cast<std::uintptr_t>(ta.EndOfUnitsArray_p);
        const auto candidate = reinterpret_cast<std::uintptr_t>(unit);
        if (last < first || (last - first) % sizeof(UnitStruct)
            || (last - first) / sizeof(UnitStruct) > 65535 || candidate <= first || candidate > last
            || (candidate - first) % sizeof(UnitStruct)) return false;
        const auto slot = static_cast<unsigned>((candidate - first) / sizeof(UnitStruct));
        const auto type = static_cast<unsigned short>(unit->UnitID);
        const auto local = static_cast<unsigned char>(ta.LocalHumanPlayer_PlayerID);
        // Owner-only for this first prototype: no remote signals or enemy/fog
        // information are synthesized. Existing custom scripts signal locally.
        return local < 10 && unit->cOwnerID == local && unit->Owner_PlayerPtr0 == &ta.Players[local]
            && static_cast<unsigned short>(unit->UnitInGameIndex) == slot && type > 0 && type < ta.UNITINFOCount
            && unit->UnitType == &ta.UnitDef[type] && GroupRadius(*unit->UnitType)
            && (unit->UnitType->UnitTypeMask_0 & 0x800u) && (unit->UnitSelected & 0x10000000u)
            && !(unit->UnitSelected & 0x4000u) && static_cast<unsigned short>(unit->Health) != 0;
    }

    void SyncWorld(const TAdynmemStruct& ta)
    {
        if (g_world != &ta || g_bank != ta.BeginUnitsArray_p || g_definitions != ta.UnitDef
            || ta.GameTime < g_lastTick)
        {
            g_effects.clear();
            g_world = &ta;
            g_bank = ta.BeginUnitsArray_p;
            g_definitions = ta.UnitDef;
        }
        g_lastTick = ta.GameTime;
    }

    void Signal(ScriptInstance* script, int value)
    {
        if (!script || !script->model || !TAmainStruct_PtrPtr) return;
        auto* ta = *TAmainStruct_PtrPtr;
        auto* unit = script->model->ThisUnit;
        if (!ta || !LocalTransport(*ta, unit) || unit->UnkPTR2 != script) return;
        const std::lock_guard<std::mutex> lock(g_mutex);
        SyncWorld(*ta);
        for (auto it = g_effects.begin(); it != g_effects.end();)
        {
            if (it->unit != unit) { ++it; continue; }
            if (value == 0) { g_effects.erase(it); return; }
            if (it->definition != unit->UnitType || it->script != script || it->model != script->model
                || it->type != static_cast<unsigned short>(unit->UnitID)
                || it->slot != static_cast<unsigned short>(unit->UnitInGameIndex)
                || ta->GameTime - it->started >= TransportTransferFx::kDurationTicks)
            { it = g_effects.erase(it); continue; }
            // Repeated starts for members of the same group never restart it.
            return;
        }
        if ((value != 1 && value != 2) || g_effects.size() >= 256) return;
        const int footprint = (unit->SizeFootX > unit->SizeFootZ ? unit->SizeFootX : unit->SizeFootZ) * 8;
        const int radius = GroupRadius(*unit->UnitType) + (footprint > 0 && footprint < 128 ? footprint : 16);
        g_effects.push_back({unit, unit->UnitType, script, script->model, static_cast<unsigned short>(unit->UnitInGameIndex),
            static_cast<unsigned short>(unit->UnitID), ta->GameTime, radius});
    }

    void SafeSignal(ScriptInstance* script, int value)
    {
        try { Signal(script, value); }
        catch (...) {} // A presentation allocation must never interrupt a COB.
    }

    int __stdcall CobSetProc(PInlineX86StackBuffer buffer)
    {
        if (!buffer) return 0;
        __try
        {
            const auto* args = reinterpret_cast<const DWORD*>(buffer->Esp);
            if (args[1] != TransportTransferFx::kCobProperty) return 0;
            SafeSignal(reinterpret_cast<ScriptInstance*>(buffer->Ecx), static_cast<int>(args[2]));
            // This one visual-only property is consumed without running the
            // native unknown-property path (which would dirty the unit).
            buffer->rtnAddr_Pvoid = reinterpret_cast<void*>(args[0]);
            buffer->Esp += 12; // return address + two __thiscall stack arguments
            return X86STRACKBUFFERCHANGE;
        }
        __except (EXCEPTION_EXECUTE_HANDLER) {}
        return 0;
    }

    AlliedCursorGeometry::BlendTable BlueBlends()
    {
        static AlliedCursorGeometry::Palette previous = {};
        static AlliedCursorGeometry::BlendTable blends = {};
        static bool ready = false;
        AlliedCursorGeometry::Palette palette = {};
        bool changed = !ready;
        int nearest = 0, distance = 1000000;
        for (int i = 0; i < 256; ++i)
        {
            const auto& p = TAPalette[i];
            palette[i] = {p.peRed, p.peGreen, p.peBlue};
            changed = changed || previous[i].red != p.peRed || previous[i].green != p.peGreen
                || previous[i].blue != p.peBlue;
            const int dr = p.peRed - 40, dg = p.peGreen - 145, db = p.peBlue - 255;
            const int candidate = dr * dr + dg * dg + db * db;
            if (candidate < distance) { nearest = i; distance = candidate; }
        }
        if (changed)
        {
            blends = AlliedCursorGeometry::MakeBlendTable(palette, static_cast<unsigned char>(nearest));
            previous = palette;
            ready = true;
        }
        return blends;
    }

    SmallMapViewport::Rect PopupRect(const TAdynmemStruct& ta)
    {
        const auto* gui = ta.desktopGUI.TheActive_GUIMEM;
        if (!gui || !gui->per_active || !gui->ControlsAry) return {};
        const auto& panel = *gui->ControlsAry;
        return {panel.xpos, panel.ypos, panel.xpos + panel.width, panel.ypos + panel.height};
    }
}

namespace TransportTransferFx
{
    void Install()
    {
        if (g_setHook) return;
        if (!Bytes(kSetValueAddress, kSetValuePrefix, sizeof(kSetValuePrefix)))
        {
            IDDrawSurface::OutptTxt("[TransportTransferFx] disabled: unexpected COB setter bytes at 0x00480B20");
            return;
        }
        try
        {
            g_setHook.reset(new InlineSingleHook(kSetValueAddress, 6, INLINE_5BYTESLAGGERJMP, CobSetProc));
            // The hook library does not report a failed write. Verify its JMP
            // before enabling presentation; destruction rolls back the site.
            if (!g_setHook->m_NewBytes_Pbyte || !Bytes(kSetValueAddress, g_setHook->m_NewBytes_Pbyte, 5))
            {
                Shutdown();
                IDDrawSurface::OutptTxt("[TransportTransferFx] hook write failed; left disabled");
                return;
            }
        }
        catch (...)
        {
            Shutdown();
            IDDrawSurface::OutptTxt("[TransportTransferFx] installation failed; left disabled");
            return;
        }
        IDDrawSurface::OutptTxt("[TransportTransferFx] installed: local blue transfer effect, COB SET 0x5458");
    }

    void Shutdown()
    {
        g_setHook.reset(); // InlineSingleHook restores the original six bytes.
        const std::lock_guard<std::mutex> lock(g_mutex);
        g_effects.clear();
        g_world = nullptr;
        g_bank = nullptr;
        g_definitions = nullptr;
        g_lastTick = -1;
    }

    void Render(char* pixels, int width, int height, int pitch, const TAdynmemStruct& ta)
    {
        if (!g_setHook) return;
        if (!Context(ta))
        {
            const std::lock_guard<std::mutex> lock(g_mutex);
            g_effects.clear();
            g_world = nullptr;
            g_bank = nullptr;
            g_definitions = nullptr;
            g_lastTick = -1;
            return;
        }
#if USEMEGAMAP
        if (GUIExpander && GUIExpander->myMinimap && GUIExpander->myMinimap->IsBliting()) return;
#endif
        namespace G = AlliedCursorGeometry;
        const auto& screen = ta.GameSreen_Rect;
        G::Surface surface = {reinterpret_cast<unsigned char*>(pixels), width, height, pitch,
            SmallMapViewport::MapClip({screen.left, screen.top, screen.right + 1, screen.bottom + 1},
                ta.EyeBallMapXPos, ta.EyeBallMapYPos, ta.MapSizeX, ta.MapSizeY), PopupRect(ta)};
        if (!G::Valid(surface)) return;
        const std::lock_guard<std::mutex> lock(g_mutex);
        SyncWorld(ta);
        if (g_effects.empty()) return;
        const auto blends = BlueBlends();
        for (auto it = g_effects.begin(); it != g_effects.end();)
        {
            const auto& fx = *it;
            const int elapsed = ta.GameTime - fx.started;
            if (elapsed < 0 || elapsed >= kDurationTicks || !LocalTransport(ta, fx.unit)
                || fx.unit->UnitType != fx.definition || static_cast<unsigned short>(fx.unit->UnitID) != fx.type
                || static_cast<unsigned short>(fx.unit->UnitInGameIndex) != fx.slot
                || fx.unit->UnkPTR2 != fx.script || fx.unit->Object3do != fx.model)
            { it = g_effects.erase(it); continue; }
            const auto& unit = *fx.unit;
            if (unit.XPos < ta.MapSizeX && unit.YPos < ta.MapSizeY && GetPosHeight)
            {
                Position_Dword ground = {};
                ground.X = unit.XPos;
                ground.Y = unit.YPos;
                int groundHeight = GetPosHeight(&ground);
                if (groundHeight < ta.SeaLevel) groundHeight = ta.SeaLevel;
                const int altitude = unit.ZPos;
                if (groundHeight > altitude) groundHeight = altitude;
                const int x = unit.XPos - ta.EyeBallMapXPos + screen.left;
                const int y = unit.YPos - ta.EyeBallMapYPos + screen.top;
                TransportTransferFxGeometry::Cylinder(surface,
                    {x, y - altitude / 2, y - groundHeight / 2, fx.radius, elapsed}, blends);
            }
            ++it;
        }
    }
}

#else

namespace TransportTransferFx
{
    void Install() {}
    void Shutdown() {}
    void Render(char*, int, int, int, const TAdynmemStruct&) {}
}

#endif
