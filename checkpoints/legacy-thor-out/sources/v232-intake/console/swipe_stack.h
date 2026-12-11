#ifndef THOR_SWIPE_STACK_H
#define THOR_SWIPE_STACK_H
#include <mach/mach.h>
#include <mach-o/dyld_images.h>
#include <mach/arm/thread_status.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdbool.h>
#include <unistd.h>
#include <errno.h>
#include <uuid/uuid.h>
#include "loaded_image_identity.h"

/* Emit complete records even on short writes. The caller supplies a private
 * snapshot fd. No device, display queue, or task-wide suspend is required. */
static bool thor_stack_line(int fd, const char *format, ...) {
    char buf[768];
    va_list ap;
    va_start(ap, format);
    int n = vsnprintf(buf, sizeof(buf), format, ap);
    va_end(ap);
    if (n < 0 || (size_t)n >= sizeof(buf)) return false;
    for (int written = 0; written < n;) {
        ssize_t k = write(fd, buf + written, (size_t)(n - written));
        if (k < 0 && errno == EINTR) continue;
        if (k <= 0) return false;
        written += (int)k;
    }
    return true;
}
static bool thor_stack_image_line(void *context,const char *line) {
    return thor_stack_line(*(int *)context,"%s",line);
}
static bool thor_stack_flush(int fd) {
    int rc;
#ifdef F_FULLFSYNC
    do rc = fcntl(fd, F_FULLFSYNC); while (rc && errno == EINTR);
    if (!rc) return true;
    if (errno != ENOTSUP && errno != EOPNOTSUPP && errno != ENOTTY && errno != EINVAL) return false;
#endif
    do rc = fsync(fd); while (rc && errno == EINTR);
    return rc == 0;
}
static bool thor_stack_read(vm_address_t address, void *dst, vm_size_t bytes) {
    vm_size_t got = 0;
    return vm_read_overwrite(mach_task_self(), address, bytes,
                             (vm_address_t)dst, &got) == KERN_SUCCESS && got == bytes;
}
/* Captured in the existing thread walk, bounded by the actual thread_get_state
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
    out[used++]='\n';
    out[used]=0;
    return used;
}
/* Keep the registered main thread inside the existing sampling limit even if the
 * kernel returns it late in the list. Exchange two send rights before the walk
 * so the number of sampled threads and the deallocation of every right match. */
static void thor_include_main(thread_act_array_t threads, unsigned total, unsigned limit,
                              mach_port_t self, mach_port_t main_port) {
    if (!main_port || !limit || total<=limit || main_port==self) return;
    unsigned i=0;
    while (i<total && threads[i]!=main_port) ++i;
    if (i<limit || i==total) return;
    unsigned last=limit-1;
    if (threads[last]==self) {
        if (!last) return;
        --last;
    }
    threads[i]=threads[last];
    threads[last]=main_port;
}

static bool thor_stack_sample(int fd, struct thor_main_receipt *receipt) {
    /* Read dyld metadata through the task rather than acquiring dyld's lock. */
    task_dyld_info_data_t di = {0};
    mach_msg_type_number_t count = TASK_DYLD_INFO_COUNT;
    struct dyld_all_image_infos dyld = {0};
    if (task_info(mach_task_self(), TASK_DYLD_INFO, (task_info_t)&di, &count) == KERN_SUCCESS &&
        di.all_image_info_size >= sizeof(dyld) &&
        thor_stack_read((vm_address_t)di.all_image_info_addr, &dyld, sizeof(dyld))) {
        char uuid[37];
        uuid_unparse_upper(dyld.sharedCacheUUID, uuid);
        if (receipt && receipt->port && !uuid_is_null(dyld.sharedCacheUUID)) {
            memcpy(receipt->uuid,uuid,sizeof(uuid));
            receipt->slide=dyld.sharedCacheSlide;
        }
        if (!thor_stack_line(fd, "CACHE uuid=%s slide=%llx base=%llx\n", uuid,
            (unsigned long long)dyld.sharedCacheSlide, (unsigned long long)dyld.sharedCacheBaseAddress)) return false;
    }
    thread_act_array_t threads = NULL;
    mach_msg_type_number_t total = 0;
    kern_return_t kr = task_threads(mach_task_self(), &threads, &total);
    if (kr != KERN_SUCCESS) {
        (void)thor_stack_line(fd, "TASK_THREADS_ERROR kr=%d\n", kr);
        return false;
    }
    mach_port_t self = mach_thread_self();
    const unsigned limit = total < 64 ? total : 64;
    if (receipt) thor_include_main(threads,total,limit,self,receipt->port);
    bool ok = thor_stack_line(fd, "THREADS total=%u limit=%u\n", total, limit);
    for (unsigned i = 0; i < total; ++i) {
        if (ok && i < limit && threads[i] != self) {
            arm_thread_state64_t st = {0};
            thread_identifier_info_data_t id = {0};
            thread_basic_info_data_t info = {0};
            count = THREAD_IDENTIFIER_INFO_COUNT;
            kern_return_t id_kr=thread_info(threads[i],THREAD_IDENTIFIER_INFO,(thread_info_t)&id,&count);
            const bool valid_id=id_kr==KERN_SUCCESS && count==THREAD_IDENTIFIER_INFO_COUNT && id.thread_id;
            count = THREAD_BASIC_INFO_COUNT;
            (void)thread_info(threads[i], THREAD_BASIC_INFO, (thread_info_t)&info, &count);
            const bool is_main=receipt && threads[i]==receipt->port && valid_id && receipt->uuid[0];
            count = ARM_THREAD_STATE64_COUNT;
            if (is_main) receipt->before=capture_event_us();
            kr = thread_get_state(threads[i], ARM_THREAD_STATE64, (thread_state_t)&st, &count);
            uint64_t pc = arm_thread_state64_get_pc(st), lr = arm_thread_state64_get_lr(st);
            uint64_t sp = arm_thread_state64_get_sp(st), fp = arm_thread_state64_get_fp(st);
            if (is_main && kr==KERN_SUCCESS && count==ARM_THREAD_STATE64_COUNT) {
                receipt->after=capture_event_us();
                receipt->tid=id.thread_id;receipt->pc=pc;receipt->lr=lr;
            }
            char chain[400] = {0};
            size_t used = 0;
            for (unsigned j = 0; kr == KERN_SUCCESS && j < 20 && fp && !(fp & 15) &&
                                  fp >= sp && fp - sp < 8 * 1024 * 1024; ++j) {
                uint64_t pair[2];
                if (!thor_stack_read((vm_address_t)fp, pair, sizeof(pair))) break;
                int n = snprintf(chain + used, sizeof(chain)-used, " %llx", (unsigned long long)pair[1]);
                if (n <= 0 || (size_t)n >= sizeof(chain)-used) break;
                used += (size_t)n;
                if (is_main && receipt->tid && receipt->depth<3)
                    receipt->frames[receipt->depth++]=pair[1];
                if (pair[0] <= fp) break;
                fp = pair[0];
            }
            ok = thor_stack_line(fd, "THREAD i=%u tid=%llu state_kr=%d run=%d cpu=%d pc=%llx lr=%llx sp=%llx stack=%s\n",
                i, (unsigned long long)id.thread_id, kr, info.run_state, info.cpu_usage,
                (unsigned long long)pc, (unsigned long long)lr, (unsigned long long)sp, chain);
        }
        mach_port_deallocate(mach_task_self(), threads[i]);
    }
    mach_port_deallocate(mach_task_self(), self);
    vm_deallocate(mach_task_self(), (vm_address_t)threads, total * sizeof(*threads));
    return ok;
}
/* Bounded slot pairs keep proactive and follow-up samples independent. The
 * role's single background consumer drives this call. Every prefix is
 * attributable even if reset occurs before END; all writes are off UI threads. */
static bool thor_snapshot_target(const char *role, const char *boot, uint64_t event, unsigned reason,
                                 unsigned target_pid, uint64_t sample_us, struct thor_main_receipt *receipt) {
    uuid_t parsed;
    const char *running = getprogname();
    if (!role || !running || strcmp(running, role) ||
        (strcmp(role, "SpringBoard") && strcmp(role, "backboardd")) ||
        !boot || strnlen(boot,37) != 36 || uuid_parse(boot, parsed) ||
        !event || reason < 1 || reason > 11 || (reason>=7 && (!target_pid || sample_us<event))) return false;
    bool app_transition=reason>=6;
    uid_t uid = geteuid();
    if (uid != 0 && uid != 501) return false;
    int dir = open(uid == 0 ? "/private/var/logs" : "/private/var/mobile/Library/Logs",
                   O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
    if (dir < 0) return false;
    static unsigned sequence[10];
    unsigned channel = reason <= 3 ? (reason == 1 ? 0 : 1) : reason-2;
    unsigned slot = 2*channel + (__atomic_fetch_add(&sequence[channel], 1, __ATOMIC_RELAXED)&1u);
    char name[96];
    snprintf(name, sizeof(name), "ThorSwipeStack-v220-%s-%u.txt", role, slot);
    int fd = openat(dir, name, O_WRONLY|O_CREAT|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK, 0600);
    if (fd < 0) { close(dir); return false; }
    struct stat st;
    bool ok = !fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_uid == uid &&
              (st.st_mode & 0777) == 0600 && st.st_nlink == 1 &&
              !flock(fd, LOCK_EX|LOCK_NB) && !ftruncate(fd,0);
    if (ok) {
        ok = thor_stack_line(fd, "BEGIN role=%s boot=%s pid=%d event=%llu reason=%u\n",
                             role, boot, getpid(), (unsigned long long)event, reason) && (app_transition || thor_stack_flush(fd));
        int rc;
        if (!app_transition || st.st_size==0) {
            do rc=fsync(dir); while (rc && errno==EINTR);
        }
        if (ok && reason>=7) ok=thor_stack_line(fd,"%s app_pid=%u sample_us=%llu\n",
            reason>=10?"EXEC":"FOCUS",target_pid,(unsigned long long)sample_us);
        if (ok) {
            (void)thor_loaded_snapshot(thor_stack_image_line,&fd);
            ok = thor_stack_sample(fd,receipt);
        }
        if (ok) ok = thor_stack_line(fd, "END role=%s boot=%s pid=%d event=%llu reason=%u\n",
                                     role, boot, getpid(), (unsigned long long)event, reason) && thor_stack_flush(fd);
    }
    close(fd); close(dir);
    return ok;
}
#endif
