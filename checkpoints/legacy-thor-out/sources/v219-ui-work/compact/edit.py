from pathlib import Path
p=Path(__file__).resolve().parent/'candidate'
def repl(s,a,b):
 assert s.count(a)==1,(a,s.count(a))
 return s.replace(a,b)
f=p/'swipe_stack.h';s=f.read_text()
key='static bool thor_stack_sample(int fd) {'
struct='''/* Captured in the existing thread walk, bounded by the actual thread_get_state
 * call. The retained main-queue send right identifies the matching Mach port. */
struct thor_main_receipt {
    mach_port_t port;
    char uuid[37];
    uint64_t slide, tid, before, after, pc, lr, frames[3];
    unsigned depth;
};
static size_t thor_main_suffix(char *out, size_t room,
                               const struct thor_main_receipt *receipt,
                               uint64_t event, uint64_t completed) {
    if (!receipt || !receipt->port || !receipt->tid || !receipt->uuid[0] ||
        !receipt->pc || !receipt->before || receipt->before < event ||
        receipt->after < receipt->before || completed < receipt->after ||
        receipt->depth > 3) return 0;
    int n = snprintf(out,room," main_v1=%llu/%llu/%llu/%s/%llx/%llx/%llx",
        (unsigned long long)receipt->tid,(unsigned long long)receipt->before,
        (unsigned long long)receipt->after,receipt->uuid,(unsigned long long)receipt->slide,
        (unsigned long long)receipt->pc,(unsigned long long)receipt->lr);
    if (n <= 0 || (size_t)n+2 > room) return 0;
    size_t used = (size_t)n;
    for (unsigned i=0; i<receipt->depth; ++i) {
        char word[18];
        int len=snprintf(word,sizeof(word),"/%llx",(unsigned long long)receipt->frames[i]);
        if (len<=0 || (size_t)len>=sizeof(word) || used+(size_t)len+2>room) break;
        memcpy(out+used,word,(size_t)len);
        used+=(size_t)len;
    }
    out[used++]='\\n';
    out[used]=0;
    return used;
}
'''
s=repl(s,key,struct+'static bool thor_stack_sample(int fd, struct thor_main_receipt *receipt) {')
s=repl(s,'        uuid_unparse_upper(dyld.sharedCacheUUID, uuid);','''        uuid_unparse_upper(dyld.sharedCacheUUID, uuid);
        if (receipt && receipt->port && !uuid_is_null(dyld.sharedCacheUUID)) {
            memcpy(receipt->uuid,uuid,sizeof(uuid));
            receipt->slide=dyld.sharedCacheSlide;
        }''')
s=repl(s,'            count = ARM_THREAD_STATE64_COUNT;','''            const bool is_main=receipt && threads[i]==receipt->port && id.thread_id && receipt->uuid[0];
            count = ARM_THREAD_STATE64_COUNT;
            if (is_main) receipt->before=capture_event_us();''')
s=repl(s,'            uint64_t sp = arm_thread_state64_get_sp(st), fp = arm_thread_state64_get_fp(st);','''            uint64_t sp = arm_thread_state64_get_sp(st), fp = arm_thread_state64_get_fp(st);
            if (is_main && kr==KERN_SUCCESS && count==ARM_THREAD_STATE64_COUNT) {
                receipt->after=capture_event_us();
                receipt->tid=id.thread_id;receipt->pc=pc;receipt->lr=lr;
            }''')
s=repl(s,'                used += (size_t)n;','''                used += (size_t)n;
                if (is_main && receipt->tid && receipt->depth<3)
                    receipt->frames[receipt->depth++]=pair[1];''')
s=repl(s,'unsigned target_pid, uint64_t sample_us) {','unsigned target_pid, uint64_t sample_us, struct thor_main_receipt *receipt) {')
s=repl(s,'ok = thor_stack_sample(fd);','ok = thor_stack_sample(fd,receipt);')
s=s[:s.index('static bool thor_swipe_snapshot(')]+'#endif\n'
f.write_text(s)
f=p/'swipe_runtime.h';s=f.read_text()
s=repl(s,'static bool swipe_record(struct swipe_channel *c,','static bool swipe_record_with_main(struct swipe_channel *c,')
s=repl(s,'const struct swipe_monitor *watch)\n{','const struct swipe_monitor *watch,const struct thor_main_receipt *receipt)\n{')
s=repl(s,'    if (c->fd<0) c->fd=thor_stall_open(c->role,c->boot);','''    if (receipt) {
        char suffix[240];
        size_t room=sizeof(line)-(size_t)n+1;
        size_t bytes=thor_main_suffix(suffix,room<sizeof(suffix)?room:sizeof(suffix),receipt,event,sample);
        if (bytes) { memcpy(line+n-1,suffix,bytes+1); n+=(int)bytes-1; }
    }
    if (c->fd<0) c->fd=thor_stall_open(c->role,c->boot);''')
s=repl(s,'static bool swipe_image_line(','''static bool swipe_record(struct swipe_channel *c,const char *stage,uint64_t event,unsigned reason,
                         uint64_t contact,uint64_t swap,uint64_t sample,const struct swipe_monitor *watch) {
    return swipe_record_with_main(c,stage,event,reason,contact,swap,sample,watch,NULL);
}
static mach_port_t swipe_registered_main(void);
static void swipe_capture(struct swipe_channel *c,uint64_t event,unsigned reason,unsigned pid,uint64_t now) {
    struct thor_main_receipt receipt={0};
    struct thor_main_receipt *active=NULL;
    if (!strcmp(c->role,"SpringBoard")) {
        receipt.port=swipe_registered_main();
        if (receipt.port) active=&receipt;
    }
    bool saved=thor_snapshot_target(c->role,c->boot,event,reason,pid,now,active);
    swipe_record_with_main(c,saved?"stack-complete":"stack-failed",event,reason,0,0,
                           capture_event_us(),NULL,saved?active:NULL);
}
static bool swipe_image_line(''')
old='''    bool saved=thor_snapshot_target(c->role,c->boot,event,reason,pid,now);
    swipe_record(c,saved?"stack-complete":"stack-failed",event,reason,0,0,capture_event_us(),NULL);'''
s=repl(s,old,'    swipe_capture(c,event,reason,pid,now);')
s=repl(s,'''    bool saved=thor_swipe_snapshot(c->role,c->boot,event,reason);
    swipe_record(c,saved?"stack-complete":"stack-failed",event,reason,0,0,capture_event_us(),NULL);''','    swipe_capture(c,event,reason,0,0);')
s=repl(s,'''                bool saved=thor_swipe_snapshot(c.role,c.boot,app,SWIPE_APP_TRANSITION);
                swipe_record(&c,saved?"stack-complete":"stack-failed",app,SWIPE_APP_TRANSITION,
                             0,0,capture_event_us(),NULL);''','                swipe_capture(&c,app,SWIPE_APP_TRANSITION,0,0);')
s=repl(s,'#include "edge_witness.h"','#include "edge_witness.h"\nstatic mach_port_t swipe_registered_main(void) {\n    return atomic_load_explicit(&edge_main_port,memory_order_acquire);\n}')
f.write_text(s)
f=p/'target_runtime.h';f.write_text(repl(f.read_text(),old,'    swipe_capture(c,event,reason,pid,now);'))
