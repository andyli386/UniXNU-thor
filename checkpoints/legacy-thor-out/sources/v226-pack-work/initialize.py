from pathlib import Path
import json,hashlib,difflib
o=Path(__file__).resolve().parents[1]
r=o/'v226-unified';b=o/'v225-unified';w=o/'v226-pack-work'
p=r/'prepare'
def bump(s):
    return s.replace('225','VERSION_NEXT_MARKER').replace('224','225').replace('VERSION_NEXT_MARKER','226').replace('d1e56add461ddcde8a999b7aaedace230169872d469150a8e6bdb823b0e9c4a9','8876526b5fe1f03209fd7ee6f91930512f31d7335b4d42e8a221efeb46fc338d')
# Replace version tokens only: do not touch checksums/UUIDs embedded in scripts.
import re
def bump(s):
    s=re.sub(r'(?<![0-9a-fA-F])225(?![0-9a-fA-F])','TAG_NEXT_VER',s)
    s=re.sub(r'(?<![0-9a-fA-F])224(?![0-9a-fA-F])','225',s)
    return s.replace('TAG_NEXT_VER','226').replace('d1e56add461ddcde8a999b7aaedace230169872d469150a8e6bdb823b0e9c4a9','8876526b5fe1f03209fd7ee6f91930512f31d7335b4d42e8a221efeb46fc338d')
for path in ('clone.sh','relocate.py','rebuild.sh','build.sh','package.sh','record-source.py','audit-driver-objects.py','stage-path.py','stage-settings.py','stage-collector.py'):
    s=bump((b/'prepare'/path).read_text()).replace('"--batch", "-s"','"--batch", "--fuzz=0", "-s"');(p/path).write_text(s)
s=bump((b/'package-v225.py').read_text()).replace('Display, cellular and Wi-Fi','Display, cellular, Wi-Fi and battery')
(r/'package-v226.py').write_text(s)
for name in ('history.py','prepare.py','check.py','report.py','capture-history.sh'):
    s=bump((o/'v225-history-work'/name).read_text()).replace('ThorSettingsReturn-v226.bin','ThorSettingsReturn-v225.bin')
    (o/'v226-history-work'/name).write_text(s)
for name in ('prepare-host.py','record-evidence.py','provisional.py','match-combined.py','check-display-objects.py','independent.py'):
    (w/name).write_text(bump((o/'v225-pack-work'/name).read_text()))
src='build-tree/.cache/xnu-work/bsd/kern/kern_exec.c'
s=(b/src).read_text();assert s.count('thor-console-v225')==2
t=s.replace('thor-console-v225','thor-console-v226')
f=p/'01-collector-directory.patch'
f.write_text(''.join(difflib.unified_diff(s.splitlines(True),t.splitlines(True),'a/'+src,'b/'+src)))
scope={'release':r.name,'parent_sha256':'8876526b5fe1f03209fd7ee6f91930512f31d7335b4d42e8a221efeb46fc338d','changes':['Identify captures from the v226 boot in both persisted console histories.'],'patches':[dict(file=f.name,directory='.',sha256=hashlib.sha256(f.read_bytes()).hexdigest())],'added_selectors':{},'kernel_new_strings':['/private/var/thor-console-v226/libpong-console-v205.dylib'],'changed_objects':['xnu/ios-obj/DEVELOPMENT_ARM64_PONG/bsd/DEVELOPMENT/kern_exec.o'],'independent_driver_objects':{},'evidence':{},'collector_path':'/private/var/thor-console-v226/libpong-console-v205.dylib'}
(p/'scope.json').write_text(json.dumps(scope,indent=2)+'\n')
(w/'evidence.json').write_text('{}\n')
