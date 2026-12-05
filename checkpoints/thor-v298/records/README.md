# Thor v298 SIM PIN presentation

The v297 console from 2026-12-05 11:14 (local time) contains a successful slot 1 UIM activation, then PIN1 required with three tries and ten PUK tries remaining. All seven requests from Settings returned a phone-service error before any PIN entry. The original diagnostic did not preserve the error code. The seven errors arrived 7.6–12.0 ms after their requests. NAS reported searching in all 16 samples. The 12, 18 and 35 second Settings samples shared the main run-loop stack (CFRunLoopRun and CFRunLoopServiceMachPort). Preferences continued to process the subsequent seven taps. The isolated console had zero Preferences exit records. CommCenter recorded 45,166 CPU wakeups in about 21 seconds. Recovery measured a battery temperature of 39.0 °C. Firmware returned EFI_NOT_FOUND at USB handoff stage 1 and the runtime USB console never enumerated.

Settings now waits for its status alert to finish dismissing, queries CoreTelephony asynchronously and passes the unique service-issued subscription for the selected slot to its native PIN presenter. It checks the current SIM state again before presentation. The diagnostic records an error category and numeric error code. The simulator uses a stand-in phone service to exercise the transition and immediate failure.

Private CoreTelephony interfaces were checked against the 22H374 system. The native system service, the modem, and their handling of the SIM credential are outside this patch. A native success acknowledgement alone does not establish that a PIN entry field was visible on the phone.

## Verification

The Settings simulator regression passed using iOS 27.0 and a stub telephone service. It checked the slot-specific action, suppression of a duplicate tap while the chooser was up, immediate native-service failure after dismissal, and the diagnostic shown for a missing subscription. The host also passed 350 modem checks, 9 Settings launch-list cases, the Settings component regressions, and all 5 image publication suites. Both loader checks reported 147 records already present and zero writes in the test fixture.

Image size is 96,624,640 bytes. SHA-256 is `e10eb9197f46265d225240d19859b7da21cae49e1f1ad12db122d57be2c99d2a`. Kernel UUID is `DFE7FDCB-53CD-3F47-9607-91E712A5C05B`.
