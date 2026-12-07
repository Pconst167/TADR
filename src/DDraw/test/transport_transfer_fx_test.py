#!/usr/bin/env python3
"""Exercise production beam geometry under ASan/UBSan; check its native signal ABI."""
from pathlib import Path
import os
import re
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parent.parent


class TransportTransferFxTests(unittest.TestCase):
    def test_native_signal_and_owner_binding(self):
        source = (ROOT / "TransportTransferFx.cpp").read_text()
        header = (ROOT / "TransportTransferFx.h").read_text()
        self.assertRegex(header, r"kCobProperty\s*=\s*0x5458u")
        self.assertRegex(header, r"kDurationTicks\s*=\s*90")
        self.assertIn("0x00480B20u", source)
        self.assertIn("kSetValueAddress, 6, INLINE_5BYTESLAGGERJMP", source)
        prefix = re.search(r"kSetValuePrefix\[\]\s*=\s*\{(.*?)\}", source, re.S).group(1)
        self.assertEqual(bytes(int(b, 16) for b in re.findall(r"0x([0-9A-Fa-f]{2})", prefix)), bytes.fromhex("8B81400500008B4C2404568B700C"))
        self.assertIn("args[1] != TransportTransferFx::kCobProperty", source)
        self.assertIn("static_cast<int>(args[2])", source)
        self.assertIn("reinterpret_cast<void*>(args[0])", source)
        self.assertRegex(source, r"buffer->Esp\s*\+=\s*12")
        self.assertIn("unit->UnkPTR2 != script", source)
        self.assertIn("unit->cOwnerID == local", source)
        for name in ("armatlas", "corvalk", "armmuat", "cormuat"):
            self.assertIn(f'"{name}"', source)
        self.assertIn("value != 1 && value != 2", source)
        self.assertIn("elapsed >= kDurationTicks", source)
        self.assertIn("IsBliting()", source)
        self.assertIn("PopupRect(ta)", source)
        self.assertIn("g_effects.clear()", source)
        executable = re.sub(r"//[^\n]*|/\*.*?\*/", "", source, flags=re.S)
        self.assertNotRegex(executable, r"\b(?:AttachUnitToPiece|TA_AttachDetachUnit|BroadcastPacket|SendMessage|SetUnitValue)\s*\(")

    def test_actual_runtime_signal_hook_and_effect_lifecycle(self):
        production = (ROOT / "TransportTransferFx.cpp").read_text()
        production = re.sub(r'^#include "[^"\n]+"\s*$', '', production, flags=re.M)
        self.assertIn('ReadProcessMemory(GetCurrentProcess()', production)
        # Compile the actual production implementation.  Only platform types,
        # the hook installer and its native signature read are substituted.
        stubs = r'''
#include <algorithm>
#include <array>
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <string>
#include <vector>
#include "TransportTransferFx.h"
#include "TransportTransferFxGeometry.h"
#define TRANSPORT_TRANSFER_FX_ENABLE 1
#define USEMEGAMAP 0
#define __stdcall
#define __try try
#define __except(x) catch(...)
#define EXCEPTION_EXECUTE_HANDLER 1
using BYTE=unsigned char;
using DWORD=std::uintptr_t;
using SIZE_T=std::size_t;
struct UnitStruct;
#pragma pack(push,1)
struct Object3doStruct { BYTE pad[12]={}; UnitStruct* ThisUnit=nullptr; };
struct UnitDefStruct { char UnitName[32]={}; unsigned UnitTypeMask_0=0x800; };
struct PlayerStruct {};
struct UnitStruct {
    BYTE pad[0x9A]={}; void* UnkPTR2=nullptr;
    unsigned short UnitID=0,UnitInGameIndex=0;
    unsigned char cOwnerID=0;
    PlayerStruct* Owner_PlayerPtr0=nullptr;
    UnitDefStruct* UnitType=nullptr;
    unsigned UnitSelected=0x10000000;
    unsigned short Health=100;
    int SizeFootX=2,SizeFootZ=2;
    int XPos=96,YPos=120,ZPos=100;
    Object3doStruct* Object3do=nullptr;
};
#pragma pack(pop)
struct Rect { int left=0,top=0,right=191,bottom=159; };
struct Control { int xpos=0,ypos=0,width=0,height=0; };
struct Gui { bool per_active=false;Control* ControlsAry=nullptr; };
struct TAdynmemStruct {
    int GameTime=0;UnitStruct* BeginUnitsArray_p=nullptr;UnitStruct* EndOfUnitsArray_p=nullptr;
    UnitDefStruct* UnitDef=nullptr;int UNITINFOCount=3,LocalHumanPlayer_PlayerID=0;
    PlayerStruct Players[10];Rect GameSreen_Rect;
    int EyeBallMapXPos=0,EyeBallMapYPos=0,MapSizeX=1024,MapSizeY=1024,SeaLevel=0;
    struct { Gui* TheActive_GUIMEM=nullptr; } desktopGUI;
};
constexpr int TAInGame=3;
struct Shared { int TAProgress=TAInGame; } shared;
Shared* DataShare=&shared;
TAdynmemStruct* world=nullptr;
TAdynmemStruct** TAmainStruct_PtrPtr=&world;
struct Position_Dword {int X=0,Y=0;};
int sampledGround=70;
int Ground(Position_Dword*) {return sampledGround;}
int(*GetPosHeight)(Position_Dword*)=Ground;
struct PALETTEENTRY {BYTE peRed=0,peGreen=0,peBlue=0,peFlags=0;};
PALETTEENTRY TAPalette[256];
std::array<BYTE,14> nativeSignature={};
void* GetCurrentProcess(){return nullptr;}
bool ReadProcessMemory(void*,const void* address,void* output,SIZE_T length,SIZE_T* read) {
    assert(reinterpret_cast<std::uintptr_t>(address)==0x480B20&&length<=nativeSignature.size());
    std::memcpy(output,nativeSignature.data(),length);*read=length;return true;
}
struct InlineX86StackBuffer {std::uintptr_t Esp=0,Ecx=0;void* rtnAddr_Pvoid=nullptr;};
using PInlineX86StackBuffer=InlineX86StackBuffer*;
constexpr int X86STRACKBUFFERCHANGE=1,INLINE_5BYTESLAGGERJMP=5;
unsigned hookCount=0,hookLength=0;
struct InlineSingleHook {
    std::array<BYTE,14> before={};
    BYTE replacement[6]={0xE9,1,2,3,4,0x90};
    BYTE* m_NewBytes_Pbyte=replacement;
    InlineSingleHook(DWORD address,unsigned length,int,int(*router)(PInlineX86StackBuffer)) {
        assert(address==0x480B20&&router);++hookCount;hookLength=length;
        before=nativeSignature;std::copy(std::begin(replacement),std::end(replacement),nativeSignature.begin());
    }
    ~InlineSingleHook(){nativeSignature=before;}
};
std::vector<std::string> logs;
struct IDDrawSurface {static void OutptTxt(const char* s){logs.emplace_back(s);}};
'''
        tests = r'''
int main() {
    std::array<UnitStruct,3> units={};
    std::array<UnitDefStruct,3> definitions={};
    std::strcpy(definitions[1].UnitName,"armatlas");
    TAdynmemStruct ta;
    ta.BeginUnitsArray_p=units.data();ta.EndOfUnitsArray_p=&units[2];ta.UnitDef=definitions.data();world=&ta;
    ScriptInstance script={};Object3doStruct model={};
    script.model=&model;model.ThisUnit=&units[1];
    units[1].UnitID=1;units[1].UnitInGameIndex=1;units[1].Owner_PlayerPtr0=&ta.Players[0];
    units[1].UnitType=&definitions[1];units[1].UnkPTR2=&script;units[1].Object3do=&model;
    for(int i=0;i<256;++i)TAPalette[i]={static_cast<BYTE>(i),static_cast<BYTE>(i),static_cast<BYTE>(i),0};
    TAPalette[42]={40,145,255,0};
    std::copy(std::begin(kSetValuePrefix),std::end(kSetValuePrefix),nativeSignature.begin());
    nativeSignature[0]^=1;TransportTransferFx::Install();assert(!g_setHook&&hookCount==0);
    nativeSignature[0]^=1;TransportTransferFx::Install();assert(g_setHook&&hookCount==1&&hookLength==6);
    TransportTransferFx::Install();assert(hookCount==1);
    auto set=[&](unsigned property,unsigned value) {
        DWORD args[]={0x12345678,property,value};
        InlineX86StackBuffer b;
        b.Esp=reinterpret_cast<std::uintptr_t>(args);b.Ecx=reinterpret_cast<std::uintptr_t>(&script);
        const auto before=b.Esp;
        int result=CobSetProc(&b);
        if(property==0x5458){assert(result==1&&b.Esp==before+12&&b.rtnAddr_Pvoid==reinterpret_cast<void*>(args[0]));}
        else{assert(result==0&&b.Esp==before&&b.rtnAddr_Pvoid==nullptr);}
    };
    units[1].SizeFootX=8;units[1].SizeFootZ=9;
    const auto originalUnits=units;
    set(6,1);assert(g_effects.empty());
    set(0x5458,1);assert(g_effects.size()==1&&g_effects[0].started==0&&g_effects[0].radius==100);
    ta.GameTime=5;set(0x5458,1);assert(g_effects.size()==1&&g_effects[0].started==0);
    set(0x5458,0);assert(g_effects.empty());
    std::strcpy(definitions[1].UnitName,"armmuat");set(0x5458,1);assert(g_effects.size()==1&&g_effects[0].radius==150);
    set(0x5458,0);std::strcpy(definitions[1].UnitName,"armatlas");
    set(0x5458,2);assert(g_effects.size()==1&&g_effects[0].started==5);
    std::vector<char> pixels(200*160,17);
    ta.GameTime=35;TransportTransferFx::Render(pixels.data(),192,160,200,ta);
    assert(std::count_if(pixels.begin(),pixels.end(),[](char p){return p!=17;})>0);
    assert(std::memcmp(units.data(),originalUnits.data(),sizeof(units))==0);
    // The native a2 mesh is 100 world units below its owner, regardless of
    // terrain sampling. Its round footprint must follow the same bobbing plane.
    auto nativeReference=[&](int top,int bottom) {
        std::vector<char> expected(200*160,17);
        AlliedCursorGeometry::Surface surface={reinterpret_cast<unsigned char*>(expected.data()),192,160,200,{0,0,192,160},{}};
        TransportTransferFxGeometry::Cylinder(surface,{96,top,bottom,100,30},BlueBlends());
        return expected;
    };
    assert(pixels==nativeReference(70,120));
    units[1].ZPos=124;std::fill(pixels.begin(),pixels.end(),17);
    TransportTransferFx::Render(pixels.data(),192,160,200,ta);
    assert(pixels==nativeReference(58,108));
    units[1].ZPos=100;
    ta.GameTime=95;TransportTransferFx::Render(pixels.data(),192,160,200,ta);assert(g_effects.empty());
    set(0x5458,1);assert(g_effects.size()==1);
    ta.GameTime=0;TransportTransferFx::Render(pixels.data(),192,160,200,ta);assert(g_effects.empty());
    units[1].cOwnerID=1;set(0x5458,1);assert(g_effects.empty());units[1].cOwnerID=0;
    units[1].Health=0;set(0x5458,1);assert(g_effects.empty());units[1].Health=100;
    std::strcpy(definitions[1].UnitName,"armcom");set(0x5458,1);assert(g_effects.empty());
    std::strcpy(definitions[1].UnitName,"armatlas");set(0x5458,1);assert(g_effects.size()==1);
    ScriptInstance replacement={};units[1].UnkPTR2=&replacement;
    TransportTransferFx::Render(pixels.data(),192,160,200,ta);assert(g_effects.empty());
    units[1].UnkPTR2=&script;set(0x5458,1);assert(g_effects.size()==1);
    shared.TAProgress=0;TransportTransferFx::Render(pixels.data(),192,160,200,ta);assert(g_effects.empty());
    TransportTransferFx::Shutdown();assert(!g_setHook&&g_effects.empty());
    std::cout<<"Actual runtime magic/fallback ABI, owner binding, repeat suppression, rendering, expiry, reuse and cleanup passed\n";
}
'''
        with tempfile.TemporaryDirectory(prefix="transport-transfer-runtime-") as tmp:
            source = Path(tmp) / "runtime.cpp"
            exe = Path(tmp) / "runtime"
            source.write_text(stubs + production + tests)
            subprocess.run(["g++", "-std=c++17", "-O1", "-g", "-fsanitize=address,undefined", "-fno-omit-frame-pointer", "-I", str(ROOT), str(source), "-o", str(exe)], check=True)
            environment = dict(os.environ, ASAN_OPTIONS="detect_leaks=0", UBSAN_OPTIONS="halt_on_error=1")
            result = subprocess.run([str(exe)], check=True, capture_output=True, text=True, env=environment, timeout=10)
            self.assertIn("Actual runtime magic/fallback ABI", result.stdout)

    def test_actual_geometry_phases_clipping_and_extreme_coordinates(self):
        program = r'''
#include "TransportTransferFxGeometry.h"
#include <algorithm>
#include <cassert>
#include <climits>
#include <iostream>
#include <random>
#include <vector>
namespace G = AlliedCursorGeometry;
namespace B = TransportTransferFxGeometry;
constexpr int W=192,H=160,P=200,GUARD=64;
B::BloomTable blends() {
    B::BloomTable b={};
    for(int a=0;a<32;++a)for(int p=0;p<256;++p)b[a][p]=a?100+a:p;
    return b;
}
std::vector<unsigned char> raster(B::Beam beam,G::Rect clip={0,0,W,H},G::Rect excluded={}) {
    std::vector<unsigned char> data(GUARD+P*H+GUARD,17);
    G::Surface surface={data.data()+GUARD,W,H,P,clip,excluded};
    B::Cylinder(surface,beam,blends());
    for(int i=0;i<GUARD;++i)assert(data[i]==17&&data[data.size()-1-i]==17);
    for(int y=0;y<H;++y)for(int x=0;x<P;++x)
        if(x>=W||!G::Writable(surface,x,y))assert(data[GUARD+y*P+x]==17);
    return data;
}
int changed(const std::vector<unsigned char>& d) { return std::count_if(d.begin(),d.end(),[](unsigned char p){return p!=17;}); }
int main() {
    assert(B::kDurationTicks==90);
    int previous=40;
    for(int tick=0;tick<90;++tick) {
        const int radius=B::Radius({96,30,130,40,tick});
        assert(radius<=previous&&radius>=14);
        if(tick<30)assert(radius==40);
        previous=radius;
    }
    assert(previous==14);
    assert(B::Radius({96,30,130,40,-1})==0&&B::Radius({96,30,130,40,90})==0);
    const auto start=raster({96,30,130,40,0});
    const auto extended=raster({96,30,130,40,30});
    const auto gathered=raster({96,30,130,40,89});
    assert(changed(start)>0&&changed(start)<changed(extended));
    assert(start[GUARD+130*P+96]==17&&extended[GUARD+130*P+96]!=17);
    assert(changed(gathered)<changed(extended));
    assert(extended[GUARD+80*P+130]!=17&&gathered[GUARD+80*P+130]==17);
    // Native TA projects a ground disk with equal X/Z scale.  Use one cap,
    // then compare its horizontal/vertical core and soft bloom numerically.
    const auto circle=raster({96,80,80,40,30});
    auto at=[&](int dx,int dy){return circle[GUARD+(80+dy)*P+96+dx];};
    for(int r=0;r<=40+B::BloomMargin(40);++r)assert(at(r,0)==at(0,r));
    assert(at(0,0)>at(20,0)&&at(20,0)>at(40,0));
    assert(at(40,0)>at(45,0)&&at(45,0)>17&&at(40+B::BloomMargin(40),0)==17);
    const auto ordinary=raster({96,30,130,40,75});
    const auto flash=raster({96,30,130,40,85});
    assert(flash[GUARD+80*P+96]>ordinary[GUARD+80*P+96]);
    G::Palette palette={};
    for(int i=0;i<256;++i)palette[i]={((i>>5)&7)*255/7,((i>>2)&7)*255/7,(i&3)*255/3};
    const auto additive=B::MakeBloomTable(palette);
    for(int background=0;background<256;++background) {
        assert(additive[0][background]==background);
        auto prior=palette[background];
        for(int level=1;level<32;++level) {
            const auto color=palette[additive[level][background]];
            assert(color.blue>=prior.blue);
            assert(3*color.red+6*color.green+color.blue>=3*prior.red+6*prior.green+prior.blue);
            prior=color;
        }
        assert(prior.red==255&&prior.green==255&&prior.blue==255);
    }
    const auto haloBlue=palette[additive[10][0]],whiteCore=palette[additive[31][0]];
    assert(haloBlue.blue>haloBlue.red&&haloBlue.blue>haloBlue.green);
    assert(whiteCore.red==255&&whiteCore.green==255&&whiteCore.blue==255);
    raster({96,30,130,40,45},{20,15,170,145},{80,70,110,95});
    for(auto beam:std::vector<B::Beam>{{96,30,130,0,1},{96,30,130,513,1},{96,130,30,40,1},
        {96,0,4097,40,1},{96,30,130,40,90},{INT_MAX,INT_MIN,INT_MIN+100,40,30},
        {INT_MIN,INT_MAX-100,INT_MAX,40,89},{0,INT_MIN,INT_MAX,40,30}})
        assert(changed(raster(beam))==0);
    std::mt19937 rng(4781);
    for(int i=0;i<1000;++i) {
        int x=static_cast<int>(rng()),top=static_cast<int>(rng());
        if(i%3==0){x=static_cast<int>(rng()%400)-100;top=static_cast<int>(rng()%200)-50;}
        const int span=rng()%4097;
        int bottom=top>INT_MAX-span?INT_MAX:top+span;
        raster({x,top,bottom,static_cast<int>(rng()%515),static_cast<int>(rng()%94)-2},
            {10,10,W-10,H-10},{75,50,115,100});
    }
    std::cout<<"Production geometry phase, clip, exclusion, pitch guards and 1000 extreme-coordinate cases passed\n";
}
'''
        with tempfile.TemporaryDirectory(prefix="transport-transfer-fx-test-") as tmp:
            source = Path(tmp) / "geometry.cpp"
            exe = Path(tmp) / "geometry"
            source.write_text(program)
            subprocess.run(["g++", "-std=c++17", "-O1", "-g", "-fsanitize=address,undefined", "-fno-omit-frame-pointer", "-I", str(ROOT), str(source), "-o", str(exe)], check=True)
            environment = dict(os.environ, ASAN_OPTIONS="detect_leaks=0", UBSAN_OPTIONS="halt_on_error=1")
            result = subprocess.run([str(exe)], check=True, capture_output=True, text=True, env=environment, timeout=10)
            self.assertIn("1000 extreme-coordinate cases passed", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
