#!/usr/bin/env python3
"""sampler276.py <sample263.c>: the switcher's list of keyboards is answered whole, whatever object asks (exact anchors; a
second run refuses).

What v275's first session showed.  A tap on the globe in Settings (a touch-up the star handed on, then the emoji keyplane
0.8 s later) called no method this library had wrapped: the switch of that keyboard was not -[UIInputSwitcher
handleSwitchingKeyEvent:] at all.  In Notes the method WAS called, twelve times at one tap, on a UIHUDInputSwitcher whose
availableInputModes was empty and stayed empty (the library's making whole writes setAvailableInputModes:, which the HUD's
switcher does not answer from).  So the count that decides between the globe's path and the emoji picker is taken from a list
this library cannot fill by writing it.

From v276 the getter itself is wrapped on every class of the switcher that answers it (UIInputSwitcher and the subclasses
that override it): a list of fewer than two keyboards is answered with the selectable keyboards (the emoji one left out),
built once per selectable list and kept; the first answers are said (at most eight a process).  While this library reads a
list to make it whole, the getter answers as before, so the making whole still sees the short list."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'switcher_list_answer' not in s, 'in place'


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new)


edit('''static void (*switching_key_original)(id, SEL, id);
static unsigned switching_key_reports;
''', '''static void (*switching_key_original)(id, SEL, id);
static unsigned switching_key_reports;

/* v276: the whole list, built from the selectable keyboards (the emoji one left out), kept while the selectable list is the
 * same; the getter of the switcher answers with it when its own list holds fewer than two. */
static id switcher_whole_list, switcher_whole_source;
static unsigned switcher_answer_reports, switcher_making;

static id
switcher_list_answer(void)
{
	Class controllers = objc_getClass("UIKeyboardInputModeController");
	Class arrays = objc_getClass("NSArray");
	if (!controllers || !arrays || !class_respondsToSelector(object_getClass((id)controllers), sel_sharedInputModeController) ||
	    !class_respondsToSelector(object_getClass((id)arrays), sel_arrayWithObjects_count)) {
		return NULL;
	}
	const id controller = ((id (*)(id, SEL))objc_msgSend)((id)controllers, sel_sharedInputModeController);
	const id selectable = key_give(controller, sel_activeUserSelectableInputModeIdentifiers);
	if (!selectable || !key_answers(selectable, sel_count) || !key_answers(selectable, sel_objectAtIndex)) {
		return NULL;
	}
	if (switcher_whole_list && selectable == switcher_whole_source) {
		return switcher_whole_list;         /* the same selectable keyboards as when it was made */
	}
	id all[8];
	unsigned count = 0;
	for (unsigned i = 0; i < count_of(selectable) && count < 8; ++i) {
		const id one = object_at(selectable, i);
		const id mode = key_answers(controller, sel_inputModeWithIdentifier) ? key_give2(controller, sel_inputModeWithIdentifier, one) : NULL;
		if (!mode || (key_answers(mode, sel_isEmojiInputMode) && key_flag_with(mode, sel_isEmojiInputMode, NULL))) {
			continue;                       /* the controller has no mode for it, or it is the emoji keyboard */
		}
		all[count++] = one;
	}
	if (count < 2) {
		return NULL;
	}
	const id list = ((id (*)(id, SEL, id *, unsigned))objc_msgSend)((id)arrays, sel_arrayWithObjects_count, all, count);
	if (list) {
		if (switcher_whole_list) {
			((void (*)(id, SEL))objc_msgSend)(switcher_whole_list, sel_registerName("release"));
		}
		switcher_whole_list = ((id (*)(id, SEL))objc_msgSend)(list, sel_retain);
		switcher_whole_source = ((id (*)(id, SEL))objc_msgSend)(selectable, sel_retain);
	}
	return switcher_whole_list;
}

static id (*available_modes_original)(id, SEL);

static id
available_modes_hook(id self, SEL command)
{
	const id list = available_modes_original ? available_modes_original(self, command) : NULL;
	if (__atomic_load_n(&switcher_making, __ATOMIC_RELAXED)) {
		return list;                        /* the library's own making whole reads the list as it is */
	}
	const unsigned count = list && key_answers(list, sel_count) ? count_of(list) : 0;
	const id whole = count >= 2 ? NULL : switcher_list_answer();
	if (whole && switcher_answer_reports < 8) {
		switcher_answer_reports++;
		(void)!emit_line(SAMPLE_PREFIX "switcher: the list of a switcher of class %s held %u keyboards: it is answered with %u",
		    class_getName(object_getClass(self)), count, count_of(whole));
	}
	return whole ? whole : list;
}

static void
available_modes_install(void)
{
	static bool base, inline_, hud, indicator;
	const struct { const char *name; bool *done; } classes[] = {
		{ "UIInputSwitcher", &base }, { "UIInlineInputSwitcher", &inline_ },
		{ "UIHUDInputSwitcher", &hud }, { "UIIndicatorInputSwitcher", &indicator },
	};
	for (unsigned i = 0; i < sizeof classes / sizeof classes[0]; ++i) {
		if (*classes[i].done || !objc_getClass(classes[i].name)) {
			continue;
		}
		IMP previous = NULL;
		if (trace_method(classes[i].name, "availableInputModes", false, (IMP)available_modes_hook, (IMP *)&previous)) {
			*classes[i].done = true;
			if (!available_modes_original) {
				available_modes_original = (id (*)(id, SEL))previous;
			}
		}
	}
}
''')

# the HUD's list is asked through its view as well, before UIKit counts (the switch hook)
edit('''static void
switching_key_hook(id self, SEL command, id event)
{
	const unsigned before = switcher_list_count(self);
	switcher_list_made_whole(self);''', '''static SEL sel_view;

static void switcher_list_made_whole(id self);      /* v276: declared here, defined after the making whole it wraps */

static void
switching_key_hook(id self, SEL command, id event)
{
	const unsigned before = switcher_list_count(self);
	/* a switcher of the HUD keeps no list of its own: its view does (v275's report: 0 of its own, 0 after the write) */
	const id view = key_answers(self, sel_view) ? key_give(self, sel_view) : NULL;
	if (view) {
		switcher_list_made_whole(view);
	}
	switcher_list_made_whole(self);''')

# the making whole is one body; the wrapper raises the flag while it runs
s = s.replace('''static void
switcher_list_made_whole(id self)
{''', '''static void
switcher_list_whole_body(id self)
{''')
edit('''static void
inline_reload_hook(id self, SEL command)
{''', '''/* The making whole, with the getter's own answer kept out of it (it reads the list as it is). */
static void
switcher_list_made_whole(id self)
{
	__atomic_fetch_add(&switcher_making, 1U, __ATOMIC_RELAXED);
	switcher_list_whole_body(self);
	__atomic_fetch_sub(&switcher_making, 1U, __ATOMIC_RELAXED);
}

static void
inline_reload_hook(id self, SEL command)
{''')

# both installs are asked for at every look of the switcher
edit('''	const unsigned again = switcher_tries++;
	switching_key_install();   /* v275 */''', '''	const unsigned again = switcher_tries++;
	sel_view = sel_registerName("view");
	switching_key_install();   /* v275 */
	available_modes_install(); /* v276 */''')
p.write_text(s)
print('sampler: the list is answered whole')
