#!/usr/bin/env python3
"""sampler275b.py <sample263.c>: the globe's switch is caught where it is decided (exact anchors; a second run finds the edit in
place).

On v274's first session (2026-12-02 14:31 to 15:12) a tap on the globe key in Settings reached the star (four "a special
key's touch-up" lines) and the keyboard took the emoji path at once (the keyplane changed to the emoji one 0.8 s after the
tap): -[UIInputSwitcher handleSwitchingKeyEvent:] counted a list of fewer than two keyboards, although the library had made
the switcher's list whole when it was loaded at the process's start.  So the count is made at a moment this library did not
see: the switcher the keyboard uses at the tap is not the one whose list was made whole.  From v275 the method itself is
wrapped in the keyboard's process and in the applications whose keyboard is traced: before UIKit counts, the list of the
receiver (switcher or view) is made whole from the selectable keyboards, and the class and the counts are said (at most
twelve lines a process)."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'switching_key_hook' not in s, 'in place'


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new)


edit('''static void
inline_reload_hook(id self, SEL command)
{''', '''/* v275: the count of the switch is made here.  -[UIInputSwitcher handleSwitchingKeyEvent:] takes the globe's own path only
 * when its list holds two keyboards or more, and on v274's first session a tap on the globe (the star took its touch-up)
 * brought the emoji keyboard: the switcher that decided then had a list this library's reload hook never saw.  The list of
 * the receiver is made whole before UIKit counts it, and what it held and holds is said. */
static void (*switching_key_original)(id, SEL, id);
static unsigned switching_key_reports;

static unsigned
switcher_list_count(id self)
{
	const id list = key_answers(self, sel_availableInputModes) ? key_give(self, sel_availableInputModes) : key_give(self, sel_inputModes);
	return key_answers(list, sel_count) ? count_of(list) : 0;
}

static void
switching_key_hook(id self, SEL command, id event)
{
	const unsigned before = switcher_list_count(self);
	switcher_list_made_whole(self);
	const unsigned after = switcher_list_count(self);
	if (switching_key_reports < 12) {
		switching_key_reports++;
		(void)!emit_line(SAMPLE_PREFIX "switcher: the globe's switch (the %u of this process): a switcher of class %s held %u keyboards; "
		    "when the list was made whole it held %u", switching_key_reports, class_getName(object_getClass(self)), before, after);
	}
	if (switching_key_original) {
		switching_key_original(self, command, event);
	}
}

static void
inline_reload_hook(id self, SEL command)
{''')

edit('''/* In the keyboard's own process (which decides) and in the applications whose keyboard is traced. */
static unsigned
switcher_install(const char *name)
{''', '''/* v275: the switch itself, in every class of the switcher that has the method (a subclass may override it: then its own
 * implementation is wrapped, and the base one when the subclass calls through).  Wrapped once per class. */
static unsigned
switching_key_install(void)
{
	static bool base, inline_, hud;
	unsigned hooked = 0;
	if (!base && objc_getClass("UIInputSwitcher")) {
		base = trace_method("UIInputSwitcher", "handleSwitchingKeyEvent:", false, (IMP)switching_key_hook,
		    (IMP *)&switching_key_original);
		hooked += base;
	}
	if (!inline_ && objc_getClass("UIInlineInputSwitcher")) {
		inline_ = trace_method("UIInlineInputSwitcher", "handleSwitchingKeyEvent:", false, (IMP)switching_key_hook,
		    (IMP *)&switching_key_original);
	}
	if (!hud && objc_getClass("UIHUDInputSwitcher")) {
		hud = trace_method("UIHUDInputSwitcher", "handleSwitchingKeyEvent:", false, (IMP)switching_key_hook,
		    (IMP *)&switching_key_original);
	}
	return hooked;
}

/* In the keyboard's own process (which decides) and in the applications whose keyboard is traced. */
static unsigned
switcher_install(const char *name)
{''')

# the switch hook is installed with the switcher's own, and looked for again while the class is not there yet
edit('''	const unsigned again = switcher_tries++;
	if (again == 0) {''', '''	const unsigned again = switcher_tries++;
	switching_key_install();   /* v275 */
	if (again == 0) {''')
p.write_text(s)
print('sampler: the switch itself is wrapped')
