from pathlib import Path
import hashlib,json,re,difflib,subprocess

out=Path.cwd()
reference=out.parent/'v179-about-trace'
overlays=out/'v180-patches'
work=out/'build-tree/.cache/xnu-work'
base=reference/'build-tree/.cache/xnu-work'
relative='bsd/kern/kern_exec.c'
original=(base/relative).read_text()
replacement=original
changes={
    'THOR_ABOUT_V179_STAGE_PATH':'THOR_SETTINGS_V180_STAGE_PATH',
    'thor_about_v179_ready':'thor_settings_v180_ready',
    'thor_stage_about_v179':'thor_stage_settings_v180',
    'thor_about_v179_payload':'thor_settings_v180_payload',
    'THOR ABOUT V179:':'THOR SETTINGS V180:',
    'about_process':'settings_process',
    'about_library':'settings_library',
    'about_env_size':'settings_env_size',
}
for old,new in changes.items():
    if old not in original: raise SystemExit('Missing exec anchor '+old)
replacement=re.sub('|'.join(map(re.escape,changes)),lambda m:changes[m[0]],original)
patch=out/'0001-thor-settings-v180-exec.patch'
patch.write_text(''.join(difflib.unified_diff(original.splitlines(keepends=True),
    replacement.splitlines(keepends=True),fromfile='a/'+relative,tofile='b/'+relative)))

apply_source=(reference/'v179-patches/apply-xnu.py').read_text()
relabels={'v178-freeze-guard':reference.name,'identical to v178':'identical to v179',
          'against v178':'against v179','v179 overlay':'v180 overlay','v179 XNU overlay':'v180 XNU overlay'}
apply_source=re.sub('|'.join(map(re.escape,relabels)),lambda m:relabels[m[0]],apply_source)
compile(apply_source,str(overlays/'apply-xnu.py'),'exec')
(overlays/'apply-xnu.py').write_text(apply_source)
budget=out.parent/'v180-settings-kernel-staging/0001-thor-settings-trace-budget.patch'
if hashlib.sha256(budget.read_bytes()).hexdigest()!='3a405cfc08bed643dda09e431cd40e0a9dedcf889399c5fbd848a4f0cfd6d498':
    raise SystemExit('Unexpected diagnostic budget patch')
subprocess.run(['/opt/homebrew/bin/python3.13','-I',str(overlays/'apply-xnu.py'),'--stage',str(patch),str(budget)],check=True)
patch.unlink()
builder=out/'device/scripts/build-xnu-ipados18.sh'
source=builder.read_text()
builder_replacements={
    'THOR_ABOUT_RUNTIME':'THOR_SETTINGS_RUNTIME',
    'THOR_ABOUT_V179_STAGE_PATH':'THOR_SETTINGS_V180_STAGE_PATH',
    '/private/var/pong/libpong-about-v179.dylib':'/private/var/pong/libpong-settings-v180.dylib',
    'thor_about_v179_payload':'thor_settings_v180_payload',
    'about_runtime':'settings_runtime',
    'about_file':'settings_file',
    'About diagnostic':'Settings diagnostic',
}
for old in builder_replacements:
    if old not in source: raise SystemExit('Missing generator anchor '+old)
source=re.sub('|'.join(map(re.escape,builder_replacements)),lambda m:builder_replacements[m[0]],source)
anchor='python3 "$ROOT/../v179-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"\nBOOT_PROGRESS='
if source.count(anchor)!=1: raise SystemExit('Missing builder overlay anchor')
source=source.replace(anchor,
    'python3 "$ROOT/../v179-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"\n'
    'python3 "$ROOT/../v180-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"\nBOOT_PROGRESS=')
builder.write_text(source)
subprocess.run(['/bin/bash','-n',str(builder)],check=True)
print('Staged v180 replacement helper injection and generated payload macro')
