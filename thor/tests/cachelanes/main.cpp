// Host test of submit/NativeAdrenoCacheLanes.h of the GPU driver (PongAdreno): the header the kernel driver compiles, over a
// std::mutex and a condition_variable in place of the IOLock and threads in place of the thread calls.  One phase is a list
// of items to maintain; a worker comes at once, comes late (it sleeps first) or never comes; two callers ask for the lanes
// at the same time; an item fails.  In every phase each item is maintained exactly once and the lanes come back free; when
// one item fails, it and the items before it are maintained exactly once, no item twice, and the failure is returned.
// A caller that is refused the lanes (they are not started, or another caller holds them) maintains the items itself.
// v268: each lane has a number (the caller 0, a worker 1, 2 or 3): no item is ever maintained by a higher one.
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <mutex>
#include <thread>
#include <vector>

static std::mutex laneMutex;
static std::condition_variable laneWake;
static bool laneReadyFlag = true;
static std::atomic<unsigned> laneComeback{0}; /* 0: a worker comes at once; 1: it sleeps first (late); 2: it never comes */
static std::atomic<unsigned> dispatched{0};

static bool NativeAdrenoLaneReady() { return laneReadyFlag; }
/* Each thread holds the lanes' lock through its own unique_lock, as an IOLock is held through a thread's own call. */
static thread_local std::unique_lock<std::mutex> laneHold{laneMutex, std::defer_lock};
static void NativeAdrenoLaneLock() { laneHold.lock(); }
static void NativeAdrenoLaneUnlock() { laneHold.unlock(); }
static bool NativeAdrenoLaneTryLock() { return laneHold.try_lock(); }
static void NativeAdrenoLaneSleep(void *) { laneWake.wait(laneHold); }      /* the caller looks again after every wake */
static void NativeAdrenoLaneWake(void *) { laneWake.notify_all(); }
static void NativeAdrenoLaneBarrier() {}
static void laneWorker();                      /* the header's worker, defined after the header is included */
static void NativeAdrenoLaneDispatch(unsigned)
{
	++dispatched;
	if (laneComeback == 2) return;
	std::thread([] {
		if (laneComeback == 1) std::this_thread::sleep_for(std::chrono::microseconds(std::rand() % 2000));
		laneWorker();
	}).detach();
}

#include HEADER

static void laneWorker() { NativeAdrenoCacheLanes::worker(); }

struct Item {
	std::atomic<unsigned> maintained{0};
	int status = 0;
	unsigned spin = 0;
};

static std::atomic<unsigned> lane_mask{0};   /* the lanes that maintained an item: bit 0 the caller, 1 to 3 workers */
static std::atomic<unsigned> bad_lanes{0};

static int maintain(void *, void *item, unsigned lane)
{
	if (lane >= NativeAdrenoCacheLanes::most) bad_lanes.fetch_add(1, std::memory_order_relaxed);
	lane_mask.fetch_or(1u << lane, std::memory_order_relaxed);
	auto *it = static_cast<Item *>(item);
	it->maintained.fetch_add(1, std::memory_order_relaxed);
	volatile unsigned sum = 0;
	for (unsigned i = 0; i < it->spin; ++i) sum += i;
	return it->status;
}

/* What the caller of the lanes does: the lanes, or else the items one by one. */
static bool phase(std::vector<Item> &items, size_t bytes, int &status)
{
	std::vector<void *> pointers;
	for (auto &it : items) pointers.push_back(&it);
	const bool ran = NativeAdrenoCacheLanes::start(pointers.data(), pointers.size(), bytes, maintain, nullptr, status);
	if (!ran) {
		status = 0;
		for (auto &it : items) {
			const int one = maintain(nullptr, &it, 0);
			if (one && !status) status = one;
		}
	}
	return ran;
}

static unsigned failures = 0;
static void expect(bool ok, const char *what)
{
	if (!ok) {
		++failures;
		printf("  FAIL %s\n", what);
	} else {
		printf("  ok   %s\n", what);
	}
}

/* Counts the items by how often they were maintained. */
static void tally(const std::vector<Item> &items, unsigned &none, unsigned &once, unsigned &twice)
{
	none = once = twice = 0;
	for (const auto &it : items) {
		const unsigned n = it.maintained.load();
		if (n == 0) ++none; else if (n == 1) ++once; else ++twice;
	}
}

int main()
{
	setvbuf(stdout, nullptr, _IONBF, 0);   // a line is not lost when a run hangs or dies
	unsigned seed = static_cast<unsigned>(std::rand() % 1000);
	printf("seed %u\n", seed);

	printf("[1] how many workers a phase is given\n");
	using NativeAdrenoCacheLanes::workersFor;
	expect(workersFor(0, 1u << 30) == 0 && workersFor(1, 1u << 30) == 0, "one item or none: no worker");
	expect(workersFor(2, 4096) == 0, "two small items: no worker (less than 4 MiB of work)");
	expect(workersFor(2, 8u << 20) == 1 && workersFor(3, 8u << 20) == 1, "two or three items of 8 MiB: one worker");
	expect(workersFor(3, 12u << 20) == 2, "three items of 12 MiB: two workers");
	expect(workersFor(40, 16u << 20) == 3 && workersFor(400, 2u << 30) == 3, "more: three workers at the most");
	expect(workersFor(400, 10u << 20) == 1, "400 small items of 10 MiB in all: one worker (10 MiB is two lanes of work)");

	printf("[2] phases with a worker that comes at once, late, or never\n");
	for (unsigned comeback = 0; comeback < 3; ++comeback) {
		laneComeback = comeback;
		bool allOnce = true, returned = true;
		unsigned ranCount = 0, none = 0, once = 0, twice = 0;
		for (unsigned trial = 0; trial < 400; ++trial) {
			std::vector<Item> items(2 + std::rand() % 60);
			for (auto &it : items) it.spin = std::rand() % 400;
			int status = -1;
			const size_t bytes = size_t(1 + std::rand() % 64) << 20;
			const bool ran = phase(items, bytes, status);
			if (ran) ++ranCount;
			tally(items, none, once, twice);
			if (once != items.size() || status != 0) allOnce = false;
		}
		/* After every phase the lanes are free again: one more phase must be able to take them. */
		{
			std::vector<Item> items(8);
			for (auto &it : items) it.spin = 2000;
			int status = -1;
			const bool ran = phase(items, 32u << 20, status);
			unsigned a, b, c;
			tally(items, a, b, c);
			if (comeback != 2 && !ran) returned = false;
			if (b != 8 || status != 0) returned = false;
			ranCount += ran ? 1 : 0;
		}
		laneComeback = 0;
		expect(allOnce, "every item of every phase was maintained exactly once and no status failed");
		expect(returned && (comeback == 2 || ranCount > 0), "the lanes were free for the next phase (they were taken when they could be)");
	}

	printf("[3] an item fails\n");
	{
		laneComeback = 0;
		bool shape = true;
		for (unsigned trial = 0; trial < 300; ++trial) {
			std::vector<Item> items(4 + std::rand() % 40);
			for (auto &it : items) it.spin = std::rand() % 300;
			const size_t failing = std::rand() % items.size();
			items[failing].status = 7;
			int status = -1;
			(void)phase(items, 32u << 20, status);
			bool ok = status == 7;
			for (size_t i = 0; i < items.size() && ok; ++i) {
				const unsigned n = items[i].maintained.load();
				if (n > 1 || (i <= failing && n != 1)) ok = false;
			}
			if (!ok) shape = false;
		}
		expect(shape, "the failing item and those before it exactly once, no item twice, the failure returned");
	}

	printf("[4] four callers at once, each with its own items\n");
	{
		laneComeback = 0;
		std::atomic<unsigned> bad{0};
		std::vector<std::thread> callers;
		for (unsigned caller = 0; caller < 4; ++caller) {
			callers.emplace_back([&bad, caller] {
				std::vector<Item> items(16);
				for (auto &it : items) it.spin = 300 + caller * 10;
				unsigned state = 977 * (caller + 1);            /* this caller's own numbers: rand() is not safe across threads */
				for (unsigned trial = 0; trial < 300; ++trial) {
					for (auto &it : items) it.spin = (state = state * 1103515245u + 12345u) % 700;
					for (auto &it : items) it.maintained.store(0);
					int status = -1;
					(void)phase(items, 32u << 20, status);
					unsigned none, once, twice;
					tally(items, none, once, twice);
					if (once != items.size() || status != 0) ++bad;
				}
			});
		}
		for (auto &caller : callers) caller.join();
		expect(bad.load() == 0, "every item of every caller was maintained exactly once");
	}

	printf("[5] the lanes are not started\n");
	{
		laneReadyFlag = false;
		std::vector<Item> items(6);
		for (auto &it : items) it.spin = 100;
		int status = -1;
		const bool ran = phase(items, 32u << 20, status);
		unsigned none, once, twice;
		tally(items, none, once, twice);
		laneReadyFlag = true;
		expect(!ran && once == 6 && status == 0, "the caller is refused the lanes and maintains the items itself");
	expect(bad_lanes.load() == 0, "no lane was above the three workers (v268: a lane has a number of its own)");
	expect((lane_mask.load() & 1u) != 0, "the caller is lane 0");
	}

	/* The workers of the last phases are let to end before the program's own variables go. */
	std::this_thread::sleep_for(std::chrono::milliseconds(100));
	printf(failures ? "FAILURES %u\n" : "ALL PASS\n", failures);
	return failures ? 1 : 0;
}
