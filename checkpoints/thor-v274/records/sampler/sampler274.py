#!/usr/bin/env python3
"""sampler274.py <sample263.c>: the edits of v274 in the thread sampler (exact anchors; a second run finds its edits in place).

The globe key.  On the phone (v269 and v273) a tap on the globe brought the emoji keyboard every time.  Read in UIKit of
22H374: -[UIInputSwitcher handleSwitchingKeyEvent:] calls reloadInputModes, counts availableInputModes, calls
handleEmojiPicker, and takes handleGlobeKeyEvent:switcherIsVisible: (which asks inputModeIdentifierWithNextFlag:, where the
hook of v269 works) only when the count is two or more.  -[UIInlineInputSwitcher reloadInputModes] builds its list from the
active input modes, skipping the emoji keyboard; on the phone that list held fewer than two.  From v274 the list is made
whole after UIInlineInputSwitcher loads it again: when it holds fewer than two keyboards it is made from the keyboards the
controller says are selectable, the emoji one left out; the same after the reload of UIInputSwitcherView, the view whose
mutable list the HUD's switcher answers (an independent reader found that the HUD's switcher has no setter of its own).  The
budget of lines never ends the making whole (the reader found that it did).

Two lines are set right: the hook of the star's international action is reached by every special key (123, ABC, return,
shift), not by the globe key only, and its line said "the globe key's touch-up"; and the hit test says where in the star
the touch is (the touch's initialPoint is 0,0 on the phone)."""
import sys
from pathlib import Path

path = Path(sys.argv[1])
text = path.read_text()
if 'static void\nswitcher_list_made_whole(id self)' in text:
    assert text.count('switcher: a special key\'s touch-up is handed on by the star') == 1 and 'sel_locationInView)' in text \
        and 'UIInputSwitcherView' in text, 'half in place'
    print('in place')
    sys.exit(0)


def edit(old, new):
    global text
    assert text.count(old) == 1, (text.count(old), old[:70])
    text = text.replace(old, new)


edit('''#define TRACE_BELOW 10          /* views below the star, and below its keyplane view, that are written out */
''', '''#define TRACE_BELOW 10          /* views below the star, and below its keyplane view, that are written out */
#define TRACE_SWITCHER_LISTS 24 /* v274: lines of the switcher's lists made whole (and of those left as UIKit made them) */
''')
edit('''static SEL sel_retain, sel_name, sel_UTF8String;
''', '''static SEL sel_retain, sel_name, sel_UTF8String;
static SEL sel_locationInView;            /* v274: where the touch is in the star */
static SEL sel_inputModes, sel_addObject; /* v274: the list of the switcher's view (the HUD's switcher), and a word to add to it */
''')
edit('''	sel_objectAtIndex = sel_registerName("objectAtIndex:");
	sel_bounds = sel_registerName("bounds");
''', '''	sel_objectAtIndex = sel_registerName("objectAtIndex:");
	sel_bounds = sel_registerName("bounds");
	sel_locationInView = sel_registerName("locationInView:");   /* v274 */
	sel_inputModes = sel_registerName("inputModes");           /* v274 */
	sel_addObject = sel_registerName("addObject:");            /* v274 */
''')
# the hit test: where the touch is in the star, when the touch says it
edit('''	const CGRect frame = key_rect(key, sel_frame);
	const CGPoint point = key_point(touch, sel_initialPoint);
	(void)!emit_line(SAMPLE_PREFIX "keys: a touch (hit %u at t=%llums) at %.1f,%.1f finds the key \\"%s\\" of class %s, whose frame "
	    "is {{%.1f,%.1f},{%.1f,%.1f}}", reports, (unsigned long long)(now_ms() - started_ms), point.x, point.y, name,
	    class_getName(object_getClass(key)), frame.origin.x, frame.origin.y, frame.size.width, frame.size.height);
	return key;''',
     '''	const CGRect frame = key_rect(key, sel_frame);
	const CGPoint point = key_point(touch, sel_initialPoint);
	/* v274: the touch's own point in the star (on the phone its initialPoint is 0,0: that said nothing of where the
	 * touch was, and the user could not hit the globe key) */
	char where[96];
	where[0] = 0;
	if (key_answers(touch, sel_locationInView)) {
		const CGPoint in = ((CGPoint (*)(id, SEL, id))objc_msgSend)(touch, sel_locationInView, self);
		(void)snprintf(where, sizeof where, " (the touch is at %.1f,%.1f in the star)", in.x, in.y);
	}
	(void)!emit_line(SAMPLE_PREFIX "keys: a touch (hit %u at t=%llums) at %.1f,%.1f%s finds the key \\"%s\\" of class %s, whose frame "
	    "is {{%.1f,%.1f},{%.1f,%.1f}}", reports, (unsigned long long)(now_ms() - started_ms), point.x, point.y, where, name,
	    class_getName(object_getClass(key)), frame.origin.x, frame.origin.y, frame.size.width, frame.size.height);
	return key;''')
# the star's international action is reached by every special key
edit('''		(void)!emit_line(SAMPLE_PREFIX "switcher: the globe key's touch-up is handed on by the star (%u at t=%llums; a long press %d)", reports,''',
     '''		/* v274: the star's international action continues the touch-up of every special key (123, ABC, return, shift and
		 * the globe key): until v273 this line said it was the globe key's */
		(void)!emit_line(SAMPLE_PREFIX "switcher: a special key's touch-up is handed on by the star (%u at t=%llums; a long press %d)", reports,''')
# the new functions before switcher_install
edit('''/* In the keyboard's own process (which decides) and in the applications whose keyboard is traced. */
static unsigned
switcher_install(const char *name)
{''',
     r'''/* v274: the switcher's list of keyboards after UIKit loads it again.  On the phone (v269 and v273) a tap on the globe
 * brought the emoji keyboard every time: -[UIInputSwitcher handleSwitchingKeyEvent:] counts availableInputModes and takes
 * the globe's own path (handleGlobeKeyEvent:, and so the hook of v269) only when there are two or more; otherwise the key is
 * the emoji key's.  -[UIInlineInputSwitcher reloadInputModes] builds the list from the active input modes, the emoji
 * keyboard left out, and on the phone fewer than two came of it.  So the list is made whole here after it is loaded again:
 * fewer than two, and it is made from the keyboards the controller says are selectable, the emoji one left out.
 * There are two switchers.  +[UIInputSwitcher sharedInstance] makes UIIndicatorInputSwitcher, a subclass of
 * UIInlineInputSwitcher, when the language indicator is on, and UIHUDInputSwitcher otherwise; the HUD one keeps no list of
 * its own: it answers [view inputModes] and forwards reloadInputModes to its UIInputSwitcherView, whose list is a mutable
 * array (removeAllObjects, then addObject: for each identifier).  So the list is made whole after the reload of
 * UIInlineInputSwitcher (set on the switcher: setAvailableInputModes:) and after the reload of UIInputSwitcherView (the
 * missing identifiers are added to its array).  The budget is for the lines only: the list is always made whole, whatever
 * the count of the lines.  UIKit is asked nothing outside its own work. */
static void (*inline_reload_original)(id, SEL);
static void (*view_reload_original)(id, SEL);
static unsigned switcher_list_reports, switcher_reload_said;

static void
switcher_list_made_whole(id self)
{
	const bool on_switcher = key_answers(self, sel_availableInputModes);
	if (!on_switcher && !key_answers(self, sel_inputModes)) {
		return;
	}
	const id list = key_give(self, on_switcher ? sel_availableInputModes : sel_inputModes);
	const unsigned count = key_answers(list, sel_count) ? count_of(list) : 0;
	if (count >= 2) {
		return;                             /* as on a device whose lists are whole */
	}
	Class controllers = objc_getClass("UIKeyboardInputModeController");
	Class arrays = objc_getClass("NSArray");
	if (!controllers || !arrays || !class_respondsToSelector(object_getClass((id)controllers), sel_sharedInputModeController) ||
	    !class_respondsToSelector(object_getClass((id)arrays), sel_arrayWithObjects_count)) {
		return;
	}
	const id controller = ((id (*)(id, SEL))objc_msgSend)((id)controllers, sel_sharedInputModeController);
	const id selectable = key_give(controller, sel_activeUserSelectableInputModeIdentifiers);
	if (!controller || !key_answers(selectable, sel_count) || !key_answers(selectable, sel_objectAtIndex)) {
		return;
	}
	/* every keyboard that is selectable and is not the emoji one, and those of them the list lacks */
	id all[8], missing[8];
	unsigned all_count = 0, missing_count = 0;
	const bool holds = key_answers(list, sel_containsObject);
	for (unsigned i = 0; i < count_of(selectable) && all_count < 8; ++i) {
		const id one = object_at(selectable, i);
		const id mode = key_answers(controller, sel_inputModeWithIdentifier) ? key_give2(controller, sel_inputModeWithIdentifier, one) : NULL;
		if (!mode || (key_answers(mode, sel_isEmojiInputMode) && key_flag_with(mode, sel_isEmojiInputMode, NULL))) {
			continue;                       /* the controller has no mode for it, or it is the emoji keyboard */
		}
		all[all_count++] = one;
		if (!holds || !key_flag_with(list, sel_containsObject, one)) {
			missing[missing_count++] = one;
		}
	}
	/* a switcher takes another list (every keyboard that may be switched to); a view takes what it lacks into its own */
	const bool sets = key_answers(self, sel_setAvailableInputModes);
	const bool adds = !on_switcher && key_answers(list, sel_addObject);
	const char *why = NULL;
	if (!sets && !adds) {
		why = "and the switcher offers no way to change its list";
	} else if ((sets ? all_count : count + missing_count) < 2) {
		why = "and the controller offers fewer than two keyboards that are not the emoji keyboard";
	}
	if (why) {
		if (switcher_list_reports < TRACE_SWITCHER_LISTS) {
			switcher_list_reports++;
			char held[400];
			array_text(list, held, sizeof held);
			(void)!emit_line(SAMPLE_PREFIX "switcher: the switcher's list of keyboards holds %s (%u, in a switcher of class %s): %s",
			    or_none(held), count, class_getName(object_getClass(self)), why);
		}
		return;
	}
	char held[400], made[400];
	array_text(list, held, sizeof held);
	if (sets) {
		const id more = ((id (*)(id, SEL, id *, unsigned))objc_msgSend)((id)arrays, sel_arrayWithObjects_count, all, all_count);
		((void (*)(id, SEL, id))objc_msgSend)(self, sel_setAvailableInputModes, more);
		array_text(more, made, sizeof made);
	} else {
		for (unsigned i = 0; i < missing_count; ++i) {
			((void (*)(id, SEL, id))objc_msgSend)(list, sel_addObject, missing[i]);
		}
		array_text(list, made, sizeof made);
	}
	if (switcher_list_reports < TRACE_SWITCHER_LISTS) {
		switcher_list_reports++;
		(void)!emit_line(SAMPLE_PREFIX "switcher: the switcher's list of keyboards held %s (%u): it is made from the selectable keyboards "
		    "(%u in it now, in a switcher of class %s): %s", or_none(held), count, sets ? all_count : count + missing_count,
		    class_getName(object_getClass(self)), or_none(made));
	}
}

static void
inline_reload_hook(id self, SEL command)
{
	if (inline_reload_original) inline_reload_original(self, command);
	switcher_list_made_whole(self);
}

static void
view_reload_hook(id self, SEL command)
{
	if (view_reload_original) view_reload_original(self, command);
	switcher_list_made_whole(self);
}

/* In the keyboard's own process (which decides) and in the applications whose keyboard is traced. */
static unsigned
switcher_install(const char *name)
{''')
edit('''	if (!globe_action_original) {
		(void)trace_method("UIKeyboardLayoutStar", "continueFromInternationalActionForTouchUp:withActions:timestamp:interval:didLongPress:prevActions:executionContext:",
		    false, (IMP)globe_action_hook, (IMP *)&globe_action_original);
	}
''', '''	if (!globe_action_original) {
		(void)trace_method("UIKeyboardLayoutStar", "continueFromInternationalActionForTouchUp:withActions:timestamp:interval:didLongPress:prevActions:executionContext:",
		    false, (IMP)globe_action_hook, (IMP *)&globe_action_original);
	}
	/* v274: the switcher's list of keyboards is made whole after the inline switcher and the view of the HUD's switcher
	 * load it again; said when one more of them is wrapped (a class may come at a later look), at most three times */
	const unsigned wrapped_before = (inline_reload_original ? 1u : 0u) + (view_reload_original ? 1u : 0u);
	if (!inline_reload_original) {
		(void)trace_method("UIInlineInputSwitcher", "reloadInputModes", false, (IMP)inline_reload_hook, (IMP *)&inline_reload_original);
	}
	if (!view_reload_original) {
		(void)trace_method("UIInputSwitcherView", "reloadInputModes", false, (IMP)view_reload_hook, (IMP *)&view_reload_original);
	}
	const unsigned wrapped = (inline_reload_original ? 1u : 0u) + (view_reload_original ? 1u : 0u);
	if (wrapped > wrapped_before && switcher_reload_said < 3) {
		switcher_reload_said++;
		(void)!emit_line(SAMPLE_PREFIX "switcher: the list of the switcher's keyboards is made whole after it is loaded again "
		    "(reloadInputModes of UIInlineInputSwitcher: %u; of UIInputSwitcherView, the list of the HUD's switcher: %u)",
		    inline_reload_original ? 1u : 0u, view_reload_original ? 1u : 0u);
	}
''')
path.write_text(text)
print('sampler274: ok')
