# Thor v151 Balanced Rows

Temporary Thor boot image for the established iPadOS 18 layout.

V150 verified eight online CPUs, the 119.7 Hz panel switch, and active SpringBoard callback targets near 8.33 ms. Copy time in a late interactive window had a 4.63 ms median. The existing three-way fixed split waited for every helper even when some could not begin promptly. The GPU cache worker's assist rate also fell during that part of the session.

V151 lets the same presenter and helpers claim 256-row chunks and waits only for helpers that actually began writing. The IOSurface remains held until all claimed writes finish. The GPU cache worker uses the higher kernel callout priority while keeping its join, cache operations, disjoint range checks and caller fallback.

The image preserves the verified conservative Metal bridge, immediate three-spare refill, native 1440×3200 output, and the physical 120 Hz switch. The row-mode and worker receipts support comparison against v150.
