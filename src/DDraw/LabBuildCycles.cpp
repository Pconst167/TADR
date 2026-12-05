#ifndef NOMINMAX
#define NOMINMAX
#endif
#include "config.h"
#include "LabBuildCycles.h"

#if LAB_BUILD_CYCLES_ENABLE
#include "LabBuildCycleMenu.h"
#include "GameTickHook.h"
#include "oddraw.h"
#include "tamem.h"
#include "tafunctions.h"
#include "iddrawsurface.h"
#include "hook/hook.h"

#include <cstddef>
#include <cstdarg>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <limits>
#include <memory>
#include <unordered_map>

static_assert(sizeof(UnitStruct) == 0x118, "Native unit stride");
static_assert(sizeof(UnitOrdersStruct) == 0x56, "Native order stride");
static_assert(offsetof(UnitStruct, UnitOrders) == 0x5c, "Factory production list");
static_assert(offsetof(UnitStruct, UnitType) == 0x92, "Native unit type");
static_assert(offsetof(UnitStruct, UnitInGameIndex) == 0xa8, "Native unit slot");
static_assert(offsetof(UnitOrdersStruct, State) == 0x05, "Production phase");
static_assert(offsetof(UnitOrdersStruct, Unit_ptr) == 0x0e, "Production owner");
static_assert(offsetof(UnitOrdersStruct, BuildUnitID) == 0x36, "Production type");
static_assert(offsetof(UnitOrdersStruct, BuildCount) == 0x3a, "Production batch count");
static_assert(offsetof(UnitOrdersStruct, NextOrder) == 0x4a, "Native queue link");

namespace
{
    // BuildingBuild phase 4, after FinishConstruction, clearing the target,
    // and decrementing the batch count. EDI = lab; ESI = production order.
    // The displaced CALL still refreshes the native menu with the new count.
    // Neither cancellation (wake bit 2), failed construction (bit 8), nor
    // stockpiled weapons reach this site. Verified in ESC and ProTA exes.
    constexpr unsigned kCompletedCall = 0x00402B3Cu;
    constexpr unsigned char kCompletedBytes[] = {0xE8,0x0F,0x96,0x01,0x00};
    constexpr unsigned char kBuildingEntryBytes[] = {0x8A,0x44,0x24,0x0C,0x83,0xEC,0x30,0xA8};
    constexpr unsigned char kAdjustBytes[] = {0x53,0x55,0x8B,0x6C,0x24,0x18,0x56,0x85,0xED,0x57,0x7E,0x70};

    // Unit slots are recycled, even into the same unit type. InitUnitFromType
    // is the shared creation/transfer initializer, so clearing here provides
    // a real lifetime boundary instead of guessing from a cached pointer.
    // Hook at function entry: the first argument remains [ESP+4].
    constexpr unsigned kInitUnit = 0x00485A40u;
    constexpr unsigned char kInitBytes[] = {0x53,0x56,0x8B,0x74,0x24,0x0C};
    constexpr unsigned kMaximumSlots = 65535u;
    constexpr unsigned kMaximumQueue = 4096u;
    constexpr int kDiagnosticInterval = 30 * 30; // TA simulation ticks, not wall time.
    using NativeAdjust = void (__stdcall*)(unsigned, UnitStruct*, int, int);
    NativeAdjust const AdjustBuildCount = reinterpret_cast<NativeAdjust>(0x0043B0B0u);

    struct Entry
    {
        UnitStruct* unit;
        UnitDefStruct* type;
        PlayerStruct* owner;
        void* script;
        Object3doStruct* object;
        unsigned completions;
        unsigned refillAccepted;
        unsigned refillMissing;
        unsigned refillUnknown;
        unsigned rejected;
        int lastCompletionTick;
        int lastWaitingTick;
        int lastIssueTick;

        Entry(UnitStruct* u, UnitDefStruct* t, PlayerStruct* p, void* s,
            Object3doStruct* o, int tick)
            : unit(u), type(t), owner(p), script(s), object(o), completions(0),
            refillAccepted(0), refillMissing(0), refillUnknown(0), rejected(0),
            lastCompletionTick(tick), lastWaitingTick(tick), lastIssueTick(-1) {}
    };

    std::unordered_map<unsigned,Entry> g_enabled;
    std::unique_ptr<InlineSingleHook> g_completedHook;
    std::unique_ptr<InlineSingleHook> g_initHook;
    TAdynmemStruct* g_world = nullptr;
    UnitStruct* g_bank = nullptr;
    UnitDefStruct* g_definitions = nullptr;
    int g_lastTick = -1;
    bool g_installed = false;
    bool g_callbackRegistered = false;

    // Diagnostic writes are optional. Neither allocation failures in the log
    // sink nor native read faults may change the controller's decisions.
    void DiagnosticWriteCaught(const char* line)
    {
        try { IDDrawSurface::OutptTxt(line); }
        catch (...) {}
    }

    void DiagnosticWriteSafe(const char* line)
    {
        __try { DiagnosticWriteCaught(line); }
        __except (EXCEPTION_EXECUTE_HANDLER) {}
    }

    void DiagnosticLog(const char* format, ...)
    {
        char line[768]={};
        va_list args;
        va_start(args,format);
        std::vsnprintf(line,sizeof(line),format,args);
        va_end(args);
        line[sizeof(line)-1]=0;
        DiagnosticWriteSafe(line);
    }

    bool DiagnosticDue(int now, int last)
    {
        return last < 0 || now < last || now-last >= kDiagnosticInterval;
    }

    void DiagnosticDrop(unsigned slot, const Entry& entry, const char* reason)
    {
        DiagnosticLog("[LabBuildCycles] event=drop tick=%d lab=%u reason=%s completed=%u accepted=%u missing=%u unknown=%u rejected=%u",
            g_lastTick,slot,reason,entry.completions,entry.refillAccepted,
            entry.refillMissing,entry.refillUnknown,entry.rejected);
    }

    void DiagnosticDropAll(const char* reason)
    {
        unsigned logged=0;
        for (const auto& item : g_enabled)
        {
            if (logged++ == 8)
            {
                DiagnosticLog("[LabBuildCycles] event=drop-summary tick=%d reason=%s enabled=%u detail-limit=8",
                    g_lastTick,reason,static_cast<unsigned>(g_enabled.size()));
                break;
            }
            DiagnosticDrop(item.first,item.second,reason);
        }
    }

    void DiagnosticFault(const char* reason)
    {
        static bool reported=false;
        static int last=-1;
        if (!reported || (g_lastTick >= 0 && DiagnosticDue(g_lastTick,last)))
        {
            reported=true;
            last=g_lastTick;
            DiagnosticLog("[LabBuildCycles] event=diagnostic-fault tick=%d reason=%s",g_lastTick,reason);
        }
    }

    bool Slot(TAdynmemStruct* ta, const UnitStruct* unit, unsigned& index)
    {
        if (!ta || !ta->BeginUnitsArray_p || !ta->EndOfUnitsArray_p || !unit) return false;
        const auto begin=reinterpret_cast<std::uintptr_t>(ta->BeginUnitsArray_p);
        const auto end=reinterpret_cast<std::uintptr_t>(ta->EndOfUnitsArray_p);
        const auto value=reinterpret_cast<std::uintptr_t>(unit);
        if (end < begin || (end-begin)%sizeof(UnitStruct)
            || (end-begin)/sizeof(UnitStruct) >= kMaximumSlots
            || value < begin || value > end || (value-begin)%sizeof(UnitStruct)) return false;
        index=static_cast<unsigned>((value-begin)/sizeof(UnitStruct));
        return index != 0;
    }

    TAdynmemStruct* LocalWorld()
    {
        if (!DataShare || DataShare->TAProgress != TAInGame || DataShare->PlayingDemo
            || DataShare->ehaOff == 1) return nullptr;
        TAdynmemStruct* ta=*TAmainStruct_PtrPtr;
        if (!ta || !ta->UnitDef || ta->UNITINFOCount < 2 || ta->UNITINFOCount > kMaximumSlots
            || ta->GameTime < 0) return nullptr;
        const unsigned local=static_cast<unsigned char>(ta->LocalHumanPlayer_PlayerID);
        if (local >= 10) return nullptr;
        const PlayerStruct& player=ta->Players[local];
        if (!player.PlayerActive || player.My_PlayerType != Player_LocalHuman
            || !player.PlayerInfo || (player.PlayerInfo->PropertyMask & WATCH)) return nullptr;
        return ta;
    }

    bool Lab(TAdynmemStruct* ta, UnitStruct* unit, unsigned& index)
    {
        if (!Slot(ta,unit,index) || static_cast<unsigned short>(unit->UnitInGameIndex) != index)
            return false;
        const unsigned local=static_cast<unsigned char>(ta->LocalHumanPlayer_PlayerID);
        const unsigned type=static_cast<unsigned short>(unit->UnitID);
        if (!type || type >= ta->UNITINFOCount || unit->UnitType != &ta->UnitDef[type]
            || unit->Owner_PlayerPtr0 != &ta->Players[local] || unit->cOwnerID != local
            || !(unit->UnitSelected & 0x10000000u) || (unit->UnitSelected & 0x4000u)
            || !(unit->UnitSelected & 0x20000000u) || unit->Nanoframe != 0.0f
            || static_cast<unsigned short>(unit->Health) == 0 || unit->IsUnit != 0) return false;
        const UnitDefStruct& def=*unit->UnitType;
        // Human build menus can differ from the AI CANBUILD list. The native
        // menu page count identifies a build menu without excluding factories
        // whose AI-only list is empty.
        return def.bmcode == 0 && (def.UnitTypeMask_0 & builder) && def.GUINum > 0;
    }

    bool SameEntry(TAdynmemStruct* ta, unsigned index, const Entry& entry)
    {
        unsigned current=0;
        return Lab(ta,entry.unit,current) && current == index
            && entry.unit->UnitType == entry.type && entry.unit->Owner_PlayerPtr0 == entry.owner
            && entry.unit->UnkPTR2 == entry.script && entry.unit->Object3do == entry.object;
    }

    const char* DiagnosticIdentityReason(TAdynmemStruct* ta, unsigned slot, const Entry& entry)
    {
        unsigned current=0;
        if (!Lab(ta,entry.unit,current) || current != slot) return "lab-invalid";
        if (entry.unit->UnitType != entry.type) return "type-changed";
        if (entry.unit->Owner_PlayerPtr0 != entry.owner) return "owner-changed";
        if (entry.unit->UnkPTR2 != entry.script) return "script-changed";
        if (entry.unit->Object3do != entry.object) return "object-changed";
        return "identity-changed";
    }

    const char* DiagnosticIdentityReasonSafe(TAdynmemStruct* ta, unsigned slot, const Entry& entry)
    {
        __try { return DiagnosticIdentityReason(ta,slot,entry); }
        __except (EXCEPTION_EXECUTE_HANDLER) { return "identity-read-fault"; }
    }

    struct QueueObservation
    {
        unsigned nodes;
        unsigned long long queued;
        unsigned long long matching;
    };

    bool DiagnosticQueue(UnitStruct* unit, unsigned kind, unsigned type, QueueObservation& result)
    {
        result={};
        // Always start from the factory's current list. In particular, no
        // pointer to the completed order survives a native append call.
        for (UnitOrdersStruct* node=unit->UnitOrders; node; node=node->NextOrder)
        {
            if (++result.nodes > kMaximumQueue || node->Unit_ptr != unit || node->BuildCount < 0)
                return false;
            result.queued+=static_cast<unsigned>(node->BuildCount);
            if (node->COBHandler_index == kind && node->BuildUnitID == type)
                result.matching+=static_cast<unsigned>(node->BuildCount);
        }
        return true;
    }

    bool DiagnosticQueueSafe(UnitStruct* unit, unsigned kind, unsigned type, QueueObservation& result)
    {
        __try { return DiagnosticQueue(unit,kind,type,result); }
        __except (EXCEPTION_EXECUTE_HANDLER) { DiagnosticFault("queue-read"); return false; }
    }

    void DiagnosticSnapshot(TAdynmemStruct* ta, unsigned slot, const Entry& entry)
    {
        UnitStruct* unit=entry.unit;
        UnitOrdersStruct* head=unit->UnitOrders;
        unsigned type=0,phase=0,wait=0,timer=0,state=0,wake=0;
        int count=0,progress=0,buildLimit=-1;
        unsigned targetSlot=0,targetType=0;
        float targetFrame=0.0f;
        const char* targetState="none";
        if (head)
        {
            type=head->BuildUnitID;
            phase=head->State;
            count=head->BuildCount;
            wait=static_cast<unsigned>(head->unknow_1) | (static_cast<unsigned>(head->field_8)<<16);
            timer=head->unknow_0;
            progress=head->OrderParameter3;
            state=head->Order_State;
            wake=head->mask;
            if (type && type < ta->UNITINFOCount) buildLimit=ta->UnitDef[type].buildLimit;
            UnitStruct* target=head->AttackTargat;
            if (target)
            {
                targetState="invalid";
                unsigned index=0;
                // Validate the slot and live identity before dereferencing
                // the target's type or construction fraction.
                if (Slot(ta,target,index) && static_cast<unsigned short>(target->UnitInGameIndex) == index
                    && (target->UnitSelected & 0x10000000u) && !(target->UnitSelected & 0x4000u)
                    && static_cast<unsigned short>(target->Health) != 0)
                {
                    const unsigned id=static_cast<unsigned short>(target->UnitID);
                    if (id && id < ta->UNITINFOCount && target->UnitType == &ta->UnitDef[id])
                    {
                        targetState="live";
                        targetSlot=index;
                        targetType=id;
                        targetFrame=target->Nanoframe;
                    }
                }
            }
        }
        QueueObservation queue={};
        const bool queueValid=DiagnosticQueueSafe(unit,head ? head->COBHandler_index : 0,type,queue);
        unsigned allocated=0,typeAllocated=0;
        unsigned first=0,last=0;
        const PlayerStruct& owner=ta->Players[static_cast<unsigned char>(ta->LocalHumanPlayer_PlayerID)];
        const bool allocationValid=Slot(ta,owner.Units,first) && Slot(ta,owner.UnitsAry_End,last) && first <= last;
        if (allocationValid)
            for (unsigned index=first; index<=last; ++index)
            {
                const UnitStruct& candidate=ta->BeginUnitsArray_p[index];
                if (candidate.Owner_PlayerPtr0 != &owner || candidate.cOwnerID != ta->LocalHumanPlayer_PlayerID
                    || static_cast<unsigned short>(candidate.UnitInGameIndex) != index
                    || !(candidate.UnitSelected & 0x10000000u) || (candidate.UnitSelected & 0x4000u)
                    || static_cast<unsigned short>(candidate.Health) == 0) continue;
                ++allocated;
                if (static_cast<unsigned short>(candidate.UnitID) == type) ++typeAllocated;
            }
        DiagnosticLog("[LabBuildCycles] event=waiting tick=%d lab=%u since-completion=%d completed=%u accepted=%u missing=%u unknown=%u rejected=%u head=%u type=%u phase=%u count=%d wait=0x%08x timer=%u progress=%d state=0x%08x wake=0x%08x stance=%u dirty=0x%04x nodes=%u queued=%llu queue-valid=%u target=%s target-slot=%u target-type=%u target-frame=%.6f buildlimit=%d local-allocated=%u type-allocated=%u allocation-valid=%u local-capacity=%u actual-limit=%u per-player-limit=%u",
            ta->GameTime,slot,ta->GameTime-entry.lastCompletionTick,entry.completions,
            entry.refillAccepted,entry.refillMissing,entry.refillUnknown,entry.rejected,
            head ? 1u : 0u,type,phase,count,wait,timer,progress,state,wake,
            (static_cast<unsigned>(unit->cIsCloaked)>>8)&1u,static_cast<unsigned>(unit->NetDirtyFlags),
            queue.nodes,queue.queued,queueValid ? 1u : 0u,targetState,targetSlot,targetType,
            static_cast<double>(targetFrame),buildLimit,allocated,typeAllocated,allocationValid ? 1u : 0u,
            allocationValid ? last-first+1u : 0u,static_cast<unsigned>(ta->ActualUnitLimit),
            static_cast<unsigned>(ta->MaxUnitNumberPerPlayer));
    }

    void DiagnosticSnapshotSafe(TAdynmemStruct* ta, unsigned slot, const Entry& entry)
    {
        __try { DiagnosticSnapshot(ta,slot,entry); }
        __except (EXCEPTION_EXECUTE_HANDLER) { DiagnosticFault("snapshot-read"); }
    }

    void DiagnosticTick()
    {
        if (!g_world) return;
        const int now=g_lastTick;
        for (auto& item : g_enabled)
        {
            Entry& entry=item.second;
            if (now-entry.lastCompletionTick >= kDiagnosticInterval && DiagnosticDue(now,entry.lastWaitingTick))
            {
                entry.lastWaitingTick=now;
                DiagnosticSnapshotSafe(g_world,item.first,entry);
            }
        }
    }

    void DiagnosticTickCaught()
    {
        try { DiagnosticTick(); }
        catch (...) { DiagnosticFault("tick-cxx"); }
    }

    void DiagnosticTickSafe()
    {
        __try { DiagnosticTickCaught(); }
        __except (EXCEPTION_EXECUTE_HANDLER) { DiagnosticFault("tick-read"); }
    }

    void ResetState(const char* reason="reset")
    {
        DiagnosticDropAll(reason);
        g_enabled.clear();
        g_world=nullptr;
        g_bank=nullptr;
        g_definitions=nullptr;
        g_lastTick=-1;
    }

    TAdynmemStruct* RefreshState()
    {
        TAdynmemStruct* ta=g_installed ? LocalWorld() : nullptr;
        if (!ta) { ResetState("world-unavailable"); return nullptr; }
        if (ta != g_world || ta->BeginUnitsArray_p != g_bank || ta->UnitDef != g_definitions
            || ta->GameTime < g_lastTick)
        {
            const char* reason=ta != g_world ? "world-changed" :
                ta->BeginUnitsArray_p != g_bank ? "unit-bank-changed" :
                ta->UnitDef != g_definitions ? "definitions-changed" : "time-rewound";
            ResetState(reason);
        }
        g_world=ta;
        g_bank=ta->BeginUnitsArray_p;
        g_definitions=ta->UnitDef;
        g_lastTick=ta->GameTime;
        for (auto it=g_enabled.begin(); it!=g_enabled.end();)
            if (!SameEntry(ta,it->first,it->second))
            {
                DiagnosticDrop(it->first,it->second,DiagnosticIdentityReasonSafe(ta,it->first,it->second));
                it=g_enabled.erase(it);
            }
            else ++it;
        return ta;
    }

    UnitStruct* ResolveSelection()
    {
        TAdynmemStruct* ta=RefreshState();
        if (!ta || (ta->GameStateMask & 3) == 3 || (ta->GameStateMask & 0x60)) return nullptr;
        PlayerStruct& owner=ta->Players[static_cast<unsigned char>(ta->LocalHumanPlayer_PlayerID)];
        unsigned first=0,last=0;
        if (!Slot(ta,owner.Units,first) || !Slot(ta,owner.UnitsAry_End,last) || first > last)
            return nullptr;
        UnitStruct* selected=nullptr;
        for (unsigned index=first; index<=last; ++index)
        {
            UnitStruct* unit=&ta->BeginUnitsArray_p[index];
            if (unit->Owner_PlayerPtr0 != &owner || !(unit->UnitSelected & UnitSelected_State)) continue;
            if (selected) return nullptr;
            selected=unit;
        }
        unsigned slot=0;
        return selected && Lab(ta,selected,slot) ? selected : nullptr;
    }

    // Only inspect the native primary list; rally orders and stockpiles have
    // their own lists/types. Bounded walking also rejects cycles/corruption
    // before handing the list to the engine's unbounded tail search.
    bool AppendRejected(const char** reason, const char* value)
    {
        if (reason) *reason=value;
        return false;
    }

    bool CanAppend(UnitStruct* unit, UnitOrdersStruct* completed, const char** reason=nullptr)
    {
        if (!completed) return AppendRejected(reason,"null-order");
        if (unit->UnitOrders != completed) return AppendRejected(reason,"head-changed");
        if (completed->Unit_ptr != unit) return AppendRejected(reason,"order-owner");
        if (completed->State != 4) return AppendRejected(reason,"completion-phase");
        if (completed->AttackTargat) return AppendRejected(reason,"completion-target");
        if (completed->BuildCount < 0) return AppendRejected(reason,"negative-count");
        UnitOrdersStruct* tail=nullptr;
        unsigned walked=0;
        for (UnitOrdersStruct* node=completed; node; node=node->NextOrder)
        {
            if (++walked > kMaximumQueue) return AppendRejected(reason,"queue-bound-or-cycle");
            if (node->Unit_ptr != unit) return AppendRejected(reason,"queue-owner");
            tail=node;
        }
        if (tail->COBHandler_index == completed->COBHandler_index
            && tail->BuildUnitID == completed->BuildUnitID)
        {
            const int count=tail->BuildCount;
            if (count < 0) return AppendRejected(reason,"tail-negative-count");
            if (count == (std::numeric_limits<int>::max)()) return AppendRejected(reason,"tail-count-max");
        }
        return true;
    }

    void DiagnosticRejected(unsigned slot, Entry& entry, const char* reason)
    {
        ++entry.rejected;
        if (DiagnosticDue(g_lastTick,entry.lastIssueTick))
        {
            entry.lastIssueTick=g_lastTick;
            DiagnosticLog("[LabBuildCycles] event=completion-rejected tick=%d lab=%u reason=%s completed=%u rejected=%u",
                g_lastTick,slot,reason,entry.completions,entry.rejected);
        }
    }

    void DiagnosticRefill(unsigned slot, Entry& entry, unsigned type,
        bool beforeValid, const QueueObservation& before, bool afterValid, const QueueObservation& after)
    {
        const char* result="unknown";
        if (beforeValid && afterValid && after.matching == before.matching+1)
        {
            ++entry.refillAccepted;
            result="accepted";
        }
        else if (beforeValid && afterValid && after.matching == before.matching)
        {
            ++entry.refillMissing;
            result="missing";
        }
        else ++entry.refillUnknown;
        if (result[0] == 'm' && DiagnosticDue(g_lastTick,entry.lastIssueTick))
        {
            entry.lastIssueTick=g_lastTick;
            DiagnosticLog("[LabBuildCycles] event=refill-missing tick=%d lab=%u type=%u completed=%u missing=%u before=%llu after=%llu",
                g_lastTick,slot,type,entry.completions,entry.refillMissing,before.matching,after.matching);
        }
        if (entry.completions <= 3 || entry.completions%100 == 0)
            DiagnosticLog("[LabBuildCycles] event=completion tick=%d lab=%u type=%u completed=%u refill=%s accepted=%u missing=%u unknown=%u rejected=%u before=%llu after=%llu queue-valid=%u nodes=%u queued=%llu",
                g_lastTick,slot,type,entry.completions,result,entry.refillAccepted,entry.refillMissing,
                entry.refillUnknown,entry.rejected,before.matching,after.matching,
                beforeValid && afterValid ? 1u : 0u,after.nodes,after.queued);
    }

    void Completed(UnitStruct* unit, UnitOrdersStruct* order)
    {
        TAdynmemStruct* ta=RefreshState();
        unsigned slot=0;
        if (!ta || !Lab(ta,unit,slot)) return;
        const auto enabled=g_enabled.find(slot);
        if (enabled == g_enabled.end()) return;
        Entry& entry=enabled->second;
        ++entry.completions;
        entry.lastCompletionTick=ta->GameTime;
        const char* reason=nullptr;
        if (!order) reason="null-order";
        else if (!order->COBHandler_index) reason="zero-handler";
        else if (!order->BuildUnitID || order->BuildUnitID >= ta->UNITINFOCount) reason="build-type";
        else CanAppend(unit,order,&reason);
        if (reason) { DiagnosticRejected(slot,entry,reason); return; }
        const unsigned kind=order->COBHandler_index;
        const unsigned type=order->BuildUnitID;
        QueueObservation before={},after={};
        const bool beforeValid=DiagnosticQueueSafe(unit,kind,type,before);
        // Native menu queue append, without click sounds. Tail merging keeps
        // the original production order: F5,C1 -> F4,C1,F1 -> ... -> C1,F5.
        // Off simply stops appending; the remaining native queue drains.
        AdjustBuildCount(kind,unit,static_cast<int>(type),1);
        const bool afterValid=DiagnosticQueueSafe(unit,kind,type,after);
        // A native call could invalidate controller identity in the future.
        // Resolve the entry again and never reuse an order pointer here.
        const auto current=g_enabled.find(slot);
        if (current != g_enabled.end())
            DiagnosticRefill(slot,current->second,type,beforeValid,before,afterValid,after);
    }

    void CompletedCaught(UnitStruct* unit, UnitOrdersStruct* order)
    {
        try { Completed(unit,order); }
        catch (...)
        {
            // An optional refill must not unwind through the engine's tick
            // dispatcher (for example, if its order allocation fails).
            DiagnosticDropAll("completion-cxx-fault");
            g_enabled.clear();
        }
    }

    void CompletedSafe(UnitStruct* unit, UnitOrdersStruct* order)
    {
        __try { CompletedCaught(unit,order); }
        __except (EXCEPTION_EXECUTE_HANDLER)
        {
            DiagnosticFault("completion-native-fault");
            g_enabled.clear();
        }
    }

    int __stdcall CompletionProc(PInlineX86StackBuffer buffer)
    {
        CompletedSafe(reinterpret_cast<UnitStruct*>(buffer->Edi),
            reinterpret_cast<UnitOrdersStruct*>(buffer->Esi));
        return 0; // Preserve the original call and all registers/stack.
    }

    void ForgetUnit(UnitStruct* unit)
    {
        unsigned slot=0;
        if (Slot(g_world,unit,slot))
        {
            const auto entry=g_enabled.find(slot);
            if (entry != g_enabled.end()) DiagnosticDrop(slot,entry->second,"unit-initialized");
            g_enabled.erase(slot);
        }
    }

    int __stdcall InitUnitProc(PInlineX86StackBuffer buffer)
    {
        __try
        {
            UnitStruct* unit=*reinterpret_cast<UnitStruct**>(buffer->Esp+4u);
            ForgetUnit(unit);
        }
        __except (EXCEPTION_EXECUTE_HANDLER) { DiagnosticFault("initializer-native-fault"); }
        return 0;
    }

    void RefreshSafe()
    {
        __try { RefreshState(); }
        __except (EXCEPTION_EXECUTE_HANDLER) { DiagnosticFault("refresh-native-fault"); ResetState("refresh-fault"); }
    }

    void OnGameTick(int)
    {
        if (!g_installed) return;
        RefreshSafe();
        DiagnosticTickSafe();
        LabBuildCycleMenu::Update();
    }

    bool Bytes(unsigned address, const unsigned char* expected, std::size_t size)
    {
        unsigned char actual[16]={};
        SIZE_T read=0;
        return size <= sizeof(actual) && ReadProcessMemory(GetCurrentProcess(),
            reinterpret_cast<const void*>(address),actual,size,&read) && read == size
            && std::memcmp(actual,expected,size) == 0;
    }

    bool SelectionStateImpl(bool& enabled)
    {
        UnitStruct* unit=ResolveSelection();
        if (!unit) { enabled=false; return false; }
        unsigned slot=0;
        enabled=Slot(g_world,unit,slot) && g_enabled.find(slot) != g_enabled.end();
        return true;
    }

    bool EnabledImpl(UnitStruct* unit)
    {
        TAdynmemStruct* ta=RefreshState();
        unsigned slot=0;
        return ta && Lab(ta,unit,slot) && g_enabled.find(slot) != g_enabled.end();
    }

    bool SelectionStateSafe(bool& enabled)
    {
        // Checked iterators in MSVC Debug have destructors. Keep them outside
        // SEH wrappers too, so Debug and Release use the same safe boundaries.
        __try { return SelectionStateImpl(enabled); }
        __except (EXCEPTION_EXECUTE_HANDLER) { enabled=false; return false; }
    }

    bool Toggle()
    {
        UnitStruct* unit=ResolveSelection();
        unsigned slot=0;
        if (!unit || !Slot(g_world,unit,slot)) return false;
        const auto it=g_enabled.find(slot);
        if (it != g_enabled.end())
        {
            DiagnosticDrop(slot,it->second,"toggle-off");
            g_enabled.erase(it);
        }
        else
        {
            g_enabled.emplace(slot,Entry{unit,unit->UnitType,unit->Owner_PlayerPtr0,
                unit->UnkPTR2,unit->Object3do,g_lastTick});
            DiagnosticLog("[LabBuildCycles] event=enabled tick=%d lab=%u",g_lastTick,slot);
        }
        return true;
    }

    bool ToggleSafe()
    {
        __try { return Toggle(); }
        __except (EXCEPTION_EXECUTE_HANDLER) { return false; }
    }
}

namespace LabBuildCycles
{
    void Install()
    {
        if (g_installed) return;
        if (!Bytes(kCompletedCall,kCompletedBytes,sizeof(kCompletedBytes))
            || !Bytes(0x00402640u,kBuildingEntryBytes,sizeof(kBuildingEntryBytes))
            || !Bytes(0x0043B0B0u,kAdjustBytes,sizeof(kAdjustBytes))
            || !Bytes(kInitUnit,kInitBytes,sizeof(kInitBytes)))
        {
            IDDrawSurface::OutptTxt("[LabBuildCycles] incompatible engine; left disabled");
            return;
        }
        try
        {
            ResetState();
            g_initHook.reset(new InlineSingleHook(kInitUnit,sizeof(kInitBytes),
                INLINE_5BYTESLAGGERJMP,InitUnitProc));
            g_completedHook.reset(new InlineSingleHook(kCompletedCall,sizeof(kCompletedBytes),
                INLINE_5BYTESLAGGERJMP,CompletionProc));
            if (!g_callbackRegistered)
            {
                GameTickHook::GetInstance()->addCallback(OnGameTick);
                g_callbackRegistered=true;
            }
            g_installed=true;
            if (!LabBuildCycleMenu::Install()) { Shutdown(); return; }
        }
        catch (...) { Shutdown(); return; }
        IDDrawSurface::OutptTxt("[LabBuildCycles] build=native-cycle-v3");
        DiagnosticWriteSafe("[LabBuildCycles] diagnostic=stall-v1");
    }

    void Shutdown()
    {
        g_installed=false;
        LabBuildCycleMenu::Shutdown();
        g_completedHook.reset();
        g_initHook.reset();
        ResetState("shutdown");
    }

    bool SelectionState(bool& enabled) { return SelectionStateSafe(enabled); }

    bool ToggleSelection()
    {
        try { return ToggleSafe(); }
        catch (...) { return false; }
    }

    bool IsEnabled(UnitStruct* unit)
    {
        __try { return EnabledImpl(unit); }
        __except (EXCEPTION_EXECUTE_HANDLER) { return false; }
    }
}
#else
namespace LabBuildCycles
{
    void Install() {}
    void Shutdown() {}
    bool SelectionState(bool& enabled) { enabled=false; return false; }
    bool ToggleSelection() { return false; }
    bool IsEnabled(UnitStruct*) { return false; }
}
#endif
