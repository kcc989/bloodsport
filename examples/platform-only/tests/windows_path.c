#include <assert.h>
#include "windows_path.h"

int main(void) {
    const wchar_t *bad[] = {L"",L".",L"..",L"a/../b",L"a/./b",L"a//b",L"a/",L"/root",
        L"C:relative",L"C:/absolute",L"\\\\server\\share",L"\\\\?\\C:\\x",L"a\\b",
        L"data:stream",L"a|b",L"wild?card",L"x*",L"x.",L"file ",L"sub/nul.txt",
        L"COM1",L"con .txt",L"conin$",L"conout$.txt",L"AUX",L"lpt\u00b2.bin",L"x\t"};
    for (size_t i=0; i<sizeof bad/sizeof *bad; ++i)
        assert(!bs_windows_parts(bad[i],wcslen(bad[i]),0));
    assert(!bs_windows_parts(L"a\0b",3,0));
    assert(bs_windows_parts(L"music/.hidden",13,0));
    assert(bs_windows_parts(L"\u732b/box.bin",9,0));
    assert(bs_windows_parts(L"room\\assets",11,1));
    assert(bs_drive_absolute(L"C:\\",3));
    assert(!bs_drive_absolute(L"\\\\server",8));
    wchar_t long_name[256];
    wmemset(long_name,L'a',256);
    assert(bs_windows_parts(long_name,255,0));
    assert(!bs_windows_parts(long_name,256,0));
}
