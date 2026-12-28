// Windows 10+ local-drive adapter. Included only by files.c on Windows.
// Pin the drive, then pass exactly one validated component to each NT open.
// Never validate by string-prefix comparison or reopen a previously checked path.
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <winternl.h>
#include <process.h>
#include <string.h>
#include "windows_path.h"

#ifndef OBJ_DONT_REPARSE
#define OBJ_DONT_REPARSE 0x1000L
#endif

typedef NTSTATUS (NTAPI *OpenRelative)(PHANDLE, ACCESS_MASK, POBJECT_ATTRIBUTES,
    PIO_STATUS_BLOCK, PLARGE_INTEGER, ULONG, ULONG, ULONG, ULONG, PVOID, ULONG);

typedef struct { uint32_t id; HANDLE handle; } Root;
static Root roots[32];
static uint32_t next_root = 1;

static Root *root_slot(uint32_t id) {
    for (size_t i=0; i<32; ++i) if (roots[i].id==id) return &roots[i];
    return NULL;
}

static int check_handle(HANDLE h, int directory, uint64_t *size) {
    BY_HANDLE_FILE_INFORMATION info;
    if (GetFileType(h)!=FILE_TYPE_DISK || !GetFileInformationByHandle(h,&info)) return -4;
    DWORD flags = info.dwFileAttributes;
    if (flags & (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DEVICE)) return -4;
    if (!!(flags & FILE_ATTRIBUTE_DIRECTORY)!=directory) return -4;
    if (!directory) {
        if (info.nNumberOfLinks!=1) return -4;
        *size = ((uint64_t)info.nFileSizeHigh<<32) | info.nFileSizeLow;
        if (*size>INT64_MAX-16) return -1;
    }
    return 0;
}

static int relative_open(HANDLE parent, wchar_t *name, size_t n, int directory,
                         HANDLE *out, uint64_t *size) {
    HMODULE nt = GetModuleHandleW(L"ntdll.dll");
    FARPROC proc = nt ? GetProcAddress(nt,"NtCreateFile") : NULL;
    OpenRelative open;
    _Static_assert(sizeof open == sizeof proc,"Windows function pointer size");
    memcpy(&open,&proc,sizeof open);
    if (!open) return -6;
    UNICODE_STRING part;
    part.Buffer = name;
    part.Length = part.MaximumLength = (USHORT)(n*sizeof(wchar_t));
    OBJECT_ATTRIBUTES attrs = {0};
    attrs.Length = sizeof attrs;
    attrs.RootDirectory = parent;
    attrs.ObjectName = &part;
    attrs.Attributes = OBJ_CASE_INSENSITIVE | OBJ_DONT_REPARSE;
    IO_STATUS_BLOCK io = {0};
    HANDLE h = NULL;
    // No FILE_SHARE_DELETE. Pin every directory until the leaf is acquired.
    NTSTATUS status = open(&h,FILE_READ_ATTRIBUTES | SYNCHRONIZE |
        (directory ? FILE_TRAVERSE : FILE_READ_DATA),&attrs,&io,NULL,0,
        FILE_SHARE_READ | (directory ? FILE_SHARE_WRITE : 0),FILE_OPEN,
        FILE_OPEN_REPARSE_POINT | FILE_SYNCHRONOUS_IO_NONALERT |
        (directory ? FILE_DIRECTORY_FILE : FILE_NON_DIRECTORY_FILE),NULL,0);
    if (status!=0) {
        if (h && h!=INVALID_HANDLE_VALUE) CloseHandle(h);
        switch ((ULONG)status) {
            case 0xc0000034: case 0xc000003a: return -3; // object/path not found
            case 0xc000000d: return -6; // no support for requested flags
            default: return -4;
        }
    }
    int result = check_handle(h,directory,size);
    if (result) CloseHandle(h);
    else *out = h;
    return result;
}

static int walk(HANDLE root, wchar_t *parts, size_t n, int mount, HANDLE *out, uint64_t *size) {
    if (!bs_windows_parts(parts,n,mount)) return -2;
    HANDLE held[2048]; // at most 2048 components in 4096 validated characters
    size_t count=0, start=0;
    int result=-2;
    for (size_t i=0; i<=n; ++i) {
        if (i<n && parts[i]!=L'/' && parts[i]!=L'\\') continue;
        HANDLE parent = count ? held[count-1] : root;
        result = relative_open(parent,parts+start,i-start,mount || i<n,&held[count],size);
        if (result) break;
        ++count;
        start = i+1;
    }
    if (!result) *out = held[--count];
    while (count) CloseHandle(held[--count]);
    return result;
}

static int decode(const uint8_t *bytes, size_t len, wchar_t *wide) {
    if (!bytes || !len || len>4096 || memchr(bytes,0,len)) return 0;
    return MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,(const char *)bytes,(int)len,wide,4096);
}

int64_t bs_files_root(const uint8_t *path, size_t len) {
    Root *slot = root_slot(0);
    if (!slot || !next_root) return -1;
    wchar_t name[4096], full[4097];
    size_t n = decode(path,len,name);
    if (!n) return -2;
    if (bs_drive_absolute(name,n)) {
        wmemcpy(full,name,n);
    } else {
        DWORD cwd = GetCurrentDirectoryW(4097,full);
        if (!cwd || cwd>4096 || !bs_drive_absolute(full,cwd)) return -6;
        size_t at = cwd;
        if (n!=1 || name[0]!=L'.') {
            if (!bs_windows_parts(name,n,1)) return -2;
            if (full[at-1]!=L'\\') full[at++]=L'\\';
            if (at+n>4096) return -2;
            wmemcpy(full+at,name,n);
            at+=n;
        }
        n=at;
    }
    wchar_t drive[] = {full[0],L':',L'\\',0};
    UINT type = GetDriveTypeW(drive);
    if (type!=DRIVE_FIXED && type!=DRIVE_REMOVABLE) return -6;
    HANDLE base = CreateFileW(drive,FILE_TRAVERSE | FILE_READ_ATTRIBUTES | SYNCHRONIZE,
        FILE_SHARE_READ | FILE_SHARE_WRITE,NULL,OPEN_EXISTING,
        FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT,NULL);
    if (base==INVALID_HANDLE_VALUE) return -4;
    int result = check_handle(base,1,NULL);
    HANDLE root = base;
    if (!result && n>3) result = walk(base,full+3,n-3,1,&root,NULL);
    if (result || n>3) CloseHandle(base);
    if (result) return result;
    slot->handle = root;
    slot->id = next_root++;
    return slot->id;
}

int32_t bs_files_close(uint32_t id) {
    Root *slot = root_slot(id);
    if (!id || !slot) return -5;
    slot->id=0;
    return CloseHandle(slot->handle) ? 1 : -1;
}

static int key(const uint8_t *bytes, size_t len, wchar_t *name) {
    int n = decode(bytes,len,name);
    if (!n || !bs_windows_parts(name,(size_t)n,0)) return 0;
    size_t part=0;
    for (size_t i=0; i<len; ++i) {
        if (bytes[i]=='/') part=0;
        else if (++part>255) return 0;
    }
    return n;
}

int64_t bs_files_read(uint32_t id, const uint8_t *name, size_t len, uint8_t *out, size_t cap) {
    Root *slot = root_slot(id);
    if (!id || !slot) return -5;
    wchar_t wide[4096];
    int n = key(name,len,wide);
    if (!n || (cap && !out)) return -2;
    HANDLE file;
    uint64_t size;
    int error = walk(slot->handle,wide,(size_t)n,0,&file,&size);
    if (error) return error;
    int64_t result = (int64_t)size;
    if (size>cap) result = -16-(int64_t)size;
    else for (size_t used=0; used<size;) {
        DWORD got;
        DWORD want = size-used>65536 ? 65536 : (DWORD)(size-used);
        if (!ReadFile(file,out+used,want,&got,NULL) || !got) { result=-1; break; }
        used+=got;
    }
    CloseHandle(file);
    return result;
}

// One worker per bounded slot. Only the main thread manages tokens. The
// worker owns a duplicate root and publishes at most one chunk at a time.
enum { PENDING=-7, CANCELLED=-8, TOO_LARGE=-9 };
typedef struct {
    uint32_t token;
    HANDLE root, thread;
    SRWLOCK lock;
    CONDITION_VARIABLE drained;
    wchar_t name[4096];
    size_t len, offset;
    uint64_t limit, start;
    uint8_t data[65536];
    int status;
} WinStream;

static WinStream streams[8];
static uint32_t next_token = 1;
static WinStream *stream_slot(uint32_t token) {
    for (size_t i=0; i<8; ++i) if (streams[i].token==token) return &streams[i];
    return NULL;
}

static int produce(WinStream *s, HANDLE file, uint64_t left) {
    if (left>s->limit) return TOO_LARGE;
    if (s->start>left) return -14;
    if (s->start) {
        // check_handle bounded the entire file below INT64_MAX. Seek only
        // on the worker's private synchronous handle, never reopen the key.
        LARGE_INTEGER position, actual;
        position.QuadPart = (LONGLONG)s->start;
        if (!SetFilePointerEx(file,position,&actual,FILE_BEGIN) ||
            actual.QuadPart!=position.QuadPart) return -1;
        left-=s->start;
    }
    while (left) {
        DWORD got;
        DWORD want = left>sizeof s->data ? (DWORD)sizeof s->data : (DWORD)left;
        if (!ReadFile(file,s->data,want,&got,NULL) || !got) return -1;
        left-=got;
        AcquireSRWLockExclusive(&s->lock);
        if (s->status==PENDING) {
            s->offset=0;
            s->status=(int)got;
            while (s->status>0) {
                if (!SleepConditionVariableSRW(&s->drained,&s->lock,INFINITE,0)) {
                    s->status=-1;
                    break;
                }
            }
        }
        int state = s->status;
        ReleaseSRWLockExclusive(&s->lock);
        if (state!=PENDING) return state;
    }
    return 0;
}

static unsigned __stdcall worker(void *arg) {
    WinStream *s = arg;
    HANDLE file;
    uint64_t size;
    int result = walk(s->root,s->name,s->len,0,&file,&size);
    CloseHandle(s->root);
    if (!result) {
        result = produce(s,file,size);
        CloseHandle(file);
    }
    AcquireSRWLockExclusive(&s->lock);
    if (s->status==PENDING) s->status=result;
    ReleaseSRWLockExclusive(&s->lock);
    return 0;
}

int64_t bs_files_begin(uint32_t id, const uint8_t *name, size_t len, uint64_t limit) {
    return bs_files_begin_at(id,name,len,limit,0);
}

int64_t bs_files_begin_at(uint32_t id, const uint8_t *name, size_t len, uint64_t limit, uint64_t start) {
    Root *root = root_slot(id);
    if (!id || !root) return -5;
    WinStream *s = stream_slot(0);
    if (!s || !next_token) return -1;
    s->len = key(name,len,s->name);
    if (!s->len) return -2;
    HANDLE process = GetCurrentProcess();
    if (!DuplicateHandle(process,root->handle,process,&s->root,0,FALSE,DUPLICATE_SAME_ACCESS))
        return -1;
    InitializeSRWLock(&s->lock);
    InitializeConditionVariable(&s->drained);
    s->limit=limit;
    s->start=start;
    s->status=PENDING;
    s->thread=(HANDLE)_beginthreadex(NULL,0,worker,s,0,NULL);
    if (!s->thread) { CloseHandle(s->root); return -1; }
    s->token=next_token++;
    return s->token;
}

int64_t bs_files_poll(uint32_t token, uint8_t *out, size_t capacity) {
    WinStream *s=stream_slot(token);
    if (!token || !s) return -5;
    if (!out || !capacity) return -1;
    AcquireSRWLockExclusive(&s->lock);
    int result=s->status;
    if (result>0) {
        if ((size_t)result>capacity) result=(int)capacity;
        memcpy(out,s->data+s->offset,(size_t)result);
        s->offset+=(size_t)result;
        s->status-=result;
        if (!s->status) {
            s->status=PENDING;
            WakeConditionVariable(&s->drained);
        }
    }
    ReleaseSRWLockExclusive(&s->lock);
    return result;
}

int32_t bs_files_cancel(uint32_t token) {
    WinStream *s=stream_slot(token);
    if (!token || !s) return -5;
    AcquireSRWLockExclusive(&s->lock);
    if (s->status==PENDING || s->status>0) {
        s->status=CANCELLED;
        WakeConditionVariable(&s->drained);
    }
    ReleaseSRWLockExclusive(&s->lock);
    return 1;
}

int32_t bs_files_release(uint32_t token) {
    if (bs_files_cancel(token)!=1) return -5;
    WinStream *s=stream_slot(token);
    if (WaitForSingleObject(s->thread,INFINITE)!=WAIT_OBJECT_0) return -1;
    CloseHandle(s->thread);
    s->token=0;
    return 1;
}
