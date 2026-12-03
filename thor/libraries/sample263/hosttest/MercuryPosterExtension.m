/* The fifth program of the host test of the library of v263 (this Mac): the live wallpaper's display link (v270).  The
   program is called MercuryPosterExtension, as the poster extension of the phone, and holds a stand-in of a display link
   (QuartzCore's own class cannot be made on this Mac without a target, and Foundation loads it here, so the stand-in
   has another name; on the phone the extension's link is made with displayLinkWithTarget:selector:).  The library holds the frame rate range of that
   process at 10 a second; (v275) at 2 a second after three seconds without a touch, and at 10 again at the first touch.
   The program prints the ranges the stand-in is given. */
#import <Foundation/Foundation.h>
#include <dlfcn.h>

typedef struct {
	float minimum;
	float maximum;
	float preferred;
} PongFrameRateRange;

@interface PongTestDisplayLink : NSObject
@property (nonatomic) PongFrameRateRange preferredFrameRateRange;
@end

@implementation PongTestDisplayLink
@synthesize preferredFrameRateRange;
@end

static PongTestDisplayLink *poster_link;

/* v275: the test's answer to the library's question (on the phone the kernel's kern.thor_touch_idle_ms): how long nobody
   has touched the phone.  The program hands it to the library below (the library's test build has the way in). */
static uint32_t host_idle_ms = 0;
static uint32_t host_answer(void) { return host_idle_ms; }

static void print_range(const char *what)
{
	PongFrameRateRange now = poster_link.preferredFrameRateRange;
	printf("%s: the link holds (%.0f, %.0f, %.0f)\n", what, now.minimum, now.maximum, now.preferred);
}

static void set_range(float minimum, float maximum, float preferred, const char *what)
{
	/* through objc_msgSend, as the extension's own code calls it (a call of the property inside the class would go straight
	 * to the setter and never through the library) */
	SEL command = @selector(setPreferredFrameRateRange:);
	void (*set)(id, SEL, PongFrameRateRange) = (void (*)(id, SEL, PongFrameRateRange))[poster_link methodForSelector:command];
	set(poster_link, command, (PongFrameRateRange){minimum, maximum, preferred});
	PongFrameRateRange now = poster_link.preferredFrameRateRange;
	printf("%s: asked (%.0f, %.0f, %.0f); the link now holds (%.0f, %.0f, %.0f)\n", what, minimum, maximum, preferred, now.minimum, now.maximum,
	    now.preferred);
}

int
main(void)
{
	@autoreleasepool {
		poster_link = [[PongTestDisplayLink alloc] init];
		/* from now on the library's thread asks this answer */
		void (*give)(uint32_t (*)(void)) = dlsym(RTLD_DEFAULT, "pong_sample_host_touch_idle_answer");
		if (!give) {
			printf("the library has no pong_sample_host_touch_idle_answer\n");
			return 2;
		}
		give(host_answer);
		set_range(60, 120, 120, "1 the lock screen's live wallpaper");
		set_range(5, 8, 8, "2 a range already low");
		set_range(2, 60, 30, "3 a wide range");
		/* v275: nobody touches the phone for four seconds: the link rests at two frames a second; a range asked then is
		 * held at two as well; a touch brings ten back */
		host_idle_ms = 4000;
		sleep(3);
		print_range("4 three seconds after the last touch");
		set_range(2, 60, 30, "5 a wide range asked while the wallpaper rests");
		host_idle_ms = 0;
		sleep(3);
		print_range("6 three seconds after a touch");
		set_range(80, 120, 120, "7 unlock animation");
		void (*pressure)(uint32_t) = dlsym(RTLD_DEFAULT, "pong_sample_host_writer_pressure");
		if (!pressure) return 3;
		pressure(1);
		for (unsigned i = 0; i < 40 && poster_link.preferredFrameRateRange.maximum == 30; ++i) usleep(10000);
		print_range("7b writer over budget");
		usleep(650000);
		print_range("8 after the unlock animation");
	}
	return 0;
}
