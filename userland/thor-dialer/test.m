// SPDX-License-Identifier: MIT
#define THOR_DIALER_TEST 1
#import "main.m"
int main(void) {
    @autoreleasepool {
        NSDictionary *valid = @{ @"+86 138-0000-0000": @"+8613800000000",
                                 @"(020) 12345678": @"02012345678" };
        for (NSString *input in valid)
            if (![dialNumber(input) isEqualToString:valid[input]]) return 1;
        for (NSString *input in @[@"", @"+", @"++81", @"1+2", @"*#06#", @"1;2", @"tel:1", @"1234567890123456"])
            if (dialNumber(input)) return 1;
    }
    return 0;
}
