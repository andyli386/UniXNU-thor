# v189 cellular admission staging

This isolated source patch adds read-only, fail-closed inherited ICC admission diagnostics to the v188 candidate's PongPower sources. It does not modify the v188 sources, images or release records. No phone operation is part of this staging task.

`ThorModemIccAdmission.h` supplies a bounded diagnostic snapshot and blocker mask. CMD DB descriptions and DDR statistics retain their source identity; they never become an inherited baseline. Descriptions replace prior descriptions, so incomplete observations cannot accumulate into completeness. Required baseline coverage is all six BCMs in active, wake and sleep sets; the observed baseline and owner coverage remain zero, the inherited voter is unknown, and epoch is unavailable. There is no trusted-baseline importer or admission setter. `authAllowed` is permanently false.

The staged `PongPlatformResources.cpp` records snapshots at CMD DB, DDR statistics and the PAS auth gate. `powerLock` protects the entire inventory and logging operates on a copied snapshot. The existing `modemIccHeld` flag is never set true; the gate additionally requires the snapshot's false `authAllowed`. The new layer performs no hardware access or RPMh transaction. The baseline's existing `PongProbeRecord` shim is a no-op; this patch calls its SKIP API but cannot claim persistent panic snapshots.

The current sources expose no documented inherited BCM baseline or owner-handoff interface. Advancing to a real admission implementation requires:

- An authoritative readback/handoff protocol identifying the inherited APSS voter and all ACV, MC0, CE0, SN3, SN0 and SH0 votes for active/wake/sleep, including ACV enable/performance bits and numeric x/y fields.
- A consistent snapshot epoch or equivalent serialization, and explicit transfer of each prior owner's contribution/lifetime. CMD DB, 18-DRV DDR statistics and reusable TCS command data are insufficient.
- An owned aggregate merge, VCD-preserving batch/commit and acknowledgement protocol that retains ownership on timeout and releases only the modem contribution.

Portable negative tests and an isolated ARM64 object compile can be run with:

```sh
python3 tests/run-host-tests.py
python3 tests/compile-arm64.py
```

Outputs go to this staging directory's `build/`. The ARM64 compile reads the existing v188 prepared headers and writes only the staged object, without replacing an archive or image. These checks establish source behavior and compilation only; no hardware validation is claimed.
