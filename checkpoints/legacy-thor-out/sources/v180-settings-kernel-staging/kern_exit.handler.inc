/* Give the Metal test a bounded number of records in PongConsole per boot. */
static unsigned pong_settings_receipt_count;
static unsigned pong_settings_about_receipt_count;
static unsigned pong_settings_trace_receipt_count;
static unsigned pong_settings_trace_stall_receipt_count;
static unsigned pong_desktop_receipt_count;
static unsigned pong_touch_receipt_count;
static unsigned pong_touch_edge_receipt_count;
static unsigned pong_touch_slow_receipt_count;
static unsigned pong_desktop_handoff_count;

static bool
pong_metal_receipt_reserve(unsigned *counter, unsigned limit)
{
	unsigned count = __atomic_load_n(counter, __ATOMIC_RELAXED);
	while (count < limit) {
		if (__atomic_compare_exchange_n(counter, &count,
		    count + 1, false, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
			return true;
		}
	}
	return false;
}

/* A write-only, small diagnostic endpoint for the Settings adapter. No
 * process can read kernel memory or choose a physical address through it.
 * Resolve its MIB once in userspace before installing fatal signal handlers.
 */
static int
pong_diagnostic_sysctl SYSCTL_HANDLER_ARGS
{
	char text[1024], line[1152];
	proc_t process = current_proc();
	if (!process) return EPERM;
	bool settings = strcmp(process->p_comm, "Preferences") == 0;
	bool desktop = strcmp(process->p_comm, "backboardd") == 0;
	bool renderer = desktop || strcmp(process->p_comm, "SpringBoard") == 0;
	if (!settings && !renderer) return EPERM;
	if (!req->newptr || !req->newlen || req->newlen >= sizeof(text)) return EINVAL;
	int error = SYSCTL_IN(req, text, req->newlen);
	if (error) return error;
	text[req->newlen] = 0;

#if XNU_PONG_ADRENO_PLATFORM
	/* This fixed-size cue is accepted only through the existing SpringBoard endpoint. */
	static unsigned switcher_status_count;
	static const char switcher_status[] = "Pong Switcher: timing armed drag=";
	if (!strcmp(process->p_comm, "SpringBoard") &&
	    (!strcmp(text, "Pong Switcher: timing unavailable") ||
	    !strncmp(text, switcher_status, sizeof(switcher_status) - 1)) &&
	    pong_metal_receipt_reserve(&switcher_status_count, 2)) {
		printf("PONG SWITCHER STATUS: %s\n", text);
	}
	static const char switcher_prefix[] = "Pong Switcher: ";
	const size_t prefix_size = sizeof(switcher_prefix) - 1;
	if (!strcmp(process->p_comm, "SpringBoard") && req->newlen == prefix_size + 18 &&
	    !memcmp(text, switcher_prefix, prefix_size) &&
	    (text[prefix_size] == 'P' || text[prefix_size] == 'K') &&
	    text[prefix_size + 1] == ' ') {
		uint64_t timestamp = 0;
		for (size_t i = prefix_size + 2; i < req->newlen; ++i) {
			const char digit = text[i];
			if (!((digit >= '0' && digit <= '9') || (digit >= 'a' && digit <= 'f'))) {
				return EINVAL;
			}
			timestamp = (timestamp << 4) | (uint64_t)(digit <= '9' ?
			    digit - '0' : digit - 'a' + 10);
		}
		extern int thor_switcher_trace_arm(unsigned, uint64_t);
		return thor_switcher_trace_arm(text[prefix_size] == 'P' ? 1 : 2, timestamp);
	}
#endif
	int length = snprintf(line, sizeof(line), "%s[%d]: %s\n",
	    settings ? "PONG SETTINGS" : "PONG GPU", proc_getpid(process), text);
	if (length > 0) pong_ramoops_diagnostic_write(line,
	    length < (int)sizeof(line) ? length : (int)sizeof(line)-1);

	/* Keep late desktop handoff failures independent of startup telemetry. */
	bool handoff = desktop &&
	    strncmp(text, "Pong Metal: handoff ", sizeof("Pong Metal: handoff ") - 1) == 0;
	/* Keep each client in its own bounded console budget. */
	unsigned metal = 0, scanout = 0;
	const bool settings_timing = settings &&
	    strncmp(text, "Pong Settings: ", sizeof("Pong Settings: ") - 1) == 0;
	static const char about_prefix[] = "Pong Settings: About ";
	const bool settings_about = settings_timing &&
	    strncmp(text, about_prefix, sizeof(about_prefix) - 1) == 0;
	static const char trace_prefix[] = "Pong Settings: Trace ";
	const bool settings_trace = settings_timing &&
	    strncmp(text, trace_prefix, sizeof(trace_prefix) - 1) == 0;
	const bool settings_trace_stall = settings_trace &&
	    (!strncmp(text, "Pong Settings: Trace timeout ", sizeof("Pong Settings: Trace timeout ") - 1) ||
	    !strncmp(text, "Pong Settings: Trace stack ", sizeof("Pong Settings: Trace stack ") - 1));
	unsigned *settings_counter = settings_trace_stall ? &pong_settings_trace_stall_receipt_count :
	    settings_trace ? &pong_settings_trace_receipt_count :
	    settings_about ? &pong_settings_about_receipt_count : &pong_settings_receipt_count;
	const bool metal_timing =
	    strncmp(text, "Pong Metal: ", sizeof("Pong Metal: ") - 1) == 0 &&
	    PE_parse_boot_argn("pong_metal", &metal, sizeof(metal)) && metal == 1 &&
	    (settings || (desktop && PE_parse_boot_argn("pong_gpu_scanout", &scanout, sizeof(scanout)) &&
	    scanout == 1));
	const bool touch_timing = desktop &&
	    strncmp(text, "Pong Touch: ", sizeof("Pong Touch: ") - 1) == 0;
	unsigned *touch_counter = &pong_touch_receipt_count;
	if (touch_timing) {
		if (!strncmp(text, "Pong Touch: edge ", sizeof("Pong Touch: edge ") - 1)) {
			touch_counter = &pong_touch_edge_receipt_count;
		} else if (!strncmp(text, "Pong Touch: slow ", sizeof("Pong Touch: slow ") - 1) ||
		    !strncmp(text, "Pong Touch: refused ", sizeof("Pong Touch: refused ") - 1)) {
			touch_counter = &pong_touch_slow_receipt_count;
		}
	}
	if (req->newlen < 256 && (settings_timing || metal_timing || touch_timing) &&
	    pong_metal_receipt_reserve(touch_timing ? touch_counter :
	        settings ? settings_counter :
	        (handoff ? &pong_desktop_handoff_count : &pong_desktop_receipt_count),
	        touch_counter == &pong_touch_edge_receipt_count ? 2048 :
	        (settings_trace ? 256 : settings_about ? 128 : 48))) {
		size_t end = strnlen(text, req->newlen);
		if (end && text[end - 1] == '\n') {
			end--;
		}
		for (size_t i = 0; i < end; i++) {
			uint8_t value = (uint8_t)text[i];
			if (value < 0x20 || value > 0x7e) {
				text[i] = '?';
			}
		}
		text[end] = 0;
		printf("%s[%d]: %s\n", touch_timing ? "PONG INPUT" :
	        settings ? "PONG SETTINGS" : "PONG GPU", proc_getpid(process), text);
	}
	return 0;
}
SYSCTL_PROC(_kern, OID_AUTO, pong_diagnostic,
    CTLTYPE_STRING | CTLFLAG_WR | CTLFLAG_ANYBODY | CTLFLAG_LOCKED,
    0, 0, pong_diagnostic_sysctl, "A", "Pong Settings and renderer failure record");
