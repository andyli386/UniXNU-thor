#include <assert.h>
#include <sys/wait.h>
#include "../candidate/console-v205.c"
static struct swipe_channel open_channel(const char *role,const char *dir,const char *boot) {
    struct swipe_channel c={.fd=-1,.return_token=-1,.role=role};
    assert(strlcpy(c.boot,boot,sizeof(c.boot))==36);
    snprintf(c.return_key,sizeof(c.return_key),"com.pong.thor.regression.return.%s",boot);
    snprintf(c.key,sizeof(c.key),"com.pong.thor.regression.wake.%s",boot);
    c.fd=thor_journal_open_in(dir,role,boot);
    assert(c.fd>=0 && return_subscribe(&c));
    return c;
}
int main(int argc,char **argv) {
    assert(argc==3);
    const char *names[]={"SpringBoard","backboardd"};
    int ready[2]; assert(pipe(ready)==0);
    pid_t workers[2];
    for (unsigned i=0;i<2;i++) {
        workers[i]=fork(); assert(workers[i]>=0);
        if (!workers[i]) {
            close(ready[0]);
            struct swipe_channel c=open_channel(names[i],argv[1],argv[2]);
            char b='r'; assert(write(ready[1],&b,1)==1);
            uint64_t last=0;
            for (unsigned j=0;j<200 && !last;j++) {
                return_witness(&c,&last);
                if (!last) usleep(10000);
            }
            _exit(last?0:2);
        }
    }
    close(ready[1]);
    for (unsigned i=0;i<2;i++) {char b=0;assert(read(ready[0],&b,1)==1 && b=='r');}
    struct swipe_channel c=open_channel("runningboardd",argv[1],argv[2]);
    uint64_t t=capture_event_us();
    struct return_packet p={.channel=&c,.now=t+1};
    struct return_tail sample={.app_pid=306,.background=t-100,.down=t,.contact=21,.active=true};
    strlcpy(sample.app_name,"Podcasts",sizeof(sample.app_name));
    return_collect("down",&sample,t,&p);
    return_flush(&p); assert(!p.count && p.announced==t);
    for (unsigned i=0;i<2;i++) {int status; assert(waitpid(workers[i],&status,0)==workers[i] && WIFEXITED(status) && WEXITSTATUS(status)==0);}
}
