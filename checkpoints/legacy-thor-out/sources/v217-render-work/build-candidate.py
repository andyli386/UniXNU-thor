from pathlib import Path
from difflib import unified_diff
base=Path('../v216-unified/build-tree/.cache/xnu-work/bsd/kern/kern_exec.c').read_text()
lo=base.index('static int\nthor_backboard_display_exec(')
hi=base.index('\n#endif',lo)
f=base[lo:hi]
def sub(old,new):
    global f
    assert f.count(old)==1, old
    f=f.replace(old,new)
sub('const char *end = imgp->ip_strendp;', '''bool existing_async_policy = false;
	const char *end = imgp->ip_strendp;''')
sub('if (length >= key_length &&', '''if (length >= sizeof(software_key) - 1 &&
		    !memcmp(entry, software_key, sizeof(software_key) - 1)) {
			existing_async_policy = true;
		}
		if (length >= key_length &&''')
sub('printf("THOR METAL POOL: first backboardd exec given trial lookup path\\n");', '''printf("THOR METAL POOL: first backboardd exec given trial lookup path\\n");
			/* QuartzCore reads its server-side LayerHost option at startup.
			 * Preserve an explicit policy, custom path, or stock respawn. */
			if (!existing_async_policy &&
			    imgp->ip_argspace >= sizeof(software_env) + 2 * pointer_size &&
			    imgp->ip_strspace >= sizeof(software_env)) {
				error = exec_add_user_string(imgp, CAST_USER_ADDR_T(software_env),
				    UIO_SYSSPACE, TRUE);
				if (!error) {
					imgp->ip_argspace -= pointer_size;
					imgp->ip_envc++;
					printf("THOR LAYERHOST V217: hardware backboardd CA_DISABLE_ASYNCHRONOUS=1 at exec\\n");
				}
			}''')
candidate=base[:lo]+f+base[hi:]
Path('v217-hardware-layerhost.patch').write_text(''.join(unified_diff(base.splitlines(True),candidate.splitlines(True),fromfile='a/build-tree/.cache/xnu-work/bsd/kern/kern_exec.c',tofile='b/build-tree/.cache/xnu-work/bsd/kern/kern_exec.c')))
Path('test-exec-function.inc').write_text(f+'\n')
