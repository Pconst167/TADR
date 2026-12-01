#!/usr/bin/env python3
"""Exercise production clearance batches with native queue-toggle semantics."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

from mex_upgrade_test import DDRAW, build_harness


CASES = r'''
static Upgrade TwoBlockerPlan(World& world) {
    PutBuilding(world,3,17,17); PutBuilding(world,4,23,22);
    allowedGridSites = {Packed(17,17)};
    auto plan = world.candidate();
    assert(PrepareUpgrade(world.ta,plan,false) && plan.clearance.size()==2);
    return plan;
}
static std::vector<UnitOrdersStruct*> QueueNodes(UnitStruct& constructor) {
    std::vector<UnitOrdersStruct*> result;
    for(auto* order=constructor.UnitOrders;order;order=order->NextOrder) {
        assert(result.size()<kMaxOrders);result.push_back(order);
    }
    return result;
}
static void TestClearanceBatchOrderAndCancellation() {
    World world;auto plan=TwoBlockerPlan(world);auto& builder=world.units[1];
    assert(QueueUpgrade(world.ta,plan,UpgradeActions(builder),false));
    auto orders=QueueNodes(builder);assert(orders.size()==4);
    assert(orders[0]->AttackTargat==&world.units[3] && orders[1]->AttackTargat==&world.units[4]);
    assert(orders[2]->AttackTargat==&world.old() && orders[3]->BuildUnitID==3);
    assert(MexUpgrade::IsQueuedBuild(&world.ta,&builder,orders[2]));
    // Already completed clearance nodes may have been destroyed and freed.
    auto* completed=orders[0];Remove(&builder,completed);
    allocatedOrders.erase(std::remove_if(allocatedOrders.begin(),allocatedOrders.end(),
        [=](const std::unique_ptr<UnitOrdersStruct>& order){return order.get()==completed;}),allocatedOrders.end());
    world.units[3].UnitID=0;world.units[3].UnitSelected=0;
    gridAllowed=false;world.defs[3].buildLimit=0;
    assert(CancelUpgrade(world.ta,plan,UpgradeActions(builder)));
    assert(!builder.UnitOrders && upgradeBatches.empty());
}
static void TestManualAndSharedBlockerOrdersAreIndependent() {
    {
        World world;auto plan=TwoBlockerPlan(world);auto& builder=world.units[1];
        Position_Dword position={};position.X=world.units[3].XPos;position.Y=world.units[3].YPos;
        Append(11,0,&builder,&world.units[3],&position,0,0);
        auto* manual=builder.UnitOrders;
        assert(QueueUpgrade(world.ta,plan,UpgradeActions(builder),true));
        assert(QueueNodes(builder).size()==5 && builder.UnitOrders==manual);
        assert(manual->NextOrder->AttackTargat==manual->AttackTargat); // Never toggled off.
        assert(CancelUpgrade(world.ta,plan,UpgradeActions(builder)));
        assert(builder.UnitOrders==manual && !manual->NextOrder);
    }
    {
        World world;auto plan=TwoBlockerPlan(world);auto& builder=world.units[1];
        plan.clearance.resize(1); // A shared windmill prerequisite.
        world.units[5]=world.old();world.units[5].UnitInGameIndex=5;
        world.units[5].YGridPos=25;world.units[5].YPos=440;
        Upgrade second=plan;second.target=&world.units[5];second.buildPos.Y=440;
        assert(QueueUpgrade(world.ta,plan,UpgradeActions(builder),false));
        assert(QueueUpgrade(world.ta,second,UpgradeActions(builder),true));
        auto orders=QueueNodes(builder);assert(orders.size()==6);
        assert(orders[0]->AttackTargat==orders[3]->AttackTargat && orders[0]!=orders[3]);
        assert(CancelUpgrade(world.ta,plan,UpgradeActions(builder)));
        orders=QueueNodes(builder);assert(orders.size()==3);
        assert(orders[0]->AttackTargat==&world.units[3] && orders[1]->AttackTargat==second.target);
        assert(CancelUpgrade(world.ta,second,UpgradeActions(builder)) && !builder.UnitOrders);
    }
}
static void TestEveryPartialFailureRollsBackDestruction() {
    for(int failure=1;failure<=4;++failure)for(bool queued:{false,true}) {
        World world;auto plan=TwoBlockerPlan(world);auto& builder=world.units[1];
        Position_Dword position={};UnitOrdersStruct* manual=nullptr;
        if(queued){Append(99,0,&builder,nullptr,&position,0,0);manual=builder.UnitOrders;}
        failSendAt=nativeSends+failure;
        assert(QueueUpgrade(world.ta,plan,UpgradeActions(builder),queued));
        assert(builder.UnitOrders==manual && (!manual || !manual->NextOrder));
        assert(upgradeBatches.empty());
    }
}
static void TestQueueIdentityLifecycleAndBounds() {
    World world;auto plan=TwoBlockerPlan(world);auto& builder=world.units[1];
    assert(QueueUpgrade(world.ta,plan,UpgradeActions(builder),false) && !upgradeBatches.empty());
    for(auto* order:QueueNodes(builder))Remove(&builder,order);
    allocatedOrders.clear(); // Retained addresses must never be dereferenced.
    Position_Dword position={};Append(99,0,&builder,nullptr,&position,0,0);
    auto* manual=builder.UnitOrders;
    RefreshUpgradeBatches(world.ta);
    assert(upgradeBatches.empty() && builder.UnitOrders==manual);
    assert(QueueUpgrade(world.ta,plan,UpgradeActions(builder),true));
    world.ta.GameTime=0;RefreshUpgradeBatches(world.ta);
    assert(upgradeBatches.empty());
    // Corrupt/cyclic native queues fail before issuing any command.
    builder.UnitOrders=manual;manual->NextOrder=manual;
    const int before=nativeSends;
    assert(!QueueUpgrade(world.ta,plan,UpgradeActions(builder),true) && nativeSends==before);
    manual->NextOrder=nullptr;
}
static void TestUrgentSharedTargetCannotTogglePreviousOrder() {
#if PREPEND_ORDERS_ENABLE
    for(bool manualBuild:{false,true}) {
        World world;auto plan=TwoBlockerPlan(world);auto& builder=world.units[1];
        Position_Dword position=plan.buildPos;
        if(manualBuild)position.X+=16; // Native toggle radius includes the boundary, regardless of build type.
        else {position={};position.X=world.units[3].XPos;position.Y=world.units[3].YPos;}
        Append(manualBuild?12:11,0,&builder,manualBuild?nullptr:&world.units[3],&position,manualBuild?4:0,0);
        auto* manual=builder.UnitOrders;const int before=nativeSends;
        mockPrepending=true;
        assert(QueueUpgrade(world.ta,plan,UpgradeActions(builder),false));
        mockPrepending=false;
        assert(nativeSends==before && builder.UnitOrders==manual && !manual->NextOrder);
    }
#endif
}
static void TestRestoredClearanceAndExplicitTeardown() {
    World world;auto plan=TwoBlockerPlan(world);auto& builder=world.units[1];
    assert(QueueUpgrade(world.ta,plan,UpgradeActions(builder),false));
    const auto saved=QueueNodes(builder);
    upgradeBatches.clear(); // Native save data has no local group ownership.
    assert(CancelUpgrade(world.ta,plan,UpgradeActions(builder)));
    assert(QueueNodes(builder)==saved); // Never leave destructive reclaims without their build.
    const int sends=nativeSends, removals=removedOrders;
    MexUpgrade::OnGameTeardown();
    assert(upgradeBatches.empty() && !batchWorld && !batchDefinitions && !batchUnits);
    assert(!feedback.world && batchPlayer==-1 && batchTick==0);
    assert(QueueNodes(builder)==saved && nativeSends==sends && removedOrders==removals);
    MexUpgrade::OnGameTeardown(); // Idempotent; no native queue or freed-memory access.
}
static void TestFocusedClearanceQueues() {
    TestClearanceBatchOrderAndCancellation();
    TestManualAndSharedBlockerOrdersAreIndependent();
    TestEveryPartialFailureRollsBackDestruction();
    TestQueueIdentityLifecycleAndBounds();
    TestUrgentSharedTargetCannotTogglePreviousOrder();
    TestRestoredClearanceAndExplicitTeardown();
    std::cout<<"Clearance batches: ordering, shared/manual nodes, rollback and lifecycle passed\n";
}
'''


def main():
    harness = build_harness((DDRAW / "MexUpgrade.cpp").read_text())
    harness = harness.replace("int main(int argc, char** argv) {", CASES + "\nint main(int argc, char** argv) {", 1)
    harness = harness.replace("        TestUpgradePreviewStateAndContext();", "        TestUpgradePreviewStateAndContext();\n        TestFocusedClearanceQueues();", 1)
    # Model prepend's native idle append fallback to test duplicate refusal.
    stubs = """
static bool mockPrepending=false;
namespace PrependOrders {
bool Active(){return mockPrepending;}
bool ModifierDown(){return false;}
bool ModifierForMouse(unsigned){return false;}
}
"""
    harness = harness.replace("// PRODUCTION_CONSTANTS_AND_TABLE", "")
    harness = harness.replace("bool UpgradeControlHeld(", stubs + "\nbool UpgradeControlHeld(", 1)
    with tempfile.TemporaryDirectory(prefix="mex-clearance-queue-") as temp:
        cpp = Path(temp) / "queue.cpp"
        cpp.write_text(harness)
        env = os.environ.copy()
        env["ASAN_OPTIONS"] = env.get("ASAN_OPTIONS", "") + ":detect_leaks=0"
        for prepend in (0, 1):
            binary = Path(temp) / ("queue-" + str(prepend))
            subprocess.run(shlex.split(os.environ.get("CXX", "g++")) + [
                "-std=c++11", "-Wall", "-Wextra", "-Werror", "-g",
                "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                "-I", str(DDRAW), "-DTDRAW_CONFIG_ESCALATION", "-DMEX_UPGRADE_ENABLE=1",
                "-DPREPEND_ORDERS_ENABLE=" + str(prepend), "-DDRAWN_MOVE_FORMATIONS_ENABLE=0",
                "-DGRID_BUILDING_ENABLE=0", str(cpp), "-o", str(binary),
            ], check=True)
            for enabled in ("1", "0"):
                subprocess.run([str(binary), enabled], check=True, env=env)


if __name__ == "__main__":
    main()
