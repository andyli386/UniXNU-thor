#include <assert.h>
#include <signal.h>
#include <string.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <errno.h>
/* Force EINTR and short I/O at the real user's file boundary. */
static unsigned calls;
static ssize_t flaky_write(int fd,const void *buf,size_t count,off_t off)
{
    if ((++calls % 13) == 0) { errno=EINTR; return -1; }
    return pwrite(fd,buf,count>45 ? 45:count,off);
}
static ssize_t flaky_read(int fd,void *buf,size_t count,off_t off)
{
    if ((++calls % 13) == 0) { errno=EINTR; return -1; }
    return pread(fd,buf,count>97 ? 97:count,off);
}
#define pwrite flaky_write
#define pread flaky_read
#include "stall_store.h"
#undef pwrite
#undef pread

int main(int argc, char **argv)
{
    assert(argc >= 5);
    int fd = thor_journal_open_in(argv[1], argv[2], argv[3]);
    if (fd < 0) return 10;
    int count=atoi(argv[4]);
    assert(!thor_stall_write(fd,"unframed",8));
    assert(!thor_stall_write(fd,"bad\npart\n",9));
    for (int i=0;i<count;++i) {
        char line[256];
        int n=snprintf(line,sizeof(line),"boot=%s role=%s event=armed sample=%d\n",argv[3],argv[2],i);
        assert(n>0 && (size_t)n<sizeof(line));
        assert(thor_stall_write(fd,line,(size_t)n));
    }
    if (argc>5 && !strcmp(argv[5],"kill")) {
        kill(getpid(),SIGKILL);
        return 77;
    }
    assert(close(fd)==0);
    if (argc>5 && !strcmp(argv[5],"switch")) {
        int switched=thor_journal_open_in(argv[1],"SpringBoard",argv[3]);
        assert(switched==fd);
        assert(thor_stall_write(switched,"switched pid\n",13));
        assert(close(switched)==0);
    }
    return 0;
}
