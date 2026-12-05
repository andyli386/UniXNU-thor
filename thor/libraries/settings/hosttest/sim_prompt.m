// SPDX-License-Identifier: BSD-2-Clause-Patent
#import "../base/sim_prompt.h"
#include <assert.h>

@interface Slot : NSObject <ThorSlotAddress>
@property long long slotID;
@property (strong) NSUUID *uuid;
@end
@implementation Slot
@end

@interface Info : NSObject <ThorSubscriptionList>
@property (copy) NSArray *subscriptions;
@end
@implementation Info
@end

int main(void) { @autoreleasepool {
    uint8_t data[22] = {1,2, 1,0,0,2,2,0,0,1,3,10};
    NSMutableData *state = [NSMutableData dataWithBytes:data length:sizeof data];
    uint8_t *bytes = state.mutableBytes;
    assert(thorCanRequestPIN(state,1) && !thorCanRequestPIN(state,2));
    memcpy(bytes+12,bytes+2,10); bytes[18]=1; bytes[20]=UINT8_MAX;
    assert(thorCanRequestPIN(state,2));
    assert(!thorCanRequestPIN(nil,1));
    assert(!thorCanRequestPIN([state subdataWithRange:NSMakeRange(0,21)],1));
    assert(!thorCanRequestPIN(state,0) && !thorCanRequestPIN(state,3));
    bytes[6]=7; bytes[9]=2; assert(!thorCanRequestPIN(state,1));
    bytes[6]=3; bytes[9]=4; assert(!thorCanRequestPIN(state,1));
    bytes[6]=2; bytes[9]=1; bytes[10]=0; assert(!thorCanRequestPIN(state,1));
    bytes[10]=3; bytes[4]=UINT8_MAX; assert(!thorCanRequestPIN(state,1));
    bytes[4]=0; bytes[5]=4; assert(!thorCanRequestPIN(state,1));
    bytes[5]=2; bytes[0]=2; assert(!thorCanRequestPIN(state,1));
    bytes[0]=1; bytes[1]=3; assert(!thorCanRequestPIN(state,1));

    Info *info = [Info new];
    Slot *primary = [Slot new], *secondary = [Slot new], *duplicate = [Slot new];
    primary.slotID = duplicate.slotID = 1;
    secondary.slotID = 2;
    secondary.uuid = NSUUID.UUID;
    BOOL ambiguous = YES;
    assert(!thorSubscriptionForSlot(nil,1,&ambiguous) && !ambiguous);
    info.subscriptions = @[NSNull.null, secondary, primary];
    assert(!thorSubscriptionForSlot(info,1,&ambiguous) && !ambiguous);
    primary.uuid = NSUUID.UUID;
    duplicate.uuid = [[NSUUID alloc] initWithUUIDString:primary.uuid.UUIDString];
    info.subscriptions = @[secondary, primary, duplicate];
    assert(thorSubscriptionForSlot(info,1,&ambiguous) == primary && !ambiguous);
    assert(thorSubscriptionForSlot(info,2,&ambiguous) == secondary && !ambiguous);
    duplicate.uuid = NSUUID.UUID;
    assert(!thorSubscriptionForSlot(info,1,&ambiguous) && ambiguous);
    assert(!thorSubscriptionForSlot(info,0,&ambiguous) && !ambiguous);
    puts("SIM PIN state gating and service-issued subscription selection: passed");
} return 0; }
