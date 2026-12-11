#!/opt/homebrew/bin/python3.13
import difflib
import hashlib
import json
from pathlib import Path

work = Path(__file__).resolve().parent
base = work.parent / "v159-fence-modem/build-tree/.cache/xnu-work"


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"expected one source anchor: {old[:90]!r}")
    return text.replace(old, new, 1)


header_path = Path("iokit/Kernel/MiniIOSurface.h")
source_path = Path("iokit/Kernel/MiniIOSurface.cpp")
header = (base / header_path).read_text()
header = replace(
    header,
    "\tbool                            ownershipAttempted;\n",
    "\tbool                            ownershipAttempted;\n"
    "\tuint8_t                         gpuPoisonReports; /* protected by gSurfaceLock */\n",
)

source = (base / source_path).read_text()
source = replace(
    source,
    "\tinfo = &s->info;\n\n\tplaneInfo",
    "\ts->gpuPoisonReports = 0;\n\tinfo = &s->info;\n\n\tplaneInfo",
)
source = replace(
    source,
    "void IOSurfaceRootUserClient::abandonGpuHolds(void)\n",
    """/* Separate failure budgets from ordinary transient display waits.
 * Call with gSurfaceLock held. The retry flag is local to this surface. */
enum GpuPoisonReport : uint8_t {
    kGpuPoisonWriterRetry = 1,
    kGpuPoisonDisplayRetry = 2,
};

static bool
logGpuPoisonReceipt(unsigned &count)
{
    if (count >= 24) {
        return false;
    }
    ++count;
    return true;
}

static bool
logGpuPoisonRetry(MiniIOSurface *surface, GpuPoisonReport flag, unsigned &count)
{
    if (surface->gpuPoisonReports & flag) {
        return false;
    }
    surface->gpuPoisonReports |= flag;
    return logGpuPoisonReceipt(count);
}

void IOSurfaceRootUserClient::abandonGpuHolds(void)
""",
)
source = replace(
    source,
    """    for(auto &hold:fGpuHolds)if(hold.surface) {
        auto *surface=hold.surface;
        if (!surface->gpuFailed && logGpuSurfaceReceipt()) {""",
    """    static unsigned poisonCloseReceipts;
    for(auto &hold:fGpuHolds)if(hold.surface) {
        auto *surface=hold.surface;
        if (!surface->gpuFailed && logGpuPoisonReceipt(poisonCloseReceipts)) {""",
)
source = replace(
    source,
    """    auto *surface=right->surface;
    IOLockLock(gSurfaceLock);
    if(args->scalarInput[1]==0) {
        if(surface->displayReaders)result=kIOReturnBusy;
        if(!result && surface->gpuFailed)result=kIOReturnNotReady;
""",
    """    auto *surface=right->surface;
    static unsigned poisonEndReceipts, poisonWriterRetryReceipts;
    const char *poisonAction = nullptr;
    IOLockLock(gSurfaceLock);
    if(args->scalarInput[1]==0) {
        if(surface->displayReaders)result=kIOReturnBusy;
        if (!result && surface->gpuFailed) {
            result = kIOReturnNotReady;
            if (logGpuPoisonRetry(surface, kGpuPoisonWriterRetry, poisonWriterRetryReceipts)) {
                poisonAction = "producer-begin-blocked";
            }
        }
""",
)
source = replace(
    source,
    """                if (!surface->gpuFailed && logGpuSurfaceReceipt()) {
                    IOLog("PONG IOSURFACE: sid=%u poison=producer-end pid=%d writers=%u\\n",
                        surface->sid, proc_selfpid(), surface->gpuWriters);
                }
""",
    """                if (!surface->gpuFailed && logGpuPoisonReceipt(poisonEndReceipts)) {
                    poisonAction = "producer-end";
                }
""",
)
source = replace(
    source,
    """    IOLockUnlock(gSurfaceLock);object->release();return result;
}

IOReturn
IOSurfaceRootUserClient::methodSetOwnershipIdentity""",
    """    const uint32_t sid = poisonAction ? surface->sid : 0;
    const uint32_t writers = poisonAction ? surface->gpuWriters : 0;
    const uint64_t receiptAt = poisonAction ? mach_absolute_time() : 0;
    IOLockUnlock(gSurfaceLock);
    if (poisonAction) {
        uint64_t nanos;
        absolutetime_to_nanoseconds(receiptAt, &nanos);
        IOLog("PONG IOSURFACE V160: at_us=%llu sid=%u poison=%s pid=%d writers=%u result=0x%x\\n",
            nanos / NSEC_PER_USEC, sid, poisonAction, proc_selfpid(), writers, result);
    }
    object->release();
    return result;
}

IOReturn
IOSurfaceRootUserClient::methodSetOwnershipIdentity""",
)
source = replace(
    source,
    """\tconst bool logFailure = !ready && logGpuSurfaceReceipt();
\tconst uint32_t writers = surface->gpuWriters, readers = surface->displayReaders;
\tconst bool poison = surface->gpuFailed, drawn = surface->drawn;
""",
    """\tstatic unsigned poisonDisplayRetryReceipts;
\tconst bool poison = surface->gpuFailed, drawn = surface->drawn;
\tconst bool logFailure = !ready && (poison ?
\t    logGpuPoisonRetry(surface, kGpuPoisonDisplayRetry, poisonDisplayRetryReceipts) :
\t    logGpuSurfaceReceipt());
\tconst uint32_t writers = surface->gpuWriters, readers = surface->displayReaders;
""",
)

patch = work / "v160-iosurface-poison-receipts.patch"
hashes = {}
with patch.open("w") as output:
    for path, changed in [(header_path, header), (source_path, source)]:
        raw = (base / path).read_bytes()
        hashes[str(path)] = hashlib.sha256(raw).hexdigest()
        staged = work / "src" / path
        staged.parent.mkdir(exist_ok=True, parents=True)
        staged.write_text(changed)
        output.write(f"diff --git a/{path} b/{path}\n")
        output.writelines(difflib.unified_diff(
            raw.decode().splitlines(keepends=True),
            changed.splitlines(keepends=True),
            f"a/{path}",
            f"b/{path}",
        ))
(work / "source-baselines.json").write_text(json.dumps(hashes, indent=2) + "\n")
print(patch)
