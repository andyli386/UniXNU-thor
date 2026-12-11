from pathlib import Path
import hashlib, os, re, shutil, subprocess
out=Path('/__THOR_ARCHIVE__/THOR_OUT')
review=out/'v180-integration-review'
base=out/'v179-about-trace/build-tree/.cache/xnu-work'
current=out/'v180-storage-trace'
shadow=review/'source'
shadow.mkdir()
subprocess.run(['git','init','-q',str(shadow)],check=True)
relative='bsd/kern/kern_exec.c'
p=shadow/relative
p.parent.mkdir(parents=True)
shutil.copy2(base/relative,p)
patch=current/'v180-patches/0001-thor-settings-v180-exec.patch'
subprocess.run(['git','-C',str(shadow),'apply','--check',str(patch)],check=True)
subprocess.run(['git','-C',str(shadow),'apply',str(patch)],check=True)
s=p.read_text()
a=s.index('static bool\nexec_inject_env(')
b=s.index('\n}\n#endif',a)+2
body=s[a:b]
old=(out/'v179-injection-review/review-inject.c').read_text()
x=old.index('static bool\nexec_inject_env(')
y=old.index('\nint main(void)',x)
fixture=old[:x]+body+old[y:]
fixture=fixture.replace('THOR_ABOUT_V179_STAGE_PATH','THOR_SETTINGS_V180_STAGE_PATH').replace('libpong-about-v179.dylib','libpong-settings-v180.dylib').replace('thor_about_v179_ready','thor_settings_v180_ready')
(test:=review/'review-inject.c').write_text(fixture)
subprocess.run(['clang','-std=c17','-O2','-Wall','-Wextra','-Werror',str(test),'-o',str(review/'review-inject')],check=True)
with (review/'review-inject.log').open('w') as log:
    subprocess.run([str(review/'review-inject')],stdout=log,stderr=subprocess.STDOUT,check=True)
script=(current/'device/scripts/build-xnu-ipados18.sh').read_text()
code=script.split("python3 - <<'PY_THOR_PAYLOADS'\n",1)[1].split('\nPY_THOR_PAYLOADS',1)[0]
work=review/'payload-test'
(work/'.cache/xnu-work/bsd/kern').mkdir(parents=True)
env=os.environ.copy()
env.update(THOR_UI_RUNTIME=str(current/'runtime/libpong-ui.dylib'),THOR_UI_RUNTIME_TAG=(current/'runtime/ui-tag.txt').read_text().strip(),THOR_SETTINGS_RUNTIME=str(out/'v179-about-runtime/runtime/libpong-about-v179.dylib'))
for key in ('THOR_APP_INSTALLER','THOR_PERSONA_LAUNCHD','THOR_PERSONA_LAUNCHD_SOURCE','THOR_ABOUT_RUNTIME'):
    env.pop(key,None)
subprocess.run(['/opt/homebrew/bin/python3.13','-I','-c',code],cwd=work,env=env,check=True)
header=(work/'.cache/xnu-work/bsd/kern/thor_ui_runtime_payload.h').read_text()
macro='#define THOR_SETTINGS_V180_STAGE_PATH "/private/var/pong/libpong-settings-v180.dylib"'
assert header.count(macro)==1
assert 'THOR_ABOUT_V179' not in header
raw=re.search(r'static const unsigned char thor_settings_v180_payload\[\] = \{(.*?)\};',header,re.S)
assert raw
payload=bytes(int(x,16) for x in re.findall(r'0x([0-9a-f]{2})',raw[1]))
assert payload==(out/'v179-about-runtime/runtime/libpong-about-v179.dylib').read_bytes()
(review/'review-payload.log').write_text('PASS extracted actual payload generator: exact Settings V180 macro and full supplied arm64 MH_DYLIB byte identity\n')
print((review/'review-inject.log').read_text(),end='')
print((review/'review-payload.log').read_text(),end='')
