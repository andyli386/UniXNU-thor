#!/usr/bin/env python3
"""brightness264.py <xnu-work>: the panel's brightness in iokit/Kernel/MiniIOMobileFramebuffer.cpp (run with -I): the
command batches of the panel one at a time, a level sent to it as Android sends one, and a service backboardd finds by
the class name AppleARMBacklight (none of Apple's is in this kernel).  Every anchor must be found exactly once."""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
p = root / 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
s = p.read_text()


def rep(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:90])
    s = s.replace(old, new)


# ---------------------------------------------------------------- one command batch at a time
rep('''static ThorDsiTransfer
thorDsiTransferBatch(const ThorDpuMappings &map, const ThorDsiInstance &dsi, uint64_t framebuffer,
    vm_offset_t regs, const ThorDsiCommandBuffer &memory,
    const uint8_t *program, size_t bytes, const char *tag)
{
	if (!thorDsiDomainAudit(map, dsi)''', '''static ThorDsiTransfer
thorDsiTransferBatchLocked(const ThorDpuMappings &map, const ThorDsiInstance &dsi, uint64_t framebuffer,
    vm_offset_t regs, const ThorDsiCommandBuffer &memory,
    const uint8_t *program, size_t bytes, const char *tag, bool log)
{
	if (!thorDsiDomainAudit(map, dsi)''')
rep('''		IOLog("THOR DSI 120: %s skipped; controller or context changed\\n", tag);
		return ThorDsiNotStarted;
''', '''		if (log) IOLog("THOR DSI 120: %s skipped; controller or context changed\\n", tag);
		return ThorDsiNotStarted;
''')
rep('''	snprintf(receipt, sizeof(receipt), "THOR DSI 120: %s awaiting command window pa=%#x bytes=%zu\\n", tag, physical, bytes);
	thorDpuMarker(receipt);
''', '''	if (log) {
		snprintf(receipt, sizeof(receipt), "THOR DSI 120: %s awaiting command window pa=%#x bytes=%zu\\n", tag, physical, bytes);
		thorDpuMarker(receipt);
	}
''')
rep('''	const bool pass = complete && !(irq & kThorDsiError);
	IOLog("THOR DSI 120: %s result=%s status=%#x irq=%#x\\n", tag, pass ? "done" : "failed", status, irq);
	return pass ? ThorDsiComplete : ThorDsiFailedIdle;
}
''', '''	const bool pass = complete && !(irq & kThorDsiError);
	if (log) IOLog("THOR DSI 120: %s result=%s status=%#x irq=%#x\\n", tag, pass ? "done" : "failed", status, irq);
	return pass ? ThorDsiComplete : ThorDsiFailedIdle;
}

/* v264: the gate of the command batches.  The refresh switch, the panel's off and on and its brightness share the
 * controller's command registers and its command page: one batch at a time. */
static IOLock *
thorDsiGate()
{
	static IOLock *gate;
	if (!gate) {
		IOLock *made = IOLockAlloc();
		if (made) {
			IOLock *expected = nullptr;
			if (!__atomic_compare_exchange_n(&gate, &expected, made, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
				IOLockFree(made);
			}
		}
	}
	return gate;
}

static ThorDsiTransfer
thorDsiTransferBatch(const ThorDpuMappings &map, const ThorDsiInstance &dsi, uint64_t framebuffer,
    vm_offset_t regs, const ThorDsiCommandBuffer &memory,
    const uint8_t *program, size_t bytes, const char *tag, bool log = true)
{
	IOLock *gate = thorDsiGate();
	if (gate) IOLockLock(gate);
	const ThorDsiTransfer result = thorDsiTransferBatchLocked(map, dsi, framebuffer, regs, memory, program, bytes, tag, log);
	if (gate) IOLockUnlock(gate);
	return result;
}
''')

# ---------------------------------------------------------------- the panel's brightness
rep('''void
IOMobileFramebuffer::panelPower(unsigned count, uint64_t raw)
{
''', r'''/* v264: the panel's brightness.  The panel ("xiaomi 38 0c 0a cmd mode dsc dsi panel" in the phone's Android tree,
 * the node qcom,mdss_dsi_l1_38_0c_0a_dsc_cmd) takes a level of eleven bits, 0 to 2047, in the two bytes of 51h,
 * the higher byte first (the tree: qcom,mdss-dsi-bl-max-level = <0x7ff>, bl-min-level = <0x04>; the kernel of that
 * tree writes the level as one DCS long write, 51 <level >> 8> <level & 0xff>, at every change of the brightness,
 * and patches the same two bytes into the "51 00 00" of its NOLP set: <0x51 0x02 0x02>).  That one command is what
 * is sent here; the page's unlock (F0 5A 5A) and 53h are left alone (the panel's own start leaves 53 28: the
 * brightness comes from 51h).  The mappings and the command page are made once for the boot and never let go; a
 * page the controller is still reading is kept, and a new one is taken. */
constexpr uint32_t kThorPanelBrightnessMax = 2047, kThorPanelBrightnessMin = 4;

enum ThorBrightnessResult { ThorBrightnessSent, ThorBrightnessNoController, ThorBrightnessFailed, ThorBrightnessNoMemory };

struct ThorBrightnessPort {
	ThorDpuMappings map{};
	vm_offset_t regs = 0;
	ThorDsiCommandBuffer *page = nullptr;
	bool mapped = false;
};
static ThorBrightnessPort gThorBrightnessPort;   /* of the brightness thread; it lives as long as the boot */

static bool
thorBrightnessPortOpen(ThorBrightnessPort &port)
{
	if (!port.mapped) {
		port.mapped = true;
		port.map.gcc = io_map(kThorGccDispAhb & ~0xffful, 0x1000, VM_WIMG_IO, VM_PROT_READ, true);
		port.map.clocks = io_map(kThorDispCc + 0x8000, 0x2000, VM_WIMG_IO, VM_PROT_READ, true);
		port.map.mdss = io_map(kThorMdss, 0x84000, VM_WIMG_IO, VM_PROT_READ, true);
		port.regs = io_map(kThorDsi[0].address, 0x1000, VM_WIMG_IO, VM_PROT_READ | VM_PROT_WRITE, true);
	}
	if (!port.map.gcc || !port.map.clocks || !port.map.mdss || !port.regs) return false;
	if (!port.page) {
		/* Zero-filled: the fields of a fresh ThorDsiCommandBuffer are null. */
		ThorDsiCommandBuffer *page = IONewZero(ThorDsiCommandBuffer, 1);
		if (!page) return false;
		if (!thorDsiPrepareCommandBuffer(*page)) {
			IODelete(page, ThorDsiCommandBuffer, 1);
			return false;
		}
		port.page = page;
	}
	return true;
}

static ThorBrightnessResult
thorPanelBrightness(uint32_t level)
{
	ThorBrightnessPort &port = gThorBrightnessPort;
	if (!thorBrightnessPortOpen(port)) return ThorBrightnessNoMemory;
	/* DCS long write in the layout of the refresh switch: [length][flags][type][last], then the bytes. */
	const uint8_t program[] = {
		0x03, 0x00, 0x39, 0xc0, 0x51, static_cast<uint8_t>(level >> 8), static_cast<uint8_t>(level), 0xff,
	};
	const ThorDsiTransfer result = thorDsiTransferBatch(port.map, kThorDsi[0], vinfo.v_physaddr, port.regs, *port.page,
	    program, sizeof program, "brightness", false);
	if (result == ThorDsiRetain && port.page) {
		port.page->retainForDma = true;   /* the controller is still reading it: it is kept and never used again */
		port.page = nullptr;
	}
	if (result == ThorDsiComplete) return ThorBrightnessSent;
	if (result == ThorDsiNotStarted || result == ThorDsiRetain) return ThorBrightnessNoController;
	return ThorBrightnessFailed;
}

/* v264: backboardd finds the backlight by the class name AppleARMBacklight (it logged "no backlight found" until
 * now) and writes the level as the property `brightness`, an integer within the bounds IODisplayParameters names
 * (a dictionary a display of Apple's gives the same way).  No class of that name is in this kernel (Apple's is in a
 * kext this port does not have), so the service is declared under it and attached to the framebuffer.  Selected by
 * /chosen thor-panel-brightness = 1; the panel keeps its brightness until a level is asked for.
 *
 * A thread of the service sends at most one level in 20 ms (a fade writes dozens a second, and every command waits
 * for the controller).  A command that was not started (the panel is off, or the controller is changing) is tried
 * again after 50 ms to 3.2 s, seven times, and whenever a level is asked for again; after three commands in a row
 * that failed on the controller no more go to the panel in this boot.  When the panel is turned on again the last
 * level is written once more.  A level is never below the panel's minimum (4): the panel is not left black by a
 * number that is not what was expected. */
constexpr uint32_t kThorBacklightMax = 255;
constexpr unsigned kThorBacklightLines = 24, kThorBacklightReportEvery = 500;
static const uint32_t kThorBacklightRetryMs[] = {50, 100, 200, 400, 800, 1600, 3200};

class AppleARMBacklight : public IOService {
	OSDeclareDefaultStructors(AppleARMBacklight)
public:
	bool prepare(IOMobileFramebuffer *panel);
	void free() override;
	IOReturn setProperties(OSObject *object) override;
	void work();
	static void panelOn();            /* the framebuffer's power path: the panel is lit again */
private:
	void publish();
	IOMobileFramebuffer *fPanel = nullptr;   /* retained until the service is freed */
	IOLock *fLock = nullptr;
	bool fWake = false, fResend = false;     /* under fLock */
	uint32_t fWanted = 0;                    /* under fLock: the level of the panel last asked for */
	unsigned fAsked = 0;                     /* under fLock */
	unsigned fSentCount = 0, fNotStarted = 0, fFailed = 0, fInARow = 0, fLines = 0, fAsks = 0;   /* the thread's */
	uint64_t fLongestUs = 0;
};

OSDefineMetaClassAndStructors(AppleARMBacklight, IOService);

static AppleARMBacklight *gThorBacklight;   /* set once the service is made; it lives as long as the boot */

static void
thorBacklightThread(void *parameter, __unused wait_result_t result)
{
	thread_set_thread_name(current_thread(), "thor_backlight");
	auto *backlight = static_cast<AppleARMBacklight *>(parameter);
	backlight->work();
	backlight->release();
	(void)thread_terminate(current_thread());
}

bool
AppleARMBacklight::prepare(IOMobileFramebuffer *panel)
{
	fLock = IOLockAlloc();
	if (!fLock) return false;
	fPanel = panel;
	panel->retain();
	setProperty("backlight-control", true);
	setProperty("built-in", true);
	publish();              /* no other thread has the service yet */
	/* the thread keeps the service until it ends (it never does: the panel and the service live as long as the boot) */
	retain();
	thread_t thread = THREAD_NULL;
	if (kernel_thread_start(thorBacklightThread, this, &thread) != KERN_SUCCESS) {
		release();
		return false;
	}
	thread_deallocate(thread);
	return true;
}

void
AppleARMBacklight::free()
{
	if (fPanel) fPanel->release();
	if (fLock) IOLockFree(fLock);
	IOService::free();
}

/* What the panel was last asked for, for iOS to read (with fLock held). */
void
AppleARMBacklight::publish()
{
	OSDictionary *item = OSDictionary::withCapacity(3);
	OSDictionary *parameters = OSDictionary::withCapacity(1);
	OSNumber *minimum = OSNumber::withNumber(0ULL, 32);
	OSNumber *maximum = OSNumber::withNumber(kThorBacklightMax, 32);
	OSNumber *value = OSNumber::withNumber(static_cast<uint64_t>(fWanted), 32);
	if (item && parameters && minimum && maximum && value) {
		item->setObject("min", minimum);
		item->setObject("max", maximum);
		item->setObject("value", value);
		parameters->setObject("brightness", item);
		setProperty("IODisplayParameters", parameters);
	}
	OSSafeReleaseNULL(item);
	OSSafeReleaseNULL(parameters);
	OSSafeReleaseNULL(minimum);
	OSSafeReleaseNULL(maximum);
	OSSafeReleaseNULL(value);
}

/* The iOS level (0 to 255) as the panel's (kThorPanelBrightnessMin to kThorPanelBrightnessMax). */
static uint32_t
thorBacklightPanelLevel(uint32_t level)
{
	const uint32_t panel = static_cast<uint32_t>((static_cast<uint64_t>(level) * kThorPanelBrightnessMax + kThorBacklightMax / 2) / kThorBacklightMax);
	return panel < kThorPanelBrightnessMin ? kThorPanelBrightnessMin : panel;
}

IOReturn
AppleARMBacklight::setProperties(OSObject *object)
{
	OSDictionary *properties = OSDynamicCast(OSDictionary, object);
	if (!properties) return kIOReturnBadArgument;
	OSNumber *brightness = OSDynamicCast(OSNumber, properties->getObject("brightness"));
	uint32_t panel = 0;
	bool wake = false;
	IOLockLock(fLock);
	/* The first three dictionaries are told as they came: what iOS writes is read from them. */
	if (fAsks < 3) {
		++fAsks;
		char seen[200];
		int at = snprintf(seen, sizeof(seen), "THOR BACKLIGHT V264: asked (call %u):", fAsks);
		OSCollectionIterator *keys = OSCollectionIterator::withCollection(properties);
		OSString *key;
		while (keys && at > 0 && (size_t)at < sizeof(seen) - 1 &&
		    (key = OSDynamicCast(OSString, keys->getNextObject())) != nullptr) {
			OSObject *value = properties->getObject(key);
			OSNumber *number = OSDynamicCast(OSNumber, value);
			if (number) {
				at += snprintf(seen + at, sizeof(seen) - (size_t)at, " %s=%llu", key->getCStringNoCopy(),
				    (unsigned long long)number->unsigned64BitValue());
			} else {
				at += snprintf(seen + at, sizeof(seen) - (size_t)at, " %s=%s", key->getCStringNoCopy(),
				    value ? value->getMetaClass()->getClassName() : "(nothing)");
			}
		}
		OSSafeReleaseNULL(keys);
		if (at > (int)sizeof(seen) - 1) at = sizeof(seen) - 1;
		if (at > 0) IOLog("%.*s\n", at, seen);
	}
	if (brightness) {
		/* FadePeriod and the rest are metadata here.  A negative number would come as a huge one: no light asked for. */
		const uint64_t value = brightness->unsigned64BitValue();
		const uint32_t level = value > kThorBacklightMax ?
		    (brightness->numberOfBits() == 64 && (int64_t)value < 0 ? 0 : kThorBacklightMax) : (uint32_t)value;
		panel = thorBacklightPanelLevel(level);
		if (fWake || panel != fWanted) {
			fWanted = panel;
			fWake = true;
			wake = true;
		}
		fAsked++;
	}
	if (wake) IOLockWakeup(fLock, this, false);
	IOLockUnlock(fLock);
	return kIOReturnSuccess;
}

void
AppleARMBacklight::panelOn()
{
	AppleARMBacklight *backlight = gThorBacklight;
	if (!backlight || !backlight->fLock) return;
	IOLockLock(backlight->fLock);
	backlight->fResend = true;
	backlight->fWake = true;
	IOLockWakeup(backlight->fLock, backlight, false);
	IOLockUnlock(backlight->fLock);
}

/* The thread: it sleeps until a level is asked for, sends the latest one, and waits 20 ms before it looks again. */
void
AppleARMBacklight::work()
{
	uint32_t level = 0;
	bool held = false;              /* the panel was last told this level */
	unsigned retry = 0;             /* tries left after a command that was not started */
	uint64_t retryAt = 0;
	for (;;) {
		IOLockLock(fLock);
		for (;;) {
			if (fWake) break;
			if (retry) {
				if (IOLockSleepDeadline(fLock, this, retryAt, THREAD_UNINT) == THREAD_TIMED_OUT) break;
			} else {
				IOLockSleep(fLock, this, THREAD_UNINT);
			}
		}
		fWake = false;
		const bool resend = fResend;
		fResend = false;
		const uint32_t wanted = fWanted;
		const unsigned asked = fAsked;
		IOLockUnlock(fLock);
		bool pending = !(held && wanted == level && !resend);
		if (fInARow >= 3) pending = false;   /* three in a row failed on the controller */
		if (!pending) {
			retry = 0;
			IOSleep(20);
			continue;
		}
		const uint64_t began = mach_absolute_time();
		const ThorBrightnessResult result = thorPanelBrightness(wanted);
		uint64_t took = 0;
		absolutetime_to_nanoseconds(mach_absolute_time() - began, &took);
		const uint64_t tookUs = took / 1000;
		if (tookUs > fLongestUs) fLongestUs = tookUs;
		const bool sent = result == ThorBrightnessSent;
		if (sent) {
			level = wanted;
			held = true;
			fSentCount++;
			fInARow = 0;
			retry = 0;
			IOLockLock(fLock);
			publish();
			IOLockUnlock(fLock);
		} else if (result == ThorBrightnessFailed) {
			fFailed++;
			fInARow++;
			retry = 0;
		} else {
			fNotStarted++;
			/* tried again, later each time, while the level stands */
			retry = retry < sizeof(kThorBacklightRetryMs) / sizeof(kThorBacklightRetryMs[0]) ? retry + 1 : 0;
		}
		if (fLines < kThorBacklightLines && (fSentCount <= 3 || !sent || fSentCount % kThorBacklightReportEvery == 0)) {
			fLines++;
			IOLog("THOR BACKLIGHT V264: level %u of %u %s (asked %u times, sent %u, failed %u, not started %u; the longest command took %llu us)%s\n",
			    wanted, kThorPanelBrightnessMax, sent ? "sent" : result == ThorBrightnessFailed ? "NOT sent: the controller failed the command" :
			    result == ThorBrightnessNoMemory ? "NOT sent: no command page" : "NOT started: the panel is off or the controller is changing",
			    asked, fSentCount, fFailed, fNotStarted, (unsigned long long)fLongestUs,
			    fInARow == 3 ? "; three in a row failed: no more commands go to the panel in this boot" : "");
		}
		if (retry) {
			clock_interval_to_deadline(kThorBacklightRetryMs[retry - 1], kMillisecondScale, &retryAt);
		}
		IOSleep(20);
	}
}

static bool
thorPanelBrightnessRequested()
{
	static int read;   /* 0 not read yet, 1 asked for, -1 not */
	if (!read) {
		IORegistryEntry *chosen = IORegistryEntry::fromPath("/chosen", gIODTPlane);
		auto data = chosen ? OSDynamicCast(OSData, chosen->getProperty("thor-panel-brightness")) : nullptr;
		uint32_t value = 0;
		if (data && data->getLength() == sizeof value) memcpy(&value, data->getBytesNoCopy(), sizeof value);
		if (chosen) chosen->release();
		read = value == 1 ? 1 : -1;
	}
	return read > 0;
}

static void
thor_backlight_start(IOMobileFramebuffer *panel)
{
	if (!thorPanelBrightnessRequested()) {
		IOLog("THOR BACKLIGHT V264: not asked for (/chosen thor-panel-brightness); the panel keeps its brightness\n");
		return;
	}
	AppleARMBacklight *backlight = OSTypeAlloc(AppleARMBacklight);
	if (!backlight || !backlight->init() || !backlight->attach(panel) || !backlight->start(panel) || !backlight->prepare(panel)) {
		IOLog("THOR BACKLIGHT V264: the service could not be made; the panel keeps its brightness\n");
		if (backlight) {
			if (backlight->getProvider()) backlight->detach(panel);
			backlight->release();
		}
		return;
	}
	gThorBacklight = backlight;
	backlight->release();   // the attachment keeps it
	IOLog("THOR BACKLIGHT V264: service ready (/chosen thor-panel-brightness=1); the panel keeps its brightness until iOS writes a level\n");
	backlight->registerService();
}

void
IOMobileFramebuffer::panelPower(unsigned count, uint64_t raw)
{
''')

# the panel lit again: the level is written once more (thor_load_panel_off/on are added by load264.py)
rep('''	if (thorPanelDisplayOn(on)) off = !on;
''', '''	if (thorPanelDisplayOn(on)) off = !on;
	if (!off) AppleARMBacklight::panelOn();   /* v264: the panel is lit again: its level is written once more */
''')

# ---------------------------------------------------------------- the service starts with the framebuffer
rep('''	if (!fb->start(provider)) {
		fb->detach(provider);
	}
#if XNU_PONG_BACKLIGHT
	else {
		pong_backlight_start(fb);
	}
#endif
	fb->release();
''', '''	bool started = false;
	if (!fb->start(provider)) {
		fb->detach(provider);
	} else {
		started = true;
	}
#if XNU_PONG_BACKLIGHT
	if (started) {
		pong_backlight_start(fb);
	}
#endif
#if XNU_PONG_ADRENO_PLATFORM
	if (started) {
		thor_backlight_start(fb);   /* v264: the panel's brightness, when /chosen asks for it */
	}
#endif
	fb->release();
''')
p.write_text(s)
print('MiniIOMobileFramebuffer.cpp: the brightness of v264 written')
