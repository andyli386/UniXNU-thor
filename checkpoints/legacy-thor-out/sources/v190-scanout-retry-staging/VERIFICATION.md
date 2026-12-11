# v190 GPU scanout handoff retry candidate

`PongMetalScanout::start` now retries `IOServiceOpen(..., 0x4148)` only when the driver returns its explicit not-ready code `0xe00002d8`, for at most 100 attempts with a 10 ms interval. Other errors still enter the existing CPU fallback immediately. This addresses a startup ordering race where Metal discovery can run before `pong_scanout_initialize()` creates the handoff gate; the v189 log had exactly this code and no `actual framebuffer handoff available` line.

Host policy regression passed:

```text
PASS: retries only bounded not-ready handoff results; other errors fail immediately
```

The patch is staged only. It still needs the normal ObjC++/ARM64 build and boot-only image test. It does not touch phone storage.
