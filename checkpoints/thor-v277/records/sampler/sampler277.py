#!/usr/bin/env python3
"""sampler277.py <sample263.c>: the getter of the switcher's list is wrapped only where a class implements it itself, and the
implementation it had is the one called back, each class its own (exact anchors; a second run refuses).

What v276's first session showed.  A tap on the keyboard's globe in Settings, and later the keyboard's appearance in Notes,
ended the process: NSInternalInconsistencyException 'Subclass must implement', UIInputSwitcher.m:588.  The library had wrapped
availableInputModes on UIInputSwitcher as well, whose own implementation is that assertion, and its hook called back the one
original it kept (the base class's) for every subclass -- so a UIHUDInputSwitcher's call reached the base class's assertion.
From v277 a class is wrapped only when it implements the getter itself (its method list, not class_getInstanceMethod, which
finds an inherited one), and the implementation it had is kept per class and called for that class (or the nearest wrapped
superclass)."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'available_modes_original' in s and 'available_origins' not in s, 'not as left by v276, or in place'

start = s.index('static id (*available_modes_original)(id, SEL);')
end = s.index('static unsigned\nswitcher_list_count(id self)')
assert start < end
NEW = '''/* v277: one wrapped class and the implementation it had (called back for its own instances).  A class that does not
 * implement the getter itself is not wrapped: UIInputSwitcher's own implementation is an assertion, 'Subclass must
 * implement' (UIInputSwitcher.m:588), and v276's single original called it for every subclass's instances. */
struct available_origin { const char *name; id (*original)(id, SEL); };
static struct available_origin available_origins[4];
static unsigned available_origins_count;

/* True when the class itself (not a superclass) has an instance method of this name. */
static bool
class_defines(Class cls, const char *selector)
{
	unsigned count = 0;
	Method *methods = class_copyMethodList(cls, &count);
	bool found = false;
	for (unsigned i = 0; i < count && !found; ++i) {
		const char *name = sel_getName(method_getName(methods[i]));
		found = name && !strcmp(name, selector);
	}
	if (methods) {
		free(methods);
	}
	return found;
}

static id (*
original_of(id self))(id, SEL)
{
	for (Class cls = object_getClass(self); cls; cls = class_getSuperclass(cls)) {
		for (unsigned i = 0; i < available_origins_count; ++i) {
			if (!strcmp(available_origins[i].name, class_getName(cls))) {
				return available_origins[i].original;
			}
		}
	}
	return NULL;
}

static id
available_modes_hook(id self, SEL command)
{
	id (*original)(id, SEL) = original_of(self);
	const id list = original ? original(self, command) : NULL;
	if (__atomic_load_n(&switcher_making, __ATOMIC_RELAXED)) {
		return list;                        /* the library's own making whole reads the list as it is */
	}
	const unsigned count = list && key_answers(list, sel_count) ? count_of(list) : 0;
	id whole = NULL;
	if (count < 2) {
		__atomic_fetch_add(&switcher_making, 1U, __ATOMIC_RELAXED);   /* the building asks the controller, which may ask a list */
		whole = switcher_list_answer();
		__atomic_fetch_sub(&switcher_making, 1U, __ATOMIC_RELAXED);
	}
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
		Class cls = objc_getClass(classes[i].name);
		if (*classes[i].done || !cls || !class_defines(cls, "availableInputModes")) {
			continue;                       /* the base class's own implementation is an assertion: it is left alone */
		}
		IMP previous = NULL;
		if (trace_method(classes[i].name, "availableInputModes", false, (IMP)available_modes_hook, (IMP *)&previous) &&
		    available_origins_count < sizeof available_origins / sizeof available_origins[0]) {
			*classes[i].done = true;
			available_origins[available_origins_count].name = classes[i].name;
			available_origins[available_origins_count].original = (id (*)(id, SEL))previous;
			available_origins_count++;
		}
	}
}

'''
s = s[:start] + NEW + s[end:]
p.write_text(s)
print('sampler: the getter is wrapped per class')
