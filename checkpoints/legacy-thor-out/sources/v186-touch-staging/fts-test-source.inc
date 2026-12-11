#define SALIXP_OP_FIFO 0x87
#define SALIXP_OP_SCAN_MODE     0xa0
#define SALIXP_FIFO_DEPTH       32
#define SALIXP_EVENTS_REMAINING 0x1f
#define FTS_EVENT_SIZE          8
#define FTS_EVENT_READY         0x03
#define FTS_EVENT_ENTER         0x13
#define FTS_EVENT_MOTION        0x23
#define FTS_EVENT_LEAVE         0x33
#define FTS_EVENT_ERROR         0xf3
#define SALIXP_TOUCH_TYPE_HOVER  5
#define SALIXP_EVENT_STATUS     0x43
#define SALIXP_STATUS_ECHO      0x01
#define SALIXP_ERROR_WATCHDOG   0x06
#define SALIXP_ERROR_ESD        0xf0
#define FTS_MAX_TOUCHES         10
static struct {
	uint32_t polls, events, touches, releases, errors, io_failures, last_x, last_y;
	uint32_t downs, unknown_events;
} seen;

static struct {
	bool down;
	uint32_t x, y;
} contact[FTS_MAX_TOUCHES];

/* SALIXP FIFO entries have no hardware timestamps. Track when the AP observed
 * each slot so long presses can be compared with the queued HID edges. */
struct salixp_contact_trace {
	uint64_t down_us, last_us, max_gap_us;
	uint32_t first_poll, first_empty, reports, enters, kinds;
};
static struct salixp_contact_trace salixp_trace[FTS_MAX_TOUCHES];
static uint32_t salixp_empty_reads;
static uint64_t salixp_scan_echo_us, salixp_status_us;
static uint8_t salixp_status, salixp_status_detail;
static unsigned salixp_fault_attempts;
static bool salixp_fault_limit_reported;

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

/*
 * boot-arg touch_flip: bit 0 mirrors the screen's x, bit 1 its y, bit 2 keeps the controller's axes unswapped.
 * The controller reports 0..19139 across the 1914-pixel side and 0..21599 along the 2160-pixel side, while the
 * framebuffer is 2160 x 1916, so by default the axes are swapped. Measured on t3 (taps on the top-left and
 * bottom-right corners of the upright home screen: raw 18345,485 and 675,20565) the screen's y also runs against
 * the controller's x, hence the default 2.
 */
static uint32_t flip = 2;

/* Every touch report sent up, real or synthetic: the GPU governor's touch boost (PongAdrenoPlatform.cpp) watches it. */
volatile uint32_t pong_touch_activity;

static void
fts_release_all(void)
{
	for (uint32_t id = 0; id < FTS_MAX_TOUCHES; id++) {
		if (contact[id].down) {
			contact[id].down = false;
			if (thor_salixp) {
				seen.releases++;
			}
			touch_post(PONG_TOUCH_UP, id, contact[id].x, contact[id].y);
		}
	}
}

/* Local to one FIFO read/dispatch. The controller reports no edge time here. */
struct salixp_poll_timing {
	uint64_t read_us, observed_us;
	unsigned events;
	uint32_t down_mask;
	uint32_t paired_mask;
	uint8_t last_event_header;
	bool empty;
	bool discard_batch;
	bool scan_sent_during_batch;
};

static void
salixp_contact_report(uint32_t id, uint8_t type, uint8_t kind, uint64_t now_us, bool ending)
{
	struct salixp_contact_trace *trace = &salixp_trace[id];
	if (!contact[id].down) {
		if (ending || kind < 1 || kind > 3) {
			return;
		}
		*trace = (struct salixp_contact_trace){
			.down_us = now_us, .last_us = now_us,
			.first_poll = seen.polls, .first_empty = salixp_empty_reads
		};
	}
	const uint64_t gap_us = now_us - trace->last_us;
	if (gap_us > trace->max_gap_us) {
		trace->max_gap_us = gap_us;
	}
	trace->reports++;
	trace->enters += type == FTS_EVENT_ENTER;
	trace->kinds |= 1u << kind;
	if (ending && (kind == SALIXP_TOUCH_TYPE_HOVER || now_us - trace->down_us >= 300000)) {
		printf("Pong FTS CONTACT V184: slot=%u down_us=%llu prior_us=%llu end_us=%llu "
		    "max_gap_us=%llu reports=%u enters=%u kinds=%#x event=%#x end_kind=%u polls=%u empty=%u\n",
		    id, trace->down_us, trace->last_us, now_us, trace->max_gap_us, trace->reports,
		    trace->enters, trace->kinds, type, kind, seen.polls - trace->first_poll,
		    salixp_empty_reads - trace->first_empty);
	}
	trace->last_us = now_us;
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
	/* A SALIXP hover stays in range but no longer touches the glass. The
	 * virtual touchscreen only exposes contacts, so end a held slot once. */
	const bool ends_contact = type == FTS_EVENT_LEAVE ||
	    (thor_salixp && kind == SALIXP_TOUCH_TYPE_HOVER);
	if (ends_contact) {
		if (contact[id].down) {
			seen.releases++;
			touch_post(PONG_TOUCH_UP, id, contact[id].x, contact[id].y);
			if (thor_salixp && timing) {
				salixp_contact_report(id, type, kind, timing->observed_us, true);
			}
			contact[id].down = false;
			if (timing) {
				const uint32_t bit = 1u << id;
				timing->paired_mask |= timing->down_mask & bit;
				timing->down_mask &= ~bit;
			}
		}
		return;
	}
	if (thor_salixp && timing) {
		salixp_contact_report(id, type, kind, timing->observed_us, false);
	}
	if (kind < 1 || kind > 3) {             /* retain the supported contact types */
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
		if (thor_salixp) {
			/* A real new contact establishes that scanning resumed. */
			salixp_fault_attempts = 0;
			salixp_fault_limit_reported = false;
		}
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
	if (thor_salixp && type == SALIXP_EVENT_STATUS) {
		salixp_status = event[1];
		salixp_status_detail = event[2];
		if (timing) {
			salixp_status_us = timing->observed_us;
		}
		/* The controller echoes the command bytes after the status subtype. */
		if (event[1] == SALIXP_STATUS_ECHO && event[2] == SALIXP_OP_SCAN_MODE &&
		    event[3] == 0 && event[4] == 1 && timing && !timing->scan_sent_during_batch) {
			salixp_scan_echo_us = timing->observed_us;
		}
		return true;
	}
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
		if (thor_salixp) {
			salixp_scan_echo_us = 0;
			/* Every event in this burst was read before the new scan command.
			 * Later contacts still count, but its echo must come in a new read. */
			if (timing) {
				timing->scan_sent_during_batch = true;
			}
		}
		return fts_scan_on();
	case FTS_EVENT_ERROR:
		seen.errors++;
		if (seen.errors <= 8) {
			printf("Pong FTS: FIFO error %02x\n", event[1]);
		}
		if (thor_salixp) {
			/* FTm5 SALIXP and FST2 use different error subtypes. Only a
			 * reported watchdog/ESD fault authorizes a SALIXP reset. */
			if (event[1] != SALIXP_ERROR_WATCHDOG && event[1] != SALIXP_ERROR_ESD) {
				break;
			}
			fts_release_all();
			salixp_scan_echo_us = 0;
			if (timing) {
				timing->down_mask = 0;
				timing->discard_batch = true;
			}
			/* Use the dedicated reset pin. The shared regulator votes
			 * cannot be dropped to replicate the vendor ESD power cycle. */
			while (salixp_fault_attempts < 3) {
				++salixp_fault_attempts;
				const bool ready = fts_system_reset();
				const bool sent = ready && fts_scan_on();
				printf("Pong FTS RECOVERY V186: fault=%#x attempt=%u reset_ready=%u scan_sent=%u\n",
				    event[1], salixp_fault_attempts, ready, sent);
				if (sent) {
					return true;
				}
			}
			if (!salixp_fault_limit_reported) {
				salixp_fault_limit_reported = true;
				printf("Pong FTS RECOVERY V186: fault=%#x reset budget exhausted; polling continues\n",
				    event[1]);
			}
			return true;
		}
		if (event[1] == 0x01 || event[1] == 0x05) {
			fts_release_all();
			if (timing) {
				timing->down_mask = 0;
			}
			return fts_system_reset() && fts_scan_on();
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
	salixp_empty_reads += timing->empty;
	if (!first_read || timing->empty) {
		timing->read_us = fts_monotonic_us() - read_start_us;
		return first_read;
	}
	const unsigned remaining = events[0][7] & SALIXP_EVENTS_REMAINING;
	const bool read_all = !remaining ||
	    fts_read(SALIXP_OP_FIFO, 0, 0, events[1], remaining * FTS_EVENT_SIZE);
	timing->observed_us = fts_monotonic_us();
	timing->read_us = timing->observed_us - read_start_us;
	/* The first read consumed its event even if the burst failed. */
	const unsigned available = read_all ? remaining + 1 : 1;
	for (unsigned index = 0; index < available && events[index][0]; index++) {
		timing->events++;
		timing->last_event_header = events[index][0];
		if (!fts_dispatch(events[index], timing)) {
			return false;
		}
		/* Further entries in this SPI burst are from before recovery. */
		if (timing->discard_batch) {
			break;
		}
	}
	return read_all;
}


static const char *run_probe(uint16_t *result) {
const bool irq_low = !gpio_get(PIN_INT);
				uint16_t chip_id = 0;
				const char *chip_probe = "busy";
				if (!irq_low && !fts_has_contact()) {
					if (!salixp_identify(&chip_id)) {
						chip_probe = "io-error";
					} else {
						chip_probe = chip_id == SALIXP_CHIP_ID ? "match" : "mismatch";
					}
				}
*result = chip_id; return chip_probe;
}
