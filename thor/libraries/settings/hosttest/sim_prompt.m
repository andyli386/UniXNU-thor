// SPDX-License-Identifier: BSD-2-Clause-Patent
#import "../base/sim_prompt.h"
#include <assert.h>

@interface Slot : NSObject <ThorSlotAddress>
@property long long slotID;
@end
@implementation Slot
+ (id)contextWithSlot:(long long)number {
    Slot *slot = [self new];
    slot.slotID = number;
    return slot;
}
@end

@interface WrongSlot : Slot @end
@implementation WrongSlot
+ (id)contextWithSlot:(long long)number { return [super contextWithSlot:3-number]; }
@end

@interface Prompt : NSObject
@property unsigned calls;
@property long long slot;
@property NSError *error;
@end
@implementation Prompt
- (void)promptForSIMUnlock:(Slot *)slot completion:(void (^)(NSError *))reply {
    self.calls++;
    self.slot = slot.slotID;
    reply(self.error);
}
@end

int main(void) { @autoreleasepool {
    uint8_t data[22] = {1,2, 1,0,0,2,2,0,0,1,3,10};
    NSMutableData *state = [NSMutableData dataWithBytes:data length:sizeof data];
    uint8_t *bytes = state.mutableBytes;
    Prompt *mock = [Prompt new];
    id<ThorSystemPINClient> client = (id)mock;
    __block unsigned replies = 0;
    void (^reply)(NSError *) = ^(NSError *error){ assert(error == mock.error); replies++; };
    assert(thorRequestPIN(state,1,Slot.class,client,reply) && mock.slot == 1 && replies == 1);
    assert(!thorRequestPIN(state,2,Slot.class,client,reply)); // absent second card
    memcpy(bytes+12,bytes+2,10); bytes[18]=1; bytes[20]=UINT8_MAX; // UPIN with unknown retries
    mock.error=[NSError errorWithDomain:@"Test" code:1 userInfo:nil];
    assert(thorRequestPIN(state,2,Slot.class,client,reply) && mock.slot == 2 && replies == 2);
    assert(!thorRequestPIN(nil,1,Slot.class,client,reply));
    assert(!thorRequestPIN([state subdataWithRange:NSMakeRange(0,21)],1,Slot.class,client,reply));
    assert(!thorRequestPIN(state,0,Slot.class,client,reply));
    assert(!thorRequestPIN(state,3,Slot.class,client,reply));
    assert(!thorRequestPIN(state,1,Nil,client,reply));
    assert(!thorRequestPIN(state,1,WrongSlot.class,client,reply));
    assert(!thorRequestPIN(state,1,Slot.class,nil,reply));
    bytes[6]=7; bytes[9]=2; assert(!thorRequestPIN(state,1,Slot.class,client,reply)); // unlocked
    bytes[6]=3; bytes[9]=4; assert(!thorCanRequestPIN(state,1)); // PUK
    bytes[6]=2; bytes[9]=1; bytes[10]=0; assert(!thorCanRequestPIN(state,1));
    bytes[10]=3; bytes[4]=UINT8_MAX; assert(!thorCanRequestPIN(state,1));
    bytes[4]=0; bytes[5]=4; assert(!thorCanRequestPIN(state,1));
    bytes[5]=2; bytes[0]=2; assert(!thorCanRequestPIN(state,1));
    bytes[0]=1; bytes[1]=3; assert(!thorCanRequestPIN(state,1));
    assert(mock.calls == 2 && replies == 2);
    puts("native PIN prompt routing and error propagation: passed");
} return 0; }
