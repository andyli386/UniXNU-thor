/* Host test of the dictation guard (this Mac; written for v255 and extended for v256).  The two classes of UIKit it
   hooks are stand-ins here: the questions count how often they are asked (and answer slowly, as the real ones do
   when AssistantServices has no language code saved), and the tell of a changed availability counts how often it
   reaches the class.  On the main queue, after a fifth of a second, everything is asked three hundred times (the
   dictionary of enabled languages with and without an argument) and the connection is told fifty times; two
   seconds in the counts are compared with what the guard promises. */
#import <Foundation/Foundation.h>
#include <dispatch/dispatch.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

@interface UIKeyboardInputModeController : NSObject
@property (nonatomic) unsigned askedEnabled;
@property (nonatomic) unsigned askedSuggested;
@property (nonatomic) unsigned askedLanguages;
@property (nonatomic) unsigned askedLanguagesFlagged;
- (BOOL)isDictationLanguageEnabled:(NSString *)language;
- (NSArray<NSString *> *)suggestedDictationLanguagesForDeviceLanguage;
- (NSDictionary<NSString *, NSNumber *> *)updateEnabledDictationLanguages:(BOOL)flag;
@end

@implementation UIKeyboardInputModeController

- (BOOL)isDictationLanguageEnabled:(NSString *)language
{
	self.askedEnabled += 1;
	usleep(20000);
	return [language isEqualToString:@"en-US"];
}

- (NSArray<NSString *> *)suggestedDictationLanguagesForDeviceLanguage
{
	self.askedSuggested += 1;
	usleep(20000);
	return @[ @"en-US", @"zh-CN" ];
}

- (NSDictionary<NSString *, NSNumber *> *)updateEnabledDictationLanguages:(BOOL)flag
{
	if (flag) {
		self.askedLanguagesFlagged += 1;
	} else {
		self.askedLanguages += 1;
	}
	usleep(20000);
	return @{ @"en-US": @YES, @"zh-CN": @NO };
}

@end

@interface UIDictationController : NSObject
@end

static unsigned asked_sls;

@implementation UIDictationController

+ (NSArray<NSString *> *)activeSLSDictationLanguages
{
	asked_sls += 1;
	usleep(20000);
	return @[ @"en-US" ];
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
static unsigned wrong;

static void
ask(void)
{
	for (unsigned i = 0; i < 300; ++i) {
		if ([controller isDictationLanguageEnabled:@"zh-Hans"]) wrong |= 1u;
		if (![controller isDictationLanguageEnabled:@"en-US"]) wrong |= 2u;
		if (![connection dictationIsAvailableForLanguage:@"en-US"]) wrong |= 4u;
		if ([connection dictationIsAvailableForLanguage:@"zh-Hans"]) wrong |= 8u;
		if ([[controller suggestedDictationLanguagesForDeviceLanguage] count] != 2) wrong |= 16u;
		if ([[controller updateEnabledDictationLanguages:NO] count] != 2) wrong |= 32u;
		if ([[controller updateEnabledDictationLanguages:YES] count] != 2) wrong |= 64u;
		if ([[UIDictationController activeSLSDictationLanguages] count] != 1) wrong |= 128u;
	}
	for (unsigned i = 0; i < 50; ++i) {
		[connection dictationConnnectionDidChangeAvailability:nil];
	}
	told_at_once = connection.told;
}

static void
finish(void)
{
	printf("the stand-ins were asked %u, %u, %u, %u and %lu times, and %u times with the argument; the connection was told %u time at once and %u times in all; wrong answers %u\n",
	    controller.askedEnabled, connection.askedAvailable, controller.askedSuggested, controller.askedLanguages,
	    (unsigned long)asked_sls, controller.askedLanguagesFlagged, told_at_once, connection.told, wrong);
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
	dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 13000 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^(void) {
		finish();
	});
	dispatch_main();
	return 0;
}
