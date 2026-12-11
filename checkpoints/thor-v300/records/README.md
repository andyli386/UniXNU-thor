# Thor v300 native baseband board controller

## v299 physical device

The RAM boot left fastboot at 12:40:31 local on 2026-12-05. After the first Recovery transfer failed, a fresh bootloader session accepted the complete temporary Recovery image. The 13:03:51 capture matched the v299 kernel build, isolated 2,001,623 bytes of console and verified zero APFS device writes. A selected unified log from boot C6ABF007-ADAF-42DC-9BC5-7D3FD8A33ED3 contains 3,255 CommCenter and 1,408 Preferences rows.

* Slot 1 activation transaction 8 returned result and error zero at +101.495 s. PIN1 required was observed from +102.091 through +312.386 s with three PIN and ten PUK attempts left. All 14 NAS samples were searching with CS and PS detached.
* Preferences opened its SIM sheet at +214.573 s; three PIN actions at +216.825, +221.931 and +234.201 s each returned NSCocoaErrorDomain 4097 in getSubscriptionInfo. No native prompt call followed. HasBaseband returned true. The v299 PCI probe returned -1 twice. Its single unknown code covered both failures and successful lookups with a null iterator.
* CommCenter selected NoBBRadioModule / kNoBaseband. There were 34 reports of a missing subscription personality and an explicit missing slot-one personality. The archive identifies three remote-proxy 4097 errors in Preferences; it does not expose their private reason.
* No new Preferences crash report or Settings exit appeared. CommCenter had already woken the CPU 45,143 times in approximately 16 s at +54.756 s. Recovery measured 36.9 °C after the run; neither the peak temperature nor the cause of heating is established.
* USB handoff failed at stage 1, and the Mac live listener saw zero Thor CDC ports. The SIM evidence came from Recovery.

## Board interface

The existing device-tree baseband node only provides the launch flag. The v299 linked source has no native board provider backed by PAS4. The retained PAS4 worker now publishes the AppleBaseband board service only after authentication and verified SMP2P READY. It supplies the read-only board GetReset operation (22H374 selector 3) when the hardware is running, with no outgoing stop, fatal or shutdown indication. Other or missing hardware state yields NotReady. The connection requires the existing AppleBasebandPCI.user-access entitlement, present in the signed 22H374 CommCenter executable. There is no root exception. Unsupported selectors return an error. Withdrawal marks the board offline before termination and clients keep a safe reference until close.

The implementation neither registers a PCI transport nor supplies a subscription. Native client attachment, transport readiness, and eventual PIN presentation are distinct test milestones. No modem credentials are collected or sent. The Settings read-only inventory now includes the native board and IOResources, preserves individual return codes and honors the successful null-iterator case in Darwin 24.

## Validation

Driver commit 91129a1f166d is pinned by device integration commit dc7d1b8. The first checkpoint pass completed the XNU checkpoint, then stopped because the driver pointer still differed from the device repository commit. After committing that exact pointer and its build integration, the driver-only checkpoint passed. The copied build script matches the committed source.

The arm64 kernel built with UUID B61F705F-5ABD-3354-82EE-3E78870AB73E. The controller publisher, withdrawal function and late initializer are present in the linked kernel. The class initializer runs under the normal IOKit metaclass registration path. The sanitized host controller test exercised readiness, entitlement denial, native scalar GetReset, malformed/unsupported requests and withdrawal with an open client. Eight new hardware-state tests cover valid READY, unstable or missing inputs, stop, fatal and shutdown indications. The Settings simulator passed including hot insertion/removal, interrupted subscription lookup and duplicate-tap handling.

## Published image and physical trial

All 358 modem checks, nine launch-list checks, Settings host regressions, the UI simulator, all five publication suites and eight RAM transport cases passed. Both loader fixtures contained 147 already-current records and required zero writes. The verified release image boot-thor-unixnu-v300-unified.img is 96,632,832 bytes with SHA-256 07644076b250e581f3f642f5a475d4671c661ea1bc2c4fee5524a0e71f1007f5.

Recovery battery temperature before the trial was 37.0 °C. The targeted bootloader accepted the RAM image and left fastboot at 2026-12-05T13:30:15+08:00. The installation was untouched. The USB listener and the next-return read-only capture are active. No device-side board-client open, GetReset query, subscription or PIN dialog has yet been verified for this image.
