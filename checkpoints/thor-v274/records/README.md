# The record of v274's scripts

Every script here takes its files as arguments and holds no local path. They were run from the scratch directory of the
version; the files they made are in the repository (the kernel's tree in the checkpoint patch, the driver, the tests).

## The kernel's edits

`v274-kernel-edits.py <xnu-work> apply|check`: the five files changed since thor-v273 on the tree of thor-v273. Run a
second time it finds its edits in place and says so. The C texts are written in it with spaces and put into the sources
with tabs. How it was made, in this order: `kernel274.py` as it stood after the first reading (the file here is not kept:
the first two scripts below change it), then `fix-load-figure.py` (the load with the panel off had been read as ten times
what it is: the line of the load rule is for ten seconds), then `kernel274-review.py` (the last reading's points on the
rules and on the sentinel), then by hand one line, which makes an anchor unique (the lock line of the rule of v251 is the
same as the slow loop's first line): `kernel274-review.py` alone leaves that one line as it was before. The host test of
the rules, `thor/tests/storm` of the device repository (it compiles the header of a kernel's working copy), and its
negatives (`thor/tests/storm/negatives.sh`) were edited in the repository itself.

## The modem's file service (`drivers/PongPower/ThorMssServe.inc`)

In this order, on the file of v273 (the commit d2b325b of the driver's repository):

1. `serve-engine/splice-tftp.py <ThorMssServe.inc> <tftp-engine.inc>`: the engine in place of the probe of v273, the
   lines of v273 gone and those of v274 in. This makes the committed file from the committed file of v273 byte for byte.
2. `serve-engine/tftp-engine.inc` is the engine as it stands at the end.

The revisions of the engine are kept as they were written, and they were applied in this order, each to the engine as it
stood after the one before (so they do not run on `tftp-engine.inc`, which is past them all):

- `engine-rev2.py` (after the first reading): blocks of 512 bytes, a new request from the port of a finished write retires
  it, two writers of one file, a write under the firmware is an access violation, the end of a grace is no error; then
  `engine-forward.py` (the forward declaration before its first use).
- `engine-rev3.py` (after the host test delivered packets without the pump): a refusal, a repeated block and a repeated
  request are answered at once.
- `engine-rev4.py`: a reader's repeated acknowledgement of the block before the last brings the last block again.
- `engine-rev5.py` (after the last reading): a transfer lives thirty seconds past the last word of its client that moved
  it; a packet that moves nothing does not keep it (any packet did, so a client could hold a place all day).

The host test is `thor/tests/serve` of the device repository. `serve-test/test-first-revision.cc` is the test as it was
before the revisions; the six scripts of `serve-test` make the committed test from it, in this order: `rev2`, `rev2b`,
`rev2c`, `rev2d`, `rev2e`, `rev2f` (each `<test.cc>`). The negatives are `thor/tests/serve/negatives.sh`.

## The switcher of the globe's key (`thor/libraries/sample263`)

On the files of v273 (the commit e255d7f of the device repository): `sampler/sampler274.py <sample263.c>`, then
`sampler/edit-sampler-test-274.py <run.sh> <switcher.m>` (the host test). Both make the committed files from v273's. The
library was rebuilt with its build script, and its digest, size and UUID were written into `thor/libraries.json`.

## The page cache of the GPU (`drivers/PongAdreno`)

Its account of sizes (`submit/NativeAdrenoPageCache.h`, `submit/NativeAdrenoMemory.cpp`) and its host test
(`thor/tests/pagecache`) were edited in the repository itself; there is no script.
