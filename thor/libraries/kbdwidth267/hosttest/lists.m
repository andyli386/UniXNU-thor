/* The third program of the host test of the keyboard's lists (this Mac): the preferences are a store of this
   program, filled as the phone's were at the end of its boot on v266, and the calls into CoreFoundation are the
   test's, so that this Mac's preferences are never touched.  The program prints what the library made of each run;
   the library's own lines go to the error output and are compared by run.sh. */
#import <Foundation/Foundation.h>
#include <dlfcn.h>

struct pong_kbd_lists_result {
	unsigned changed, written, domains, posted, per[5];
};
typedef struct pong_kbd_lists_result result_t;
typedef void (*hooks_t)(CFTypeRef (*)(CFStringRef, CFStringRef), void (*)(CFStringRef, CFTypeRef, CFStringRef, CFStringRef, CFStringRef),
    Boolean (*)(CFStringRef), void (*)(const char *), const char *(*)(void));

static NSMutableDictionary<NSString *, id> *store;
static unsigned copies, sets, syncs;
static bool fail_sync;
static unsigned posts;
static NSString *posted;
static const char *process = "Notes";
static bool right = true;            /* every write went to the current user and to any host */
static NSString *synced;            /* the domains synchronized, in order */

static NSString *
name_of(CFStringRef key, CFStringRef application)
{
	/* the library asks for the global domain with kCFPreferencesAnyApplication, as CoreFoundation names it */
	NSString *domain = application == kCFPreferencesAnyApplication ? @"(global)" : (__bridge NSString *)application;
	return [NSString stringWithFormat:@"%@|%@", domain, (__bridge NSString *)key];
}

static CFTypeRef
test_copy(CFStringRef key, CFStringRef application)
{
	copies++;
	id value = store[name_of(key, application)];
	return value ? CFBridgingRetain(value) : NULL;
}

static void
test_set(CFStringRef key, CFTypeRef value, CFStringRef application, CFStringRef user, CFStringRef host)
{
	sets++;
	right &= user == kCFPreferencesCurrentUser && host == kCFPreferencesAnyHost;
	store[name_of(key, application)] = (__bridge id)value;   /* the library lets its own reference go afterwards */
}

static Boolean
test_sync(CFStringRef application)
{
	syncs++;
	synced = synced.length ? [synced stringByAppendingFormat:@" %@", (__bridge NSString *)application]
	                       : (__bridge NSString *)application;
	return fail_sync ? false : true;
}

static void
test_post(const char *name)
{
	posts++;
	posted = posted.length ? [posted stringByAppendingFormat:@" %@", [NSString stringWithUTF8String:name]] : [NSString stringWithUTF8String:name];
}

static const char *
test_name(void)
{
	return process;
}

/* What the store holds under a key, as one line: an array joined by " | ", a dictionary by key and value with its
   keys in order, or the value itself. */
static NSString *
shown(NSString *key)
{
	id value = store[key];
	if (!value) {
		return @"(nothing)";
	}
	if ([value isKindOfClass:[NSArray class]]) {
		return [(NSArray *)value componentsJoinedByString:@" | "];
	}
	if ([value isKindOfClass:[NSDictionary class]]) {
		NSArray *keys = [[(NSDictionary *)value allKeys] sortedArrayUsingSelector:@selector(compare:)];
		NSMutableArray *parts = [NSMutableArray array];
		for (id k in keys) {
			[parts addObject:[NSString stringWithFormat:@"%@ = %@", k, [(NSDictionary *)value objectForKey:k]]];
		}
		return [parts componentsJoinedByString:@" | "];
	}
	return [value description];
}

static result_t
run(const char *as)
{
	process = as;
	copies = sets = syncs = posts = 0;
	posted = @"";
	synced = @"";
	result_t (*fix)(void) = (result_t (*)(void))dlsym(RTLD_DEFAULT, "pong_kbd_lists_run");
	if (!fix) {
		printf("the library is not here\n");
		exit(2);
	}
	result_t r = fix();
	printf("as %s: %u names changed (%u, %u, %u, %u, %u), %u of %u domains written, %u values set, %u notifications posted:%s%s\n", as,
	    r.changed, r.per[0], r.per[1], r.per[2], r.per[3], r.per[4], r.written, r.domains, sets, r.posted, r.posted ? " " : "",
	    r.posted ? posted.UTF8String : "");
	printf("   read %u values, synchronized:%s%s\n", copies, synced.length ? " " : "", synced.UTF8String);
	return r;
}

static void
load_phone(void)
{
	[store removeAllObjects];
	store[@"(global)|AppleKeyboards"] = @[
		@"zh_Hans-Pinyin@sw=Pinyin10-Simplified;hw=US", @"en_US@sw=QWERTY;hw=Automatic", @"emoji@sw=Emoji"
	];
	store[@"com.apple.keyboard.preferences|KeyboardsCurrentAndNext"] = @[
		@"en_US@sw=QWERTY;hw=Automatic", @"en_US@sw=QWERTY;hw=Automatic", @"zh_Hans-Pinyin@sw=Pinyin10-Simplified;hw=US"
	];
	store[@"com.apple.keyboard.preferences|KeyboardLayoutLastUsedForKeyboard"] = @{
		@"en_US" : @"en_US@sw=QWERTZ;hw=Automatic", @"zh_Hans-Pinyin" : @"zh_Hans-Pinyin@sw=Pinyin10-Simplified;hw=US"
	};
	store[@"com.apple.keyboard.preferences|KeyboardLastUsedForLanguage"] = @{
		@"ASCIICapable" : @"en_US@sw=QWERTY;hw=Automatic", @"en_US" : @"en_US@sw=QWERTY;hw=Automatic",
		@"NonASCII" : @"zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US", @"zh_Hans" : @"zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US"
	};
	store[@"com.apple.keyboard.preferences|KeyboardLastUsed"] = @"en_US@sw=QWERTY;hw=Automatic";
}

int
main(void)
{
	@autoreleasepool {
		store = [NSMutableDictionary dictionary];
		hooks_t hooks = (hooks_t)dlsym(RTLD_DEFAULT, "pong_kbd_lists_hooks");
		if (!hooks) {
			printf("the library is not here\n");
			return 2;
		}
		hooks(test_copy, test_set, test_sync, test_post, test_name);

		/* the phone at the end of its boot on v266: another process than SpringBoard touches nothing */
		load_phone();
		result_t r = run("Notes");
		if (r.changed || sets || posts) {
			printf("FAIL: another process than SpringBoard changed something\n");
		}
		/* v268: backboardd, which starts before the keyboard's own process: the same three names, in each of three values */
		load_phone();
		r = run("backboardd");
		printf("after (backboardd): AppleKeyboards = %s\n", shown(@"(global)|AppleKeyboards").UTF8String);
		printf("after (backboardd): KeyboardsCurrentAndNext = %s\n", shown(@"com.apple.keyboard.preferences|KeyboardsCurrentAndNext").UTF8String);
		printf("after (backboardd): KeyboardLayoutLastUsedForKeyboard = %s\n", shown(@"com.apple.keyboard.preferences|KeyboardLayoutLastUsedForKeyboard").UTF8String);
		/* SpringBoard: one name in each of three values */
		load_phone();
		r = run("SpringBoard");
		printf("after: AppleKeyboards = %s\n", shown(@"(global)|AppleKeyboards").UTF8String);
		printf("after: KeyboardsCurrentAndNext = %s\n", shown(@"com.apple.keyboard.preferences|KeyboardsCurrentAndNext").UTF8String);
		printf("after: KeyboardLayoutLastUsedForKeyboard = %s\n", shown(@"com.apple.keyboard.preferences|KeyboardLayoutLastUsedForKeyboard").UTF8String);
		printf("after: KeyboardLastUsedForLanguage = %s\n", shown(@"com.apple.keyboard.preferences|KeyboardLastUsedForLanguage").UTF8String);
		printf("after: KeyboardLastUsed = %s\n", shown(@"com.apple.keyboard.preferences|KeyboardLastUsed").UTF8String);
		/* again: nothing names the layout that is not there any more: nothing is written */
		r = run("SpringBoard");
		/* a name alone */
		[store removeAllObjects];
		store[@"com.apple.keyboard.preferences|KeyboardLastUsed"] = @"zh_Hans-Pinyin@sw=Pinyin10-Simplified";
		r = run("SpringBoard");
		printf("after: KeyboardLastUsed = %s\n", shown(@"com.apple.keyboard.preferences|KeyboardLastUsed").UTF8String);
		/* names that are not the ten-key Pinyin stay; numbers in a list stay */
		[store removeAllObjects];
		store[@"(global)|AppleKeyboards"] = @[ @"zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US", @"zh_Hans-Pinyin@sw=Pinyin10-Traditional;hw=US",
		    @"zh_Hant-Pinyin@sw=Pinyin10-Simplified;hw=US", @"zh_Hans-Pinyin@sw=QWERTY;hw=US", @"emoji@sw=Emoji" ];
		store[@"com.apple.keyboard.preferences|KeyboardsCurrentAndNext"] = @[ @UINT32_C(7), @"zh_Hans-Pinyin@sw=Pinyin10-Simplified;hw=US" ];
		store[@"com.apple.keyboard.preferences|KeyboardLayoutLastUsedForKeyboard"] = @{ @"a" : @YES, @"b" : @"zh_Hans-Pinyin@sw=Pinyin10-Simplified" };
		r = run("SpringBoard");
		printf("after: AppleKeyboards = %s\n", shown(@"(global)|AppleKeyboards").UTF8String);
		printf("after: KeyboardsCurrentAndNext = %s\n", shown(@"com.apple.keyboard.preferences|KeyboardsCurrentAndNext").UTF8String);
		printf("after: KeyboardLayoutLastUsedForKeyboard = %s\n", shown(@"com.apple.keyboard.preferences|KeyboardLayoutLastUsedForKeyboard").UTF8String);
		/* the preferences cannot be written: the names are counted and the notifications are posted all the same */
		[store removeAllObjects];
		fail_sync = true;
		store[@"(global)|AppleKeyboards"] = @[ @"zh_Hans-Pinyin@sw=Pinyin10-Simplified;hw=US", @"en_US@sw=QWERTY;hw=Automatic" ];
		r = run("SpringBoard");
		fail_sync = false;
		/* nothing there at all */
		[store removeAllObjects];
		r = run("SpringBoard");
		if (r.changed || sets) {
			printf("FAIL: something was written with nothing there\n");
		}
		printf("every write went to the current user and to any host: %s\n", right ? "yes" : "no");
	}
	return 0;
}
