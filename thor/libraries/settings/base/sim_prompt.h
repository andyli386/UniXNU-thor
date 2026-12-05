// SPDX-License-Identifier: BSD-2-Clause-Patent
#import <Foundation/Foundation.h>

@protocol ThorSlotAddress
- (NSUUID *)uuid;
- (long long)slotID;
@end

@protocol ThorSubscriptionList
- (NSArray *)subscriptions;
@end

@protocol ThorSystemPINClient
- (instancetype)initWithQueue:(dispatch_queue_t)queue;
- (void)getSubscriptionInfo:(void (^)(id<ThorSubscriptionList>, NSError *))completion;
- (void)promptForSIMUnlock:(id)context completion:(void (^)(NSError *error))completion;
@end

static BOOL thorCanRequestPIN(NSData *snapshot, unsigned slot) {
    if (snapshot.length != 22 || slot < 1 || slot > 2) return NO;
    const uint8_t *b = snapshot.bytes;
    if (b[0] != 1 || b[1] > 2 || slot > b[1]) return NO;
    const uint8_t *s = b + 2 + (slot - 1) * 10;
    return s[0] == 1 && s[2] != UINT8_MAX && (s[3] == 1 || s[3] == 2) &&
           s[4] == 2 && s[7] == 1 && s[8] != 0;
}

// Use the object issued by CoreTelephony so its subscription identity survives IPC.
static id thorSubscriptionForSlot(id<ThorSubscriptionList> info, unsigned slot, BOOL *ambiguous) {
    *ambiguous = NO;
    if (slot < 1 || slot > 2 || ![(id)info respondsToSelector:@selector(subscriptions)]) return nil;
    id items = [info subscriptions];
    if (![items isKindOfClass:NSArray.class]) return nil;
    id<ThorSlotAddress> found = nil;
    for (id item in items) {
        if (![item respondsToSelector:@selector(slotID)] || ![item respondsToSelector:@selector(uuid)]) continue;
        id<ThorSlotAddress> candidate = item;
        if ([candidate slotID] != slot || ![[candidate uuid] isKindOfClass:NSUUID.class]) continue;
        if (found && ![[found uuid] isEqual:[candidate uuid]]) {
            *ambiguous = YES;
            return nil;
        }
        if (!found) found = candidate;
    }
    return found;
}
