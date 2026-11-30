/* Host test of the dictation guard of v255 (this Mac).  The two classes of UIKit it hooks are stand-ins here: the
   three questions count how often they are asked (and answer slowly, as the real ones do when AssistantServices has
   no language code saved), and the tell of a changed availability counts how often it reaches the class.  On the
   main queue, after a fifth of a second, everything is asked three hundred times and the connection is told fifty
   times; two seconds in the counts are compared with what the guard promises. */
#import <Foundation/Foundation.h>
#include <dispatch/dispatch.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

static unsigned asked_suggested;
static unsigned wrong;

@interface UIKeyboardInputModeController : NSObject
@property (nonatomic) unsigned askedEnabled;
- (BOOL)isDictationLanguageEnabled:(NSString *)language;
+ (NSUInteger)askedSuggested;
+ (NSArray<NSString *> *)suggestedDictationLanguagesForDeviceLanguage;
@end

@implementation UIKeyboardInputModeController

- (BOOL)isDictationLanguageEnabled:(NSString *)language
{
	self.askedEnabled += 1;
	usleep(20000);
	return [language isEqualToString:@"en-US"];
}

+ (NSUInteger)askedSuggested
{
	return asked_suggested;
}

+ (NSArray<NSString *> *)suggestedDictationLanguagesForDeviceLanguage
{
	asked_suggested += 1;
	usleep(20000);
	return @[ @"en-US", @"zh-CN" ];
}

@end

@interface UIDictationConnection : NSObject
@property (nonatomic) unsigned askedAvailable;
@property (nonatomic) unsigned told;
- (BOOL)dictationIsAvailableForLanguage:(NSString *)language;
- (void)dictationConnnectionDidChangeAvailability:(id)connection;
@end

@implementation UIDictationConnection

- (BOOL)dictationIsAvailableForLanguage:(NSString *)language
{
	self.askedAvailable += 1;
	usleep(20000);
	return [language isEqualToString:@"en-US"];
}

- (void)dictationConnnectionDidChangeAvailability:(id)connection
{
	self.told += 1;
}

@end

static UIKeyboardInputModeController *controller;
static UIDictationConnection *connection;
static unsigned told_at_once;

static void
ask(void)
{
	for (unsigned i = 0; i < 300; ++i) {
		if ([controller isDictationLanguageEnabled:@"zh-Hans"]) wrong |= 1u;
		if (![controller isDictationLanguageEnabled:@"en-US"]) wrong |= 2u;
		if (![connection dictationIsAvailableForLanguage:@"en-US"]) wrong |= 4u;
		if ([connection dictationIsAvailableForLanguage:@"zh-Hans"]) wrong |= 8u;
		if ([[UIKeyboardInputModeController suggestedDictationLanguagesForDeviceLanguage] count] != 2) wrong |= 16u;
	}
	for (unsigned i = 0; i < 50; ++i) {
		[connection dictationConnnectionDidChangeAvailability:nil];
	}
	told_at_once = connection.told;
}

static void
finish(void)
{
	printf("the stand-ins were asked %u, %u and %lu times; the connection was told %u time at once and %u times in all; wrong answers %u\n",
	    controller.askedEnabled, connection.askedAvailable, (unsigned long)[UIKeyboardInputModeController askedSuggested],
	    told_at_once, connection.told, wrong);
	fflush(stdout);
	exit(0);
}

int
main(void)
{
	controller = [[UIKeyboardInputModeController alloc] init];
	connection = [[UIDictationConnection alloc] init];
	dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 200 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^(void) {
		ask();
	});
	dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 2000 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^(void) {
		finish();
	});
	dispatch_main();
	return 0;
}
