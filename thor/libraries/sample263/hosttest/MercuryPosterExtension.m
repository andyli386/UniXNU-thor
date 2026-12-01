/* The fifth program of the host test of the library of v263 (this Mac): the live wallpaper's display link (v270).  The
   program is called MercuryPosterExtension, as the poster extension of the phone, and holds a stand-in of a display link
   (QuartzCore's own class cannot be made on this Mac without a target, and Foundation loads it here, so the stand-in
   has another name; on the phone the extension's link is made with displayLinkWithTarget:selector:).  The library holds the frame rate range of that
   process at 10 a second.  The program prints the ranges the stand-in is given. */
#import <Foundation/Foundation.h>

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
		set_range(60, 120, 120, "1 the lock screen's live wallpaper");
		set_range(5, 8, 8, "2 a range already low");
		set_range(2, 60, 30, "3 a wide range");
	}
	return 0;
}
