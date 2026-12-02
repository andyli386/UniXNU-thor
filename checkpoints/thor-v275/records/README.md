# The record of v275's scripts

Every script here takes its files as arguments or finds the repository from the working directory (THOR_ROOT); none holds a
local path.

## The kernel's edits

`v275-kernel-edits.py <xnu-work> apply|check`: the three files changed since thor-v274 on the tree of thor-v274 --
bsd/kern/kern_exec.c (the sysctl kern.thor_touch_idle_ms), iokit/Kernel/MiniIOMobileFramebuffer.cpp (the brightness service
says its first sixteen sends and the resend after the panel's light; diagnostics only) and the witness line.  The C texts are
written with spaces and put into the sources with tabs.  `kernel/mkpatch275.py` is how the OS patch of this version was made
(the patch of v274 with 275 at byte 16).

## The sampler (`thor/libraries/sample263`, rebuilt: 146976 bytes, E80EADC1-8F08-30F4-A0A6-632E02950E23)

On the files of v274, in this order: `sampler/sampler275.py <sample263.c>` (the live wallpaper rests at 2 frames a second after
15 s without a touch, by the kernel's kern.thor_touch_idle_ms), `sampler/sampler275b.py <sample263.c>` (the globe's switch
itself is wrapped where UIKit counts the switcher's keyboards), then `sampler/edit-sampler-test-275.py <run.sh>
<MercuryPosterExtension.m>` (the host test: the test gives the library its own touch-idle answer; three seconds without a
touch in the test are fifteen on the phone).  The library was rebuilt with its build script (`build-sample263.sh`).
