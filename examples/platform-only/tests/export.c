// Run in a fresh private directory, using only disposable test files.
#define _POSIX_C_SOURCE 200809L
#include "files.h"
#include <assert.h>
#include <string.h>
#include <unistd.h>
#include <stdio.h>
#include <sys/stat.h>

static char root[4097];

static int64_t choose(const char *name) {
    char path[4097];
    int size=snprintf(path,sizeof path,"%s/%s",root,name);
    assert(size>0 && size<4097);
    return bs_files_save_choose((const uint8_t *)path,(size_t)size);
}

int main(void) {
    assert(bs_files_save_available()==1 && getcwd(root,sizeof root));
    assert(bs_files_save_choose((const uint8_t *)"relative",8)==-2);
    assert(choose("../out")==-2 && choose("bad//file")==-2 && choose("x:stream")==-2);
    assert(choose("missing/file")==-3);
    assert(!mkdir("selected",0700) && !mkdir("other",0700));
    assert(!symlink("other","alias") && choose("alias/file")==-4);
    int64_t id=choose("cancelled");
    assert(id>0 && access("cancelled",F_OK));
    assert(bs_files_save_discard((uint32_t)id)==1);
    assert(bs_files_save_finish((uint32_t)id,NULL,0)==-5 && access("cancelled",F_OK));
    uint32_t ids[8];
    for (int i=0;i<8;i++) {
        id=choose("one");
        assert(id>0);
        ids[i]=(uint32_t)id;
    }
    assert(choose("ninth")==-7 && access("one",F_OK));
    const uint8_t bytes[]={0,1,2,255};
    assert(bs_files_save_finish(ids[0],bytes,4)==4);
    for (int i=1;i<8;i++) assert(bs_files_save_finish(ids[i],NULL,0)==-11);
    struct stat info;
    assert(!stat("one",&info) && info.st_size==4 && (info.st_mode&0777)==0600);
    id=choose("alias");
    assert(id>0 && bs_files_save_finish((uint32_t)id,bytes,4)==-11);
    assert(!lstat("alias",&info) && S_ISLNK(info.st_mode));
    id=choose("big");
    assert(id>0 && bs_files_save_finish((uint32_t)id,bytes,16777217)==-9 && access("big",F_OK));
    id=choose("selected/log");
    assert(id>0);
    assert(!rename("selected","moved") && !symlink("other","selected"));
    assert(bs_files_save_finish((uint32_t)id,NULL,0)==0);
    assert(!stat("moved/log",&info) && info.st_size==0 && access("other/log",F_OK));
    puts("Export: single use, revoke, no replacement, limit and pinned directory passed");
}
