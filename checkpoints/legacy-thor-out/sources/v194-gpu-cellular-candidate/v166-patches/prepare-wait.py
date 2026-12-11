from pathlib import Path
import difflib

patches = Path(__file__).resolve().parent
out = patches.parent
path = Path('submit/NativeAdrenoPublish.cpp')
original = out.parent / 'v165-graphics-cellular/device/drivers/PongAdreno' / path
target = out / 'device/drivers/PongAdreno' / path
before = original.read_text()
assert target.read_text() == before
old = """         * board's (until the next GPU interrupt, at most 100 us). */"""
new = """         * board's interrupt-driven wait with a bounded timer fallback. */"""
assert before.count(old) == 1
after = before.replace(old, new)
old = """            if(status!=kIOReturnTimeout || waited>=timeout_us)break;
            native_adreno_wait_outer[2]=native_adreno_wait_outer[2]+1;
            if(!g.clock.idle || g.clock.idle(g.clock.cookie))break;
"""
new = """            if(status!=kIOReturnTimeout || waited>=timeout_us)break;
            // CP may have completed since the locked read. Recheck the
            // fence against the IRQ generation before going to sleep.
            if(g.clock.idle_if_fence_pending && g.ring && poll.fence<=UINT32_MAX)continue;
            native_adreno_wait_outer[2]=native_adreno_wait_outer[2]+1;
            if(!g.clock.idle || g.clock.idle(g.clock.cookie))break;
"""
assert after.count(old) == 1
after = after.replace(old, new)
old = """    gBoTiming=PE_parse_boot_argn("memlog",&memlog,sizeof memlog) && memlog==1;
"""
assert after.count(old) == 1
after = after.replace(old, old + """    if(gBoTiming && clock->idle_if_fence_pending)
        IOLog("PONG GPU WAIT V166: timeout-recheck=irq-generation\\n");
""")
patch = ''.join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                      'a/' + str(path), 'b/' + str(path)))
(patches / 'gpu-v166-fence-recheck.patch').write_text(patch)
target.write_text(after)
