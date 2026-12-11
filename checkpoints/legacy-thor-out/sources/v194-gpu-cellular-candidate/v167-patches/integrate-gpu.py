import difflib
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

patches = Path(__file__).resolve().parent
out = patches.parent
adreno = out / 'device/drivers/PongAdreno'
assert adreno.resolve(strict=True) == adreno
base = out.parent / 'v166-frame-sync'
record = json.loads((patches / 'source-hashes.json').read_text())
prior = json.loads((base / 'v166-patches/integrated-sources.json').read_text())
patch = patches / 'gpu167-fence-snapshot.patch'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

assert sha(patch) == record['patch']
assert set(record['before']) == set(record['after']) == {
    'submit/NativeAdrenoSubmit.cpp', 'submit/NativeAdrenoSubmit.h'}
for relative, expected in {**prior, **record['before']}.items():
    assert sha(adreno / relative) == expected

publish = 'submit/NativeAdrenoPublish.cpp'
submit = 'submit/NativeAdrenoSubmit.cpp'
ring = 'submit/NativeAdrenoRing.h'
def replace(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f'Unexpected trace anchor {old[:100]!r}')
    return text.replace(old, new, 1)

paths = set(record['before']) | {publish, ring}
with tempfile.TemporaryDirectory(dir=patches) as directory:
    stage = Path(directory)
    for relative in paths:
        dst = stage / relative
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(adreno / relative, dst)
    args = ['git', '-C', str(stage), 'apply', '--whitespace=error']
    subprocess.run([*args, '--check', str(patch)], check=True)
    subprocess.run([*args, str(patch)], check=True)
    for relative, expected in record['after'].items():
        assert sha(stage / relative) == expected

    before = {path: (stage / path).read_text() for path in (publish, submit, ring)}
    after = dict(before)
    after[ring] = replace(after[ring],
        '    uint64_t cp_end_est_us=0, irq_candidate_us=0;',
        '    uint64_t cp_end_est_us=0, irq_candidate_us=0, submit_us=0;')
    after[submit] = replace(after[submit],
        '        trace->acquire_begin_us = acquire_began;\n',
        '        trace->submit_us = job.submit_us;\n        trace->acquire_begin_us = acquire_began;\n')
    after[publish] = replace(after[publish],
        """/* Earliest entry sampled since the switcher trace was armed. Zero-time
 * collectors and actual blocking requests are separate. Per-fence slots
 * use a try-lock so this diagnostic never blocks a waiter. A collision,
 * or a request starting before the armed window, may leave an entry absent. */""",
        """/* Earliest traced entry. Zero-time collectors and blocking requests
 * are separate. A per-fence try-lock keeps this diagnostic from blocking
 * a waiter. Collisions or untraced requests may leave an entry absent. */""")
    after[publish] = replace(after[publish],
        """        const bool tracing = poll.fence && poll.fence <= UINT32_MAX &&
            &thor_switcher_producer_active && thor_switcher_producer_active(mach_absolute_time()) &&
            thorSwitcherGpuCaller();
""",
        """        const bool validFence = poll.fence && poll.fence <= UINT32_MAX;
        const bool desktopTiming = validFence && gBoTiming && !strcmp(connection->name_, "backboardd");
        const bool switcherTiming = validFence && &thor_switcher_producer_active &&
            thor_switcher_producer_active(mach_absolute_time()) && thorSwitcherGpuCaller();
        const bool tracing = desktopTiming || switcherTiming;
""")
    after[publish] = replace(after[publish],
        """        if (tracing && (slow_observe || waited >= 8000) && BoTiming::take(detail_count, 48)) {""",
        """        if (switcherTiming && (slow_observe || waited >= 8000) && BoTiming::take(detail_count, 48)) {""")
    after[publish] = replace(after[publish],
        """                __atomic_load_n(&gWaitOriginBusy, __ATOMIC_RELAXED));
        }
#endif
        native_adreno_wait_outer[0]""",
        """                __atomic_load_n(&gWaitOriginBusy, __ATOMIC_RELAXED));
        }
        // A successful WaitFence can be short even when its caller entered
        // tens of milliseconds after submit. Give long retirements a
        // separate budget so ordinary wait samples cannot hide them.
        static unsigned desktopSlowRetireCount, desktopSlowWaitCount;
        const bool slowRetirement = trace.submit_us && trace.acquire_end_us >= trace.submit_us &&
            trace.acquire_end_us - trace.submit_us >= 33000;
        if (desktopTiming && (slowRetirement ? BoTiming::take(desktopSlowRetireCount, 48) :
            waited >= 16000 && BoTiming::take(desktopSlowWaitCount, 48))) {
            IOLog("PONG GPU WAIT V167: pid=%u fence=%llu status=0x%x request_ns=%llu "
                "submit_us=%llu first_poll_us=%llu first_block_us=%llu entry_us=%llu "
                "first_gate_us=%llu final_gate_us=%llu first_read_us=%llu qualified_us=%llu "
                "acquire_us=%llu/%llu return_us=%llu last_wake_us=%llu irq_gen=%u/%u/%u "
                "gate_max_us=%llu dispatch_max_us=%llu sleep_max_us=%llu\\n",
                trace_pid, (unsigned long long)poll.fence, (unsigned)status, (unsigned long long)requested_ns,
                (unsigned long long)trace.submit_us, (unsigned long long)origins.poll_us,
                (unsigned long long)origins.block_us, (unsigned long long)began,
                (unsigned long long)first_gate_us, (unsigned long long)final_gate_us,
                (unsigned long long)trace.first_read_us, (unsigned long long)trace.qualified_us,
                (unsigned long long)trace.acquire_begin_us, (unsigned long long)trace.acquire_end_us,
                (unsigned long long)return_us, (unsigned long long)last_wake_us,
                irq_entry, irq_after_wake, pong_adreno_irq_generation(),
                (unsigned long long)gate_max, (unsigned long long)dispatch_max, (unsigned long long)sleep_max);
        }
#endif
        native_adreno_wait_outer[0]""")
    diff = ''
    for relative, body in after.items():
        diff += ''.join(difflib.unified_diff(before[relative].splitlines(keepends=True),
            body.splitlines(keepends=True), 'a/' + relative, 'b/' + relative))
        (stage / relative).write_text(body)
    (patches / 'gpu167-desktop-wait-trace.patch').write_text(diff)
    combined = dict(prior)
    for relative in paths:
        combined[relative] = sha(stage / relative)
    for relative in paths:
        (stage / relative).replace(adreno / relative)
(patches / 'integrated-sources.json').write_text(json.dumps(combined, indent=2) + '\n')
print('Integrated v167 GPU retirement and bounded desktop wait tracing.', flush=True)
