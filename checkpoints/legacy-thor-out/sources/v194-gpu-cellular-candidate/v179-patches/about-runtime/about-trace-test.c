#include <assert.h>
#include <dispatch/dispatch.h>
#include <mach/mach.h>
#include <objc/runtime.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sysctl.h>
#include <unistd.h>

static _Atomic(unsigned) emitted, timeouts, begin_lines, end_lines;
static char records[512][256];
static int fake_lookup(const char *name, int *mib, size_t *length)
{
    assert(!pthread_main_np());
    assert(!strcmp(name, "kern.pong_diagnostic"));
    assert(*length >= 1);
    mib[0] = 123;
    *length = 1;
    return 0;
}
static int fake_sysctl(int *name, u_int length, void *old, size_t *old_length, void *new_data, size_t bytes)
{
    (void)old; (void)old_length;
    assert(!pthread_main_np());
    assert(length == 1 && name[0] == 123);
    assert(bytes > 0 && bytes < 255);
    unsigned i = atomic_fetch_add(&emitted, 1);
    assert(i < sizeof(records) / sizeof(records[0]));
    memcpy(records[i], new_data, bytes);
    records[i][bytes] = 0;
    assert(!strncmp(records[i], "Pong Settings: About ", 21));
    if (strstr(records[i], " timeout ")) atomic_fetch_add(&timeouts, 1);
    if (strstr(records[i], " begin ")) atomic_fetch_add(&begin_lines, 1);
    if (strstr(records[i], " end ")) atomic_fetch_add(&end_lines, 1);
    return 0;
}
static const char *fake_class_image(Class cls)
{
    (void)cls;
    return "/System/Library/PrivateFrameworks/Settings/GeneralSettingsUI.framework/GeneralSettingsUI";
}

#define sysctlnametomib fake_lookup
#define sysctl fake_sysctl
#define class_getImageName fake_class_image
#include "about_trace18.c"
#undef sysctlnametomib
#undef sysctl
#undef class_getImageName

static unsigned native_calls[5];
static id native_init(id object, SEL selector)
{ (void)selector; ++native_calls[0]; return object; }
static void native_specifiers(id object, SEL selector)
{ (void)object; (void)selector; ++native_calls[1]; }
static void native_values(id object, SEL selector)
{ (void)object; (void)selector; ++native_calls[2]; }
static void native_will(id object, SEL selector, BOOL animated)
{ (void)object; (void)selector; assert(animated == YES); ++native_calls[3]; }
static void native_did(id object, SEL selector, BOOL animated)
{ (void)object; (void)selector; assert(animated == NO); ++native_calls[4]; }

static void verify_bound(void *unused)
{
    (void)unused;
    unsigned saved = spans_used;
    spans_used = ABOUT_MAX_SPANS;
    assert(begin_span(nil, ABOUT_INIT) == NULL);
    spans_used = saved;
}

static void verify_normal(void *unused)
{
    (void)unused;
    assert(atomic_load(&begin_lines) == 5);
    assert(atomic_load(&end_lines) == 5);
    assert(atomic_load(&timeouts) == 0);
    for (unsigned i = 0; i < 5; ++i) {
        assert(native_calls[i] == 1);
        assert(atomic_load(&spans[i].finished_ms) >= spans[i].started_ms);
        assert(atomic_load(&spans[i].main_ack_ms) >= spans[i].started_ms);
    }

    /* Simulate a native call that never returns. This must be bounded to
     * one timeout and a fixed-size walk, without changing main-thread work. */
    spans[5].sequence = 6;
    spans[5].method = ABOUT_VALUES;
    spans[5].object = 0x1234;
    spans[5].started_ms = monotonic_ms() - 2000;
    capture_stack(&spans[5]);
    assert(atomic_load(&timeouts) == 1);
    unsigned count = atomic_load(&emitted);
    bool native_timeout = false;
    for (unsigned i = 0; i < count; ++i)
        if (strstr(records[i], "timeout id=6") && strstr(records[i], "phase=native"))
            native_timeout = true;
    assert(native_timeout);

    atomic_store(&spans[5].finished_ms, monotonic_ms());
    capture_stack(&spans[5]);
    assert(atomic_load(&timeouts) == 2);
    count = atomic_load(&emitted);
    bool queue_timeout = false;
    for (unsigned i = 0; i < count; ++i)
        if (strstr(records[i], "timeout id=6") && strstr(records[i], "phase=main-queue"))
            queue_timeout = true;
    assert(queue_timeout);

    atomic_store(&spans[5].main_ack_ms, monotonic_ms());
    count = atomic_load(&emitted);
    capture_stack(&spans[5]);
    assert(count == atomic_load(&emitted));
    puts("PASS actual helper bodies: exact-ABI forwarding, init/object and return identity, begin/end order, background-only reports, normal main queue ack without false timeout, native and async UI timeout, completed timeout cancellation, 48-span bound.");
    fflush(stdout);
    exit(0);
}

int main(void)
{
    assert(pthread_main_np());
    Class parent = objc_getClass("NSObject");
    Class cls = objc_allocateClassPair(parent, "PSGAboutDataSource", 0);
    assert(cls);
    assert(class_addMethod(cls, sel_registerName("init"), (IMP)native_init, "@@:"));
    assert(class_addMethod(cls, sel_registerName("loadSpecifiers"), (IMP)native_specifiers, "v@:"));
    assert(class_addMethod(cls, sel_registerName("_loadValues"), (IMP)native_values, "v@:"));
    Class controller = objc_allocateClassPair(parent, "PSGAboutController", 0);
    assert(controller);
    assert(class_addMethod(controller, sel_registerName("viewWillAppear:"), (IMP)native_will, "v@:B"));
    assert(class_addMethod(controller, sel_registerName("viewDidDisappear:"), (IMP)native_did, "v@:c"));
    objc_registerClassPair(cls);
    objc_registerClassPair(controller);
    preferences_main_thread = mach_thread_self();
    about_queue = dispatch_queue_create("org.unixnu.pong.about-test", NULL);
    atomic_store(&qualified_image, (const struct mach_header *)1);
    install_methods(NULL);

    id object = class_createInstance(cls, 0);
    assert(object);
    assert(observe_init(object, sel_registerName("init")) == object);
    IMP specifiers = class_getMethodImplementation(cls, sel_registerName("loadSpecifiers"));
    assert(specifiers == (IMP)observe_specifiers);
    ((void (*)(id, SEL))specifiers)(object, sel_registerName("loadSpecifiers"));
    observe_values(object, sel_registerName("_loadValues"));
    id view = class_createInstance(controller, 0);
    IMP will = class_getMethodImplementation(controller, sel_registerName("viewWillAppear:"));
    IMP did = class_getMethodImplementation(controller, sel_registerName("viewDidDisappear:"));
    assert(will == (IMP)observe_will_appear && did == (IMP)observe_did_disappear);
    ((void (*)(id, SEL, BOOL))will)(view, sel_registerName("viewWillAppear:"), YES);
    ((void (*)(id, SEL, BOOL))did)(view, sel_registerName("viewDidDisappear:"), NO);
    verify_bound(NULL);

    /* Wrong shape gets rejected before any replacement. */
    assert(!verify_abi(class_getInstanceMethod(cls, sel_registerName("_loadValues")), '@', false));
    assert(!verify_abi(class_getInstanceMethod(cls, sel_registerName("init")), '@', true));
    dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW, 1800 * NSEC_PER_MSEC),
                     about_queue, NULL, verify_normal);
    dispatch_main();
}
