// Run through check-windows-files.ps1 on a local NTFS volume.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdlib.h>
#define CHECK(condition) do { if (!(condition)) { \
    fprintf(stderr,"line %d failed: %s\n",__LINE__,#condition); exit(1); \
} } while (0)
#include <stdio.h>
#include <string.h>
#include "files.h"

#define BYTES(s) (const uint8_t *)(s),sizeof(s)-1

static int64_t consume(uint32_t token, size_t *used) {
    uint8_t buf[1003];
    ULONGLONG start=GetTickCount64();
    for (;;) {
        CHECK(GetTickCount64()-start<30000);
        int64_t got=bs_files_poll(token,buf,sizeof buf);
        if (got==-7) { Sleep(1); continue; }
        if (got<=0) return got;
        CHECK((size_t)got<=sizeof buf);
        for (int64_t i=0; i<got; ++i) CHECK(buf[i]==(uint8_t)(*used+i));
        *used+=(size_t)got;
    }
}

static void suffix(uint32_t id, uint64_t limit, uint64_t start, int expected) {
    int64_t token=bs_files_begin_at(id,BYTES("large"),limit,start);
    CHECK(token>0);
    size_t used=expected ? 0 : (size_t)start;
    CHECK(consume((uint32_t)token,&used)==expected);
    CHECK(used==(expected ? 0 : 164001));
    CHECK(bs_files_release((uint32_t)token)==1);
}

int main(void) {
    int64_t root=bs_files_root(BYTES("assets"));
    CHECK(root>0);
    uint32_t id=(uint32_t)root;
    CHECK(bs_files_root(BYTES("assets/jump"))<0);
    CHECK(bs_files_root(BYTES(".."))==-2);
    CHECK(bs_files_root(BYTES("\\\\?\\C:\\assets"))==-2);
    uint8_t dst[4]={17};
    CHECK(bs_files_read(id,BYTES("nested/small"),dst,3)==-20 && dst[0]==17);
    CHECK(bs_files_read(id,BYTES("nested/small"),dst,4)==4 && !memcmp(dst,"good",4));
    CHECK(bs_files_read(id,BYTES("empty"),NULL,0)==0);
    CHECK(bs_files_read(id,BYTES("missing"),dst,4)==-3);
    CHECK(bs_files_read(id,BYTES("jump/secret"),dst,4)<0);
    CHECK(bs_files_read(id,BYTES("hard"),dst,4)<0);
    CHECK(bs_files_read(id,BYTES("nested"),dst,4)<0);
    CHECK(bs_files_read(id,BYTES("nested/small:stream"),dst,4)==-2);
    CHECK(bs_files_read(id,BYTES("nested/../empty"),dst,4)==-2);
    CHECK(bs_files_read(id,BYTES("nul.txt"),dst,4)==-2);
    CHECK(bs_files_read(id,BYTES("\xc0\x80"),dst,4)==-2);
    CHECK(bs_files_read(id,BYTES("nested\\small"),dst,4)==-2);
    CHECK(bs_files_read(id,BYTES("nested/small."),dst,4)==-2);
    CHECK(bs_files_read(id,BYTES("C:/outside"),dst,4)==-2);
    int64_t denied=bs_files_begin(id,BYTES("jump/secret"),100);
    size_t used=0;
    CHECK(denied>0 && consume((uint32_t)denied,&used)<0 && !used);
    CHECK(bs_files_release((uint32_t)denied)==1);
    int64_t stop=bs_files_begin_at(id,BYTES("large"),164001,65539);
    CHECK(stop>0 && bs_files_cancel((uint32_t)stop)==1);
    CHECK(bs_files_poll((uint32_t)stop,dst,4)==-8);
    CHECK(bs_files_release((uint32_t)stop)==1);
    CHECK(bs_files_poll((uint32_t)stop,dst,4)==-5);
    suffix(id,164001,65539,0); // unaligned restart spans two chunks
    suffix(id,164001,164000,0);
    suffix(id,164001,164001,0);
    suffix(id,164001,164002,-14);
    suffix(id,164001,UINT64_MAX,-14);
    suffix(id,164000,164000,-9);
    suffix(id,164000,UINT64_MAX,-9);
    int64_t small=bs_files_begin(id,BYTES("large"),164000);
    CHECK(small>0 && consume((uint32_t)small,&used)==-9 && !used);
    CHECK(bs_files_release((uint32_t)small)==1);
    int64_t token=bs_files_begin(id,BYTES("large"),164001);
    CHECK(token>0 && token!=stop);
    CHECK(bs_files_close(id)==1 && bs_files_close(id)==-5);
    CHECK(bs_files_read(id,BYTES("empty"),NULL,0)==-5);
    CHECK(consume((uint32_t)token,&used)==0 && used==164001);
    CHECK(bs_files_release((uint32_t)token)==1);
    puts("Windows rooted reads, rejection, cancellation, restart and lifetime passed");
    return 0;
}
