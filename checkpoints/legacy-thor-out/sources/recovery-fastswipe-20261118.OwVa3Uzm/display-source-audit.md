# Fast horizontal swipe: v180 display source audit

Read-only audit of the sources in `/__THOR_ARCHIVE__/THOR_OUT/v180-storage-trace`. No source or image was edited, and no phone action was taken by this audit.

## Conclusion

The reviewed framebuffer, IOSurface and Adreno code does not establish a lock cycle that explains this freeze. The CPU scanout helper join is an unbounded progress dependency, but its synchronization is internally coherent. A helper that stops making progress can retain the current frame and block later framebuffer operations; that is a remaining diagnostic target, not a demonstrated cause. Do not turn this observation into a timeout that frees the stack job or returns while helpers still run.

The actual packed v180 image arguments include `fb_threads=3 fb_filter=0 pong_gpu_scanout=1 pong_gpu_prime=0`. Thus the v173 Adreno cache-worker change did not disable the separate framebuffer CPU helpers. Whether a particular frame reaches the helper path is still conditional on its drawing layout and `fDiff`.

## Locks and lifetimes

Paths below are relative to the v180 source root named above.

| Path | Actual dependency | What it proves |
| --- | --- | --- |
| `build-tree/.cache/xnu-work/iokit/Kernel/MiniIOMobileFramebuffer.cpp:3688,3838,4012` | `show()` acquires framebuffer `fLock`, calls `drawLayer()`, then releases `fLock`. | Framebuffer state remains serialized during drawing and its helper join. |
| Same file, `drawClaimedRows()` around 3023 and helper entry around 3048 | Helper claims a bounded row range under `fHelperLock`, releases that lock while copying pixels, reacquires it, then decrements `fHelpersBusy`. Helpers do not acquire framebuffer `fLock`, IOSurface `gSurfaceLock`, the GPU gate, or `scanout_gate`. | No helper-to-framebuffer reverse lock edge was found. |
| Same file, 3225–3244 | Presenter publishes stack-backed `RowJob`, increments generation, draws its own rows, clears the published pointer after all rows have been claimed, and waits for `fHelpersBusy==0`. | Late helpers cannot join an exhausted job; existing helpers keep its stack and IOSurface reader alive until they finish. |
| Same file, 3241 | `IOLockSleep(fHelperLock, &fHelpersBusy, THREAD_UNINT)` releases **fHelperLock** while asleep and reacquires it on return. It does not release the distinct caller-held framebuffer **fLock**. | Describing this as monopolizing the helper lock would be incorrect. The framebuffer lock remains held, but helpers do not need that lock to complete. |
| Same file, 3621 and 3688 | `MiniIOSurfaceDrawn()` resolves writer/read access before `show()` takes framebuffer `fLock`. The display reader is relinquished by the local guard after drawing/return. | The inspected normal writer wait is not nested under framebuffer `fLock`. |
| `device/drivers/PongAdreno/PongAdrenoScanout.cpp:180–239` | A conditional GPU scanout offer runs under `scanout_gate`; its frame wait uses `IOLockSleepDeadline` with a 2 s deadline, releasing `scanout_gate` while sleeping. | A delivered but uncertain DMA copy poisons the path and preserves pages rather than falling through to CPU writes. The frame wait is bounded. |
| Same scanout file, around 167 and 207 | Presenter-task mapping, subdescriptor prepare, and source eviction/release can run under `scanout_gate`. | This is a VM-blocking edge. No inspected reverse callback takes framebuffer `fLock` or IOSurface `gSurfaceLock`. |
| `device/drivers/PongAdreno/submit/NativeAdrenoPublish.cpp:1315–1316` | Handoff methods dispatch before normal GPU-gate processing. Closing disconnect at 416 follows unlocking the GPU gate at 415; free disconnect at 495 precedes teardown. | No direct GPU-gate-to-scanout-gate cycle was found in these handoff paths. |
| `build-tree/.cache/xnu-work/iokit/Kernel/MiniIOSurface.cpp:1399–1410` | `addRef()` maps the header and possibly foreign pixels while caller holds `gSurfaceLock`. Failed admission and `dropRef()` around 1445 can still release mappings or a final surface under that lock. | Admission/failure paths retain blocking VM work under the surface lock even after the v172/v175 teardown changes. There is no demonstrated VM-to-surface/framebuffer reverse edge in the reviewed runtime calls. |

`drawLayer()` around 3096–3208 checks source bounds, forms transformed endpoints in 64 bits, rejects invalid/offscreen/overflowing spans, clips X and Y before row work, and disables filtering if blend storage is unavailable. The horizontal translation path did not reveal a new concrete out-of-bounds index or overflow. This is a source inspection result, not proof that all inputs and VM states are harmless.

`MiniIOSurfaceCost()` around 453 uses atomic counter exchanges; its periodic call under framebuffer `fLock` does not acquire `gSurfaceLock`. `MiniIOSurface.cpp` has no runtime call back into the framebuffer; its only framebuffer entry is startup. Generic VM mapping can block, but that fact alone is not a proven lock cycle.

The completion watermark concern was also checked: `NativeAdrenoSubmit::retireCompleted()` around 526 samples the software `completed_` watermark. `NativeAdrenoRing.h:117` returns that member; it is not an asynchronous live hardware read during the release loop. The apparent mixed-watermark lifetime bug was not reproduced in this implementation.

## Safest next instrumentation

1. Add a small last-progress snapshot readable without acquiring `fLock`, `fHelperLock`, `gSurfaceLock`, GPU `g.lock`, or `scanout_gate`. Publish thread IDs and stage timestamps at presenter dequeue, IOSurface reader entry/exit, framebuffer-lock request/acquisition, draw begin, helper join begin/end, and frame completion. Include swap ID, surface ID, queued-frame count and current helper generation. Report only when progress stalls or at a low bounded rate.
2. For each CPU helper, publish its thread ID, generation, claimed first/last row, last completed row-range timestamp, and state (idle, copying, rejoining). Presenter publishes next/end rows and busy count. Use individual atomic fields or a sequence-checked snapshot; a watchdog must not take the lock it is diagnosing. Record before pixel copying and after it, so a stopped row copy differs from an unscheduled helper or missed wakeup.
3. Capture SpringBoard and backboardd main-thread IDs/stacks, plus the presenter and any busy helper stacks, when touch remains active and neither frame production nor presentation advances. Settings-only tracing cannot explain a desktop-only stop. A frame completed after a touch does not identify where the following frame stopped.
4. Add begin/end receipts around remaining `gSurfaceLock` mapping/final-release operations and `scanout_gate` VM mapping/preparation/eviction. Record owner thread/task, operation, surface or source generation, start time, and result. This will establish which VM edge is actually stuck before lock ownership is changed.

Do not add an early-return timeout to the helper join while `RowJob` lives on the presenter's stack. Do not release the IOSurface reader or source mapping until every helper finishes. A future cancellable design would need durable job ownership and a separately proven retirement protocol; it is not a safe one-line freeze fix.

No claim in this note establishes that memory churn, GPU work, scanout, or a specific lock caused the final stop. The next image should make those alternatives observable before changing ownership rules.
