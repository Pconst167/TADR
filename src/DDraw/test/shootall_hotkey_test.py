#!/usr/bin/env python3
"""Exercise the production keyboard handler against mock native/UI bridges."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent

HARNESS = r'''
#include <cassert>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <string>
#include <vector>
using HWND = void*; using UINT = unsigned; using WPARAM = unsigned long;
using LPARAM = long; struct RECT {};
enum {
    VK_BACK=8, VK_SHIFT=16, VK_CONTROL=17, VK_MENU=18, VK_CAPITAL=20,
    VK_LWIN=91, VK_SLEEP=95, VK_F10=121, VK_LSHIFT=160, VK_RMENU=165,
    WM_KILLFOCUS=8, WM_CANCELMODE=31, WM_ACTIVATEAPP=28, WM_KEYDOWN=256,
    WM_KEYUP=257, WM_CHAR=258, WM_SYSKEYDOWN=260, WM_SYSKEYUP=261, WM_SYSCHAR=262,
    TAInGame=2, Player_LocalHuman=1, WATCH=32
};
namespace softwaredebugmode { enum {Shootall=0x400}; }
struct Info {unsigned PropertyMask=0;};
struct PlayerStruct {int PlayerActive=1,My_PlayerType=Player_LocalHuman;Info* PlayerInfo=nullptr;};
struct GUI0IDControl {int width=128,xpos=0,height=768;};
struct GUIMEMSTRUCT {char GUIName[16]={};GUI0IDControl* ControlsAry=nullptr;};
struct TAdynmemStruct {
    int LocalHumanPlayer_PlayerID=0;PlayerStruct Players[10];unsigned short SoftwareDebugMode=0x31;
    struct {GUIMEMSTRUCT* TheActive_GUIMEM=nullptr;} desktopGUI;
};
struct Shared {int TAProgress=TAInGame;bool PlayingDemo=false;int ehaOff=0;};
struct Local {bool CompatibleVersion=true;void* Dialog=nullptr;void* Whiteboard=nullptr;};
struct Dialog {bool shown=false;bool IsShow(RECT*){return shown;}};
struct VoteDialog {bool shown=false;bool IsVisible(){return shown;}};
struct AlliesWhiteboard {bool input=false;bool IsInputActive(){return input;}};
struct Config {int key='P';int GetIniInt(const char* name,int def){assert(std::strcmp(name,"ShootAllKey")==0);assert(def=='P');return key;}};
Shared shared;Shared* DataShare=&shared;Local local;Local* LocalShare=&local;
Info info;TAdynmemStruct ta;TAdynmemStruct* current=&ta;TAdynmemStruct** TAmainStruct_PtrPtr=&current;
Config config;Config* MyConfig=&config;VoteDialog vote;VoteDialog* g_VoteDialog=nullptr;
HWND window=reinterpret_cast<HWND>(1),foreground=window;
bool control=false,shift=false,alt=true;
HWND GetForegroundWindow(){return foreground;}
short GetAsyncKeyState(int key){return (key==VK_CONTROL?control:key==VK_SHIFT?shift:alt)?short(0x8000):0;}
std::vector<std::string> logs,notices;
struct IDDrawSurface {static void OutptTxt(const char* text){logs.emplace_back(text);}};
int commands=0;
int CallInternalCommandHandler(const char* text,int level){
    assert(std::strcmp(text,"shootall")==0&&level==1);++commands;
    ta.SoftwareDebugMode^=softwaredebugmode::Shootall;return 1;
}
void NewChatText(char* text,char channel,short zero,char player){
    assert(channel==2&&zero==0&&player==0);notices.emplace_back(text);
}

// PRODUCTION

constexpr LPARAM scan=0x19L<<16;
bool down(int key='P',LPARAM flags=scan){return ShootAllHotkey::Message(window,WM_KEYDOWN,key,flags);}
void release(int key='P',UINT message=WM_KEYUP){assert(ShootAllHotkey::OwnedMessage(message,key,scan));}
int main(int argc,char** argv){
    ta.Players[0].PlayerInfo=&info;
    if(argc>1)config.key=std::atoi(argv[1]);
#if !SHOOTALL_HOTKEY_ENABLE
    assert(!down());assert(!ShootAllHotkey::OwnedMessage(WM_KEYUP,'P',scan));
    assert(commands==0&&logs.empty()&&notices.empty());
#else
    if(config.key==0){assert(!down());assert(commands==0);return 0;}
    assert(!down('G'));assert(commands==0);
    assert(down());assert(commands==1&&ta.SoftwareDebugMode==0x431);
    assert(notices.back()=="ShootAll: ON");
    // The window prepass consumes repeats, characters and release even if a
    // modifier changes or a modal takes over after the accepted press.
    shift=true;
    assert(ShootAllHotkey::OwnedMessage(WM_KEYDOWN,'P',scan|(1L<<30)));
    assert(ShootAllHotkey::OwnedMessage(WM_SYSKEYDOWN,'P',scan));
    assert(!ShootAllHotkey::OwnedMessage(WM_KEYDOWN,'G',0x22L<<16));
    assert(ShootAllHotkey::OwnedMessage(WM_SYSCHAR,'p',scan)); // P remains owned while another key is pressed.
    assert(ShootAllHotkey::OwnedMessage(WM_CHAR,'x',scan));
    assert(!ShootAllHotkey::OwnedMessage(WM_CHAR,'y',0x20L<<16));
    alt=false;release();shift=false;assert(commands==1);
    assert(ShootAllHotkey::OwnedMessage(WM_SYSCHAR,'p',scan)); // queued after release
    assert(!ShootAllHotkey::OwnedMessage(WM_KEYDOWN,'P',scan));
    assert(!ShootAllHotkey::OwnedMessage(WM_CHAR,'p',scan)); // new plain P is untouched
    assert(!down()); // Plain P remains the native Patrol command.
    assert(!down(VK_F10)); // F10 remains the mod debug overlay.
    alt=true;
    assert(!down(VK_F10));
    assert(ShootAllHotkey::Message(window,WM_SYSKEYDOWN,'P',scan));
    assert(ShootAllHotkey::OwnedMessage(WM_SYSCHAR,'p',scan));
    release('P',WM_SYSKEYUP);assert(commands==2&&ta.SoftwareDebugMode==0x31);
    assert(notices.back()=="ShootAll: OFF");
    for(bool* modifier:{&control,&shift}){*modifier=true;assert(!down());*modifier=false;}
    alt=false;assert(!ShootAllHotkey::Message(window,WM_SYSKEYDOWN,'P',scan));alt=true;
    assert(!down('P',scan|(1L<<30)));assert(commands==2);
    shared.PlayingDemo=true;assert(!down());shared.PlayingDemo=false;
    shared.ehaOff=1;assert(!down());shared.ehaOff=0;
    shared.TAProgress=0;assert(!down());shared.TAProgress=TAInGame;
    info.PropertyMask=WATCH;assert(!down());info.PropertyMask=0;
    ta.Players[0].PlayerActive=0;assert(!down());ta.Players[0].PlayerActive=1;
    ta.Players[0].My_PlayerType=0;assert(!down());ta.Players[0].My_PlayerType=Player_LocalHuman;
    ta.Players[0].PlayerInfo=nullptr;assert(!down());ta.Players[0].PlayerInfo=&info;
    local.CompatibleVersion=false;assert(!down());local.CompatibleVersion=true;
    ta.LocalHumanPlayer_PlayerID=10;assert(!down());ta.LocalHumanPlayer_PlayerID=0;
    foreground=nullptr;assert(!down());foreground=window;
    current=nullptr;assert(!down());current=&ta;
    Shared* saved=DataShare;DataShare=nullptr;assert(!down());DataShare=saved;
    Dialog dialog;dialog.shown=true;local.Dialog=&dialog;assert(!down());local.Dialog=nullptr;
    g_VoteDialog=&vote;vote.shown=true;assert(!down());g_VoteDialog=nullptr;
    AlliesWhiteboard board;board.input=true;local.Whiteboard=&board;assert(!down());local.Whiteboard=nullptr;
    GUI0IDControl panel;GUIMEMSTRUCT gui;gui.ControlsAry=&panel;ta.desktopGUI.TheActive_GUIMEM=&gui;
    std::strcpy(gui.GUIName,"TALK");assert(!down());gui.GUIName[0]=0;
    panel.width=800;assert(!down());panel.width=128;
    assert(down());release();assert(commands==3);
    ta.desktopGUI.TheActive_GUIMEM=nullptr;
    // Keyboard state is not a cached feature state. A console/menu change is
    // reflected in the next native command and its local status message.
    ta.SoftwareDebugMode=0x431;assert(down());release();assert(notices.back()=="ShootAll: OFF");
    for(UINT reset:{WM_KILLFOCUS,WM_CANCELMODE,WM_ACTIVATEAPP}){
        assert(down());assert(!ShootAllHotkey::OwnedMessage(reset,0,0));
        assert(!ShootAllHotkey::OwnedMessage(WM_KEYUP,'P',scan));
        assert(!down('P',scan|(1L<<30)));
    }
    assert(logs.size()==1&&logs[0]=="[ShootAllHotkey] build=alt-p-v2");
#endif
    std::cout<<"Production shootall hotkey checks passed\n";
}
'''


def main():
    production = (ROOT / 'ShootAllHotkey.h').read_text()
    production = '\n'.join(line for line in production.splitlines() if not line.startswith('#include') and line != '#pragma once')
    production = production.replace('__try', 'try').replace('__except (EXCEPTION_EXECUTE_HANDLER)', 'catch (...)')
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        source = folder / 'test.cpp'
        source.write_text(HARNESS.replace('// PRODUCTION', production))
        for enabled in (0, 1):
            binary = folder / ('test-' + str(enabled))
            command = shlex.split(os.environ.get('CXX', 'g++')) + [
                '-std=c++17', '-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter',
                '-fsanitize=address,undefined', '-g', '-DSHOOTALL_HOTKEY_ENABLE=' + str(enabled),
                str(source), '-o', str(binary)]
            subprocess.run(command, check=True)
            for args in ((), ('0',), ('1',), ('-1',), ('255',), ('16',)) if enabled else ((),):
                subprocess.run([str(binary), *args], check=True)
    print('Enabled/disabled handler, key validation, native toggle, repeats, focus and UI guards passed')


if __name__ == '__main__':
    main()
