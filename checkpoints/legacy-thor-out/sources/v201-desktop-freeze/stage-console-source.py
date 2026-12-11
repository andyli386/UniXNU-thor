"""Generate the bounded v201 console change against the prepared XNU source."""
from pathlib import Path
import difflib
import hashlib

out=Path(__file__).resolve().parent
base=out.parent/'v200-turnip-ab-candidate/used-object-tree/.cache/xnu-work/bsd/kern/kern_exec.c'
raw=base.read_bytes()
if hashlib.sha256(raw).hexdigest()!='ff122275a9f26d2b7fdd280b0aa24e0731f269c8dec261734ccc97c679450cdc':
    raise SystemExit('unexpected prepared XNU source')
source=raw.decode()
start=source.index('#ifdef THOR_CONSOLE_V172_STAGE_PATH\n\tstatic const char target[]')
stop=source.index('#endif',start)+len('#endif')
new='''#ifdef THOR_CONSOLE_V172_STAGE_PATH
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
				printf("THOR CONSOLE V201: %s diagnostic armed\\n", targets[i].name);
			}
			break;
		}
	}
#endif'''
source=source[:start]+new+source[stop:]
stage_old='''	int error = thor_stage_data_payload(p, "/private/var/pong", THOR_CONSOLE_V172_STAGE_PATH,
	    thor_console_v172_payload, sizeof(thor_console_v172_payload), false);'''
stage_new='''	int error = ENOTSUP;
#ifdef THOR_APP_INSTALLER_PAYLOAD
	vfs_context_t context = vfs_context_current();
	vnode_t data = NULLVP, directory = NULLVP;
	error = vnode_lookup("/private/var", VNODE_LOOKUP_NOFOLLOW_ANY, &data, context);
	if (!error) error = thor_stage_check_directory(data, 0, 0, 0);
	if (!error) {
		error = thor_stage_ensure_directory(data, "thor-console-v201", 0, 0, 0755, &directory);
	}
	if (directory) vnode_put(directory);
	if (data) vnode_put(data);
	if (!error) {
		error = thor_stage_data_payload(p, "/private/var/thor-console-v201", THOR_CONSOLE_V172_STAGE_PATH,
		    thor_console_v172_payload, sizeof(thor_console_v172_payload), true);
	}
#endif'''
assert source.count(stage_old)==1
source=source.replace(stage_old,stage_new)
source=source.replace('THOR CONSOLE V172: staged %s','THOR CONSOLE V201: staged %s').replace('THOR CONSOLE V172: stage failed error=%d','THOR CONSOLE V201: stage failed error=%d')
(out/'console-targets-test.inc').write_text(new)
relative='bsd/kern/kern_exec.c'
delta=''.join(difflib.unified_diff(raw.decode().splitlines(True),source.splitlines(True),'a/'+relative,'b/'+relative))
(out/'0002-scope-console-to-ui-diagnostics.patch').write_text(delta)
print(hashlib.sha256(source.encode()).hexdigest())
