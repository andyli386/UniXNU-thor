import difflib
import json
from pathlib import Path
import shutil

stage = Path(__file__).resolve().parent
baseline = stage.parent / "v158-metal-staging" / "bridge"
name = "NativeBridgeMetalFrontend.mm"
old_path = baseline / name
original = old_path.read_text()
source = stage / "bridge" / name
text = original.replace('#include "PongSurfaceHandoff.h"', '#include "PongSurfaceHandoff.h"\n#include "HostCacheCoverage.h"')
begin = text.index(" // Several exact kernel replies can together")
end = text.index("\n}\n// Publish only", begin)
text = text[:begin] + """ // A complete kernel reply covers that phase's retained physical pages.
 // Fall back only on the uncovered portions of this same VA range. Kernel
 // coverage is page-aligned, so splitting never leaves a boundary line out.
 HostRanges confirmed = kernelSynced;
 std::sort(confirmed.begin(), confirmed.end());
 for (const auto &range : ranges) {
  forEachUnconfirmedHostRange(range.first, range.second, confirmed,
                              [](uintptr_t base, size_t bytes) {
   const uint64_t began = nowUs();
   sys_dcache_flush(reinterpret_cast<void *>(base), bytes);
   gSurfaceFlushBytes += bytes;
   gTimeSurfaceFlush.add(began);
  });
 }""" + text[end:]
source.write_text(text)
shutil.copyfile(baseline / "PongSurfaceHandoff.h", source.parent / "PongSurfaceHandoff.h")
header = source.parent / "HostCacheCoverage.h"
header.write_text("""#pragma once

#include <cstddef>
#include <cstdint>

// The caller supplies kernel-confirmed ranges sorted by address. Keep the
// coverage local to this cache phase and use it only at the same CPU VA.
template<class Ranges, class Flush>
void forEachUnconfirmedHostRange(uintptr_t base, size_t bytes,
                                 const Ranges &confirmed, Flush flush)
{
    constexpr uint64_t abi_page_mask = 4095;
    if (!base || !bytes || bytes > UINTPTR_MAX - base)
        return;

    const uintptr_t end = base + bytes;
    uintptr_t cursor = base;
    for (const auto &range : confirmed) {
        if (range.first >= end)
            break;
        if (!range.first || !range.second ||
            ((range.first | range.second) & abi_page_mask) ||
            range.second > UINTPTR_MAX - range.first)
            continue;

        const uintptr_t covered_end = range.first + range.second;
        if (covered_end <= cursor)
            continue;
        if (range.first > cursor)
            flush(cursor, range.first - cursor);
        if (covered_end >= end)
            return;
        cursor = covered_end;
    }
    flush(cursor, end - cursor);
}
""")
(stage / "v166-bridge-cache-coverage.patch").write_text("".join(
    difflib.unified_diff(original.splitlines(keepends=True), text.splitlines(keepends=True),
                        "a/NativeBridgeMetalFrontend.mm", "b/NativeBridgeMetalFrontend.mm")
) + "".join(difflib.unified_diff([], header.read_text().splitlines(keepends=True),
                                  "/dev/null", "b/HostCacheCoverage.h")))
recipe = json.loads((baseline / "build-command.json").read_text())
product = stage / "runtime" / "PongMetalBridge.dylib"
product.parent.mkdir(exist_ok=True)
replacements = {
    str(old_path): str(source),
    str(baseline / "PongMetalFrontend.o"): str(source.parent / "PongMetalFrontend.o"),
    str(baseline.parent / "runtime" / product.name): str(product),
}
recipe = {step: [replacements.get(arg, arg) for arg in args] for step, args in recipe.items()}
(stage / "build-command.json").write_text(json.dumps(recipe, indent=2) + "\n")
