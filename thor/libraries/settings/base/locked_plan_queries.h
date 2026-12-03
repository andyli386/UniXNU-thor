// SPDX-License-Identifier: BSD-2-Clause-Patent
#import <Foundation/Foundation.h>
#import <objc/runtime.h>
#include <string.h>

// Snapshot version 1 has two ten-byte slot records. Error 3 is no ATR.
// An unresolved second application could be usable: retain the native path.
static BOOL thorOnlyLockedCards(NSData *snapshot) {
    if (snapshot.length != 22) return NO;
    const uint8_t *b = snapshot.bytes;
    if (b[0] != 1 || !b[1] || b[1] > 2) return NO;
    BOOL locked = NO;
    for (unsigned i = 0; i < b[1]; ++i) {
        const uint8_t *s = b + 2 + i * 10;
        if (s[0] == 0 || (s[0] == 2 && s[1] == 3)) continue;
        if (s[0] != 1 || s[2] == 255 || (s[3] != 1 && s[3] != 2)) return NO;
        // Require a coherent app state and effective PIN state.
        if (!((s[4] == 2 && s[7] == 1) || (s[4] == 3 && s[7] == 4))) return NO;
        locked = YES;
    }
    return locked;
}

typedef BOOL (*ThorPlanGate)(unsigned query);

// Called under the Settings install lock. Each block binds its selector and original
// implementation before publication; an inherited method is overridden on this class only.
static BOOL thorInstallPlanQuery(Class cls, SEL sel, unsigned query, ThorPlanGate defer) {
    if (!cls) return NO;
    Method method = class_getInstanceMethod(cls, sel);
    if (!method || method_getNumberOfArguments(method) != 2) return NO;
    char ret[8] = {0};
    method_getReturnType(method, ret, sizeof ret);
    if (strcmp(ret, "B") && strcmp(ret, "c")) return NO;
    BOOL (*original)(id, SEL) = (BOOL (*)(id, SEL))method_getImplementation(method);
    IMP replacement = imp_implementationWithBlock(^BOOL(id receiver) {
        if ([NSThread isMainThread] && defer(query)) return NO;
        return original(receiver, sel);
    });
    if (!replacement) return NO;
    if (!class_addMethod(cls, sel, replacement, method_getTypeEncoding(method)))
        method_setImplementation(method, replacement);
    return YES;
}

// The native getters use this void method to refresh their cache. During a
// confirmed lock they can still return the existing cache without waiting for IPC.
static BOOL thorInstallPlanRefresh(Class cache, BOOL (*shouldDefer)(void)) {
    if (!cache) return NO;
    SEL sel = sel_registerName("_fetchPlanItemsIfNeeded");
    Method method = class_getInstanceMethod(cache, sel);
    if (!method || method_getNumberOfArguments(method) != 2) return NO;
    char ret[8] = {0};
    method_getReturnType(method, ret, sizeof ret);
    if (strcmp(ret, "v")) return NO;

    void (*refresh)(id, SEL) = (void (*)(id, SEL))method_getImplementation(method);
    IMP replacement = imp_implementationWithBlock(^(id receiver) {
        if (!shouldDefer()) refresh(receiver, sel);
    });
    if (!replacement) return NO;
    if (!class_addMethod(cache, sel, replacement, method_getTypeEncoding(method)))
        method_setImplementation(method, replacement);
    return YES;
}
