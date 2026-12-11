#include <assert.h>
#include <CoreFoundation/CoreFoundation.h>
#include "../v216-diag-work/candidate/console-v205.c"

static void replay(const char *path) {
    FILE *f=fopen(path,"r"); assert(f);
    struct edge_source s={0}; char *line=NULL; size_t cap=0;
    uint64_t last=0; unsigned count=0;
    while (getline(&line,&cap,f)>0) {
        char *start=strchr(line,'\t'); assert(start); *start++=0;
        uint64_t now=strtoull(line,NULL,10)+10;
        uint64_t word=edge_line(&s,start,now);
        if (word) {last=word; ++count; printf("up=%llu pid=%u\n", (unsigned long long)(word>>focus_pid_bits),(unsigned)(word&focus_pid_mask));}
    }
    free(line); fclose(f);
    printf("total=%u last=%llu\n",count,(unsigned long long)(last>>focus_pid_bits));

}
int main(int argc,char **argv){assert(argc==2);replay(argv[1]);return 0;}
