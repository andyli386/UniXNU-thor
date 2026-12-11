# v190 surface import retention candidate

The candidate changes only the optional PongMetal surface-import hold policy. Ordinary completion pruning retains an import for 5 seconds instead of 1 second; the existing 64-entry and 64 MiB bounds remain. `trimHeldImports(true)` is unchanged for device pressure, explicit display-idle release, and retry after allocation failure. In-flight owners continue to retain their own backing.

The change targets the observed v189 pattern of 18.4 MiB surface imports followed by repeated 64 MiB BO PREP/PREWARM and 16–29 ms wire operations. It is a performance hypothesis, not proof that the entire 120 Hz deficit has one cause.

Host check:

```text
PASS: ordinary completion retains a recently reused import; TTL, pressure-style all trim, and 64-entry bound hold
```

The source patch still requires the normal ARM64/ObjC++ kernel build and a boot-only image before device testing. No phone partition is modified by this staging directory.

Patch applicability was checked with `patch --dry-run -p1` against the v187 display source and succeeded.
