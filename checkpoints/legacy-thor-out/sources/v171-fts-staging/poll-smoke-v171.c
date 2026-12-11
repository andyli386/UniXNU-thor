
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define FTS_MAX_TOUCHES 10
#define FTS_EVENT_SIZE 8
#define SALIXP_FIFO_DEPTH 32
#define SALIXP_EVENTS_REMAINING 0x1f
#define SALIXP_OP_FIFO 0x87
#define FTS_EVENT_READY 0x03
#define FTS_EVENT_ENTER 0x13
#define FTS_EVENT_MOTION 0x23
#define FTS_EVENT_LEAVE 0x33
#define FTS_EVENT_ERROR 0xf3
#define PONG_TOUCH_DOWN 1u
#define PONG_TOUCH_MOVE 2u
#define PONG_TOUCH_UP 3u
static bool thor_salixp = true;
volatile uint32_t pong_touch_activity;
static uint32_t max_x = 14400, max_y = 32000, flip = 4;
static uint64_t mock_time = 1000;
static uint64_t mach_absolute_time(void) { mock_time += 1000; return mock_time; }
static void absolutetime_to_nanoseconds(uint64_t input, uint64_t *out) { *out = input; }
static uint8_t raw[SALIXP_FIFO_DEPTH][FTS_EVENT_SIZE];
static bool fail_first, fail_burst;
static bool fts_read_event(uint8_t *out) {
    if (fail_first) return false;
    memcpy(out, raw[0], FTS_EVENT_SIZE);
    return true;
}
static bool fts_read(uint8_t op, uint32_t address, unsigned address_bytes, uint8_t *out, uint32_t length) {
    assert(op == SALIXP_OP_FIFO && !address && !address_bytes);
    assert(length == ((uint32_t)raw[0][7] & SALIXP_EVENTS_REMAINING) * FTS_EVENT_SIZE);
    if (fail_burst) return false;
    memcpy(out, raw[1], length);
    return true;
}
static bool fts_system_reset(void) { return true; }
static bool fts_scan_on(void) { return true; }
static unsigned emitted[6], emission_count;
static void touch_post(uint32_t type, uint32_t id, uint32_t x, uint32_t y) {
    assert(id == 0 && x <= 65535 && y <= 65535 && emission_count < 6);
    emitted[emission_count++] = type;
}
static struct {
	uint32_t polls, events, touches, releases, errors, io_failures, last_x, last_y;
	uint32_t downs, unknown_events;
} seen;

static struct {
	bool down;
	uint32_t x, y;
} contact[FTS_MAX_TOUCHES];

static bool
fts_has_contact(void)
{
	for (unsigned id = 0; id < FTS_MAX_TOUCHES; id++) {
		if (contact[id].down) {
			return true;
		}
	}
	return false;
}

static void
fts_release_all(void)
{
	for (uint32_t id = 0; id < FTS_MAX_TOUCHES; id++) {
		if (contact[id].down) {
			contact[id].down = false;
			touch_post(PONG_TOUCH_UP, id, contact[id].x, contact[id].y);
		}
	}
}

/* Local to one FIFO read/dispatch. The controller reports no edge time here. */
struct salixp_poll_timing {
	uint64_t read_us;
	unsigned events;
	uint32_t down_mask;
	uint32_t paired_mask;
	uint8_t last_event_header;
	bool empty;
};

static uint64_t
fts_monotonic_us(void)
{
	uint64_t ns;
	absolutetime_to_nanoseconds(mach_absolute_time(), &ns);
	return ns / 1000;
}

static void
fts_touch(const uint8_t *e, uint8_t type, struct salixp_poll_timing *timing)
{
	static unsigned shown;
	uint32_t id = e[1] >> 4, kind = e[1] & 0xf;
	uint32_t tx = e[2] | e[3] << 8, ty = e[4] | e[5] << 8, x, y;

	if (id >= FTS_MAX_TOUCHES) {
		return;
	}
	if (type == FTS_EVENT_LEAVE) {
		if (contact[id].down) {
			contact[id].down = false;
			seen.releases++;
			touch_post(PONG_TOUCH_UP, id, contact[id].x, contact[id].y);
			if (timing) {
				const uint32_t bit = 1u << id;
				timing->paired_mask |= timing->down_mask & bit;
				timing->down_mask &= ~bit;
			}
		}
		return;
	}
	if (kind < 1 || kind > 3) {             /* 0 hover; 1 finger, 2 glove, 3 large */
		return;
	}
	if (tx >= max_x) {
		tx = max_x - 1;
	}
	if (ty >= max_y) {
		ty = max_y - 1;
	}
	if (shown < 8) {
		shown++;
		printf("fts: %s finger %u type %u raw %u, %u (of %u x %u)\n", type == FTS_EVENT_ENTER ? "enter" : "move",
		    id, kind, tx, ty, max_x, max_y);
	}
	seen.touches++;
	seen.last_x = tx;
	seen.last_y = ty;
	if (flip & 4) {
		x = tx * 65535 / (max_x - 1);
		y = ty * 65535 / (max_y - 1);
	} else {
		x = ty * 65535 / (max_y - 1);
		y = tx * 65535 / (max_x - 1);
	}
	if (flip & 1) {
		x = 65535 - x;
	}
	if (flip & 2) {
		y = 65535 - y;
	}
	pong_touch_activity++;
	if (!contact[id].down) {
		seen.downs++;
		touch_post(PONG_TOUCH_DOWN, id, x, y);
		if (timing) {
			timing->down_mask |= 1u << id;
		}
	} else if (contact[id].x != x || contact[id].y != y) {
		touch_post(PONG_TOUCH_MOVE, id, x, y);
	}
	contact[id].down = true;
	contact[id].x = x;
	contact[id].y = y;
}

static bool
fts_dispatch(const uint8_t *event, struct salixp_poll_timing *timing)
{
	static unsigned logged;
	uint8_t type = event[0];

	/* SALIXP uses low header bits for the reported contact area. */
	if (thor_salixp && (type >> 4) >= 1 && (type >> 4) <= 3) {
		type = (type & 0xf0) | 3;
	}
	seen.events++;
	switch (type) {
	case FTS_EVENT_ENTER:
	case FTS_EVENT_MOTION:
	case FTS_EVENT_LEAVE:
		fts_touch(event, type, timing);
		break;
	case FTS_EVENT_READY:
		fts_release_all();
		if (timing) {
			timing->down_mask = 0;
		}
		return fts_scan_on();
	case FTS_EVENT_ERROR:
		seen.errors++;
		if (seen.errors <= 8) {
			printf("Pong FTS: FIFO error %02x\n", event[1]);
		}
		if (event[1] == 0x01 || event[1] == 0x05) {
			fts_release_all();
			if (timing) {
				timing->down_mask = 0;
			}
			return (thor_salixp ? seen.errors <= 3 : true) && fts_system_reset() && fts_scan_on();
		}
		break;
	default:
		seen.unknown_events++;
		if (logged++ < 8) {
			printf("Pong FTS: FIFO event %02x %02x\n", event[0], event[1]);
		}
		break;
	}
	return true;
}

/* SALIXP reports the number of queued frames in the low five bits of byte 7. */
static bool
salixp_poll(struct salixp_poll_timing *timing)
{
	uint8_t events[SALIXP_FIFO_DEPTH][FTS_EVENT_SIZE];
	const uint64_t read_start_us = fts_monotonic_us();
	const bool first_read = fts_read_event(events[0]);

	timing->empty = first_read && events[0][0] == 0;
	if (!first_read || timing->empty) {
		timing->read_us = fts_monotonic_us() - read_start_us;
		return first_read;
	}
	const unsigned remaining = events[0][7] & SALIXP_EVENTS_REMAINING;
	const bool read_all = !remaining ||
	    fts_read(SALIXP_OP_FIFO, 0, 0, events[1], remaining * FTS_EVENT_SIZE);
	timing->read_us = fts_monotonic_us() - read_start_us;
	/* The first read consumed its event even if the burst failed. */
	const unsigned available = read_all ? remaining + 1 : 1;
	for (unsigned index = 0; index < available && events[index][0]; index++) {
		timing->events++;
		timing->last_event_header = events[index][0];
		if (!fts_dispatch(events[index], timing)) {
			return false;
		}
	}
	return read_all;
}


int main(void) {
    struct salixp_poll_timing timing = {0};
    assert(salixp_poll(&timing));
    assert(timing.events == 0 && !fts_has_contact());
#ifdef HEALTH_FIELDS
    assert(timing.empty && timing.last_event_header == 0);
#endif

    fail_first = true;
    timing = (struct salixp_poll_timing){0};
    assert(!salixp_poll(&timing) && !timing.events);
#ifdef HEALTH_FIELDS
    assert(!timing.empty);
#endif
    fail_first = false;

    raw[0][0] = 0x1a; raw[0][1] = 1; raw[0][2] = 50; raw[0][7] = 2;
    raw[1][0] = 0x2b; raw[1][1] = 1; raw[1][2] = 60;
    raw[2][0] = 0x3c; raw[2][1] = 1;
    timing = (struct salixp_poll_timing){0};
    assert(salixp_poll(&timing));
    assert(timing.events == 3 && timing.paired_mask == 1 && !fts_has_contact());
    assert(emission_count == 3 && emitted[0] == PONG_TOUCH_DOWN &&
           emitted[1] == PONG_TOUCH_MOVE && emitted[2] == PONG_TOUCH_UP);
#ifdef HEALTH_FIELDS
    assert(!timing.empty && timing.last_event_header == 0x3c);
#endif

    fail_burst = true;
    timing = (struct salixp_poll_timing){0};
    assert(!salixp_poll(&timing));
    assert(timing.events == 1 && fts_has_contact() && emission_count == 4);
#ifdef HEALTH_FIELDS
    assert(!timing.empty && timing.last_event_header == 0x1a);
#endif
    fail_burst = false;

    raw[0][0] = 0x33; raw[0][7] = 0;
    timing = (struct salixp_poll_timing){0};
    assert(salixp_poll(&timing));
    assert(timing.events == 1 && !fts_has_contact() && emission_count == 5);

    raw[0][0] = 0xff;
    timing = (struct salixp_poll_timing){0};
    assert(salixp_poll(&timing));
    assert(timing.events == 1 && emission_count == 5);
    assert(seen.events == 6 && seen.touches == 3 && seen.releases == 2);
#ifdef HEALTH_FIELDS
    assert(seen.unknown_events == 1 && seen.downs == 2 && timing.last_event_header == 0xff);
#endif
    for (unsigned i = 0; i < emission_count; i++) printf("%u", emitted[i]);
    putchar('\n');
}
