"""Build the display-only admission change from the exact v210 board source."""
import difflib
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

work = Path(__file__).resolve().parent
out = work.parent
board = out / "v210-metal-display/device"
relative = Path("drivers/PongPower/PongPlatformResources.cpp")
original = board / relative
old = original.read_text()
assert hashlib.sha256(old.encode()).hexdigest() == "6ac446ff7a826238533895fa6fac8a380a86feb970118c6d413090907393e5fc"
assert 'pasProbeRequested()' not in (original.parent / "ThorPas4Kernel.inc").read_text()  # regular display driver
needle = "    if (!thorModemMayRequest(prerequisites, event)) return;\n"
assert old.count(needle) == 1
new = old.replace(needle, needle + """    // The regular display build needs an owned ICC path before PAS4 can run.
    // A load-on vote and shared ARC floors can otherwise outlive this attempt.
    if (!thorModemIccHeld()) {
        IOLog("THOR MODEM LOAD: deferred before load-on, ICC ownership unavailable\\n");
        return;
    }
""")
dst = work / relative
dst.parent.mkdir(parents=True, exist_ok=True)
dst.write_text(new)
shutil.copyfile(board / 'drivers/PongProbe.h', work / 'drivers/PongProbe.h')
# Quotes seek headers alongside the copied .cpp, then the exact parent's directory.
patch = work / '0001-defer-display-modem-power-until-icc.patch'
patch.write_text("".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                        fromfile="a/"+str(relative), tofile="b/"+str(relative))))
def run(args):
    out = subprocess.run(args, text=True, capture_output=True)
    if out.returncode:
        raise RuntimeError(out.stderr[-4500:] + out.stdout[-500:])
    return out.stdout.strip()
run(["git", "-C", board, "apply", "--check", patch])
xnu = out / 'v210-metal-display/build-tree'
args = json.loads((out/'v189-cellular-admission-staging/build/arm64-compile-result.json').read_text())['command']
args = [v.replace('/v188-candidate/build-tree/', '/v210-metal-display/build-tree/') for v in args]
args[args.index('-isysroot')+1] = run(['xcrun','--sdk','iphoneos','--show-sdk-path'])
args[2:2] = ['-I'+str(original.parent)]
for i, x in enumerate(args):
    if x.startswith('-I') and 'v189-cellular-admission-staging/device/' in x: args[i] = '-I'+str(original.parent)
args[args.index('-c')+1] = str(dst)
args[args.index('-o')+1] = str(work/'PongPlatformResources.o')
run(args)
obj = (work/'PongPlatformResources.o').read_bytes()
assert b'deferred before load-on, ICC ownership unavailable' in obj
# This display source has a diagnostic-only ICC provider. clang can prove that
# authAllowed never becomes true and removes the no-longer-reachable vote site.
baseline_args = args.copy()
baseline_args[baseline_args.index('-c')+1] = str(original)
baseline_args[baseline_args.index('-o')+1] = str(work/'baseline.o')
run(baseline_args)
baseline = (work/'baseline.o').read_bytes()
for tag in (b'request=on bytes=', b'THOR MODEM ARC V187: state=%s'):
    assert tag in baseline and tag not in obj, tag
assert b'THOR PAS4 V188: state=auth-gated' in obj and b'THOR PAS4 V188: state=auth-gated' in baseline
# Exercise the actual caller and its atomic two-worker prerequisite function on host ARM64.
def function(source, signature):
    start = source.index(signature + '\n{')
    return source[start:source.index('\n}',start)+2]
event = (original.parent/'ThorModemAossPacket.h').read_text()
enum = event[event.index('enum ThorAossPrerequisite'):event.index('\n};', event.index('enum ThorAossPrerequisite'))+3]
fn = function(new, 'static void thorModemRequestLoadState(ThorAossPrerequisite event)')
gate = function(event, 'static bool thorModemMayRequest(unsigned &state, ThorAossPrerequisite event)')
proto = (work/'stubs.cpp.in').read_text()
main = (work/'host-main.cpp.in').read_text()
tmp = work/'host-test.cpp'
tmp.write_text(proto+'\n'+enum+'\n'+gate+'\n'+fn+'\n'+main)
run(['xcrun','clang++','-std=c++17','-fsanitize=address,undefined','-pthread',tmp,'-o',work/'host-test'])
checks = 0
for held in (0, 1):
    for order in range(3):
        for cold in (0, 1):
            for ack in (0, 1):
                for rails in (0, 1):
                    run([work/'host-test', *map(str, (held, order, cold, ack, rails))])
                    checks += 1
facts = dict(source_sha256=hashlib.sha256(old.encode()).hexdigest(), patch_sha256=hashlib.sha256(patch.read_bytes()).hexdigest(),
             patched_source_sha256=hashlib.sha256(new.encode()).hexdigest(), object_sha256=hashlib.sha256(obj).hexdigest(),
             arm64=run(['file',work/'PongPlatformResources.o']), tested=checks, active_phone_test=False,
             applies_to="v210 regular display driver; no signed PAS trial selector",
             owner_order="ICC admission is tested once after metadata and channel. A later owner would require a separate readiness event.")
(work/'result.json').write_text(json.dumps(facts,indent=2)+'\n')
print(json.dumps(facts,indent=2))
