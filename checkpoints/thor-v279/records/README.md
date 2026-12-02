# The record of v279

kernel279.py (the witness line), engine279.py (applied to ThorMssServe.inc of v278), nativeufs279.py (applied to
PongUfsTransport.cpp of v278; ThorModemFiles.h and .inc are in the driver repository at this checkpoint), mkpatch279.py (the
OS patch: v278's under 279).  The committed driver files are the record of the final code; the scripts were the first draft,
and an independent review then found what follows, all fixed in the repository and this checkpoint:

- Critical: a live transfer's firmware slot could be evicted and freed under it (an out-of-bounds read, or a null one).
  Now a slot a transfer reads is never let go, and the data path checks the buffer and the place.
- Every 32 KiB chunk re-admitted and re-walked the volume (a 4 MiB file: 129 GPT verifications, each holding the storage
  lock over several commands): now one call loads the whole file (thor_modem_file_load), with a ten-second bound.
- A directory entry whose first cluster was 0 read the root directory as data: the cluster is checked against the volume.
- A chain shorter than the file returned success with a short read: now EIO.
- The per-call lock could be made twice by two first callers: made once with a compare-and-swap; and the transport's lock
  is asked for before the admission uses it.
- Paths of the volume may be long: kTftpPath is 160 (the first draft's 96 refused the deeper mcfg trees).
- The host test's reader is the load API; the negatives' "fw" anchor was stale and two controls for the firmware volume
  were added.
Not done, and worth a later look: the whole file is read synchronously before the first answer (a multi-MiB file could
delay the modem's first timeout); the reviewer's FAT harness (a synthetic volume over the real walker) is not yet in the
repository as a host test.
