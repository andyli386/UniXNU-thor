#ifdef THOR_CONSOLE_V172_STAGE_PATH
	/* Each process already has the signed UI adapter. Append the matching
	 * diagnostic once, after its signed payload has been staged on Data. */
	static const struct {
		const char *name;
		size_t length;
		const char *path;
	} targets[] = {
		{ "runningboardd", sizeof("runningboardd") - 1, "/usr/libexec/runningboardd" },
		{ "backboardd", sizeof("backboardd") - 1, "/usr/libexec/backboardd" },
		{ "SpringBoard", sizeof("SpringBoard") - 1, "/System/Library/CoreServices/SpringBoard.app/SpringBoard" },
	};
	static const char library[] = THOR_CONSOLE_V172_STAGE_PATH;
	const size_t console_size = used + 1 + sizeof(library);
	if (any && console_size <= size && imgp->ip_vp &&
	    imgp->ip_argspace >= console_size + 2 * sizeof(uint64_t) &&
	    imgp->ip_strspace >= console_size + 2 * sizeof(uint64_t) &&
	    __atomic_load_n(&thor_console_v172_ready, __ATOMIC_ACQUIRE)) {
		for (unsigned i = 0; i < sizeof(targets) / sizeof(targets[0]); ++i) {
			if (imgp->ip_ndp->ni_cnd.cn_namelen != targets[i].length ||
			    memcmp(name, targets[i].name, targets[i].length)) continue;
			char path[128];
			int path_length = sizeof(path);
			const unsigned bit = 1U << i;
			if (vn_getpath(imgp->ip_vp, path, &path_length) == 0 &&
			    !strcmp(path, targets[i].path) &&
			    !(__atomic_fetch_or(&thor_console_v172_tried, bit, __ATOMIC_ACQ_REL) & bit)) {
				env[used++] = ':';
				memcpy(env + used, library, sizeof(library));
				used += sizeof(library) - 1;
				printf("THOR CONSOLE V201: %s diagnostic armed\n", targets[i].name);
			}
			break;
		}
	}
#endif