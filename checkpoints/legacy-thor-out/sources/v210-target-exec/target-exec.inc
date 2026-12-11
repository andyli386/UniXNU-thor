#ifdef THOR_CONSOLE_V172_STAGE_PATH
/*
 * This marks a cold executable entering the Mach-O loader, before dyld or a
 * foreground update. It does not imply a successful exec or scene activation.
 */
static void
thor_note_target_exec(struct image_params *imgp, proc_t p)
{
	static const struct {
		const char *name;
		size_t name_length;
		const char *suffix;
	} apps[] = {
		{ "Music", sizeof("Music") - 1, "/Music.app/Music" },
		{ "Podcasts", sizeof("Podcasts") - 1, "/Podcasts.app/Podcasts" },
		{ "MobileTimer", sizeof("MobileTimer") - 1, "/MobileTimer.app/MobileTimer" },
	};
	static const char parent[] = "/private/var/containers/Bundle/Application/";
	if (!imgp->ip_ndp || !imgp->ip_vp) {
		return;
	}
	const struct componentname *cn = &imgp->ip_ndp->ni_cnd;
	for (unsigned i = 0; i < sizeof(apps) / sizeof(apps[0]); i++) {
		if (cn->cn_namelen != (int)apps[i].name_length ||
		    memcmp(cn->cn_nameptr, apps[i].name, apps[i].name_length)) {
			continue;
		}
		char path[160];
		int length = sizeof(path);
		if (vn_getpath(imgp->ip_vp, path, &length) ||
		    strncmp(path, parent, sizeof(parent) - 1)) {
			return;
		}
		const char *container = path + sizeof(parent) - 1;
		for (unsigned j = 0; j < 36; j++) {
			const char ch = container[j];
			const bool hyphen = j == 8 || j == 13 || j == 18 || j == 23;
			if (hyphen ? ch != '-' : !((ch >= '0' && ch <= '9') ||
			    (ch >= 'A' && ch <= 'F') || (ch >= 'a' && ch <= 'f'))) {
				return;
			}
		}
		if (!strcmp(container + 36, apps[i].suffix)) {
			uint64_t ns;
			absolutetime_to_nanoseconds(mach_absolute_time(), &ns);
			printf("THOR TARGET EXEC V210: at_us=%llu pid=%d name=%s\n",
			    (unsigned long long)(ns / 1000), proc_getpid(p), apps[i].name);
		}
		return;
	}
}
#endif
