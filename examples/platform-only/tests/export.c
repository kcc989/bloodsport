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

static int64_t select_existing(const char *name) {
    char path[4097];
    int size=snprintf(path,sizeof path,"%s/%s",root,name);
    assert(size>0 && size<4097);
    return bs_files_replace_choose((const uint8_t *)path,(size_t)size);
}

static void replacements(void) {
    uint8_t old[4];
    const uint8_t update[]={9,8};
    assert(bs_files_replace_available()==1);
    assert(select_existing("missing")==-3);
    assert(select_existing("alias")==-4);
    assert(select_existing("selected/bad")==-4);
    assert(select_existing("other")==-4);
    assert(!link("one","hard"));
    assert(select_existing("one")==-4 && !unlink("hard"));
    assert(!chmod("one",0400));
    assert(select_existing("one")==-4 && !chmod("one",0600));
    int64_t id=select_existing("one");
    assert(id>0 && select_existing("one")==-7);
    assert(bs_files_replace_finish(id,update,2)==-4); // no inspection
    assert(bs_files_replace_discard(id)==-5);
    id=select_existing("one");
    assert(id>0 && bs_files_replace_read(id,old,3)==-9);
    assert(bs_files_replace_discard(id)==1);
    id=select_existing("one");
    assert(id>0 && bs_files_replace_read(id,old,4)==4);
    assert(bs_files_replace_read(id,old,4)==-5);
    assert(bs_files_replace_discard(id)==1 && bs_files_replace_finish(id,update,2)==-5);
    id=select_existing("one");
    assert(id>0 && bs_files_replace_read(id,old,4)==4);
    assert(bs_files_replace_finish(id,update,16777217)==-9);
    id=select_existing("one");
    assert(id>0 && bs_files_replace_read(id,old,4)==4);
    assert(!rename("one","orig") && !symlink("orig","one"));
    assert(bs_files_replace_finish(id,update,2)==-12);
    assert(!unlink("one") && !rename("orig","one"));
    id=select_existing("one");
    assert(id>0 && bs_files_replace_read(id,old,4)==4);
    assert(!truncate("one",3));
    assert(bs_files_replace_finish(id,update,2)==-12);
    FILE *reader=fopen("one","rb");
    id=select_existing("one");
    assert(reader && id>0 && bs_files_replace_read(id,old,4)==3);
    assert(bs_files_replace_finish(id,update,2)==2);
    assert(bs_files_replace_finish(id,update,2)==-5);
    assert(fread(old,1,sizeof old,reader)==3 && old[0]==0 && old[2]==2);
    assert(!fclose(reader));
    reader=fopen("one","rb");
    assert(reader && fread(old,1,sizeof old,reader)==2 && !memcmp(old,update,2));
    assert(!fclose(reader));
    puts("Replacement: inspection, lock, conflict, stale grants and retained readers passed");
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
    replacements();
    puts("Export: single use, revoke, no replacement, limit and pinned directory passed");
}
