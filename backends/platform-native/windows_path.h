#pragma once
#include <stddef.h>
#include <wchar.h>

// Component grammar shared with the portable policy test. The open path
// still requires a directory handle and checks the returned object.
static int bs_drive_absolute(const wchar_t *s, size_t n) {
    return n >= 3 && ((s[0]>=L'A' && s[0]<=L'Z') || (s[0]>=L'a' && s[0]<=L'z')) &&
           s[1]==L':' && (s[2]==L'/' || s[2]==L'\\');
}

static int bs_device_name(const wchar_t *s, size_t n) {
    wchar_t stem[9];
    size_t i = 0;
    while (i < n && s[i] != L'.' && s[i] != L' ') {
        if (i == 8) return 0;
        wchar_t c = s[i];
        stem[i++] = c >= L'a' && c <= L'z' ? c - 32 : c;
    }
    stem[i] = 0;
    if (!wcscmp(stem,L"CON") || !wcscmp(stem,L"AUX") || !wcscmp(stem,L"NUL") ||
        !wcscmp(stem,L"PRN") || !wcscmp(stem,L"CONIN$") || !wcscmp(stem,L"CONOUT$") ||
        !wcscmp(stem,L"CLOCK$")) return 1;
    if (i!=4 || (wcsncmp(stem,L"COM",3) && wcsncmp(stem,L"LPT",3))) return 0;
    return (stem[3]>=L'0' && stem[3]<=L'9') || stem[3]==0xb9 || stem[3]==0xb2 || stem[3]==0xb3;
}

// Only the trusted mount accepts backslashes. Asset keys always use '/'.
static int bs_windows_parts(const wchar_t *s, size_t n, int mount) {
    if (!s || !n || n>4096) return 0;
    size_t first = 0;
    for (size_t i=0; i<=n; ++i) {
        if (i<n && s[i]!=L'/' && !(mount && s[i]==L'\\')) {
            if (s[i]<32 || wcschr(L"\\:*?\"<>|",s[i])) return 0;
            continue;
        }
        if (first==i || i-first>255 || s[i-1]==L' ' || s[i-1]==L'.' ||
            bs_device_name(s+first,i-first)) return 0;
        first = i+1;
    }
    return 1;
}
