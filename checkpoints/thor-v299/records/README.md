# Thor v299 SIM status and native radio diagnosis

## v298 hardware evidence

The temporary recovery capture from 2026-12-05 12:07 local was matched to the installed kernel and previous raw console. It isolated 2,809,327 bytes. The recovery reader verified zero device writes. The matching unified-log boot UUID is AA413558-EF49-4519-B5D2-B6656BEF938E.

* Slot 1 UIM activation transaction 19 succeeded. The modem reported PIN1 required from +148.438 s through +358.699 s, with 3 PIN and 10 PUK attempts remaining. Slot 2 reported a card error. All 15 NAS serving-system replies reported registration state 2 (searching), CS 2 and PS 2 (detached).
* Settings opened the chooser at +145.726 s. The latest snapshot still said no card. The v298 chooser sampled once. Five later requests for slot 1 reached getSubscriptionInfo and each returned NSCocoaErrorDomain 4097. No native prompt call was issued.
* The unified log contains 4,405 CommCenter and 4,205 Preferences rows in the selected archive for this boot. PID 66 started NoBBRadioModule and reported kNoBaseband. It recorded 31 occurrences of “Subscription Context does not have corresponding personality” and identified slot kOne as lacking a personality. The server received and resumed connections from Preferences. Per-request reasons for the five interruptions were not established.
* No new Preferences crash report was identified. At +47.903 s CommCenter had already triggered a diagnostic for 45,750 wakeups at 2,826 per second, before the first Settings SIM button tap at +145.726 s. Battery temperature measured in recovery after the run was 40.0 °C. The wakeup report and recovery sample do not establish a heat source.
* The loader USB handoff reported SKIP at stage 1. Hardware evidence above came from Recovery.

## v299 source changes

The visible foreground SIM status sheet re-reads the existing 22-byte UIM snapshot once per second. A new eligible slot gains its PIN button. A removed or ineligible card disables its old button, including while the sheet stays open. The request path still validates the current card and a unique system-issued subscription before it asks for a native prompt. The subscription-interruption message now identifies the failed step.

The first user request samples the MobileGestalt HasBaseband answer and two native service classes visible to Preferences (AppleBasebandPCIControl and AppleBasebandPCIInterface). Values 1 and 0 denote presence or absence as seen by the caller, and -1 denotes an unknown result. This check only reads capabilities. The native radio transport and subscription provider still require integration.

Raw unified records and binary inputs remain in the Mac mini working directory. The new simulator regression exercises live insert/remove, native subscription lookup and interrupted-service behavior with fixture responses.

## Build and device trial

The signed Settings runtime passed the simulator regression, including the live card state and lost connection scenarios. The first simulator installation command timed out; the normal installer completed on the retry and the installed executable matched the tested binary. All 350 modem checks, nine launch-list cases, Settings host tests and all five publication suites passed. The loader saw 147 already-current records and zero writes in both fixtures.

The 96,624,640-byte image boot-thor-unixnu-v299-unified.img has SHA-256 90be18daec819bc43be84034bd8849fa4d7a892c7ea13ba5527bcac9cd7883cb. The USB sender accepted the boot-from-RAM operation. The previous fastboot interface disappeared at 2026-12-05T12:40:31+08:00; the live console listener and next-return capture were armed. This records transport completion only. Screen presentation, native PIN entry and cellular registration require device evidence. The installed v298 boot partition was preserved.
