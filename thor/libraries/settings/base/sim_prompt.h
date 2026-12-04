// SPDX-License-Identifier: BSD-2-Clause-Patent
#import <Foundation/Foundation.h>

@protocol ThorSlotAddress
+ (id)contextWithSlot:(long long)slot;
- (long long)slotID;
@end

@protocol ThorSystemPINClient
- (instancetype)initWithQueue:(dispatch_queue_t)queue;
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

// A locked physical SIM can lack an active subscription. Address its actual
// one-based logical slot and let the system decide whether it can present UI.
static BOOL thorRequestPIN(NSData *snapshot, unsigned slot, Class factory,
                           id<ThorSystemPINClient> client, void (^reply)(NSError *)) {
    if (!thorCanRequestPIN(snapshot, slot) ||
        ![factory respondsToSelector:@selector(contextWithSlot:)] ||
        ![(id)client respondsToSelector:@selector(promptForSIMUnlock:completion:)]) return NO;
    id context = [(Class<ThorSlotAddress>)factory contextWithSlot:slot];
    if (![context respondsToSelector:@selector(slotID)] || [(id<ThorSlotAddress>)context slotID] != slot) return NO;
    [client promptForSIMUnlock:context completion:reply];
    return YES;
}
