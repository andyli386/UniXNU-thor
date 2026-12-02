// Host test of submit/NativeAdrenoPageCache.h of the GPU driver (PongAdreno): the header the kernel driver compiles, over a
// std::mutex in place of the IOSimpleLock and a clock of the test in place of time.  A block of pages is a size and a number.
// A block is taken by its size exactly; two of a size are kept apart; the limit refuses a block too big for it and lets the
// oldest block go when that makes room; a full table lets the oldest block go; blocks older than the age go when one is kept
// and when the sweep runs; a cache that is off takes nothing and keeps nothing; the memory without headroom keeps nothing.
// In all of it the table's account equals what its slots hold, and every block the table let go of is known to the test.
#include <cstdio>
#include <cstdlib>
#include <map>
#include <mutex>
#include <vector>

struct Pages {
	size_t bytes;
	unsigned id;
};
static std::mutex cacheMutex;
static uint64_t nowTicks = 1000;
#define NativeAdrenoCachePages Pages
#define NativeAdrenoCacheBytes(pages) ((pages).bytes)
#define NativeAdrenoCacheNow() (nowTicks)
#include HEADER

static unsigned failed = 0;

static void
check(bool ok, const char *what)
{
	if (!ok) ++failed;
	printf("%s %s\n", ok ? "ok  " : "FAIL", what);
}

static void
note(bool ok, const char *what)
{
	if (!ok) {
		++failed;
		printf("FAIL %s\n", what);
	}
}

/* The number of the block in each slot as the test knows it (0: none); the blocks kept, by number and size. */
static unsigned owner[NativeAdrenoCacheSlots];
static std::map<unsigned, size_t> live;
static unsigned next_id = 1;

/* Every function of the table runs under the lock, as in the driver.  The blocks the table lets go of leave the test's
 * account here. */
static bool
lockedTake(size_t bytes, Pages &out)
{
	std::lock_guard<std::mutex> hold(cacheMutex);
	const bool had = NativeAdrenoPageCache::take(bytes, out);
	if (had) {
		unsigned found = 0;
		for (unsigned i = 0; i < NativeAdrenoCacheSlots; ++i) {
			if (owner[i] == out.id && !NativeAdrenoCacheBytes(NativeAdrenoPageCache::slots[i])) {
				owner[i] = 0;
				found++;
			}
		}
		note(found == 1 && live.count(out.id) == 1, "a taken block was a kept one, in one slot");
		live.erase(out.id);
	}
	note(NativeAdrenoPageCache::sound(), "the table is sound after a take");
	return had;
}

static int
lockedKeep(size_t bytes, bool headroom, unsigned &aged_count)
{
	std::lock_guard<std::mutex> hold(cacheMutex);
	Pages gone[NativeAdrenoCacheSlots];
	unsigned gone_count = 0;
	const int slot = NativeAdrenoPageCache::keep(bytes, headroom, gone, gone_count);
	aged_count = gone_count;
	for (unsigned i = 0; i < gone_count; ++i) {
		unsigned found = 0;
		for (unsigned k = 0; k < NativeAdrenoCacheSlots; ++k) {
			if (owner[k] == gone[i].id) {
				owner[k] = 0;
				found++;
			}
		}
		note(found == 1 && live.count(gone[i].id) == 1 && gone[i].bytes != 0, "a block let go of was a kept one, in one slot");
		live.erase(gone[i].id);
	}
	if (slot < 0) {
		note(NativeAdrenoPageCache::sound(), "the table is sound after a refused keep");
		return -1;
	}
	const unsigned id = next_id++;
	NativeAdrenoPageCache::slots[slot] = Pages{bytes, id};
	NativeAdrenoPageCache::filled(slot);
	note(owner[slot] == 0, "a block is kept in a slot the test holds nothing in");
	owner[slot] = id;
	live[id] = bytes;
	note(NativeAdrenoPageCache::sound(), "the table is sound after a keep");
	return static_cast<int>(id);
}

static unsigned
lockedSweep()
{
	std::lock_guard<std::mutex> hold(cacheMutex);
	Pages gone[NativeAdrenoCacheSlots];
	const unsigned count = NativeAdrenoPageCache::sweep(gone);
	for (unsigned i = 0; i < count; ++i) {
		unsigned found = 0;
		for (unsigned k = 0; k < NativeAdrenoCacheSlots; ++k) {
			if (owner[k] == gone[i].id) {
				owner[k] = 0;
				found++;
			}
		}
		note(found == 1 && live.count(gone[i].id) == 1, "the sweep let go of a block of the test");
		live.erase(gone[i].id);
	}
	note(NativeAdrenoPageCache::sound(), "the table is sound after a sweep");
	return count;
}

/* Said once in a while: the table's account is the test's. */
static bool
accountsAgree()
{
	size_t sum = 0;
	for (const auto &one : live) sum += one.second;
	std::lock_guard<std::mutex> hold(cacheMutex);
	if (!NativeAdrenoPageCache::sound()) return false;
	if (NativeAdrenoPageCache::heldBytes() != sum) return false;
	for (unsigned i = 0; i < NativeAdrenoCacheSlots; ++i) {
		const bool there = NativeAdrenoCacheBytes(NativeAdrenoPageCache::slots[i]) != 0;
		if (there != (owner[i] != 0)) return false;
		if (there && NativeAdrenoPageCache::slots[i].id != owner[i]) return false;
	}
	return true;
}

/* start() is called once, on an empty table, as the driver does at boot: here every block is aged out first. */
static void
restart(size_t limit)
{
	nowTicks += 100000;
	(void)lockedSweep();
	note(live.empty(), "every block went before the table was started again");
	NativeAdrenoPageCache::start(limit, 1000);
}

int
main()
{
	Pages out{};
	unsigned aged = 0;
	constexpr uint64_t age = 1000;
	constexpr size_t MiB = size_t(1) << 20;

	/* off */
	NativeAdrenoPageCache::start(0, age);
	{
		std::lock_guard<std::mutex> hold(cacheMutex);
		Pages gone[NativeAdrenoCacheSlots];
		unsigned gone_count = 0;
		check(!NativeAdrenoPageCache::on() && !NativeAdrenoPageCache::take(4096, out), "a cache that is off takes nothing");
		check(NativeAdrenoPageCache::keep(4096, true, gone, gone_count) == -1 && NativeAdrenoPageCache::counts.takes == 0,
		    "and keeps nothing, counting no take");
	}

	/* one block */
	NativeAdrenoPageCache::start(256 * MiB, age);
	check(!lockedTake(64 * MiB, out), "an empty cache has no block of the size asked for");
	const int one = lockedKeep(64 * MiB, true, aged);
	check(one > 0 && NativeAdrenoPageCache::heldBytes() == 64 * MiB && NativeAdrenoPageCache::counts.keeps == 1, "a block is kept and counted in");
	check(lockedTake(64 * MiB, out) && out.id == static_cast<unsigned>(one) && NativeAdrenoPageCache::heldBytes() == 0 &&
	    NativeAdrenoPageCache::counts.hits == 1, "the block of the size goes out and the account follows");
	check(!lockedTake(64 * MiB, out) && !lockedTake(0, out), "and once it is gone it is gone; a size of 0 is not asked");
	check(accountsAgree() && live.empty(), "leaving nothing in the table or in the account");

	/* two of a size, taken in order */
	const int first = lockedKeep(32 * MiB, true, aged), second = lockedKeep(32 * MiB, true, aged);
	check(first > 0 && second > 0 && NativeAdrenoPageCache::heldBytes() == 64 * MiB, "two blocks of one size are kept apart");
	check(lockedTake(32 * MiB, out) && out.id == static_cast<unsigned>(first) && lockedTake(32 * MiB, out) &&
	    out.id == static_cast<unsigned>(second), "and go out in their order");
	check(NativeAdrenoPageCache::heldBytes() == 0 && live.empty(), "leaving nothing again");

	/* the limit */
	restart(100 * MiB);
	nowTicks += 10;
	const int big = lockedKeep(64 * MiB, true, aged);
	nowTicks += 10;
	const int big2 = lockedKeep(64 * MiB, true, aged);
	check(big > 0 && big2 > 0 && aged == 1 && NativeAdrenoPageCache::heldBytes() == 64 * MiB && live.size() == 1,
	    "a second block that breaks the limit lets the first go");
	nowTicks += 10;
	const int c = lockedKeep(32 * MiB, true, aged);
	check(c > 0 && NativeAdrenoPageCache::heldBytes() == 96 * MiB, "a block that fits is kept beside it");
	nowTicks += 10;
	const int d = lockedKeep(32 * MiB, true, aged);
	check(d > 0 && aged == 1 && NativeAdrenoPageCache::heldBytes() == 64 * MiB && live.size() == 2 && live.count(c) == 1 &&
	    live.count(d) == 1, "a block that breaks the limit lets the oldest go when that makes room");
	check(accountsAgree(), "the account follows both");
	check(lockedKeep(128 * MiB, true, aged) < 0 && NativeAdrenoPageCache::heldBytes() == 64 * MiB, "a block bigger than the limit is never kept");
	check(lockedKeep(16 * MiB, false, aged) < 0 && NativeAdrenoPageCache::counts.no_headroom == 1, "nor one without headroom in the memory");
	check(accountsAgree(), "and nothing changed");

	/* a full table lets the oldest go */
	restart(1024 * MiB);
	const uint64_t base = nowTicks;      /* the six blocks are kept ten ticks apart: block i at base + 10 (i + 1) */
	std::vector<int> six;
	for (unsigned i = 0; i < NativeAdrenoCacheSlots; ++i) {
		nowTicks += 10;
		six.push_back(lockedKeep(size_t(i + 1) * MiB, true, aged));
	}
	check(live.size() == NativeAdrenoCacheSlots, "six blocks fill the six slots");
	nowTicks += 10;
	const int seventh = lockedKeep(70 * MiB, true, aged);
	check(seventh > 0 && aged == 1 && live.size() == NativeAdrenoCacheSlots && live.count(six[0]) == 0, "a seventh lets the oldest block go");
	check(!lockedTake(1 * MiB, out) && lockedTake(70 * MiB, out) && out.id == static_cast<unsigned>(seventh),
	    "the block let go of is not there and the new one is");
	check(accountsAgree(), "the account follows");

	/* the age: the five blocks left (2, 3, 4, 5 and 6 MiB) were kept at base + 20 up to base + 60 */
	nowTicks = base + 20 + age - 1;
	(void)lockedKeep(3 * MiB, true, aged);
	check(aged == 0 && live.size() == 6 && NativeAdrenoPageCache::heldBytes() == 23 * MiB, "a block one tick short of the age stays");
	/* the block kept just now is exactly as old as the age (and the five before it more): all six go */
	const uint64_t briefAt = nowTicks;
	nowTicks = briefAt + age;
	const int fresh = lockedKeep(3 * MiB, true, aged);
	check(fresh > 0 && aged == NativeAdrenoCacheSlots && live.size() == 1 && NativeAdrenoPageCache::heldBytes() == 3 * MiB,
	    "six blocks as old as the age go when one is kept");
	check(accountsAgree(), "the account follows the age");
	nowTicks += age + 1;
	check(NativeAdrenoPageCache::resting(nowTicks), "nothing was taken or kept for the age");
	check(lockedSweep() == 1 && NativeAdrenoPageCache::heldBytes() == 0 && live.empty(), "and the sweep lets the rest go");
	check(lockedSweep() == 0, "an empty sweep sweeps nothing");
	nowTicks += 10;
	check(lockedKeep(8 * MiB, true, aged) > 0 && !NativeAdrenoPageCache::resting(nowTicks), "a block kept makes the cache restless again");

	/* many operations at chance, with an account of its own */
	std::srand(270272);
	unsigned kept = 0, taken = 0, letGo = 0;
	for (unsigned round = 0; round < 20000; ++round) {
		const size_t bytes = size_t(1 + std::rand() % 40) * MiB;
		if (std::rand() % 3 == 0) {
			if (lockedTake(bytes, out)) taken++;
		} else {
			if (lockedKeep(bytes, std::rand() % 8 != 0, aged) > 0) kept++;
			letGo += aged;
		}
		nowTicks += 1 + std::rand() % 3;
		if (std::rand() % 50 == 0) letGo += lockedSweep();
		note(accountsAgree() && NativeAdrenoPageCache::heldBytes() <= 1024 * MiB, "through the chance operations: the accounts agree and the limit holds");
	}
	check(accountsAgree(), "after twenty thousand operations the table and the account agree");
	check(kept > 5000 && taken > 500 && letGo > 3000, "and the operations did something");
	printf("   %u blocks kept, %u taken, %u let go of\n", kept, taken, letGo);

	/* v274: the account of sizes (the eight sizes of the latest asks): what each size is asked for, served and offered.  A
	 * size not in the table takes the place of the one asked for least. */
	restart(256 * MiB);
	{
		bool empty = true;
		for (const auto &size : NativeAdrenoPageCache::sizes) empty &= size.bytes == 0 && size.takes == 0 && size.hits == 0 && size.offers == 0;
		check(empty, "the table of sizes begins empty when the table is started");
		const auto inTable = [&](size_t bytes) {
			for (const auto &size : NativeAdrenoPageCache::sizes) if (size.bytes == bytes) return true;
			return false;
		};
		const auto sized = [&](size_t bytes, unsigned takes, unsigned hits, unsigned offers) {
			const NativeAdrenoPageCache::Size *found = nullptr;
			for (const auto &size : NativeAdrenoPageCache::sizes) if (size.bytes == bytes) found = &size;
			if (!found || found->takes != takes || found->hits != hits || found->offers != offers) {
				printf("  size %zu MiB: %s\n", bytes >> 20, found ? "is not counted as expected" : "is not in the table of sizes");
				return false;
			}
			return true;
		};
		(void)lockedTake(64 * MiB, out);
		check(sized(64 * MiB, 1, 0, 0), "a take of a size is counted for it, served or not");
		(void)lockedKeep(64 * MiB, true, aged);
		check(sized(64 * MiB, 1, 0, 1), "a block offered is counted for its size");
		(void)lockedTake(64 * MiB, out);
		check(sized(64 * MiB, 2, 1, 1), "a block served is counted for its size");
		const unsigned refusedBefore = NativeAdrenoPageCache::counts.no_room;
		(void)lockedKeep(300 * MiB, true, aged);
		check(sized(300 * MiB, 0, 0, 1) && NativeAdrenoPageCache::counts.no_room == refusedBefore + 1,
		    "a block refused by the limit is counted as offered, not as taken");
		(void)lockedTake(32 * MiB, out);
		check(sized(32 * MiB, 1, 0, 0) && NativeAdrenoPageCache::sizes[0].bytes == 64 * MiB && NativeAdrenoPageCache::sizes[1].bytes == 300 * MiB &&
		    NativeAdrenoPageCache::sizes[2].bytes == 32 * MiB, "each new size takes the next empty place");
		/* five more sizes fill the table; the ninth takes the place of the one asked for least: 300 MiB, never taken */
		for (unsigned mib : {1u, 2u, 3u, 4u, 5u}) (void)lockedTake(size_t(mib) * MiB, out);
		check(inTable(5 * MiB) && !inTable(6 * MiB), "eight sizes are in the table");
		(void)lockedTake(7 * MiB, out);
		check(!inTable(300 * MiB) && sized(7 * MiB, 1, 0, 0) && sized(32 * MiB, 1, 0, 0) && sized(1 * MiB, 1, 0, 0) && sized(64 * MiB, 2, 1, 1),
		    "a ninth size takes the place of the size never taken (300 MiB): the others stay");
		/* among sizes taken once the first in the table goes (32 MiB); a size served most is never the least */
		(void)lockedKeep(7 * MiB, true, aged);
		(void)lockedTake(7 * MiB, out);
		(void)lockedTake(6 * MiB, out);
		check(!inTable(32 * MiB) && sized(6 * MiB, 1, 0, 0) && sized(7 * MiB, 2, 1, 1) && sized(1 * MiB, 1, 0, 0),
		    "the next new size takes the place of the first of those taken once (32 MiB)");
		unsigned used = 0;
		for (const auto &size : NativeAdrenoPageCache::sizes) used += size.bytes != 0;
		check(used == NativeAdrenoCacheSizes && accountsAgree(), "the table of sizes holds eight, and the table of blocks is sound");
	}
	restart(256 * MiB);
	{
		bool empty = true;
		for (const auto &size : NativeAdrenoPageCache::sizes) empty &= size.bytes == 0;
		check(empty && accountsAgree(), "and it begins empty again when the table is started again");
	}

	printf("%s: page cache of the GPU driver%s\n", failed ? "FAIL" : "passed", failed ? "" : " (the checks above)");
	return failed ? 1 : 0;
}
