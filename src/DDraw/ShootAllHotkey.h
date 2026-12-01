#pragma once

#include <cstring>

// Included by the window-procedure translation unit after the native bridges.
namespace ShootAllHotkey
{
#if SHOOTALL_HOTKEY_ENABLE
    namespace Detail
    {
        inline WPARAM& OwnedKey() { static WPARAM value = 0; return value; }
        inline unsigned& OwnedScan() { static unsigned value = 0; return value; }

        inline int ConfiguredKey()
        {
            static const int key = []() {
                const int configured = MyConfig ? MyConfig->GetIniInt("ShootAllKey", 'P') : 'P';
                IDDrawSurface::OutptTxt("[ShootAllHotkey] build=alt-p-v2");
                // Zero disables the binding. Mouse buttons and modifier keys
                // are not suitable Alt-key commands.
                if (configured == 0) return 0;
                if (configured < VK_BACK || configured > 0xFE
                    || configured == VK_SHIFT || configured == VK_CONTROL
                    || configured == VK_MENU || configured == VK_CAPITAL
                    || (configured >= VK_LWIN && configured <= VK_SLEEP)
                    || (configured >= VK_LSHIFT && configured <= VK_RMENU)) return int('P');
                return configured;
            }();
            return key;
        }

        inline bool Allowed(HWND window, TAdynmemStruct* ta)
        {
            if (!DataShare || !LocalShare || !ta || !LocalShare->CompatibleVersion
                || DataShare->TAProgress != TAInGame || DataShare->PlayingDemo
                || DataShare->ehaOff == 1 || GetForegroundWindow() != window) return false;
            const int player = ta->LocalHumanPlayer_PlayerID;
            if (player < 0 || player >= 10) return false;
            const PlayerStruct& owner = ta->Players[player];
            if (!owner.PlayerActive || owner.My_PlayerType != Player_LocalHuman
                || !owner.PlayerInfo || (owner.PlayerInfo->PropertyMask & WATCH)) return false;
            if (LocalShare->Dialog)
            {
                RECT rect = {};
                if (static_cast<Dialog*>(LocalShare->Dialog)->IsShow(&rect)) return false;
            }
            if (g_VoteDialog && g_VoteDialog->IsVisible()) return false;
            if (LocalShare->Whiteboard
                && static_cast<AlliesWhiteboard*>(LocalShare->Whiteboard)->IsInputActive()) return false;
            // Native chat, options and other modal GUIs cover the battlefield.
            // Build/order sidebar layers may remain active during normal play.
            const GUIMEMSTRUCT* gui = ta->desktopGUI.TheActive_GUIMEM;
            if (!gui) return true;
            if (!gui->ControlsAry || std::memcmp(gui->GUIName, "TALK", 4) == 0) return false;
            const GUI0IDControl& panel = gui->ControlsAry[0];
            return panel.width > 0 && panel.width <= 128 && panel.xpos >= 0
                && panel.xpos < 128 && panel.height > 0;
        }
    }
#endif

    // Run before other input consumers so releases cannot get lost when a
    // dialog opens after the initial press. Never issue a command here.
    inline bool OwnedMessage(UINT message, WPARAM key, LPARAM flags)
    {
#if SHOOTALL_HOTKEY_ENABLE
        if (message == WM_KILLFOCUS || message == WM_CANCELMODE
            || (message == WM_ACTIVATEAPP && !key))
        {
            Detail::OwnedKey() = 0;
            Detail::OwnedScan() = 0;
            return false;
        }
        // TranslateMessage may queue the character behind an already queued
        // key-up. Retain its scan code through release, until another press.
        if ((message == WM_KEYDOWN || message == WM_SYSKEYDOWN) && !Detail::OwnedKey())
            Detail::OwnedScan() = 0;
        if ((message == WM_CHAR || message == WM_SYSCHAR) && Detail::OwnedScan()
            && ((static_cast<unsigned long>(flags) >> 16) & 0x1FFu) == Detail::OwnedScan()) return true;
        if (!Detail::OwnedKey()) return false;
        if ((message == WM_KEYUP || message == WM_SYSKEYUP) && key == Detail::OwnedKey())
        {
            Detail::OwnedKey() = 0;
            return true;
        }
        if ((message == WM_KEYDOWN || message == WM_SYSKEYDOWN) && key == Detail::OwnedKey()) return true;
#endif
        return false;
    }

    // Called after the normal dialog/whiteboard handlers. A held key toggles
    // exactly once. Plain keys, Ctrl/Shift variants and repeats inherited after
    // focus changes do not become new presses.
    inline bool Message(HWND window, UINT message, WPARAM key, LPARAM flags)
    {
#if SHOOTALL_HOTKEY_ENABLE
        if ((message != WM_KEYDOWN && message != WM_SYSKEYDOWN)
            || key != static_cast<WPARAM>(Detail::ConfiguredKey()) || !key) return false;
        if ((flags & (1L << 30)) || (GetAsyncKeyState(VK_CONTROL) & 0x8000)
            || (GetAsyncKeyState(VK_SHIFT) & 0x8000) || !(GetAsyncKeyState(VK_MENU) & 0x8000)) return false;
        __try
        {
            TAdynmemStruct* ta = TAmainStruct_PtrPtr ? *TAmainStruct_PtrPtr : nullptr;
            if (!Detail::Allowed(window, ta)) return false;
            Detail::OwnedKey() = key;
            Detail::OwnedScan() = (static_cast<unsigned long>(flags) >> 16) & 0x1FFu;
            // Use precisely the existing command path; do not rewrite the
            // game's flag or broadcast a chat message to the other players.
            CallInternalCommandHandler("shootall", 1);
            char enabled[] = "ShootAll: ON";
            char disabled[] = "ShootAll: OFF";
            NewChatText((ta->SoftwareDebugMode & softwaredebugmode::Shootall) ? enabled : disabled,
                2, 0, static_cast<char>(ta->LocalHumanPlayer_PlayerID));
            return true;
        }
        __except (EXCEPTION_EXECUTE_HANDLER) { return Detail::OwnedKey() == key; }
#endif
        return false;
    }
}
