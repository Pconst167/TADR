#!/usr/bin/env python3
"""Execute the production COB signal router through the real Win32 hook library.

The fixture owns a synthetic executable page. No TA process is launched or
inspected. Its setter starts with the independently reviewed native 14 bytes;
the continuation records ordinary property calls instead of changing a unit.
SafeSignal is the only controlled production-router dependency. --emit writes
the Win32 fixture for inspection without requiring the Windows MSVC toolchain.
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
PREFIX = bytes.fromhex("8B81400500008B4C2404568B700C")


def router():
    source = (ROOT / "TransportTransferFx.cpp").read_text(encoding="utf-8")
    prefix = re.search(r"kSetValuePrefix\[\]\s*=\s*\{(.*?)\}", source, re.S).group(1)
    assert bytes(int(b, 16) for b in re.findall(r"0x([0-9a-fA-F]{2})", prefix)) == PREFIX
    start = source.index("    int __stdcall CobSetProc(")
    opening = source.index("{", start)
    depth = 1
    end = opening + 1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[start:end]


HARNESS = r'''
#include <windows.h>
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include "hook/hook.h"
#include "TransportTransferFx.h"

struct Model { BYTE prefix[12]; void* unit; };
struct ScriptInstance { BYTE interpreter[0x540]; Model* model; };
static_assert(sizeof(void*)==4,"Run this fixture with the Win32 MSVC toolchain");
static_assert(offsetof(ScriptInstance,model)==0x540,"Native script model");
static_assert(offsetof(Model,unit)==0x0c,"Native model owner");
static ScriptInstance script={};
static Model model={};
static DWORD dummyUnit=0x76543210;
static ScriptInstance* inputScript=&script;
static DWORD inputProperty=0,inputValue=0;
static DWORD nativeCalls=0,nativeProperty=0,nativeValue=0;
static unsigned signalAttempts=0,signalCalls=0;
static ScriptInstance* seenScript=nullptr;
static void* seenUnit=nullptr;
static int seenValue=-1;
static bool signalFault=false;
static void* entry=reinterpret_cast<void*>(0x20480b20u);
static DWORD beforeEsp=0,afterEsp=0,beforeFlags=0,afterFlags=0;
static DWORD afterEax=0,afterEbx=0,afterEcx=0,afterEdx=0,afterEsi=0,afterEdi=0,afterEbp=0;
static WORD beforeFp=0,afterFp=0;
static float fpOne=1.25f,fpTwo=9.5f,outFpOne=0,outFpTwo=0;

void SafeSignal(ScriptInstance* owner,int value)
{
    ++signalAttempts;
    if(signalFault)RaiseException(EXCEPTION_ACCESS_VIOLATION,0,0,nullptr);
    seenScript=owner;
    seenUnit=owner&&owner->model?owner->model->unit:nullptr;
    seenValue=value;
    ++signalCalls;
}

// PRODUCTION_ROUTER

__declspec(naked) void __cdecl Invoke()
{
    __asm {
        pushad
        mov beforeEsp,esp
        fld fpOne
        fld fpTwo
        fnstsw beforeFp
        mov eax,0x13572468
        mov ebx,0x23456789
        mov edx,0x24681357
        mov esi,0x3456789a
        mov edi,0x456789ab
        mov ebp,0x56789abc
        mov ecx,inputScript
        cmp eax,eax
        pushfd
        pop beforeFlags
        push inputValue
        push inputProperty
        call entry
        pushfd
        pop afterFlags
        mov afterEsp,esp
        mov afterEax,eax
        mov afterEbx,ebx
        mov afterEcx,ecx
        mov afterEdx,edx
        mov afterEsi,esi
        mov afterEdi,edi
        mov afterEbp,ebp
        fnstsw afterFp
        fstp outFpTwo
        fstp outFpOne
        popad
        ret
    }
}

void BaseRegisters()
{
    assert(beforeEsp==afterEsp);
    assert(afterEbx==0x23456789u&&afterEdx==0x24681357u);
    assert(afterEsi==0x3456789au&&afterEdi==0x456789abu&&afterEbp==0x56789abcu);
    assert((beforeFp&0x3800u)==(afterFp&0x3800u));
    assert(outFpOne==fpOne&&outFpTwo==fpTwo);
}
void MagicRegisters()
{
    BaseRegisters();
    assert(afterEax==0x13572468u&&afterEcx==reinterpret_cast<DWORD>(inputScript));
    assert(((beforeFlags^afterFlags)&0x0cd5u)==0);
}
void WriteBytes(std::vector<BYTE>& code,std::initializer_list<BYTE> bytes)
{code.insert(code.end(),bytes.begin(),bytes.end());}
void Word(std::vector<BYTE>& code,DWORD value)
{
    const auto* begin=reinterpret_cast<const BYTE*>(&value);
    code.insert(code.end(),begin,begin+4);
}
void ResetRecords()
{
    nativeCalls=nativeProperty=nativeValue=0;
    signalAttempts=signalCalls=0;seenScript=nullptr;seenUnit=nullptr;seenValue=-1;
    signalFault=false;
}
void Ordinary(DWORD property,DWORD value)
{
    ResetRecords();inputProperty=property;inputValue=value;Invoke();BaseRegisters();
    assert(nativeCalls==1&&nativeProperty==property&&nativeValue==value);
    assert(signalAttempts==0&&signalCalls==0);
    assert(afterEax==value&&afterEcx==property);
}

int __cdecl main()
{
    auto* memory=VirtualAlloc(reinterpret_cast<void*>(0x20480000u),0x10000,
        MEM_RESERVE|MEM_COMMIT,PAGE_EXECUTE_READWRITE);
    assert(memory==reinterpret_cast<void*>(0x20480000u));
    script.model=&model;model.unit=&dummyUnit;
    // Independent TotalA.exe setter prefix, followed by a controlled native
    // continuation. It uses the real native PUSH ESI / POP ESI / RET 8 ABI.
    const BYTE prefix[]={0x8b,0x81,0x40,0x05,0,0,0x8b,0x4c,0x24,0x04,0x56,0x8b,0x70,0x0c};
    std::vector<BYTE> code(prefix,prefix+sizeof(prefix));
    WriteBytes(code,{0x89,0x0d});Word(code,reinterpret_cast<DWORD>(&nativeProperty));
    WriteBytes(code,{0x8b,0x44,0x24,0x0c,0xa3});Word(code,reinterpret_cast<DWORD>(&nativeValue));
    WriteBytes(code,{0xff,0x05});Word(code,reinterpret_cast<DWORD>(&nativeCalls));
    WriteBytes(code,{0x5e,0xc2,0x08,0x00});
    std::memcpy(entry,code.data(),code.size());
    assert(FlushInstructionCache(GetCurrentProcess(),entry,code.size()));
    Ordinary(6,1);Ordinary(20,0);Ordinary(102,77);
    {
        InlineSingleHook hook(reinterpret_cast<DWORD>(entry),6,INLINE_5BYTESLAGGERJMP,CobSetProc);
        assert(hook.m_NewBytes_Pbyte&&std::memcmp(entry,hook.m_NewBytes_Pbyte,5)==0);
        assert(FlushInstructionCache(GetCurrentProcess(),entry,code.size()));
        for(int value:{0,1,2,7})
        {
            ResetRecords();inputProperty=TransportTransferFx::kCobProperty;inputValue=value;
            Invoke();MagicRegisters();
            assert(nativeCalls==0&&signalCalls==1&&signalAttempts==1);
            assert(seenScript==&script&&seenUnit==&dummyUnit&&seenValue==value);
        }
        Ordinary(6,1);Ordinary(20,0);Ordinary(102,77);Ordinary(0xffffffffu,123);
        // A signal-side read fault falls back to the intact original setter.
        ResetRecords();signalFault=true;inputProperty=TransportTransferFx::kCobProperty;inputValue=2;
        Invoke();BaseRegisters();
        assert(nativeCalls==1&&nativeProperty==TransportTransferFx::kCobProperty&&nativeValue==2);
        assert(signalAttempts==1&&signalCalls==0);
        assert(CobSetProc(nullptr)==0);
        InlineX86StackBuffer invalid={};invalid.Esp=1;
        const auto unchanged=invalid;
        assert(CobSetProc(&invalid)==0&&std::memcmp(&unchanged,&invalid,sizeof(invalid))==0);
    }
    assert(std::memcmp(entry,code.data(),code.size())==0);
    assert(FlushInstructionCache(GetCurrentProcess(),entry,code.size()));
    Ordinary(6,1);Ordinary(102,77);
    assert(VirtualFree(memory,0,MEM_RELEASE));
    std::puts("Transport signal native Win32: production router + real InlineSingleHook; magic ret8, exact script/model/unit/value, ordinary fallback, ESP/EBP/EBX/ESI/EDI/ECX/EAX/EDX/flags, x87 values/TOP, read-fault fallback and byte rollback passed");
}
'''


def emit(folder):
    folder.mkdir(parents=True, exist_ok=True)
    cpp = folder / "transport-transfer-fx-native.cpp"
    cpp.write_text(HARNESS.replace("// PRODUCTION_ROUTER", router()), encoding="utf-8")
    hooks = []
    preamble = "#include <windows.h>\n#include <cstdio>\n#include <cstring>\ntypedef unsigned char byte;\n"
    for name in ("Hook.cpp", "InlineHook.cpp", "etc.cpp"):
        original = (ROOT / "hook" / name).read_text(encoding="utf-8")
        include = '#include "..\\oddraw.h"'
        assert original.count(include) == 1
        copied = folder / name
        copied.write_text(original.replace(include, preamble), encoding="utf-8")
        hooks.append(copied)
    return cpp, hooks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emit", type=Path)
    args = parser.parse_args()
    if args.emit:
        cpp, _ = emit(args.emit.resolve())
        print(f"Generated native fixture: {cpp}")
        return
    if os.name != "nt":
        raise SystemExit("This check requires the existing Windows Win32 MSVC toolchain")
    with tempfile.TemporaryDirectory(prefix="transport-transfer-fx-native-") as directory:
        folder = Path(directory)
        cpp, hooks = emit(folder)
        binary = folder / "transport-transfer-fx-native.exe"
        subprocess.run(["cl", "/nologo", "/utf-8", "/std:c++17", "/EHsc", "/W3", "/O2", "/Gz", "/Oy-", "/MT",
            "/D_CRT_SECURE_NO_WARNINGS", "/I" + str(ROOT), "/I" + str(ROOT / "hook"), str(cpp),
            *(str(hook) for hook in hooks), "/Fe:" + str(binary), "/link", "/BASE:0x10000000",
            "/DYNAMICBASE:NO", "/FIXED", "kernel32.lib", "user32.lib", "advapi32.lib"], cwd=folder, check=True)
        subprocess.run([str(binary)], cwd=folder, check=True)


if __name__ == "__main__":
    main()
