#!/usr/bin/env python3
"""kernel270.py <xnu-work> apply|check: the kernel edits of v270 on the tree of thor-v269.
  iokit/Kernel/MiniIOMobileFramebuffer.cpp: the panel is lit with its first frame (a request to light it waits under
      the swap lock; the presenter lights it after a frame is in the framebuffer, or at the deadline of the wait);
  bsd/kern/kern_exec.c and bsd/kern/kern_exit.c: the thread sampler goes into MercuryPosterExtension and its lines
      are taken there (the live wallpaper of the lock screen: its display link is held at 10 frames a second);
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

# ---- the frame driver ------------------------------------------------------------------------------------------
# the statics and the light, before panelPower
HEAD = 'void\nIOMobileFramebuffer::panelPower(unsigned count, uint64_t raw)\n{\n'
LIGHT = '''/* v270: the panel is lit with its first frame.  Until v269 a request to light the panel sent display on at once,
 * and the framebuffer had been made black when the panel was put out: the panel showed black from that command until
 * the first swap of the render server (112 to 122 ms on v269: the panel on at 104.769 s, its first frame at
 * 104.891 s).  Now the request waits: the presenter lights the panel when a frame is in the framebuffer, and when
 * no frame comes within THOR_PANEL_WAIT_MS the panel is lit as it was (black until a frame comes).  The wait is kept
 * under the swap lock (the thread of the request and the presenter); one lock more keeps the power commands of the
 * panel in order when the two threads meet. */
#define THOR_PANEL_WAIT_MS 400
static IOLock *gThorPanelPowerLock;
static bool gThorPanelOff;             /* under gThorPanelPowerLock */
static bool gThorPanelWaiting;         /* under the swap lock: a request waits for a frame */
static uint64_t gThorPanelWaitDeadline;
static unsigned gThorPanelLights, gThorPanelLate;

static IOLock *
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
}

/* Lights the panel if a request waits for a frame.  by_frame: the presenter, a frame in the framebuffer; otherwise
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
	const bool lit = thorPanelDisplayOn(true);
	gThorPanelOff = !lit;
	if (lit) {
		thor_load_panel_on();
		ThorPanelBacklight::panelOn();   /* v266: the panel is lit again: its level is written once more */
	}
	const unsigned lights = ++gThorPanelLights;
	if (!by_frame) gThorPanelLate++;
	if (lights <= 16) {
		IOLog("THOR FB POWER V270: the panel is lit %s (light %u of this boot; %u of them came without a frame)\\n",
		    by_frame ? "with its first frame in the framebuffer" : "by the timeout: no frame came in time", lights, gThorPanelLate);
	}
	IOLockUnlock(gate);
}

'''
ok &= edit(FB, HEAD, LIGHT + HEAD)

ok &= edit(FB, '\tstatic bool read, enabled, off;\n', '\tstatic bool read, enabled;\n')
ok &= edit(FB, '\t    (unsigned long long)raw, unsigned(enabled), unsigned(off));\n',
           '\t    (unsigned long long)raw, unsigned(enabled), unsigned(gThorPanelOff));\n')

TAIL_OLD = '''	if (on == !off) return;
	if (!on) {
		IOLockLock(fLock);
		clearPanel();
		IOLockUnlock(fLock);
	}
	if (thorPanelDisplayOn(on)) off = !on;
	/* v264: the load report of the time the panel is off (bsd/kern/thor_load.h): nothing was known of that time. */
	if (off) thor_load_panel_off();
	else {
		thor_load_panel_on();
		ThorPanelBacklight::panelOn();   /* v266: the panel is lit again: its level is written once more */
	}
}
'''
TAIL_NEW = '''	IOLock *gate = thorPanelPowerLock();   /* v270: the power commands of the panel keep their order when two threads meet */
	if (gate) IOLockLock(gate);
	if (on == !gThorPanelOff) {
		if (gate) IOLockUnlock(gate);
		return;
	}
	if (!on) {
		/* v270: a light that waits for a frame is not wanted any more */
		IOLockLock(fSwapLock);
		gThorPanelWaiting = false;
		IOLockUnlock(fSwapLock);
		IOLockLock(fLock);
		clearPanel();
		IOLockUnlock(fLock);
		gThorPanelOff = !thorPanelDisplayOn(false);
		/* v264: the load report of the time the panel is off (bsd/kern/thor_load.h): nothing was known of that time. */
		if (gThorPanelOff) thor_load_panel_off();
		else {
			thor_load_panel_on();
			ThorPanelBacklight::panelOn();   /* v266: the panel is lit again: its level is written once more */
		}
	} else {
		/* v270: the panel is not lit here.  The request waits under the swap lock for the frame that is to be seen
		 * first: the presenter lights the panel when a frame is in the framebuffer, and when no frame comes within
		 * THOR_PANEL_WAIT_MS it lights it as it was (thorPanelLight).  The presenter is woken: it sleeps with a
		 * deadline from now on. */
		gThorPanelOff = false;
		if (gate) {
			IOLockLock(fSwapLock);
			gThorPanelWaiting = true;
			clock_interval_to_deadline(THOR_PANEL_WAIT_MS, kMillisecondScale, &gThorPanelWaitDeadline);
			IOLockWakeup(fSwapLock, fSwap, true);
			IOLockUnlock(fSwapLock);
		} else {
			/* the lock could not be made: lit at once, as before v270 */
			gThorPanelOff = !thorPanelDisplayOn(true);
			if (!gThorPanelOff) {
				thor_load_panel_on();
				ThorPanelBacklight::panelOn();
			}
		}
	}
	if (gate) IOLockUnlock(gate);
}
'''
ok &= edit(FB, TAIL_OLD, TAIL_NEW)

WAIT_OLD = '''			thorPresentStage(ThorPresentPhase::Idle);
#endif
			IOLockSleep(fSwapLock, fSwap, THREAD_UNINT);
		}
		memcpy(swap, fSwap[fSwapFirst], SWAP_SIZE);
'''
WAIT_NEW = '''			thorPresentStage(ThorPresentPhase::Idle);
			/* v270: while a request to light the panel waits for a frame, this wait ends at the deadline of that request */
			if (gThorPanelWaiting) {
				const uint64_t deadline = gThorPanelWaitDeadline;
				IOLockSleepDeadline(fSwapLock, fSwap, deadline, THREAD_UNINT);
				if (gThorPanelWaiting && mach_absolute_time() >= deadline) {
					IOLockUnlock(fSwapLock);
					thorPanelLight(this, false);
					IOLockLock(fSwapLock);
				}
				continue;
			}
#endif
			IOLockSleep(fSwapLock, fSwap, THREAD_UNINT);
		}
		memcpy(swap, fSwap[fSwapFirst], SWAP_SIZE);
'''
ok &= edit(FB, WAIT_OLD, WAIT_NEW)

RETIRE_OLD = '''        IOLockLock(fSwapLock);
        recordRetired(fSwapTicket[fSwapFirst], result, fSwapArchive[fSwapFirst]);
        fSwapFirst=(fSwapFirst+1)%SWAP_QUEUE;--fSwapsWaiting;
        IOLockWakeup(fSwapLock,&fSwapsWaiting,false);
        IOLockUnlock(fSwapLock);
'''
RETIRE_NEW = '''        IOLockLock(fSwapLock);
        recordRetired(fSwapTicket[fSwapFirst], result, fSwapArchive[fSwapFirst]);
        fSwapFirst=(fSwapFirst+1)%SWAP_QUEUE;--fSwapsWaiting;
#if XNU_PONG_ADRENO_PLATFORM
        const bool lightPanel = gThorPanelWaiting;   /* v270: read under the lock that keeps it */
#endif
        IOLockWakeup(fSwapLock,&fSwapsWaiting,false);
        IOLockUnlock(fSwapLock);
#if XNU_PONG_ADRENO_PLATFORM
        /* v270: the panel that waits for its first frame is lit with this one */
        if (lightPanel && result == kIOReturnSuccess && fLayersShown != 0) thorPanelLight(this, true);
#endif
'''
ok &= edit(FB, RETIRE_OLD, RETIRE_NEW)

# ---- the sampler in the live wallpaper of the lock screen -------------------------------------------------------
ok &= edit('bsd/kern/kern_exec.c',
           '''		{ "Reminders", NULL },             /* v257: where the keyboard's views are read */
	};
''',
           '''		{ "Reminders", NULL },             /* v257: where the keyboard's views are read */
		/* v270: the live wallpaper of the lock screen took 16 ms of the GPU for each of its frames while the frames of the
		 * render server queued behind them: the library holds its display link at 10 frames a second. */
		{ "MercuryPosterExtension", NULL },
	};
''')
ok &= edit('bsd/kern/kern_exit.c',
           '''\t    strcmp(process->p_comm, "BackgroundShortc") == 0 ||
\t    strcmp(process->p_comm, "Reminders") == 0;
''',
           '''\t    strcmp(process->p_comm, "BackgroundShortc") == 0 ||
\t    strcmp(process->p_comm, "Reminders") == 0 ||
\t    strcmp(process->p_comm, "MercuryPosterExt") == 0;   /* v270: the live wallpaper of the lock screen (the name is cut at sixteen) */
''')

# ---- the witness -----------------------------------------------------------------------------------------------
TAIL269 = 'carried: everything of v268 to v239, the v236 GPU hook, the v235 witness\\n");\n'
LINE270 = ('\tprintf("THOR WITNESS V270: the panel is lit with its first frame (until v269 it showed black from the command until the first '
           'swap of the render server, 112 to 122 ms), the live wallpaper of the lock screen is held at 10 frames a second '
           '(MercuryPosterExtension took 16 ms of the GPU for each of its frames and the frames of the render server queued behind '
           "them), the switcher of the globe is wrapped in InputUI and SpringBoard too and looked for again in the first seconds (in "
           "kbd no class of UIKit was there when the library was loaded), and every touch-up of the globe key is said; "
           'carried: everything of v269 to v239, the v236 GPU hook, the v235 witness\\n");\n')


def witness():
    path = root / WITNESS
    text = path.read_text()
    if mode == 'apply':
        if text.count(LINE270) != 1:
            assert text.count(TAIL269) == 1, (text.count(TAIL269),)
            text = text.replace(TAIL269, TAIL269 + LINE270)
            path.write_text(text)
    text = path.read_text()
    return text.count(LINE270) == 1 and text.count(TAIL269) == 1 and text.index(TAIL269) < text.index(LINE270)


ok &= witness()
print('check:', 'ok' if ok else 'FAILED')
sys.exit(0 if ok else 1)
