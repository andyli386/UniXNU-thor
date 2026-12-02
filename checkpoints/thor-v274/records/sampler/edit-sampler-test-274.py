#!/usr/bin/env python3
"""edit-sampler-test-274.py <run.sh> <switcher.m>: the host test of the sampler for v274 (exact anchors; a second run refuses).
run.sh: the line of the star is renamed, and the switcher program prints three lines more (the list loaded again with one
keyboard is made whole; with one keyboard selectable it is left as UIKit made it), then three more for the HUD's switcher
and one for the budget.  switcher.m: a stand-in of UIInlineInputSwitcher (its reload leaves one keyboard, as on the phone),
a stand-in of the HUD's switcher and of its view (the list is a mutable array), and thirty more loads."""
import sys
from pathlib import Path

Q = "'\"'\"'"          # an apostrophe inside a single-quoted word of a shell script
p = Path(sys.argv[1])
s = p.read_text()
assert 'UIInputSwitcherView' not in s, 'run.sh in place'
old = "switcher: the globe key" + Q + "s touch-up is handed on by the star"
assert s.count(old) == 3, s.count(old)
s = s.replace(old, "switcher: a special key" + Q + "s touch-up is handed on by the star")


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:80])
    s = s.replace(old, new)


edit('''test "$(wc -l < "$work/out5" | tr -d ' ')" = 6
''', '''test "$(wc -l < "$work/out5" | tr -d ' ')" = 12
''')
edit('''has5 '6 the globe key'"'"'s touch-up is handed on by the star: 101 (a tap and a long press)'
''', '''has5 '6 the globe key'"'"'s touch-up is handed on by the star: 101 (a tap and a long press)'
# v274: the switcher'"'"'s list is loaded again with one keyboard (as on the phone of v269 and v273): the library makes it whole from the
# selectable keyboards, so that the globe takes the next keyboard and not the emoji path (-[UIInputSwitcher
# handleSwitchingKeyEvent:] takes that path unless the list holds two or more)
has5 '7 the switcher'"'"'s list is loaded again with one keyboard: it holds zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US, en_US@sw=QWERTY;hw=Automatic'
has5 '8 the globe takes zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US from it; the switcher'"'"'s list holds zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US, en_US@sw=QWERTY;hw=Automatic'
has5 '9 with one keyboard selectable the list holds en_US@sw=QWERTY;hw=Automatic'
# the HUD'"'"'s switcher keeps no list of its own: its view does, in a mutable array; the library adds what the view lacks
has5 '10 the switcher of the HUD is loaded with one keyboard: it holds en_US@sw=QWERTY;hw=Automatic, zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US'
has5 '11 the globe takes zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US from the switcher of the HUD; its list holds en_US@sw=QWERTY;hw=Automatic, zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US'
# the lines have a budget (24); the making whole has none
has5 '12 thirty more loads, each begun with one keyboard: 30 of 30 ended with two'
''')
edit('''test "$(grep -c 'Pong Sample: v263: switcher: the globe asks for the next keyboard' "$work/fixed5")" = 4''',
     '''test "$(grep -c 'Pong Sample: v263: switcher: the globe asks for the next keyboard' "$work/fixed5")" = 6''')
edit('''has_fixed5 'missing and not added: (none); UIKit'"'"'s first answer was zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US; the answer that stands is zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US'
''', '''has_fixed5 'missing and not added: (none); UIKit'"'"'s first answer was zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US; the answer that stands is zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US'
# v274: what the library says of the lists it makes whole (the first line once, then at most 24 of them: the budget is for the
# lines, not for the making whole, which the thirty loads of line 12 show)
has_fixed5 'Pong Sample: v263: switcher: the list of the switcher'"'"'s keyboards is made whole after it is loaded again (reloadInputModes of UIInlineInputSwitcher: 1; of UIInputSwitcherView, the list of the HUD'"'"'s switcher: 1)'
has_fixed5 'Pong Sample: v263: switcher: the switcher'"'"'s list of keyboards held en_US@sw=QWERTY;hw=Automatic (1): it is made from the selectable keyboards (2 in it now, in a switcher of class UIInlineInputSwitcher): zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US, en_US@sw=QWERTY;hw=Automatic'
has_fixed5 'Pong Sample: v263: switcher: the switcher'"'"'s list of keyboards holds en_US@sw=QWERTY;hw=Automatic (1, in a switcher of class UIInlineInputSwitcher): and the controller offers fewer than two keyboards that are not the emoji keyboard'
has_fixed5 'Pong Sample: v263: switcher: the switcher'"'"'s list of keyboards held en_US@sw=QWERTY;hw=Automatic (1): it is made from the selectable keyboards (2 in it now, in a switcher of class UIInputSwitcherView): en_US@sw=QWERTY;hw=Automatic, zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US'
test "$(grep -c 'switcher: the switcher'"'"'s list of keyboards' "$work/fixed5")" = 24
test "$(grep -c 'in a switcher of class UIInputSwitcherView' "$work/fixed5")" = 1
''')
edit('''a keyboard without a mode and the emoji keyboard are not added; the globe key's touch-up is handed on by the star"''',
     '''a keyboard without a mode and the emoji keyboard are not added; the star hands on the touch-up of every special key (v274: the line said it was the globe key's); (v274) a list loaded again with one keyboard is made whole from the selectable keyboards, for the inline switcher and for the view of the HUD's switcher, the globe takes the next keyboard from both, and the lines have a budget while the making whole has none; with one keyboard selectable the list is left as UIKit made it"''')
p.write_text(s)

p = Path(sys.argv[2])
m = p.read_text()
assert 'UIInputSwitcherView' not in m, 'switcher.m in place'


def editm(old, new):
    global m
    assert m.count(old) == 1, (m.count(old), old[:80])
    m = m.replace(old, new)


editm('''/* v270: the star of the application, which hands the globe key's touch-up on; it counts the calls. */''',
      '''/* v274: the inline switcher as UIKit makes it on the phone: when its list is loaded again it holds one keyboard (on
   v269 and v273 the globe took the emoji path there at every tap, for -[UIInputSwitcher handleSwitchingKeyEvent:] takes
   that path unless the list holds two or more).  The library makes the list whole after the load. */
@interface UIInlineInputSwitcher : UIInputSwitcher
@end

@implementation UIInlineInputSwitcher
- (void)reloadInputModes { self.availableInputModes = @[ @"en_US@sw=QWERTY;hw=Automatic" ]; }
@end

/* v274: the switcher of the HUD keeps no list of its own: it answers its view's list and forwards the reload to the view,
   whose list is a mutable array that UIKit begins again at each reload (here with one keyboard, as on the phone). */
@interface UIInputSwitcherView : NSObject
@property (nonatomic, strong) NSMutableArray<NSString *> *inputModes;
@end

@implementation UIInputSwitcherView
- (void)reloadInputModes { self.inputModes = [NSMutableArray arrayWithObject:@"en_US@sw=QWERTY;hw=Automatic"]; }
@end

@interface UIHUDInputSwitcher : UIInputSwitcher
@property (nonatomic, strong) UIInputSwitcherView *view;
@end

@implementation UIHUDInputSwitcher
- (void)reloadInputModes { [self.view reloadInputModes]; }
- (NSArray<NSString *> *)availableInputModes { return self.view.inputModes; }
@end

/* v270: the star of the application, which hands the globe key's touch-up on; it counts the calls. */''')
editm('''		take("5 only the emoji keyboard is missing (not added)", YES);
	}
	return 0;''', '''		take("5 only the emoji keyboard is missing (not added)", YES);

		/* v274: the list is loaded again and holds one keyboard, as on the phone: made whole from the selectable keyboards */
		UIInlineInputSwitcher *locker = [[UIInlineInputSwitcher alloc] init];
		locker.selectedIdentifier = en;
		[locker reloadInputModes];
		printf("7 the switcher's list is loaded again with one keyboard: it holds %s\\n", [locker.availableInputModes componentsJoinedByString:@", "].UTF8String);
		NSString *next = [locker inputModeIdentifierWithNextFlag:YES];
		printf("8 the globe takes %s from it; the switcher's list holds %s\\n", next.UTF8String ?: "(nothing)",
		    [locker.availableInputModes componentsJoinedByString:@", "].UTF8String);
		/* with one keyboard selectable besides the emoji one, the list is left as UIKit made it */
		controller.selectable = @[ en, emoji ];
		[locker reloadInputModes];
		printf("9 with one keyboard selectable the list holds %s\\n", [locker.availableInputModes componentsJoinedByString:@", "].UTF8String);
		controller.selectable = @[ zh, en, emoji ];

		/* v274: the switcher of the HUD */
		UIHUDInputSwitcher *hud = [[UIHUDInputSwitcher alloc] init];
		hud.view = [[UIInputSwitcherView alloc] init];
		hud.selectedIdentifier = en;
		[hud reloadInputModes];
		printf("10 the switcher of the HUD is loaded with one keyboard: it holds %s\\n", [hud.availableInputModes componentsJoinedByString:@", "].UTF8String);
		NSString *fromHud = [hud inputModeIdentifierWithNextFlag:YES];
		printf("11 the globe takes %s from the switcher of the HUD; its list holds %s\\n", fromHud.UTF8String ?: "(nothing)",
		    [hud.availableInputModes componentsJoinedByString:@", "].UTF8String);

		/* the lines of the library have a budget (24); the making whole has none: thirty more loads, each begun with one keyboard */
		unsigned whole = 0;
		for (unsigned i = 0; i < 30; ++i) {
			[locker reloadInputModes];
			whole += locker.availableInputModes.count == 2;
		}
		printf("12 thirty more loads, each begun with one keyboard: %u of 30 ended with two\\n", whole);
	}
	return 0;''')
editm('''selectable keyboard that the list lacks and asks again.  The program prints what the globe takes. */''',
      '''   (a stand-in of UIInlineInputSwitcher, as on the phone) and the library makes it whole; v274: the same for the switcher of the
   HUD, whose view keeps its list in a mutable array, and thirty more loads show that only the lines have a budget.  The
   program prints what the globe takes. */''')
p.write_text(m)
print('host test edited')
