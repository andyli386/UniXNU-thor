#!/usr/bin/env python3
"""brightness266.py <xnu-work>: the panel's brightness in iokit/Kernel/MiniIOMobileFramebuffer.cpp (run with -I), on the
file as v265 left it (v263's file with the power path's call into thor_load.h).  Every anchor must be found exactly once.

After drivers/PongPower/PongBacklight.cpp of the community (BSD-2-Clause-Patent; README.backlight.md and
migration/ipados18/services62, 85, 92): a class of its own name whose published object answers that it is of Apple's
class AppleARMBacklight.  v264 declared a class under that name instead and the kernel ended at its first boot."""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
p = root / 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
s = p.read_text()
assert 'ThorPanelBacklight' not in s and 'thorDsiTransferBatchLocked' not in s and 'AppleARMBacklight' not in s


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

# ---------------------------------------------------------------- the brightness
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

/* v266: the brightness service, after drivers/PongPower/PongBacklight.cpp of the community (BSD-2-Clause-Patent), which
 * did this for another panel on this same system and recorded the two ways to lose the desktop.  CoreBrightness looks
 * for a service of Apple's class AppleARMBacklight, which this port never starts.  So this is a class of its own name
 * (the kernel collection has a class of that other name in com.apple.driver.AppleARMPlatform: a class declared under
 * it again ends the kernel at boot, as v264 did), and the object published answers, by getMetaClass(), that it is of
 * Apple's class.  backboardd writes the level as the property `brightness` with `FadePeriod` (16.16 seconds) and may
 * add `backlight-level`: CoreBrightness then sends the brightness in the range IODisplayParameters names (0 to the
 * panel's 2047 here).  The UI adapter in the image (the community's, v158) guards CoreBrightness at its start for a
 * published backlight: without that guard the desktop dies on this system when the first backlight appears (the
 * community's services84), and the adapter installs the guard only for a service whose PongPanel is that of their
 * panel: the service carries the marker although this panel is another one.
 *
 * A thread of the service sends at most one level in 20 ms (a fade writes dozens a second, and every command waits for
 * the controller), along a fade when iOS asks for one.  A command that was not started (the panel is off, or the
 * controller is changing) is tried again after 50 ms to 3.2 s, seven times, and whenever a level is asked for again;
 * after three commands in a row that failed on the controller no more go to the panel in this boot.  When the panel is
 * turned on again the last level is written once more.  A level is never below the panel's minimum (4), and 0 is 4:
 * the panel is not left black by a number that is not what was expected.  Selected by /chosen thor-panel-brightness = 1;
 * until iOS writes a level the panel keeps its brightness. */
constexpr unsigned kThorBacklightLines = 24, kThorBacklightReportEvery = 500;
static const uint32_t kThorBacklightRetryMs[] = {50, 100, 200, 400, 800, 1600, 3200};

class ThorPanelBacklight : public IOService {
	OSDeclareDefaultStructors(ThorPanelBacklight)
public:
	bool prepare(IOMobileFramebuffer *panel);
	void free() override;
	IOReturn setProperties(OSObject *object) override;
	void work();
	static void panelOn();
private:
	void publish();
	IOMobileFramebuffer *fPanel = nullptr;   /* retained until the service is freed */
	IOLock *fLock = nullptr;
	bool fWake = false, fResend = false, fRequested = false;   /* under fLock */
	uint32_t fWanted = 0, fFrom = 0, fShown = 0;   /* under fLock: the level asked for, where the fade starts, the level last sent */
	uint64_t fFadeNs = 0, fFadeAt = 0, fNextTick = 0;            /* under fLock */
	unsigned fAsked = 0, fAsks = 0;                              /* under fLock */
	uint32_t fLevel = 0;                     /* the thread's: the level last sent */
	bool fHeld = false;
	unsigned fSentCount = 0, fNotStarted = 0, fFailed = 0, fInARow = 0, fLines = 0;
	uint64_t fLongestUs = 0;
};

static ThorPanelBacklight *gThorPublishedBacklight;   /* set before the service is registered; it lives as long as the boot */
static const OSMetaClass *gThorAppleBacklightClass;

static void
thorBacklightThread(void *parameter, __unused wait_result_t result)
{
	thread_set_thread_name(current_thread(), "thor_backlight");
	auto *backlight = static_cast<ThorPanelBacklight *>(parameter);
	backlight->work();
	backlight->release();
	(void)thread_terminate(current_thread());
}

bool
ThorPanelBacklight::prepare(IOMobileFramebuffer *panel)
{
	fLock = IOLockAlloc();
	if (!fLock) return false;
	fPanel = panel;
	panel->retain();
	setProperty("ThorPanelBrightness", true);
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
ThorPanelBacklight::free()
{
	if (fPanel) fPanel->release();
	if (fLock) IOLockFree(fLock);
	IOService::free();
}

/* What the panel was last told, for iOS to read (the thread, with fLock held). */
void
ThorPanelBacklight::publish()
{
	OSDictionary *item = OSDictionary::withCapacity(3);
	OSDictionary *parameters = OSDictionary::withCapacity(1);
	OSNumber *minimum = OSNumber::withNumber(0ULL, 32);
	OSNumber *maximum = OSNumber::withNumber(kThorPanelBrightnessMax, 32);
	OSNumber *value = OSNumber::withNumber(static_cast<uint64_t>(fShown), 32);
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

static uint32_t
thorBacklightPanelLevel(int64_t value)
{
	if (value <= 0 || value > kThorPanelBrightnessMax) return value <= 0 ? kThorPanelBrightnessMin : kThorPanelBrightnessMax;
	return static_cast<uint32_t>(value) < kThorPanelBrightnessMin ? kThorPanelBrightnessMin : static_cast<uint32_t>(value);
}

IOReturn
ThorPanelBacklight::setProperties(OSObject *object)
{
	OSDictionary *properties = OSDynamicCast(OSDictionary, object);
	if (!properties) return kIOReturnBadArgument;
	/* Only the three keys of 22H374: anything else is refused, as the community's service refuses it. */
	const unsigned count = properties->getCount();
	if (count > 3 || count != unsigned(properties->getObject("brightness") != nullptr) +
	    unsigned(properties->getObject("FadePeriod") != nullptr) + unsigned(properties->getObject("backlight-level") != nullptr)) {
		return kIOReturnUnsupported;
	}
	OSNumber *brightness = OSDynamicCast(OSNumber, properties->getObject("brightness"));
	OSNumber *fade = OSDynamicCast(OSNumber, properties->getObject("FadePeriod"));
	OSNumber *calibrated = OSDynamicCast(OSNumber, properties->getObject("backlight-level"));
	if ((properties->getObject("brightness") && !brightness) || (properties->getObject("FadePeriod") && !fade) ||
	    (properties->getObject("backlight-level") && !calibrated)) return kIOReturnBadArgument;
	/* FadePeriod is in 16.16 seconds; a fade is at most five seconds, as in the community's service. */
	const uint64_t fixed = fade ? fade->unsigned64BitValue() : 0;
	const uint32_t ms = fade ? (fixed > 5u * 65536u ? 5000u : static_cast<uint32_t>((fixed * 1000) >> 16)) : 0;
	IOLockLock(fLock);
	/* The first three dictionaries are told as they came: what iOS writes is read from them. */
	if (fAsks < 3) {
		fAsks++;
		char seen[220];
		int at = snprintf(seen, sizeof(seen), "THOR BACKLIGHT V266: asked (call %u):", fAsks);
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
		const uint32_t level = thorBacklightPanelLevel((int64_t)brightness->unsigned64BitValue());
		fFrom = fShown;
		fFadeNs = static_cast<uint64_t>(ms) * 1000000ull;
		fFadeAt = mach_absolute_time();
		fWanted = level;
		fWake = true;
		fRequested = true;
	}
	fAsked++;
	if (brightness) IOLockWakeup(fLock, this, false);
	IOLockUnlock(fLock);
	return kIOReturnSuccess;
}

void
ThorPanelBacklight::panelOn()
{
	ThorPanelBacklight *backlight = gThorPublishedBacklight;
	if (!backlight || !backlight->fLock) return;
	IOLockLock(backlight->fLock);
	backlight->fResend = true;
	backlight->fWake = true;
	IOLockWakeup(backlight->fLock, backlight, false);
	IOLockUnlock(backlight->fLock);
}

/* The thread: it waits for Apple's class, publishes the service, and then sleeps until a level is asked for; it sends
 * at most one level in 20 ms, along a fade when there is one, and looks again. */
void
ThorPanelBacklight::work()
{
	clock_interval_to_absolutetime_interval(20, NSEC_PER_MSEC, &thor_backlight_tick);
	const uint64_t began = mach_absolute_time();
	for (;;) {
		const OSSymbol *name = OSSymbol::withCString("AppleARMBacklight");
		gThorAppleBacklightClass = name ? OSMetaClass::getMetaClassWithName(name) : nullptr;
		if (name) name->release();
		if (gThorAppleBacklightClass) break;
		uint64_t waited = 0;
		absolutetime_to_nanoseconds(mach_absolute_time() - began, &waited);
		if (waited >= 30000000000ull) {
			IOLog("THOR BACKLIGHT V266: Apple's class AppleARMBacklight is not in the registry after 30 s: no brightness service; the panel keeps its brightness\n");
			if (getProvider()) detach(fPanel);   /* the thread holds the last reference: free() comes with nothing attached */
			release();
			(void)thread_terminate(current_thread());
		}
		IOSleep(100);
	}
	publish();
	setName("AppleARMBacklight");
	setProperty("NativeSandboxGrantProcess", "backboardd");   /* the kernel lets this process set the properties */
	setProperty("backlight-control", true);
	setProperty("built-in", true);
	/* The marker the UI adapter in the image looks for before it guards CoreBrightness (the community's services85). */
	setProperty("PongPanel", "NT37705 Visionox / SM8475 DSI0");
	__atomic_store_n(&gThorPublishedBacklight, this, __ATOMIC_RELEASE);
	registerService();
	IOLog("THOR BACKLIGHT V266: service ready (/chosen thor-panel-brightness=1): it answers that it is of Apple's class AppleARMBacklight; the panel keeps its brightness until iOS writes a level\n");

	unsigned retry = 0;             /* tries left after a command that was not started */
	uint64_t retryAt = 0;
	for (;;) {
		IOLockLock(fLock);
		for (;;) {
			if (fWake) break;
			if (retry) {
				if (IOLockSleepDeadline(fLock, this, retryAt, THREAD_UNINT) == THREAD_TIMED_OUT) break;
			} else if (fNextTick) {
				if (IOLockSleepDeadline(fLock, this, fNextTick, THREAD_UNINT) == THREAD_TIMED_OUT) break;
			} else {
				IOLockSleep(fLock, this, THREAD_UNINT);
			}
		}
		fWake = false;
		const bool resend = fResend;
		fResend = false;
		const uint32_t wanted = fWanted, from = fFrom;
		const bool requested = fRequested;
		const uint64_t fadeNs = fFadeNs, fadeAt = fFadeAt;
		const unsigned asked = fAsked;
		IOLockUnlock(fLock);
		/* Where the fade stands: between where it started and what is asked for, by the time gone by; no fade: the level itself. */
		const uint64_t now = mach_absolute_time();
		uint32_t level = wanted;
		uint64_t nextTick = 0;
		if (fadeNs && !resend) {
			uint64_t gone = 0;
			absolutetime_to_nanoseconds(now - fadeAt, &gone);
			if (gone < fadeNs) {
				level = static_cast<uint32_t>(static_cast<int64_t>(from) +
				    (static_cast<int64_t>(wanted) - static_cast<int64_t>(from)) * static_cast<int64_t>(gone) / static_cast<int64_t>(fadeNs));
				nextTick = now + thor_backlight_tick;
			}
		}
		/* Nothing is sent before iOS has asked for a level: the panel keeps the brightness the boot loader left. */
		bool pending = requested && (!(fHeld && level == fLevel) || resend);
		if (fInARow >= 3) pending = false;   /* three in a row failed on the controller */
		if (pending) {
			const uint64_t beganCommand = mach_absolute_time();
			const ThorBrightnessResult result = thorPanelBrightness(level);
			uint64_t took = 0;
			absolutetime_to_nanoseconds(mach_absolute_time() - beganCommand, &took);
			const uint64_t tookUs = took / 1000;
			if (tookUs > fLongestUs) fLongestUs = tookUs;
			const bool sent = result == ThorBrightnessSent;
			if (sent) {
				fLevel = level;
				fHeld = true;
				fSentCount++;
				fInARow = 0;
				retry = 0;
				IOLockLock(fLock);
				fShown = level;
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
				IOLog("THOR BACKLIGHT V266: level %u of %u %s (asked %u times, sent %u, failed %u, not started %u; the longest command took %llu us)%s\n",
				    level, kThorPanelBrightnessMax, sent ? "sent" : result == ThorBrightnessFailed ? "NOT sent: the controller failed the command" :
				    result == ThorBrightnessNoMemory ? "NOT sent: no command page" : "NOT started: the panel is off or the controller is changing",
				    asked, fSentCount, fFailed, fNotStarted, (unsigned long long)fLongestUs,
				    fInARow == 3 ? "; three in a row failed: no more commands go to the panel in this boot" : "");
			}
		}
		if (retry) {
			clock_interval_to_absolutetime_interval(kThorBacklightRetryMs[retry - 1], NSEC_PER_MSEC, &retryAt);
			retryAt += mach_absolute_time();
		}
		IOLockLock(fLock);
		fNextTick = nextTick;
		IOLockUnlock(fLock);
	}
}

/* Expand the ordinary metaclass definition so the conformance getter is selected in source (the community's
 * PongBacklight does the same): the published object answers Apple's class, anything else this class. */
ThorPanelBacklight::MetaClass ThorPanelBacklight::gMetaClass;
const OSMetaClass *const ThorPanelBacklight::metaClass = &ThorPanelBacklight::gMetaClass;
const OSMetaClass *const ThorPanelBacklight::superClass = &IOService::gMetaClass;
ThorPanelBacklight::ThorPanelBacklight(const OSMetaClass *meta) : IOService(meta) {}
ThorPanelBacklight::~ThorPanelBacklight() {}
const OSMetaClass *
ThorPanelBacklight::getMetaClass() const
{
	return __atomic_load_n(&gThorPublishedBacklight, __ATOMIC_ACQUIRE) == this ? gThorAppleBacklightClass : &gMetaClass;
}
OSMetaClassConstructorInit(ThorPanelBacklight, IOService, )
OSDefineDefaultStructors(ThorPanelBacklight, IOService)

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
		IOLog("THOR BACKLIGHT V266: not asked for (/chosen thor-panel-brightness); the panel keeps its brightness\n");
		return;
	}
	ThorPanelBacklight *backlight = OSTypeAlloc(ThorPanelBacklight);
	if (!backlight || !backlight->init() || !backlight->attach(panel) || !backlight->prepare(panel)) {
		IOLog("THOR BACKLIGHT V266: the service could not be made; the panel keeps its brightness\n");
		if (backlight) {
			if (backlight->getProvider()) backlight->detach(panel);
			backlight->release();
		}
		return;
	}
	backlight->release();   // the thread keeps it
	IOLog("THOR BACKLIGHT V266: the service is made under the class of its own name; its thread waits for Apple's class and publishes it\n");
}

void
IOMobileFramebuffer::panelPower(unsigned count, uint64_t raw)
{
''')

rep('''	/* v264: the load report of the time the panel is off (bsd/kern/thor_load.h): nothing was known of that time. */
	if (off) thor_load_panel_off(); else thor_load_panel_on();
''', '''	/* v264: the load report of the time the panel is off (bsd/kern/thor_load.h): nothing was known of that time. */
	if (off) thor_load_panel_off();
	else {
		thor_load_panel_on();
		ThorPanelBacklight::panelOn();   /* v266: the panel is lit again: its level is written once more */
	}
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
		thor_backlight_start(fb);   /* v266: the panel's brightness, when /chosen asks for it */
	}
#endif
	fb->release();
''')
# the tick of a fade: 20 ms in mach absolute time, made once
rep('''constexpr unsigned kThorBacklightLines = 24, kThorBacklightReportEvery = 500;
static const uint32_t kThorBacklightRetryMs[] = {50, 100, 200, 400, 800, 1600, 3200};
''', '''constexpr unsigned kThorBacklightLines = 24, kThorBacklightReportEvery = 500;
static const uint32_t kThorBacklightRetryMs[] = {50, 100, 200, 400, 800, 1600, 3200};

/* The tick of a fade (20 ms) in mach absolute time: made once, by the thread, before it is first used. */
static uint64_t thor_backlight_tick;
''')
assert s.count('AppleARMBacklight') >= 5
p.write_text(s)
print('MiniIOMobileFramebuffer.cpp: the brightness of v266 written')
