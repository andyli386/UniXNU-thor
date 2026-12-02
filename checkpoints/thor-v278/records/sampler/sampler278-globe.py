#!/usr/bin/env python3
"""sampler278-globe.py <sample263.c>: one line naming the classes of UIKit that carry "InputSwitcher" and the methods of theirs
whose names hold Globe, Switch, Emoji or Internat (exact anchors; a second run refuses).

Why: on v275's and v276's sessions a tap on the globe in Settings called no method the library had wrapped, while the keyboard
took the emoji keyplane; the switch of that keyboard is some other object or selector.  This line says which.  At most four
lines a process (one per class), in the keyboard's process and the applications."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'globe_classes' not in s, 'in place'


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:60])
    s = s.replace(old, new)


edit('''static void
available_modes_install(void)''', '''/* v278: the classes of UIKit that carry "InputSwitcher", with their methods whose names hold Globe, Switch, Emoji or Internat
 * (at most four lines a process): the switch of the keyboard in Settings is one of them, and a tap there called no method the
 * library had wrapped. */
static void
globe_classes(const char *process)
{
	int total = objc_getClassList(NULL, 0);
	if (total <= 0 || total > 20000) {
		return;
	}
	Class *all = (Class *)malloc(sizeof(Class) * (size_t)total);
	if (!all) {
		return;
	}
	total = objc_getClassList(all, total);
	unsigned lines = 0;
	for (int i = 0; i < total && lines < 4; ++i) {
		const char *name = class_getName(all[i]);
		if (!name || !strstr(name, "InputSwitcher")) {
			continue;
		}
		unsigned count = 0;
		Method *methods = class_copyMethodList(all[i], &count);
		char text[520];
		size_t used = 0;
		used += (size_t)snprintf(text + used, sizeof text - used, "switcher: in %s: class %s has", process, name);
		unsigned listed = 0;
		for (unsigned k = 0; k < count && used < sizeof text - 48; ++k) {
			const char *sel = sel_getName(method_getName(methods[k]));
			if (!sel || !(strstr(sel, "Globe") || strstr(sel, "Globe") || strstr(sel, "Switch") || strstr(sel, "Emoji") || strstr(sel, "Internat"))) {
				continue;
			}
			used += (size_t)snprintf(text + used, sizeof text - used, " %s", sel);
			listed++;
		}
		if (methods) {
			free(methods);
		}
		if (listed) {
			lines++;
			(void)!emit_line(SAMPLE_PREFIX "%s", text);
		}
	}
	free(all);
}

static void
available_modes_install(void)''')

# called once, at the first look of the switcher
edit('''	if (again == 0) {
		(void)snprintf(process_name, sizeof process_name, "%s", name ? name : "?");
	}''', '''	if (again == 0) {
		(void)snprintf(process_name, sizeof process_name, "%s", name ? name : "?");
		globe_classes(name ? name : "?");   /* v278 */
	}''')
p.write_text(s)
print('sampler: the InputSwitcher classes and their methods are said')
