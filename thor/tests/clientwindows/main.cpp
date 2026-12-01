// Host test of submit/NativeAdrenoClientWindow.h of the GPU driver (PongAdreno): the rule that hands a user client its
// window of the GPU's virtual addresses, as the kernel driver compiles it.  The render server and SpringBoard have
// fixed windows; another process asks for a quarter of what is free when its name says Poster (never more than 384
// MiB, never less than 64 MiB, in whole steps), 256 MiB for InputUI and Preferences, 128 MiB otherwise, and less by
// 64 MiB until a hole fits.  The hole is looked for in the upper part of the aperture (0x90000000 to 4 GiB: where every
// client but the render server was put until v272) first; SpringBoard's part (0x70000000-0x90000000) counts as taken only
// while SpringBoard is live and is given to another client only when nothing of the size asked fits above.  A returned
// window lies in one of the two parts, touches no live window, and is the first hole of its size in the part it comes
// from; no step more fits anywhere (while that is still within what was asked), and nothing of the size asked was free
// above.  Twenty thousand chance tables are checked against that.
#include <cstdio>
#include <cstdlib>
#include <cstring>

#define HEADER "NativeAdrenoClientWindow.h"
#include HEADER

using NativeAdrenoClientWindows::Table;
using NativeAdrenoClientWindows::Window;

static unsigned failed = 0;

static void
check(bool ok, const char *what)
{
	if (!ok) ++failed;
	printf("%s %s\n", ok ? "ok  " : "FAIL", what);
}

static constexpr uint64_t MiB = 1024 * 1024;

static bool same(const Window &a, const Window &b)
{
	return a.start == b.start && a.bytes == b.bytes;
}

/* Asks for the window of a client in `slot`, records it as live when one is given, and says what was free before. */
static Window
take(Table &table, unsigned slot, const char *name)
{
	const uint64_t free = NativeAdrenoClientWindows::freeRoom(table);
	const Window window = NativeAdrenoClientWindows::of(table, slot, name);
	if (window.bytes) {
		table.live[slot] = true;
		table.window[slot] = window;
	}
	printf("   %-22s slot %2u: start 0x%09llx, %4llu MiB (%4llu MiB were free)\n", name, slot, (unsigned long long)window.start,
	    (unsigned long long)(window.bytes / MiB), (unsigned long long)(free / MiB));
	return window;
}

/* The first hole of `bytes` between `from` and `to` that no live window touches, by 64 MiB steps: the model. */
static bool
modelHole(const Table &table, uint64_t bytes, uint64_t from, uint64_t to, Window &out)
{
	for (uint64_t start = from; start + bytes <= to; start += NativeAdrenoClientWindows::step) {
		bool free = true;
		for (unsigned i = 1; i < NativeAdrenoClientWindows::most && free; ++i) {
			if (!table.live[i]) continue;
			const Window &live = table.window[i];
			if (start < live.start + live.bytes && live.start < start + bytes) free = false;
		}
		if (free) {
			out = {start, bytes};
			return true;
		}
	}
	return false;
}

/* The model of find(): the upper part of the aperture first, then SpringBoard's part. */
static bool
modelFind(const Table &table, uint64_t bytes, Window &out)
{
	return modelHole(table, bytes, NativeAdrenoClientWindows::upperStart, NativeAdrenoClientWindows::apertureEnd, out) ||
	    modelHole(table, bytes, NativeAdrenoClientWindows::boardStart, NativeAdrenoClientWindows::upperStart, out);
}

/* Whether [start, start + bytes) is whole steps, lies in one of the two parts of the aperture and over no live window. */
static bool
soundWindow(const Table &table, const Window &w)
{
	const uint64_t step = NativeAdrenoClientWindows::step;
	const bool whole = w.bytes >= step && !(w.bytes & (step - 1)) && !(w.start & (step - 1));
	const bool placed = (w.start >= NativeAdrenoClientWindows::upperStart && w.start + w.bytes <= NativeAdrenoClientWindows::apertureEnd) ||
	    (w.start >= NativeAdrenoClientWindows::boardStart && w.start + w.bytes <= NativeAdrenoClientWindows::upperStart);
	bool overlaps = false;
	for (unsigned i = 1; i < NativeAdrenoClientWindows::most; ++i) {
		if (!table.live[i]) continue;
		const Window &live = table.window[i];
		if (w.start < live.start + live.bytes && live.start < w.start + w.bytes) overlaps = true;
	}
	return whole && placed && !overlaps;
}

int
main()
{
	constexpr unsigned most = NativeAdrenoClientWindows::most;
	constexpr uint64_t step = NativeAdrenoClientWindows::step, apertureStart = NativeAdrenoClientWindows::apertureStart,
	                   apertureEnd = NativeAdrenoClientWindows::apertureEnd, upperStart = NativeAdrenoClientWindows::upperStart,
	                   boardStart = NativeAdrenoClientWindows::boardStart;
	check(most == 16 && step == 64 * MiB && apertureStart == 0x70000000ull && upperStart == 0x90000000ull && apertureEnd == 0x100000000ull &&
	      (apertureEnd - apertureStart) == 2304 * MiB && (upperStart - boardStart) == 512 * MiB && (apertureEnd - upperStart) == 1792 * MiB,
	    "sixteen slots, steps of 64 MiB, an aperture of 2304 MiB from 0x70000000: 512 MiB of SpringBoard's part and 1792 MiB above it");

	printf("[1] the fixed windows and the first hole of an empty aperture\n");
	Table empty{};
	const Window render = NativeAdrenoClientWindows::of(empty, 0, "backboardd");
	check(render.start == 0x20000000ull && render.bytes == 1280 * MiB, "the render server: 1280 MiB from 0x20000000");
	const Window board = NativeAdrenoClientWindows::of(empty, 1, "SpringBoard");
	check(board.start == 0x70000000ull && board.bytes == 512 * MiB, "SpringBoard: 512 MiB from 0x70000000");
	const Window first = NativeAdrenoClientWindows::of(empty, 2, "MercuryPosterExtension");
	check(first.start == 0x90000000ull && first.bytes == 384 * MiB,
	    "the first poster of an empty aperture takes 384 MiB from 0x90000000 (the upper part, where every client but the render server was put until v272)");
	const Window freeform = NativeAdrenoClientWindows::of(empty, 3, "Freeform");
	check(freeform.start == 0x90000000ull && freeform.bytes == 128 * MiB, "another process asks for 128 MiB, from 0x90000000");
	const Window prefs = NativeAdrenoClientWindows::of(empty, 3, "Preferences");
	check(prefs.start == 0x90000000ull && prefs.bytes == 256 * MiB, "Preferences asks for 256 MiB");
	const Window input = NativeAdrenoClientWindows::of(empty, 3, "InputUI");
	check(input.bytes == 256 * MiB, "InputUI asks for 256 MiB");
	check(NativeAdrenoClientWindows::poster("PosterBoard") && NativeAdrenoClientWindows::poster("com.apple.Poster") &&
	      NativeAdrenoClientWindows::poster("WallpaperKit") && NativeAdrenoClientWindows::poster("KaleidoscopePoster") &&
	      NativeAdrenoClientWindows::poster("a name with Poster inside its first twenty letters") &&
	      !NativeAdrenoClientWindows::poster("Freeform") && !NativeAdrenoClientWindows::poster("Preferences") &&
	      !NativeAdrenoClientWindows::poster("") && !NativeAdrenoClientWindows::poster("abcdefghijklmnopqrstPoster"),
	    "a name says Poster or Wallpaper in its first twenty letters");

	printf("[2] SpringBoard live: the others begin after its window; SpringBoard refused while another holds its window\n");
	Table withBoard{};
	withBoard.live[1] = true;
	withBoard.window[1] = board;
	const Window after = NativeAdrenoClientWindows::of(withBoard, 2, "AegirPoster");
	check(after.start == 0x90000000ull && after.bytes == 384 * MiB, "with SpringBoard live the first hole is at 0x90000000");
	check(NativeAdrenoClientWindows::freeRoom(withBoard) == 1792 * MiB, "1792 MiB are free then");
	Table held{};
	held.live[2] = true;
	held.window[2] = {0x70000000ull, 128 * MiB};
	check(!NativeAdrenoClientWindows::boardRoom(held), "a client in 0x70000000-0x90000000 leaves SpringBoard no room");
	held.window[2] = after;
	check(NativeAdrenoClientWindows::boardRoom(held), "a client from 0x90000000 leaves SpringBoard its window");
	/* with such a client in place, SpringBoard (whose slot is free) is given no window at all */
	check(NativeAdrenoClientWindows::of(held, 1, "SpringBoard").start == 0x70000000ull, "the rule itself still names SpringBoard's fixed window: the driver refuses the mount while another client holds it (boardRoom)");
	check(NativeAdrenoClientWindows::boardRoom(empty) && NativeAdrenoClientWindows::boardRoom(withBoard), "no other client: room for SpringBoard");
	/* a live window that begins in SpringBoard's part and ends above it */
	Table straddle{};
	straddle.live[2] = true;
	straddle.window[2] = {0x88000000ull, 192 * MiB};                       /* 0x88000000-0x94000000 */
	check(!NativeAdrenoClientWindows::boardRoom(straddle), "a window that begins in SpringBoard's part leaves it no room, though it ends above");
	const Window beside = NativeAdrenoClientWindows::of(straddle, 3, "Freeform");
	check(beside.start == 0x94000000ull && beside.bytes == 128 * MiB, "the next process begins after a window that straddles the two parts");

	printf("[3] fourteen posters one after another on an empty aperture: the first take what they need, the later ones less;\n");
	printf("    the upper part is filled first, then SpringBoard's part, then the last hole of the upper part\n");
	Table t{};
	const uint64_t sizes[] = {384, 384, 384, 256, 192, 128, 128, 64, 64, 64, 64, 64, 64, 64};
	const uint64_t starts[] = {0x90000000ull, 0xa8000000ull, 0xc0000000ull, 0xd8000000ull, 0xe8000000ull, 0xf4000000ull, 0x70000000ull,
	    0xfc000000ull, 0x78000000ull, 0x7c000000ull, 0x80000000ull, 0x84000000ull, 0x88000000ull, 0x8c000000ull};
	unsigned taken = 0;
	bool allRight = true;
	uint64_t heldBytes = 0;
	for (unsigned i = 0; i < sizeof(sizes) / sizeof(sizes[0]); ++i) {
		const unsigned slot = 2 + i;
		const Window w = NativeAdrenoClientWindows::of(t, slot, "PridePosterExtension");
		printf("   poster %2u: %3llu MiB at 0x%09llx (%4llu MiB free after)\n", i + 1, (unsigned long long)(w.bytes / MiB),
		    (unsigned long long)w.start, (unsigned long long)(NativeAdrenoClientWindows::freeRoom(t) - w.bytes) / MiB);
		if (w.bytes != sizes[i] * MiB || w.start != starts[i]) allRight = false;
		t.live[slot] = true;
		t.window[slot] = w;
		heldBytes += w.bytes;
		++taken;
	}
	check(allRight, "384, 384, 384, 256, 192 and 128 MiB from 0x90000000 on, then 128 MiB at 0x70000000 (no hole of 128 MiB was left above), the last 64 MiB above, then 64 MiB each in SpringBoard's part");
	check(taken == most - 2 && heldBytes == 2304 * MiB, "fourteen posters fill the aperture: one for every client slot there is");
	Table full = t;
	check(NativeAdrenoClientWindows::of(full, 2, "UnityPosterExtension").bytes == 0 && NativeAdrenoClientWindows::of(full, 2, "InputUI").bytes == 0,
	      "nothing is free: no window for anyone");
	Table nearlyFull = t;
	nearlyFull.live[most - 1] = false;
	nearlyFull.window[most - 1] = {};
	check(NativeAdrenoClientWindows::freeRoom(nearlyFull) == 64 * MiB, "with the last one gone 64 MiB are free");
	check(NativeAdrenoClientWindows::of(nearlyFull, 2, "InputUI").start == 0x8c000000ull &&
	      NativeAdrenoClientWindows::of(nearlyFull, 2, "InputUI").bytes == 64 * MiB, "InputUI, which asks for 256 MiB, goes down to the 64 MiB there are");
	/* the upper part holds one hole of 64 MiB and SpringBoard's part is empty: a window of the size asked in SpringBoard's
	 * part goes before a smaller one above (a poster needs what it asks for) */
	Table reserve{};
	reserve.live[2] = true;
	reserve.window[2] = {0x90000000ull, 1728 * MiB};                      /* 0x90000000-0xfc000000 */
	check(NativeAdrenoClientWindows::freeRoom(reserve) == 576 * MiB, "64 MiB above and 512 MiB in SpringBoard's part are free");
	const Window fromReserve = NativeAdrenoClientWindows::of(reserve, 3, "ClockPosterExtension");
	check(fromReserve.start == 0x70000000ull && fromReserve.bytes == 128 * MiB, "a poster asks for 128 MiB and takes them in SpringBoard's part rather than 64 MiB above");
	const Window plainReserve = NativeAdrenoClientWindows::of(reserve, 3, "Freeform");
	check(plainReserve.start == 0x70000000ull && plainReserve.bytes == 128 * MiB, "another process asks for 128 MiB and takes them there too");
	Table both{};
	both.live[2] = true;
	both.window[2] = reserve.window[2];
	both.live[3] = true;
	both.window[3] = {0x70000000ull, 448 * MiB};                           /* 64 MiB left in each part */
	check(NativeAdrenoClientWindows::of(both, 4, "Freeform").start == 0xfc000000ull &&
	      NativeAdrenoClientWindows::of(both, 4, "HelloPosterExtension").start == 0xfc000000ull,
	    "64 MiB in each part: the one above is given");

	printf("[4] the search goes down by 64 MiB until a hole fits, and never overlaps a live window\n");
	Table gaps{};
	gaps.live[2] = true; gaps.window[2] = {0x70000000ull, 384 * MiB};
	gaps.live[3] = true; gaps.window[3] = {0x90000000ull, 1024 * MiB};       /* leaves 128 MiB in SpringBoard's part and 768 MiB above */
	check(NativeAdrenoClientWindows::freeRoom(gaps) == 896 * MiB, "896 MiB are free in two holes of 128 and 768");
	Table g = gaps;
	const Window big = take(g, 4, "ClockPosterExtension");
	check(big.start == 0xd0000000ull && big.bytes == 192 * MiB, "a poster with 896 MiB free asks for 192 MiB and takes the big hole");
	const Window prefsLate = take(g, 5, "Preferences");
	check(prefsLate.start == 0xdc000000ull && prefsLate.bytes == 256 * MiB, "Preferences takes its 256 MiB after it");
	const Window small = take(g, 6, "Freeform");
	check(small.start == 0xec000000ull && small.bytes == 128 * MiB, "the next process 128 MiB above too (320 MiB were free there): the 128 MiB of SpringBoard's part are left");
	const Window lastOne = take(g, 7, "HelloPosterExtension");
	check(lastOne.start == 0xf4000000ull && lastOne.bytes == 64 * MiB, "a poster with 320 MiB free asks for 64 MiB, above");
	const Window lastPrefs = take(g, 8, "Preferences");
	check(lastPrefs.start == 0xf8000000ull && lastPrefs.bytes == 128 * MiB, "Preferences goes down to the last 128 MiB above before it takes SpringBoard's part");
	check(NativeAdrenoClientWindows::freeRoom(g) == 128 * MiB && NativeAdrenoClientWindows::of(g, 9, "Preferences").start == 0x88000000ull &&
	      NativeAdrenoClientWindows::of(g, 9, "Preferences").bytes == 128 * MiB,
	    "only SpringBoard's part is left: Preferences, which asks for 256 MiB, goes down to the 128 MiB of it");
	const Window reservePrefs = take(g, 9, "Preferences");
	check(reservePrefs.start == 0x88000000ull && reservePrefs.bytes == 128 * MiB, "and takes them whole");
	check(NativeAdrenoClientWindows::freeRoom(g) == 0 && NativeAdrenoClientWindows::of(g, 10, "Preferences").bytes == 0 &&
	      NativeAdrenoClientWindows::of(g, 10, "Freeform").bytes == 0 && NativeAdrenoClientWindows::of(g, 10, "UnityPosterExtension").bytes == 0,
	      "nothing left: no window for anyone");
	Table two = g;
	two.live[3] = false; two.window[3] = {};                                /* the window of 1 GiB goes: a hole of 1 GiB opens */
	const Window again = take(two, 3, "PhotosPosterProvider");
	check(again.start == 0x90000000ull && again.bytes == 256 * MiB, "a poster with 1024 MiB free asks for 256 MiB and takes the hole that opened");
	Table tail{};
	tail.live[2] = true; tail.window[2] = {0x70000000ull, 2176 * MiB};
	const Window shrunk = take(tail, 3, "Preferences");
	check(shrunk.start == 0xf8000000ull && shrunk.bytes == 128 * MiB, "Preferences, which asks for 256 MiB, goes down to 128 when only 128 are free");
	check(NativeAdrenoClientWindows::of(tail, 4, "HelloPosterExtension").bytes == 0, "and nothing is left for a poster after it");
	check(NativeAdrenoClientWindows::find(empty, 0).bytes == 0 && NativeAdrenoClientWindows::find(empty, 100 * MiB).bytes == 0, "no window for no bytes or for a size that is not whole steps");

	printf("[5] twenty thousand chance tables: the window is the first hole of the largest size that fits, the upper part before SpringBoard's part\n");
	std::srand(270273);
	unsigned awards = 0, refusals = 0, fromReserveCount = 0;
	bool sound = true;
	for (unsigned round = 0; round < 20000; ++round) {
		Table table{};
		/* live windows: disjoint, in whole steps, some of them SpringBoard's; the first is big in half of the
		 * tables, so that many have little room */
		if (std::rand() % 3 == 0) {
			table.live[1] = true;
			table.window[1] = board;
		}
		uint64_t at = apertureStart;
		for (unsigned i = 2; i < most; ++i) {
			if (std::rand() % 5 == 0) continue;
			const uint64_t room = (apertureEnd - at) / step;
			if (room < 1) break;
			const uint64_t skip = i == 2 ? std::rand() % 3 : std::rand() % 2;   /* a hole of 0 to 2 steps before it */
			const uint64_t size = (i == 2 && std::rand() % 2 == 0) ? 8 + std::rand() % 28 : 1 + std::rand() % (room > 8 ? 8 : room);
			if (skip + size > room) break;
			const uint64_t start = at + skip * step;
			/* never over SpringBoard's window */
			if (table.live[1] && start < NativeAdrenoClientWindows::boardStart + NativeAdrenoClientWindows::boardBytes) continue;
			table.live[i] = true;
			table.window[i] = {start, size * step};
			at = start + size * step;
		}
		if (std::rand() % 3 == 0) {                                          /* a third of the tables: a last window up to the end, or a step or two short of it */
			for (unsigned i = 2; i < most; ++i) {
				if (table.live[i]) continue;
				const uint64_t room = (apertureEnd - at) / step;
				if (room < 3) break;
				const uint64_t size = room - std::rand() % 3;
				table.live[i] = true;
				table.window[i] = {at, size * step};
				break;
			}
		}
		/* in half of the tables the upper part is filled from a step of it to its end, so that SpringBoard's part is asked */
		if (std::rand() % 2 == 0) {
			for (unsigned i = 2; i < most; ++i) {
				if (table.live[i]) continue;
				const uint64_t holeStart = upperStart + (std::rand() % 20) * step;
				if (holeStart >= apertureEnd) break;
				table.live[i] = true;
				table.window[i] = {holeStart, apertureEnd - holeStart};
				break;
			}
		}
		static const char *const names[] = {"MercuryPosterExtension", "Freeform", "Preferences", "InputUI", "PosterBoard", "kbd"};
		const char *name = names[std::rand() % 6];
		const unsigned slot = 2 + std::rand() % (most - 2);
		const Window w = NativeAdrenoClientWindows::of(table, slot, name);
		const uint64_t asked = NativeAdrenoClientWindows::asked(name, NativeAdrenoClientWindows::freeRoom(table));
		Window want{};
		bool have = false;
		for (uint64_t amount = asked; amount >= step && amount != 0; amount -= step) {
			if (modelFind(table, amount, want)) {
				have = true;
				break;
			}
		}
		if (have) {
			++awards;
		} else {
			++refusals;
		}
		if (!same(w, have ? want : Window{})) {
			sound = false;
			printf("  round %u: %s asked %llu MiB with %llu MiB free: got start 0x%llx %llu MiB, the model says start 0x%llx %llu MiB\n", round, name,
			    (unsigned long long)(asked / MiB), (unsigned long long)(NativeAdrenoClientWindows::freeRoom(table) / MiB),
			    (unsigned long long)w.start, (unsigned long long)(w.bytes / MiB), (unsigned long long)want.start, (unsigned long long)(want.bytes / MiB));
			break;
		}
		if (w.bytes) {
			/* whole steps, in one of the two parts, over no live window (SpringBoard's included); no step more
			 * (while that is within what was asked) has a hole anywhere; and when it lies in SpringBoard's part,
			 * nothing of its size was free above */
			Window bigger{};
			const bool noBigger = w.bytes == asked || !modelFind(table, w.bytes + step, bigger);
			Window above{};
			const bool noneAbove = w.start >= upperStart || !modelHole(table, w.bytes, upperStart, apertureEnd, above);
			if (!soundWindow(table, w) || w.bytes > asked || !noBigger || !noneAbove) {
				sound = false;
				printf("  round %u: %s: start 0x%llx %llu MiB (asked %llu): a sound window %d, a step more fits %d, the size asked was free above %d\n",
				    round, name, (unsigned long long)w.start, (unsigned long long)(w.bytes / MiB), (unsigned long long)(asked / MiB),
				    int(soundWindow(table, w)), int(!noBigger), int(!noneAbove));
				break;
			}
			if (w.start < upperStart) ++fromReserveCount;
		}
	}
	check(sound, "every answer equals the first hole of the largest size that fits (the upper part before SpringBoard's part), in every chance table");
	check(awards > 5000 && refusals > 500, "and the chance tables both gave windows (thousands) and refused them (hundreds)");
	printf("   %u windows given (%u of them in SpringBoard's part), %u refused\n", awards, fromReserveCount, refusals);

	printf("%s: client windows of the GPU driver%s\n", failed ? "FAIL" : "passed", failed ? "" : " (the checks above)");
	return failed ? 1 : 0;
}
