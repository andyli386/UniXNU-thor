from pathlib import Path
import difflib
import hashlib
import subprocess

out = Path.cwd()
reference = out.parent / 'v178-freeze-guard'
overlays = out / 'v179-patches'
stage_path = '/private/var/pong/libpong-about-v179.dylib'
py = '/opt/homebrew/bin/python3.13'

def apply_one(source, old, new):
    if source.count(old) != 1:
        raise SystemExit(f'Expected exactly one integration anchor: {old!r}')
    return source.replace(old, new)

def update(path, edits):
    source = path.read_text()
    for before, after in edits:
        source = apply_one(source, before, after)
    if path.suffix == '.py':
        compile(source, str(path), 'exec')
    path.write_text(source)

base = reference / 'build-tree/.cache/xnu-work/bsd/kern/kern_exec.c'
original = base.read_text()
modified = apply_one(original, '#ifdef THOR_UI_RUNTIME_PAYLOAD\n/* Keep the existing adapter untouched.', '''#ifdef THOR_ABOUT_V179_STAGE_PATH
static unsigned thor_about_v179_ready;

static void
thor_stage_about_v179(proc_t p)
{
	int error = thor_stage_data_payload(p, "/private/var/pong", THOR_ABOUT_V179_STAGE_PATH,
	    thor_about_v179_payload, sizeof(thor_about_v179_payload), false);
	if (error) {
		printf("THOR ABOUT V179: stage failed error=%d\\n", error);
		return;
	}
	__atomic_store_n(&thor_about_v179_ready, 1, __ATOMIC_RELEASE);
	printf("THOR ABOUT V179: staged %s bytes=%zu\\n", THOR_ABOUT_V179_STAGE_PATH,
	    sizeof(thor_about_v179_payload));
}
#endif

#ifdef THOR_UI_RUNTIME_PAYLOAD
/* Keep the existing adapter untouched.''')
modified = apply_one(modified, '#endif\n\treturn any;\n}\n#endif\n\n__attribute__((noinline))\nstatic int\nexec_extract_strings', '''#endif
#ifdef THOR_ABOUT_V179_STAGE_PATH
	static const char about_process[] = "Preferences";
	static const char about_library[] = THOR_ABOUT_V179_STAGE_PATH;
	const size_t about_env_size = used + 1 + sizeof(about_library);
	if (any && about_env_size <= size &&
	    imgp->ip_argspace >= about_env_size + 2 * sizeof(uint64_t) &&
	    imgp->ip_strspace >= about_env_size + 2 * sizeof(uint64_t) &&
	    __atomic_load_n(&thor_about_v179_ready, __ATOMIC_ACQUIRE) &&
	    imgp->ip_ndp->ni_cnd.cn_namelen == sizeof(about_process) - 1 &&
	    !memcmp(name, about_process, sizeof(about_process) - 1)) {
		char path[128];
		int path_length = sizeof(path);
		if (imgp->ip_vp && vn_getpath(imgp->ip_vp, path, &path_length) == 0 &&
		    !strcmp(path, "/Applications/Preferences.app/Preferences")) {
			env[used++] = ':';
			memcpy(env + used, about_library, sizeof(about_library));
			printf("THOR ABOUT V179: Preferences diagnostic armed\\n");
		}
	}
#endif
	return any;
}
#endif

__attribute__((noinline))
static int
exec_extract_strings''')
modified = apply_one(modified,
    '\t\tthor_stage_ui_runtime(p, installer_ready);\n#ifdef THOR_CONSOLE_V172_STAGE_PATH',
    '\t\tthor_stage_ui_runtime(p, installer_ready);\n#ifdef THOR_ABOUT_V179_STAGE_PATH\n'
    '\t\tthor_stage_about_v179(p);\n#endif\n#ifdef THOR_CONSOLE_V172_STAGE_PATH')
relative = 'bsd/kern/kern_exec.c'
patch_file = out / 'v179-about-exec.patch'
patch_file.write_text(''.join(difflib.unified_diff(original.splitlines(keepends=True),
    modified.splitlines(keepends=True), fromfile='a/' + relative, tofile='b/' + relative)))
prior_apply = (reference / 'v178-patches/apply-xnu.py').read_text()
import re
changes = {'v177-frame-aoss': reference.name,
           'identical to v177': 'identical to v178', 'against v177': 'against v178',
           'v178 overlay': 'v179 overlay', 'v178 XNU overlay': 'v179 XNU overlay'}
apply_program = re.sub('|'.join(map(re.escape, changes)), lambda m: changes[m[0]], prior_apply)
compile(apply_program, str(overlays / 'apply-xnu.py'), 'exec')
(overlays / 'apply-xnu.py').write_text(apply_program)
budget = out.parent / 'v179-about-kernel-staging/0001-thor-about-diagnostic-budget.patch'
if hashlib.sha256(budget.read_bytes()).hexdigest() != 'afd2fc062eca51a29a47bd6e297e5b7df7b7c1d698883b46143806ba11ab158b':
    raise SystemExit('Unexpected About budget patch')
subprocess.run([py, '-I', str(overlays / 'apply-xnu.py'), '--stage', str(patch_file), str(budget)], check=True)
patch_file.unlink()

update(out / 'device/scripts/build-xnu-ipados18.sh', [
    ("""    text += c_array('thor_ui_runtime_payload', payload)
if installer:""", """    text += c_array('thor_ui_runtime_payload', payload)
about_runtime = os.environ.get('THOR_ABOUT_RUNTIME')
if about_runtime:
    if not source:
        raise ValueError('Thor About diagnostic requires the base UI adapter')
    with Path(about_runtime).open('rb') as about_file:
        payload = about_file.read(128 * 1024 + 1)
    if not 32 <= len(payload) <= 128 * 1024:
        raise ValueError('Expected a bounded arm64 About diagnostic dylib')
    magic, cpu, _, file_type = struct.unpack_from('<IIII', payload)
    if (magic, cpu, file_type) != (0xfeedfacf, 0x0100000c, 6):
        raise ValueError('About diagnostic requires a thin arm64 MH_DYLIB')
    text += '#define THOR_ABOUT_V179_STAGE_PATH "ABOUT_PATH_LITERAL"\\n'
    text += c_array('thor_about_v179_payload', payload)
if installer:""".replace('ABOUT_PATH_LITERAL', stage_path)),
    ("""  python3 "$ROOT/../v178-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"
fi
BOOT_PROGRESS=""", """  python3 "$ROOT/../v178-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"
fi
python3 "$ROOT/../v179-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"
BOOT_PROGRESS="""),
])
update(out / 'build-kernel.sh', [
    ('runtime="$out/runtime/libpong-ui.dylib"\n', 'runtime="$out/runtime/libpong-ui.dylib"\n'
     'export THOR_ABOUT_RUNTIME="$out/runtime/libpong-about-v179.dylib"\n'),
    ('for file in "$THOR_APP_INSTALLER" "$runtime" "$bridge"; do',
     'for file in "$THOR_APP_INSTALLER" "$runtime" "$bridge" "$THOR_ABOUT_RUNTIME"; do'),
])
update(out / 'verify-v179-kernel.py', [
    ("""    (out / 'runtime/libpong-ui.dylib').read_bytes(),
""", """    (out / 'runtime/libpong-ui.dylib').read_bytes(),
    (out / 'runtime/libpong-about-v179.dylib').read_bytes(),
    b'ABOUT_PATH_LITERAL',
    b'THOR ABOUT V179: Preferences diagnostic armed',
    b'Pong Settings: About ',
""".replace('ABOUT_PATH_LITERAL', stage_path)),
])
for file in ('device/scripts/build-xnu-ipados18.sh', 'build-kernel.sh'):
    subprocess.run(['/bin/bash', '-n', str(out / file)], check=True)
print('Staged and verified v179 XNU patches and payload integration.')
