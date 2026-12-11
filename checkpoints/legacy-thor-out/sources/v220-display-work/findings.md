# v220 Thor Adreno display candidate

The production baseline is v219-unified. The affected routine is NativeAdrenoCpu.cpp, maintainPhysicalRange. publishMapped routes writable imported surfaces through publishForDevice and acquireImported routes GPU-written imports through acquireDeviceWrites. Both request CleanInvalidate on these cached imports. The IB submit only enumerates command buffers and cannot establish the exact data-surface working set.

For a wired indexed 4 KiB page, with a 64 B line confirmed from CTR on the CPU pinned for that batch, visit the same 64 addresses with the same 64 DC CIVAC operations. In the production ARM64 object the hot loop's termination comparisons and related conditional branches drop from 64 to 8 per page. Other cache-line sizes, cache operations, unprepared inputs, batches, DSBs, fence ordering, scheduler and SMMU paths retain their original behavior. The unsigned page-end check preserves the previous wrap behavior. Alias validation, page lifetime and cache ownership are unchanged.

Production build SHA-256

- Original NativeAdrenoCpu.o reproduced byte for byte, ca72f486ebaae7e3441576c38425fa4a133329e8f4608f91c7282f5a981f72c4
- Candidate NativeAdrenoCpu.o, 0a1148c3aeaf878a1abaa3debfa34d6cb7655ee64b9983486750025eece5a0d6
- v220-indexed-page-cache.patch from the v219-unified root, b216b9c695e969daa0b020c4c478cb3f6923ccf244a86af5205fcbd2e0642c7e

247 extracted-source comparisons match old/new per-line operations, order, pinning boundaries, DSBs, status and batch completion. Tests cover all three operations, 64-page boundaries, 4500/4600-page imports, sparse and duplicate aliases, unsupported and mixed-per-batch CTR values, unmanaged pages, failed aliases, wrapped page ends and multi-page spans. The indexed path also matches an independent per-address oracle.

The Mac mini's M4 permits user-mode DC CIVAC on the benchmark's owned allocation. Its reported hardware cache line is 128 B; tests intentionally issue the 64 B Thor sequence, with a shuffled alias table. Each case alternates implementations in ABBA order with clean or dirtied pages at the start of the timed pass. In the final four-surface run (4500 + 4600 + 4500 + 4600 pages) median CPU time including real DC CIVAC and DSB went from 2.385 to 2.283 ms on clean pages, and from 3.180 to 3.163 ms on dirty pages. The dirty p95 increased from 6.289 to 9.773 ms; previous runs were mixed. Address-only control showed reduced CPU loop overhead. These are host results; they establish neither improved complete cache-maintenance time on Thor nor compositor FPS or absence of freezes.

Production build: python3 compile.py. Semantic/host comparisons: python3 tests/run.py. Full results: build/validation-final.log, with earlier measurements in build/validation2.log. Test traces contain no device data.

For a matched Thor test, compare backboardd publish/acquire time per MiB for the same imported surface mix. Compare actual new frame writebacks through rapid home swipes, return from Podcasts, and app re-entry. v219's overwritten stacks cannot identify an indefinite freeze site. This optimization does not supply that diagnosis.
