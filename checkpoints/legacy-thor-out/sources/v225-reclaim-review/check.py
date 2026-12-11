from pathlib import Path
import subprocess, difflib, hashlib
root=Path('../v224-unified/build-tree/.cache/xnu-work')
path=Path('iokit/Kernel/MiniIOSurface.cpp')
a=(root/path).read_text()
old='gSurfaceClearing = thread_call_allocate(surfaceMemoryClear, NULL);'
new='''/* Pool zeroing has its own synchronous fallback on demand. Keep this
	 * background call preemptible and serialize rearming during a pass. */
	gSurfaceClearing = thread_call_allocate_with_options(surfaceMemoryClear, NULL,
	    THREAD_CALL_PRIORITY_LOW, THREAD_CALL_OPTIONS_ONCE);'''
assert a.count(old)==1
b=a.replace(old,new)
Path('MiniIOSurface.cpp').write_text(b)
patch=''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),'a/'+str(path),'b/'+str(path)))
p=Path('0001-serialize-background-surface-cleaning.patch');p.write_text(patch)
print('patch sha256',hashlib.sha256(p.read_bytes()).hexdigest(),flush=True)
t=(root/'osfmk/kern/thread_call.c').read_text()
start=t.index('static bool\n_delayed_call_enqueue(')
end=t.index('/*',start)
fn=t[start:end]
assert '_delayed_call_enqueue' in fn and 'thread_call_enqueue_deadline' in fn
baseline=t[t.index('thread_call_t\nthread_call_allocate(\n'):t.index('/*\n *\tthread_call_free:')]
assert 'THREAD_CALL_PRIORITY_HIGH, 0' in baseline
assert 'call->tc_flags |= THREAD_CALL_ONCE;' in t
src=Path('fixture.cpp').read_text().replace('/* REAL ENQUEUE */',fn)
assert 'slot.busy = true;' in a and '&& !slot.busy' in a
Path('generated.cpp').write_text(src)
subprocess.run(['xcrun','clang++','-std=c++17','-O1','-fsanitize=address,undefined','generated.cpp','-o','test'],check=True)
subprocess.run(['./test'],check=True)
# Confirm the integration site and pressure/demand/gate behavior precede any runtime test.
assert 'gSurfaceClearing = thread_call_allocate_with_options(surfaceMemoryClear, NULL,\n\t    THREAD_CALL_PRIORITY_LOW, THREAD_CALL_OPTIONS_ONCE)' in b
assert 'bzero(static_cast<uint8_t *>(memory->getBytesNoCopy()) + clearedBytes, bytes - clearedBytes);' in b
