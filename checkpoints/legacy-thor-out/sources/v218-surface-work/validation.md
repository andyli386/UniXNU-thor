# Fullscreen IOSurface import preparation

v217 physical boot reports the single cache lane. All 24 sampled complete fullscreen imports had 4,500 or 4,600 eligible alias spans. These imports previously allocated and heapsorted a second index before publication to exclude duplicate physical addresses for two parallel CPU lanes.

The v218 patch keeps both exact cache operations and the indexed pinned-page walk available in the default serial mode, without allocating the physical sort index. With a published worker the existing disjointness proof still gates the split. Duplicate PFNs, unavailable aliases or failed proof stay on a single lane. A worker that starts after preparation cannot retroactively parallelize that import.

Build evidence is in build/compile.log (six arm64 XNU objects with v217's recorded options and matching cross-object cache symbols). Tests in build/tests.log compare page operations, barriers, extreme offsets, duplicate PFNs, missing aliases, allocation failure, helper schedules and partial range failures with AddressSanitizer and UndefinedBehaviorSanitizer. build/bench.log benchmarks only metadata eligibility classification on Apple arm64. This work has no handset FPS measurement for v218.
