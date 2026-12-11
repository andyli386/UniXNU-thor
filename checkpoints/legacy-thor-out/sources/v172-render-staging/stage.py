from pathlib import Path
from difflib import unified_diff
from hashlib import sha256
import json

stage = Path(__file__).resolve().parent
baseline = stage.parent / "v171-freeze-diagnostics/build-tree/.cache/xnu-work"
files = {}
framebuffer = "iokit/Kernel/MiniIOMobileFramebuffer.cpp"
surface = "iokit/Kernel/MiniIOSurface.cpp"

def replace_one(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Expected one source match")
    return text.replace(old, new)

def framebuffer_fix(text):
    return replace_one(text,
        """            if (IOLockSleepDeadline(fSwapLock, &fSwapsWaiting, deadline, THREAD_ABORTSAFE) != THREAD_AWAKENED) {""",
        """            /* The presenter can retire this ID before sleep reacquires fSwapLock. */
            if (IOLockSleepDeadline(fSwapLock, &fSwapsWaiting, deadline, THREAD_ABORTSAFE) != THREAD_AWAKENED &&
                fRetired[id%64].id != id) {""")

def surface_fix(text):
    text = replace_one(text,
        """/* With the lock held. The caller must not touch the surface afterwards. */
static void
surfaceUnhold(MiniIOSurface * s)
{
	if (--s->holders != 0) {
		return;
	}
	gSurfaceTable[s->sid] = NULL;
	gSurfaceCount--;
	gSurfaceBytes -= s->info.allocSize;
	surfaceAccountMemory(s, false);
	s->release();
}""",
        """/* Under gSurfaceLock, remove this holder. If it was last, unpublish the
 * surface and return the table-owned reference for the caller to release. */
static MiniIOSurface *
surfaceDropHolder(MiniIOSurface * s)
{
	if (--s->holders != 0) {
		return nullptr;
	}
	gSurfaceTable[s->sid] = NULL;
	gSurfaceCount--;
	gSurfaceBytes -= s->info.allocSize;
	surfaceAccountMemory(s, false);
	return s;
}

/* With the lock held. The caller must not touch the surface afterwards. */
static void
surfaceUnhold(MiniIOSurface * s)
{
	if (auto * retired = surfaceDropHolder(s)) {
		retired->release();
	}
}""")
    return replace_one(text,
        """	IOLockLock(gSurfaceLock);
	surfaceUnhold(s);
	IOLockUnlock(gSurfaceLock);
}

MiniIOSurface *
MiniIOSurfaceCreateSimple""",
        """	IOLockLock(gSurfaceLock);
	MiniIOSurface * retired = surfaceDropHolder(s);
	IOLockUnlock(gSurfaceLock);
	/* A final free may unmap or complete large descriptors. Keep it out
	 * of the registry lock used by scanout and GPU writer retirement. */
	if (retired != nullptr) {
		retired->release();
	}
}

MiniIOSurface *
MiniIOSurfaceCreateSimple""")

parts = []
for name, transform in ((framebuffer, framebuffer_fix), (surface, surface_fix)):
    before = (baseline / name).read_bytes()
    source = before.decode()
    after = transform(source)
    parts.extend(unified_diff(source.splitlines(keepends=True), after.splitlines(keepends=True),
                              "a/" + name, "b/" + name))
    path = stage / "expected" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(after)
    files[name] = {"before": sha256(before).hexdigest(), "after": sha256(after.encode()).hexdigest()}

patch = stage / "0001-thor-retire-swap-and-iosurface-safely.patch"
patch.write_text("".join(parts))
manifest = {"patch": sha256(patch.read_bytes()).hexdigest(), "files": files}
(stage / "source-sha256.json").write_text(json.dumps(manifest, indent=2) + "\n")
