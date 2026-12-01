#!/usr/bin/env python3
"""kernel273.py <xnu-work> apply|check: the kernel edits of v273 on the tree of thor-v272, all in
iokit/Kernel/MiniIOMobileFramebuffer.cpp (what an independent review of v270 found):
  (1) the off path of panelPower kept the flag the wrong way round: thorPanelDisplayOn returns true when the DSI
      command completed, and for a request to put the panel out that means the panel is off; the flag was set to
      the opposite, so the next request to light the panel returned as a repeat of the last one, and the panel
      stayed dark until a reboot;
  (2) the lock of the power commands was made at every call: the one that exists is taken first;
  (3) without that lock the presenter returned without clearing the waiting flag, which would have kept it from
      resting: the flag is cleared and the panel is lit without the lock.
  (4) bsd/kern/kern_exit.c: the diagnostic endpoint compares process names that p_comm can never hold
      (a name is cut at sixteen letters: "MercuryPosterExte" and "CollectionsPoste" have seventeen, and
      "MessagesBlastDo" lacks the third o), so the log capture of those three processes has been refused since it
      was first armed, and AegirPoster and KaleidoscopePoster were never named at all.
osfmk/kern/thor_witness_v235.h: one line more."""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
mode = sys.argv[2]


def edit(relative, old, new):
    path = root / relative
    text = path.read_text()
    if mode == 'apply':
        if text.count(new) == 1 and (old in new or old not in text):
            pass                                   # already made
        else:
            assert text.count(old) == 1 and text.count(new) == 0, (relative, text.count(old), text.count(new))
            text = text.replace(old, new)
            path.write_text(text)
    text = path.read_text()
    return text.count(new) == 1 and (old in new or old not in text)


FB = 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
WITNESS = 'osfmk/kern/thor_witness_v235.h'
ok = True

# (1) the flag of the off path: a command that ran says the panel is off (the result of the transfer itself: a
# command that never left the controller leaves the panel lit; one that completed or ended with the controller idle
# after an error may have put it out), and only then is the next request to light the panel not a repeat
ok &= edit(FB,
           '''static bool
thorPanelDisplayOn(bool on)
{
	ThorDpuMappings map{};''',
           '''/* v273: the result of the transfer itself, so that a request to put the panel out can tell a command that never
 * left (the panel is lit) from one that ran (the panel may be dark). */
static int
thorPanelDisplay(bool on)
{
	ThorDpuMappings map{};''')
ok &= edit(FB,
           '''	/* A transfer the controller never finished keeps its page mapped. */
	memory.retainForDma = result == ThorDsiRetain;
	if (regs) ml_io_unmap(regs, 0x1000);
	return result == ThorDsiComplete;
}''',
           '''	/* A transfer the controller never finished keeps its page mapped. */
	memory.retainForDma = result == ThorDsiRetain;
	if (regs) ml_io_unmap(regs, 0x1000);
	return result;
}

/* Whether the command completed. */
static bool
thorPanelDisplayOn(bool on)
{
	return thorPanelDisplay(on) == ThorDsiComplete;
}''')
ok &= edit(FB,
           '''		gThorPanelOff = !thorPanelDisplayOn(false);
		/* v264: the load report of the time the panel is off (bsd/kern/thor_load.h): nothing was known of that time. */''',
           '''		/* v273: true when the command ran (it completed, or the controller was idle again after an error: the panel
		 * may be dark then), false only when it never left: until v272 the flag was the other way round, and the next
		 * request to light the panel returned as a repeat of the last one: the panel stayed dark until a reboot.  A
		 * request to light a panel that is lit sends one command more; a request swallowed leaves it dark. */
		gThorPanelOff = thorPanelDisplay(false) != ThorDsiNotStarted;
		/* v264: the load report of the time the panel is off (bsd/kern/thor_load.h): nothing was known of that time. */''')

# (2) the lock: the one that exists is taken first
ok &= edit(FB,
           '''static IOLock *
thorPanelPowerLock()
{
	IOLock *made = IOLockAlloc();
	if (!made) return nullptr;
	IOLock *there = __atomic_load_n(&gThorPanelPowerLock, __ATOMIC_ACQUIRE);
	if (!there && __atomic_compare_exchange_n(&gThorPanelPowerLock, &there, made, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
		return made;
	}
	IOLockFree(made);
	return there;
}''',
           '''static IOLock *
thorPanelPowerLock()
{
	/* v273: the one that exists is taken first (until v272 another was made at every call and given back) */
	IOLock *there = __atomic_load_n(&gThorPanelPowerLock, __ATOMIC_ACQUIRE);
	if (there) return there;
	IOLock *made = IOLockAlloc();
	if (!made) return nullptr;
	there = __atomic_load_n(&gThorPanelPowerLock, __ATOMIC_ACQUIRE);
	if (!there && __atomic_compare_exchange_n(&gThorPanelPowerLock, &there, made, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
		return made;
	}
	IOLockFree(made);
	return there;
}''')

# (3) the light: without the lock the waiting flag is cleared and the panel lit all the same; and a light by the
# timeout consumes only the request whose deadline ran out (a request that came in between waits for its own frame)
ok &= edit(FB,
           '''/* Lights the panel if a request waits for a frame.  by_frame: the presenter, a frame in the framebuffer; otherwise
 * the wait was given up.  The presenter's thread after each frame it shows, and at the deadline of the wait. */
static void
thorPanelLight(IOMobileFramebuffer *panel, bool by_frame)
{
	IOLock *gate = thorPanelPowerLock();
	if (!gate) return;
	IOLockLock(gate);
	bool waiting = false;
	IOLockLock(panel->fSwapLock);
	waiting = gThorPanelWaiting;
	gThorPanelWaiting = false;
	IOLockUnlock(panel->fSwapLock);
	if (!waiting) {
		IOLockUnlock(gate);
		return;
	}
	const bool lit = thorPanelDisplayOn(true);''',
           '''/* Lights the panel if a request waits for a frame.  by_frame: the presenter has shown a frame, and any request
 * that waits goes.  Otherwise the wait of the request whose deadline is `deadline` has run out, and only that one
 * is consumed: a request that came after it waits for its own frame (v273).  The presenter's thread after each
 * frame it shows, and at the deadline of the wait. */
static void
thorPanelLight(IOMobileFramebuffer *panel, bool by_frame, uint64_t deadline = 0)
{
	IOLock *gate = thorPanelPowerLock();
	/* v273: without the lock the waiting flag is cleared and the panel is lit all the same (until v272 the flag
	 * stayed set here, and the presenter, whose wait had run out, went round without end).  The gate of the DSI
	 * commands orders this command with any other; only the flag of the panel's state is not ordered. */
	if (gate) IOLockLock(gate);
	bool waiting = false;
	IOLockLock(panel->fSwapLock);
	if (gThorPanelWaiting && (by_frame || gThorPanelWaitDeadline == deadline)) {
		waiting = true;
		gThorPanelWaiting = false;
	}
	IOLockUnlock(panel->fSwapLock);
	if (!waiting) {
		if (gate) IOLockUnlock(gate);
		return;
	}
	if (!gate && gThorPanelLights < 16)
		IOLog("THOR FB POWER V273: no lock could be made for the power commands of the panel: it is lit without one\\n");
	const bool lit = thorPanelDisplayOn(true);''')
ok &= edit(FB,
           '''		IOLog("THOR FB POWER V270: the panel is lit %s (light %u of this boot; %u of them came without a frame)\\n",
		    by_frame ? "with its first frame in the framebuffer" : "by the timeout: no frame came in time", lights, gThorPanelLate);
	}
	IOLockUnlock(gate);
}''',
           '''		IOLog("THOR FB POWER V270: the panel is lit %s (light %u of this boot; %u of them came without a frame)\\n",
		    by_frame ? "with its first frame in the framebuffer" : "by the timeout: no frame came in time", lights, gThorPanelLate);
	}
	if (gate) IOLockUnlock(gate);
}''')
ok &= edit(FB,
           '''					IOLockUnlock(fSwapLock);
					thorPanelLight(this, false);
					IOLockLock(fSwapLock);''',
           '''					IOLockUnlock(fSwapLock);
					thorPanelLight(this, false, deadline);   /* v273: only the request whose deadline ran out */
					IOLockLock(fSwapLock);''')

ok &= edit('bsd/kern/kern_exit.c',
           '''\t    strcmp(process->p_comm, "chronod") == 0 ||
\t    strcmp(process->p_comm, "CollectionsPoste") == 0 ||''',
           '''\t    strcmp(process->p_comm, "chronod") == 0 ||
\t    strcmp(process->p_comm, "CollectionsPost") == 0 ||   /* v273: a name is cut at sixteen; seventeen never matched */''')
ok &= edit('bsd/kern/kern_exit.c',
           '''\t    strcmp(process->p_comm, "MercuryPosterExte") == 0 ||
\t    strcmp(process->p_comm, "LegacyPoster") == 0 ||
\t    strcmp(process->p_comm, "MessagesBlastDo") == 0 ||''',
           '''\t    strcmp(process->p_comm, "MercuryPosterExt") == 0 ||   /* v273: seventeen letters never matched a name cut at sixteen */
\t    strcmp(process->p_comm, "LegacyPoster") == 0 ||
\t    strcmp(process->p_comm, "MessagesBlastDoo") == 0 ||  /* v273: the kernel's name keeps the third o */
\t    /* v273: two poster extensions whose capture was armed in v269 and refused here for want of their names */
\t    strcmp(process->p_comm, "AegirPoster") == 0 ||
\t    strcmp(process->p_comm, "KaleidoscopePost") == 0 ||''')
ok &= edit('bsd/kern/kern_exit.c',
           '''\t    strcmp(p->p_comm, "WeatherPoster") == 0 ||
\t    strcmp(p->p_comm, "MercuryPosterExte") == 0 ||
\t    strcmp(p->p_comm, "LegacyPoster") == 0 ||''',
           '''\t    strcmp(p->p_comm, "WeatherPoster") == 0 ||
\t    strcmp(p->p_comm, "MercuryPosterExt") == 0 ||   /* v273: as above */
\t    strcmp(p->p_comm, "LegacyPoster") == 0 ||
\t    strcmp(p->p_comm, "AegirPoster") == 0 ||      /* v273: the deaths of the picker say why */
\t    strcmp(p->p_comm, "KaleidoscopePost") == 0 ||''')
# the names the endpoint compares must fit p_comm (a name is cut at sixteen letters)
import re


def names():
    text = (root / 'bsd/kern/kern_exit.c').read_text()
    long = sorted(set(n for n in re.findall(r'p_comm, "([A-Za-z0-9_.]+)"\)', text) if len(n) > 16))
    return not long, long


ok_names, long = names()
if long:
    print('names longer than sixteen letters in kern_exit.c:', long)
ok &= ok_names

TAIL272 = 'carried: everything of v271 to v239, the v236 GPU hook, the v235 witness\\n");\n'
LINE273 = ('\tprintf("THOR WITNESS V273: the flag of the panel put out is kept the right way round (from v270 to v272 the next request to light '
           'the panel after a screen-off returned as a repeat of the last one: the panel stayed dark until a reboot), the cache of prepared pages '
           'zeroes a block through the kernel\'s direct map of its pages (until v272 it could not: the descriptor has no kernel address), and the '
           "file service of the modem is announced as a probe, the diagnostic endpoint takes the lines of the processes whose names it could "
           "never match, and every client of the GPU finds a window of addresses while there is room; carried: everything of v272 to v239, the v236 GPU hook, the v235 witness\\n\");\n")


def witness():
    path = root / WITNESS
    text = path.read_text()
    if mode == 'apply':
        if text.count(LINE273) != 1:
            assert text.count(TAIL272) == 1, (text.count(TAIL272),)
            text = text.replace(TAIL272, TAIL272 + LINE273)
            path.write_text(text)
    text = path.read_text()
    return text.count(LINE273) == 1 and text.count(TAIL272) == 1 and text.index(TAIL272) < text.index(LINE273)


ok &= witness()
print('check:', 'ok' if ok else 'FAILED')
sys.exit(0 if ok else 1)
