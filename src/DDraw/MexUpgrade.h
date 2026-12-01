#pragma once

struct TAdynmemStruct;
struct _MOUSEEVENT;
struct _OFFSCREEN;
struct UnitStruct;
struct UnitOrdersStruct;

namespace MexUpgrade
{
    struct Preview
    {
        int type = 0;
        int x = 0, y = 0, z = 0;
        bool valid = false;
    };

    bool Enabled();
    bool CheckingSite();
    void OnGameTeardown();
    void ClearPreview();
    bool GetPreview(TAdynmemStruct* ta, Preview& preview);
    void DrawFeedback(TAdynmemStruct* ta, _OFFSCREEN* surface);
    bool IsQueuedBuild(const TAdynmemStruct* ta, const UnitStruct* constructor, const UnitOrdersStruct* preceding);
    bool TryCommand(TAdynmemStruct* ta, const _MOUSEEVENT* mouse);
}
