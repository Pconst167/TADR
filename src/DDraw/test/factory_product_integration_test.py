#!/usr/bin/env python3
"""Run real formation gestures and mex placement for unfinished factory products.

Factory-product identity is supplied by the independently tested FactoryPrequeue
module. Only native game bridges are mocked here. Both compile gates exercise
these production adapters, preserving their ordinary ownership/menu checks.
"""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

import mex_upgrade_test as mex

DDRAW = Path(__file__).resolve().parent.parent

DRAWN_CASES = r'''
int main() {
    UnitStruct units[3]; UnitDef definitions[3]; PlayerInfo info;
    world.Players[0].PlayerInfo=&info; world.BeginUnitsArray_p=units;
    world.EndOfUnitsArray_p=units+2; world.Players[0].Units=units;
    world.Players[0].UnitsAry_End=units+2;
    for (int i=0;i<3;++i) {
        units[i].UnitType=&definitions[i]; units[i].Owner_PlayerPtr0=&world.Players[0];
        units[i].UnitSelected=0x10000000; units[i].XPos=100+i*100;
    }
    units[1].UnitSelected|=UnitSelected_State; units[1].Nanoframe=.5f;
    units[2].UnitSelected|=UnitSelected_State;
    factoryProductUnit=&units[1];
    const auto event=[](UINT message,int x,int y) {
        return DrawnMove::Message(reinterpret_cast<HWND>(1),message,MK_SHIFT,
            (unsigned(y)<<16)|unsigned(x),true,false);
    };
    // A real Alt gesture must include the qualified product only with the
    // feature enabled. It may never alter construction progress or selection.
    const bool started=event(WM_RBUTTONDOWN,300,300);
    assert(started==bool(FACTORY_PREQUEUE_ENABLE));
    event(WM_MOUSEMOVE,550,350); event(WM_RBUTTONUP,550,350);
    assert(orders.size()==2*unsigned(FACTORY_PREQUEUE_ENABLE));
    if (!orders.empty()) {
        assert(orders[0].selected.size()==1 && orders[1].selected.size()==1);
        assert(orders[0].selected[0]!=orders[1].selected[0]);
        assert(orders[0].shift && orders[1].shift);
        assert((orders[0].x==422 && orders[0].y==318) || (orders[1].x==422 && orders[1].y==318));
    }
    assert(units[1].Nanoframe==.5f && (units[1].UnitSelected&UnitSelected_State));
    assert(!DrawnMove::OwnsInput() && capture==0);
    // Completion and ordinary selection still work in both builds.
    units[1].Nanoframe=0; assert(SelectedMobile(&units[1],&world.Players[0]));
    units[1].Nanoframe=.5f; factoryProductUnit=nullptr;
    assert(!SelectedMobile(&units[1],&world.Players[0]));
    factoryProductUnit=&units[1];
    units[1].Owner_PlayerPtr0=&world.Players[1];
    assert(!SelectedMobile(&units[1],&world.Players[0]));
    units[1].Owner_PlayerPtr0=&world.Players[0]; units[1].UnitSelected|=0x4000;
    assert(!SelectedMobile(&units[1],&world.Players[0]));
    std::cout<<"Factory-product formation gesture (gate="<<FACTORY_PREQUEUE_ENABLE<<") passed\n";
}
'''

MEX_CASES = r'''
int main() {
    config.active=true; MyConfig=&config;
    for (unsigned keys:{0u,MK_SHIFT}) {
    World world; SelectPreparedExtractor(world); auto& child=world.units[1];
    world.ta.MouseMapPos.X=world.ta.MouseMapPos.Y=328;
    UnitOrdersStruct construction; construction.COBHandler_index=99; construction.Order_State=0x225;
    construction.Unit_ptr=&child; child.UnitOrders=&construction;
    child.Nanoframe=.5f; factoryProductUnit=&child;
    assert((SelectedPreparedConstructor(&world.ta)==&child)==bool(FACTORY_PREQUEUE_ENABLE));
    bool applied=false;
    const bool intercepted=MexUpgrade::TryPreparedBuild(&world.ta,keys,&applied);
    assert(intercepted==bool(FACTORY_PREQUEUE_ENABLE));
    assert(applied==bool(FACTORY_PREQUEUE_ENABLE));
    assert(child.Nanoframe==.5f);
    if (FACTORY_PREQUEUE_ENABLE) {
        const auto queued=PreparedOrders(world);
        assert(queued.size()==3 && queued[0]==&construction && queued[1]->AttackTargat==&world.old());
        assert(queued[2]->COBHandler_index==12 && queued[2]->BuildUnitID==4);
    } else assert(child.UnitOrders==&construction && !construction.NextOrder && nativeSends==0);
    assert(construction.Order_State==0x225 && child.UnitOrders==&construction);
    // Qualification never grants a menu, faction, ownership or builder bypass.
    child.Nanoframe=0; assert(SelectedPreparedConstructor(&world.ta)==&child);
    child.Nanoframe=.5f; factoryProductUnit=nullptr;
    assert(!SelectedPreparedConstructor(&world.ta));
    factoryProductUnit=&child;
    child.Owner_PlayerPtr0=&world.ta.Players[1]; assert(!SelectedPreparedConstructor(&world.ta));
    child.Owner_PlayerPtr0=&world.owner();
    child.IsUnit=0; assert(!SelectedPreparedConstructor(&world.ta)); child.IsUnit=1;
    world.defs[1].UnitTypeMask_0=0; assert(!SelectedPreparedConstructor(&world.ta));
    world.defs[1].UnitTypeMask_0=builder|canmove;
    world.defs[1].bmcode=0; assert(!SelectedPreparedConstructor(&world.ta)); world.defs[1].bmcode=1;
    buildMenuPages.clear(); assert(!SelectedPreparedConstructor(&world.ta));
    }
    std::cout<<"Factory-product extractor placement (gate="<<FACTORY_PREQUEUE_ENABLE<<") passed\n";
}
'''


def main():
    compiler = shlex.split(os.environ.get('CXX', 'g++'))
    source = (DDRAW / 'DrawnMove.cpp').read_text()
    source = re.sub(r'^\s*#include[^\n]*$', '', source, flags=re.M)
    source = source.replace('__try', '').replace('__finally', '')
    drawn = '#include "drawn_move_test_engine.h"\n' + source + '\n' + DRAWN_CASES
    extractor = mex.build_harness((DDRAW / 'MexUpgrade.cpp').read_text())
    mock = '''static UnitStruct* factoryProductUnit=nullptr;
namespace FactoryPrequeue { bool IsFactoryProduct(UnitStruct* unit,bool=false) {return unit==factoryProductUnit;} }
'''
    extractor = extractor.replace('struct UnitOrdersStruct {', mock + 'struct UnitOrdersStruct {', 1)
    extractor = extractor.replace('int main(int argc, char** argv) {',
                                  'int ExistingRegressionMain(int argc, char** argv) {', 1)
    # The old test entry point is retained for its useful helper definitions.
    extractor = extractor.replace('    std::cout<<"Menu-only extractor regression tests passed (enabled="<<enabled<<")\\n";\n}',
                                  '    return 0;\n}', 1)
    # Native 43ADC0 preserves protected GetBuilt during non-Shift replacement;
    # the separate native instruction fixture executes that exact implementation.
    extractor = extractor.replace('if (!shift) unit->UnitOrders = nullptr;',
        'if (!shift) { auto** link=&unit->UnitOrders; while (*link) {\n'
        'if ((*link)->Order_State&4u) link=&(*link)->NextOrder; else *link=(*link)->NextOrder; } }', 1)
    extractor += '\n' + MEX_CASES
    with tempfile.TemporaryDirectory(prefix='factory-product-integration-') as directory:
        folder = Path(directory)
        for name, harness in (('formation', drawn), ('extractor', extractor)):
            cpp = folder / (name + '.cpp'); cpp.write_text(harness)
            for enabled in (0, 1):
                binary = folder / (name + str(enabled))
                subprocess.run(compiler + ['-std=c++17','-Wall','-Wextra','-Werror',
                    '-Wno-unused-function','-Wno-unused-variable','-fsanitize=address,undefined',
                    '-fno-omit-frame-pointer','-g','-DDRAWN_MOVE_FORMATIONS_ENABLE=1',
                    '-DPREPEND_ORDERS_ENABLE=0','-DMEX_UPGRADE_ENABLE=1','-DUSEMEGAMAP=0',
                    '-DCONSTRUCTION_KICKOUT_ENABLE=1',f'-DFACTORY_PREQUEUE_ENABLE={enabled}',
                    '-I',str(DDRAW / 'test'),'-I',str(DDRAW),str(cpp),'-o',str(binary)],check=True)
                subprocess.run([str(binary)],check=True,env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0'})


if __name__ == '__main__':
    main()
