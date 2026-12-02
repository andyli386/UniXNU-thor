# Building the Thor port

Everything of the port lives in one directory tree and, inside it, in a few git repositories that all keep
upstream's layout, so that a change can be offered upstream as a pull request from the fork:

```
<root>/src/UniXNU-thor      this repository: the Thor device repository (fork of SFZ97/UniXNU-thor). thor/ is this directory
   drivers/<D>/             twelve driver submodules; eight of them on thor/main of their own forks (Thor's change), four at upstream commits
   refer/, apple/           ignored local folders: the pinned reference sources and Apple's components
<root>/src/uefi-pong        the UEFI firmware (fork of Chengdong-Yu/uefi-pong)
<root>/src/UniXNU           the upstream build-system repository (fork of UniXNU/UniXNU)
<root>/src/uefi-publish-20261117/darwinboot   the loader (a worktree on thor/main of the fork of Chengdong-Yu/pong-darwin-boot24)
<root>/inputs/              decrypted IPSW components, signed libraries, private firmware inputs, tools, the image template
<root>/work/<release>/      working copies: generated, disposable
<root>/images/<release>/    boot images with their kernels and records
```

`thor/env.sh` finds the root from its own location and exports it (`THOR_ROOT`, `THOR_REPO`, `THOR_PONG` — the
device tree, which is this repository —, `THOR_INPUTS`, `THOR_WORK`, `THOR_IMAGES`, `THOR_PY`, `THOR_JOBS`, and the
`PONG_*` inputs the device scripts look for). No file here names a machine or a user.

## One branch in every repository: `thor/main`

Each repository has the user's fork as `origin` (`git@github.com:andyli386/<name>.git`) and the upstream as
`upstream`; its local `main` mirrors the upstream. Every fix is committed on `thor/main` in the repository it
belongs to, and pushed to the fork once it is verified. No other branch is made.

| Change | Where it is committed |
|---|---|
| The device tree (scripts, kits, configurations, userland sources), the kernel patch series, the records, this build system | this repository |
| A driver | the driver's submodule, on `thor/main` of its own fork |
| The UEFI platform for the phone | `src/uefi-pong` |
| The loader | `src/uefi-publish-20261117/darwinboot` (the fork of `pong-darwin-boot24`) |
| The build system of the upstream project | `src/UniXNU` |

A pull request to an upstream repository is opened from `thor/main` of its fork. The old `thor/*` topic branches of
2026-11-17 that still exist on the forks are not used.

## One version, three commands

```sh
source thor/env.sh
$THOR_PY -I thor/bootstrap.py thor/versions/v247.json                 # 1. create work/v247-unified
thor/build-kernel.sh $THOR_WORK/v247-unified                          # 2. compile the kernel (two to four minutes from scratch)
$THOR_PY -I thor/package.py thor/versions/v247.json --work $THOR_WORK/v247-unified --publish    # 3. package, verify, publish
```

1. `bootstrap.py` creates the working copy from the sources and the inputs; nothing is cloned from an older working
   copy. It makes `device/` (the device repository through links, with a real copy of `scripts/` so that build
   outputs stay out of the source tree), the build-tree skeleton (the device repository's own
   `build-ipados18-pong-macos.py --prepare-only`), the kernel source tree (the pinned Apple XNU checkout, the recorded
   patch series, the version's kernel tree checkpoint — **compared with the recorded tree hash**) and `runtime/`
   (the libraries rebuilt from `thor/libraries/` and compared with the digests in `thor/libraries.json`, the signed
   ones copied from `inputs/signed/`). It writes `recipe.json`.
2. `build-kernel.sh` compiles the kernel with the device repository's build script (`SKIP_ALL_XNU_PATCHES=1`: the tree
   already carries every patch) and prelinks it, with the storage bindings this build made and the Apple kext closure
   from `apple/` in the device tree.
3. `package.py` takes the parent image from `images/`, replaces the kernel, the device tree, the manifest and the
   menu of the template image, trims the volume, verifies the result and writes the image and its record. It needs no
   older packaging script: the format helpers are in `thor/thorimage.py`.

A working copy can be deleted at any time and is back in a few seconds.

## Making the next version

1. Copy `thor/versions/v247.json` to the next number and change `version`, `release`, `title`, `parent` (the previous
   image in `images/`), `parent_sha256`, `chosen` and `manifest` (what the image's manifest says about this version).
   `chosen` adds `/chosen` properties to the parent's device tree; `"chosen_removed": ["name", ...]` takes ones away
   (v248 took `thor-camera`); the manifest's `chosen_selectors` must then name exactly what is left.
   `"replace_args": {"fb_filter=0": "fb_filter=1"}` (v251) replaces tokens of the boot command line: each source token
   must be there once, the destination not there before, and the line stays within 1023 bytes.
2. Add to `kernel_strings`: `new` for messages this kernel prints and its parent did not, `gone` for the parent's
   that are no longer there; move earlier `new` ones into `carried`.
3. `bootstrap.py` with the new file (the `checkpoint` is still the previous one, so the tree starts from it).
4. Change the kernel under `work/<release>/build-tree/.cache/xnu-work/`; drivers in their submodules under
   `src/UniXNU-thor/drivers/`; library sources under `thor/libraries/`. A library that changes gets a new name and an
   entry in `thor/libraries.json` with its digest after the first build; `runtime/env.sh`, made by `bootstrap.py`,
   tells the kernel build which library is embedded. (v251 kept the names of the log capture and the probe library
   and changed only their digests and notes: the kernel's macros name them, and the new lines name v251.) A working
   copy is made once: `bootstrap.py` refuses to make it again while `work/<release>` exists.
   What a host test prints goes into the package record (`host_tests[].output_bytes`) and the record is compared
   again at the next run: a test must print the same on every passing run (v253's sampler test printed its counts;
   it prints fixed lines now and shows the details only when a check fails). When a block of the kernel is edited,
   its `#ifdef` guard line belongs to the edit: v253's injection block of the display library was left under the
   guard of v246 and compiled out, and the check of the kernel's strings (`kernel_strings.new`) caught it.
   A second image of the same kernel is made from the same working copy with another version file whose `chosen`
   differ (`thor/versions/v252s.json`: v252 with `/chosen thor-display-modes = 1`; `package.py … --publish` puts it
   in `images/v252s-unified/`): the kit of v252 carries it as the image to try when v252 shows no picture.
5. `build-kernel.sh`, then `package.py --publish`.
6. Record the kernel tree: **first set `"checkpoint"` in the version file to the new name (`thor-vNNN`)**, then
   `$THOR_PY -I thor/checkpoint.py thor/versions/vNNN.json --work $THOR_WORK/vNNN-unified` writes
   `patches/xnu-ipados18/checkpoints/<checkpoint>/` (the tree beyond the series, round-trip checked) and the
   commit and branch of every driver submodule; it refuses uncommitted driver changes and never replaces a
   checkpoint that exists (on 2026-11-28 a run with the old name left in the file overwrote the v247 files; they
   were restored from git).
7. Commit on `thor/main` in each repository the change belongs to and push to the forks.

## An OS patch: a change of the system volume travels in the boot image (since v249)

The system volume — the "OS" window of SHNGROOT, a raw APFS image of 0x198000000 bytes — is mounted read-only by the
port, so a change to it cannot be made on the running phone. It is made in a copy of the window on the Mac, and the
4 KiB blocks that differ travel as one file in the boot image's FAT volume; at boot the kernel streams that file
from boot_a and the storage transport applies it before it publishes any window. v249's (refused), v250's (the
keyboard resources, the wallpaper catalog and Freeform's Metal device), v251's (the Metal client list) and v252's
(the patch of v251 under its own number: on the phone every record is already new) travelled so.
Each patch must be made for the version being packaged (`os_patch.py make --version NNN`).

## The display modes (since v252) and the canvas (since v253)

The framebuffer driver publishes its modes as a real display driver does (`publishModes()` in
`iokit/Kernel/MiniIOMobileFramebuffer.cpp`: `ElementData` with each element, a preferred timing, `DisplayWidth`,
`DisplayHeight`, `PixelClock`, `DisplayAttributes`). `/chosen thor-display-modes = 1` selects the publication of
v251 (`publishModesPlain()`); anything else, or no property, the new one. **Neither gives 22H374 a mode it uses**: on
the phone (v252, 2026-11-29 20:02) backboardd still logged "Display 1 current mode (16383 x 16383), preferred mode
(0 x 0)". The registry is not where the render server's size comes from.

It comes from a preference of the data partition. IOMobileFramebuffer of 22H374 reads `canvas_width` and
`canvas_height` of `com.apple.iokit.IOMobileGraphicsFamily` when a process opens the framebuffer
(`CFPreferencesCopyAppValue`; without them, the properties `canvas-width` and `canvas-height` of the service) and
keeps them as the size of its canvas, which `-[CAWindowServerDisplay bounds]` reads in backboardd. On the phone lay
`/var/mobile/Library/Preferences/com.apple.iokit.IOMobileGraphicsFamily.plist` with 1206 and 2622, written once in a
boot before v249: so the render server drew 1206x2622 from v242 to v252 and the panel driver enlarged every frame
(the jagged text, and about 17 ms of kernel processor time a frame).

`libpong-display-v253.dylib` in backboardd (which runs as mobile, the owner of that file; `thor/libraries/display253`)
makes the two keys say what `/chosen thor-display-canvas` names through CFPreferences itself, at backboardd's start
and before the window server opens the framebuffer: 0, or no such property, removes the keys (the panel's own size,
1440x3200 at 3x); any other number is written as the canvas with the width of the identity's shape (2622 gives 1206:
the image v253s). The kernel stages the property as four bytes in `/private/var/pong/thor-display-canvas`. In the log:
`THOR DISPLAY V253: staged …; canvas=0 the panel's own size (/chosen thor-display-canvas = 0) (and the canvas file
is staged)`, then `PONG PROBE backboardd[…]: Pong Probe: display v253: the canvas of IOMobileFramebuffer was a size
(1206x2622) and is now nothing (-1x-1): written through cfprefsd`, backboardd's `StartWindowServer: initial main
screen size:{1440, 3200}`, swap lines with surfaces of 1440x3200 and `PONG SCANOUT: native CPU 1:1`.

The thread sampler `libpong-sample-v263.dylib` (`thor/libraries/sample263`) is in backboardd, SpringBoard, kbd,
Preferences, MobileNotes, Freeform, InputUI, BackgroundShortcutRunner and Reminders: `PONG SAMPLE` lines say how much
processor time a process used in a second (200 ms or more) and, after such a second, where its four busiest threads
were found in the next one: each is looked at sixteen times, at chance instants of the first eight tenths of the second,
and a line a thread tells its time with the user's part and the kernel's apart (`… 496ms in the second looked at (user 12,
system 484): 16 looks (the thread was stopped for at most 130 us at a time): 14x F1 <- F2 <- F3 <- F4; 2x …`), followed
by the whole stack of the first place, every frame by its place in its image (`UIKitCore+0x1234abcd`), which is the same
whatever address the shared cache is loaded at, with dladdr's name after it when it has one that is not `<redacted>`.
A look stops a thread only for two calls and a read of its own stack. One look every hundred milliseconds would stand
at the same phase of the 120 Hz frames each time: the instants are left to chance. The first 40 busy seconds of a process
are told, then one in four; a report tells one second and always has its threads. The library's own thread is never
looked at. **Since v263 a watch is made only when the right of the thread's port could be kept, and a right is let go
with `mach_port_deallocate`: until v262 the sampler ended SpringBoard twice at every boot (a thread that ended between
the listing of the threads and the watch took no right, and the letting go of the watch named a freed port, which is
`EXC_GUARD` `kGUARD_EXC_INVALID_NAME` on iOS).** Since v263 the host test's program asks for the guard exceptions
this Mac does not deliver by default and runs the race on the sampler's own thread. Once in every process, at its 12th tick, what a call into the kernel costs is measured on the library's own
thread: `cost of a call in <process> (wall us and processor us for one call): getpid 1.20/0.80; sysctlbyname …; a message
sent and received by itself …; thread_info of itself …; a sleep of 200 us …; the wake of another thread and its answer
…; the other thread used 6.00 us a round`, and right after it the cost of a change of thread (`cost of a dispatch in
<process>: a thread that only runs in user mode was stopped 20 times of 20 (thread_suspend returned after a median of 7 us
and at most 10 us; 20 of the stops found it in user code, the first at Image+0x…!symbol+0x…; the thread used 28747 us of
user time and 58 of kernel time), and 20 times while 8 threads run at the lowest priority of service (…); a thread woken
answers after a median of 2 us (…) and with those threads running after a median of 2 us (…); time as the kernel counts it
for this thread: 2 ms in user mode were 1999 us of user time and 1 of kernel time, and 500 calls of sysctlbyname 52 and
176`). In Notes, Settings and Freeform the names posted to `NSNotificationCenter` are counted (`Pong Sample: v263:
notice: "<name>" posted N times in the last second …; posted from: Image+0x…`). In Reminders, Freeform, Notes and Settings
the views of the keyboard's host are read 250 ms after UIKit's last change. **The system keyboard is laid out, drawn and
touched in the application's own process**, so in the same four processes eleven methods are wrapped and what UIKit made
is read after its work: the screen traits of the keyboard, the size computed for an input mode, the input mode at a show,
the frames of the views with the views below the star and its keyplane view, the keyplane before and after a change, the
key each hit test finds, what the star is asked for by `setKeyplaneName:` with the name it held and the one it holds
after, and since v262 what the controller of the input modes holds when the globe asks for the next one
(`-[UIKeyboardInputModeController nextInputModeInPreferenceListForTraits:updatePreference:skipEmoji:]`: the keyboard's
mode, the modes enabled, active and selectable, the last used, the one planned and the one taken; at most 40 asks) and
forty lines of sizes and of shows (six before) (`Pong Sample: v263: keys: …`); nothing is sent to an object that does
not say it answers. The reference size of the screen is asked once of GraphicsServices and MobileGestalt, after the first
line of the keyboard and never before (**v259 asked first and sent `count` to the canvas sizes, which are data: Notes,
Settings and Reminders died nine times**). **The keyboard's container is 414 points wide where the panel is 480:** UIKit's
screen traits are right (480 by 1066.667), but `+[UIKeyboard defaultSizeForInterfaceOrientation:]` and
`+[UIKeyboardLayoutStar keyboardSizeForInputMode:screenTraits:keyboardType:]` return 414 (the class of the device), and
`UIKeyboardAutomatic` is 414 wide around a keyboard laid out for 480. Since v261 the width they return is raised, when it
is smaller, to the screen's as MobileGestalt gives it (1440 over 3) in the four traced processes; **since v262 `libpong-kbdwidth-v262.dylib` (`thor/libraries/kbdwidth262`) does the same in SpringBoard and in every application**
(one hook, `+[UIKeyboardLayoutStar keyboardSizeForInputMode:screenTraits:keyboardType:]`; not for a floating or a split
keyboard; the height stays; quiet where UIKit is not there; `PONG KEYBOARD` lines). An abort of the process says its
frames (`Pong Sample: v263: abort: signal 6; the frames of this thread, innermost first: Image+0x… …`), and the reason
of an exception keeps its bytes outside the lower code page as `\xHH`. The look of v254 at the keyboard (which asked
UIKit for the application, its windows and the screen) killed every process in which it began; it is gone since v257.

**When a sampled frame is to be found in the cache, read the image's base from `images.txt` of the cache and
disassemble at base + place** (the slide of the boot does not matter): that is what v254's lines are for.

1. The base: **the system window as the phone holds it.** The first patch (v249) was made from
   `inputs/private/os-window-as-installed.img`, the OS window of the userdata image of 2026-11-14, and was refused on the
   phone: its window is at container transaction 462 and has been since before v233 (the kernel's log says so:
   `disk1 checkpoint search: largest xid 462`). So read it first, with the kit for the other Mac
   (`work/flash-kit-v249/os-window-kit/`: `collect-os-window.sh` has the phone hash its window in 1632 chunks of 4 MiB
   and reads only the chunks that differ from a reference list, `oswindow.py` checks every piece against the phone's own
   hash), then `python3.13 -I log-kit/oswindow.py reconstruct --reference log-kit/as-installed.sha256 --phone <capture>/phone.sha256
   --capture <capture> --output <a writable clone of the reference image>` gives that window as a file (for v250:
   `inputs/private/os-window-capture-20261129-094216`, 25 chunks, rebuilt as `work/os-patch/os-window-phone.img`, first
   16 blocks sha256 `5f6d346b…`). A patch is good only for the window it was made from. **For the version after a
   patch that was applied, the base is the window that patch made**: the working copy of the version before
   (`work/os-patch/os-window-phone-work.img` is what v250 left, transaction 469; `os-window-phone-v251.img` what
   v251 leaves) — the kernel log confirms it with `disk0 checkpoint search: largest xid …`. Take a working copy with
   `cp -c`, attach it read-write and mount it **without ownership** (that is what allows writing into Apple's
   directories).
2. Add what the change needs. Files keep or get root as their owner although the mount is without ownership: an existing
   file is overwritten in place (same inode) and a new root-owned one is made by renaming a root-owned file into its
   place, because a file created there belongs to uid 99 on the phone, which the Metal plugin and the UI adapter refuse
   (`place_file` in `thor/phone_resources.py`, `thor/metal_clients.py`). For the phone resources of the keyboard:
   `python3.13 -I thor/phone_resources.py copy --donor <OS image of the iPhone restore> --manifest <its BuildManifest.plist>
   --target-root <the mounted copy> --set keyboard --report <json>`. For the wallpaper of a phone persona:
   `python3.13 -I thor/wallpaper_resources.py copy --donor … --manifest … --target-root … --class 402w-874h@3x~iphone`.
   To let processes have a Metal device: once, `thor/patch_adapter_clients.py` (the adapter that reads the old list
   from another file; `inputs/signed/libpong-ui-v250.dylib`, named in `thor/libraries.json`) and
   `python3.13 -I thor/metal_clients.py --target-root … --process Freeform`; from then on the list is set in place
   with `python3.13 -I thor/metal_clients.py --target-root … --set --process A --process B …` (v251). Unmount and
   detach. **The fallback after a patch that changed the Metal client list is the image whose adapter reads
   `PongAdrenoMetal.client0` (v250 or later), not v249: booted on that system volume, v249 leaves the GPU desktop
   off.**
3. `python3.13 -I thor/os_patch.py make --base <as installed> --modified <the copy> --output <patch> --version NNN`
   lists the blocks (one record to a block: 925 for v249); `show <patch> --all` prints them. Test the patch with the
   code the kernel runs: `clang -O1 -o harness thor/tests/os_patch_harness.c -I <kernel tree>/bsd/kern`, then run it
   on another clone of the base: the copy it leaves equals the modified window and a second run writes nothing;
   `S<n>` stops after n writes and the next run continues, `T<n>` tears a write. After packaging,
   `bash thor/tests/loadtest.sh <kernel tree> <binary>` builds the test of the transport's read (a copy of its code
   that the script compares with the driver) and runs the same apply with the patch taken from the built image.
4. In the version file: `"os_patch": {"file": "inputs/private/os-patches/…", "sha256": …, "bytes": …, "records": …,
   "window_bytes": …, "what": …}`. `bootstrap.py` copies the patch into the working copy as `os-patch.bin`;
   `package.py` writes it into the image as `/efi/unixnu/os-patch.bin` (the first member written, so its place is
   the template's), builds once more with the device tree naming its place in boot_a (`/chosen thor-os-patch-offset`
   and `thor-os-patch-bytes`), and checks that it did not move. The manifest and the record name the patch. Since
   v250 the parent may name an OS patch of its own: its place and length are replaced, and the patch must have been
   made for the version being packaged.
5. In the kernel: `bsd/kern/thor_os_patch.h` (included at the end of `kern_exec.c`; the kernel carries the code
   only, never the patch: a 3.8 MB payload did not fit under the prelink base). In `drivers/NativeUfs`:
   `PongUfsTransport.cpp` reads the two properties, asks the firmware LUN and calls the apply before any window is
   published; `RootCommands.h` allows reads of boot_a inside the patch's blocks only; `ModemFirmwareBounds.h` names
   the partition (boot_a: 4 KiB blocks 131334..180485 of LUN 4). `PONG_UFS OS PATCH V249:` and `THOR OS PATCH V249:`
   lines in the boot log say what happened. The kernel does not parse the FAT volume: the file has to be in one
   piece, which `package.py` checks.

Nothing is written on the phone unless every record is, there, exactly the original bytes or already the new ones,
and the first blocks of the window are those of the installed image (or already of the new one); otherwise the
boot goes on unchanged. Every record is read back after it is written. The patch is not atomic: if the phone loses
power in the middle, the next boot finds part of the records new and writes the rest before anything is mounted.
If a record does not match (the window on the phone is not the base the patch was made from — this is what happened to
v249), read the window as in step 1 and make the patch from that; `python3.13 -I thor/os_patch.py apply <patch> --dry-run`
also works directly against a phone in TWRP (the same checks, the same order) for when an image cannot be booted.
A temporary `fastboot boot` of an image with a patch does not apply it (the file is read from boot_a), and from v250 on
such a boot leaves the GPU desktop off, because the adapter reads a file the patch brings: flash, do not fastboot-boot.

## History that was never pushed

Until 2026-11-28 most of the port existed only on one machine: as uncommitted changes and as commits that reached no
remote. All of it is on `thor/main` of its repository now. The final states are ordinary commits; the older lines
are merged as history through merge commits whose tree is the branch's tree, so the content of each branch is exactly
what was built and verified:
- this repository: the main of a clone of the upstream device repository (2026-10-30 to 11-15), the local
  repository "UniXNU-thor-18" (2026-11-10), the first local repository called UniXNU-thor (2026-10-29 to 11-12) and
  the October repository of the same name (the first-generation bring-up tooling, an incomplete clone);
- the driver repositories: the topic branches of 2026-11-17 and 11-18;
- `src/UniXNU`: the branch thor-ios16-migration (2026-10-29 to 11-07) and a working copy of October and November.
In the copied commits a personal author identity is replaced by the noreply one, and the phone's serial, home paths
and the personal name and e-mail in file contents and messages are replaced by placeholders. The unaltered originals
stay in bundles under `archive/git-history-20261128/` of the project directory; they are not published.

## What is where

| File | Content |
|---|---|
| `env.sh` | The layout, as environment variables |
| `bootstrap.py` | Creates a working copy from the sources and the inputs |
| `build-kernel.sh` | Compiles the kernel of a working copy and prelinks it |
| `package.py` | Packages, verifies and publishes the boot image |
| `checkpoint.py` | Records the kernel tree checkpoint and the driver pins of a version |
| `os_patch.py` | The changed blocks of the system window as one file: make, show, apply (a phone in TWRP, or an image) |
| `phone_resources.py` | Adds the resources of an iPhone restore of the same build to the guest's frameworks (the keyboard layouts) |
| `tests/os_patch_harness.c` | The OS patch code of the kernel, run against an image file on the Mac |
| `tests/boot_image_loader_test.c`, `tests/loadtest.sh` | The transport's read of the patch from boot_a, run against the built image |
| `thorimage.py` | The image format without older scripts: Android v4 boot image, the FAT16 volume, trimming, the menu, the Mach-O helpers, the device tree |
| `libraries.json` | Every library the kernel embeds: where it is built from or copied from, and the recorded digest |
| `libraries/<name>/` | Sources, build scripts and host tests of the injected libraries (the latest version of each; older ones are in `checkpoints/`) |
| `versions/vNNN.json` | One version: its parent, title, device-tree properties, manifest changes and the kernel messages packaging checks |
| `thor-gpu.defconfig` | The kernel configuration |
| `abi/BootArgs.h` | The loader's command-line ABI (1024 bytes), read by the menu check |

## What was verified on 2026-11-28

- Bootstrap, kernel build and packaging ran in a sandbox that denied every access to the old project directories.
- Packaging the members of the v247 image as shipped reproduces that image byte for byte (sha256 `4092ce88…`).
- `bootstrap.py` reproduces the v247 kernel source tree exactly (tree `a9192b569462…`) and the five rebuilt libraries
  byte for byte.
- With this repository as the device tree and the drivers as submodules: the same kernel as with the tree the
  images were built from so far — 1043 of 1044 compiled objects identical (the last is `version.o`, the build time),
  all 53 members of the seven native driver archives identical, the prelinked kernel different only in the version
  time and the working copy's path.
- A kernel rebuilt from scratch is not byte-identical to the one v247 shipped. The source trees are the same and
  1032 of 1044 objects carry the same code and data as the shipped kernel's. Eleven objects differ (`osfmk/kern/clock.c`,
  `ledger.c`, `debug.c`, the six `kdp` files, `console/video_console.c`): the old build's sanitizer ignore list
  named the tree's location of v202, so it matched nothing and those files were compiled with integer-overflow
  checks the sources mean to exclude; the new build follows the sources and is about 8 KB smaller there. The rest is
  the build time and the source paths embedded in the kernel. That kernel has not run on the phone.
- The record of v247 as shipped names the log capture library's digest under `console_sha256`; the new packaging
  writes the console library's.
- v247 was installed from `images/v247/` on 2026-11-28 at 18:31: its first boot panicked about 43.6 s after boot, the
  second reached the system and Wi-Fi joined. v248 is the first version made here (`images/v248-unified/`, sha256
  `bd87ca7c…`, kernel UUID `253D732E-…`): the same kernel sources except `osfmk/kern/thor_witness_v235.h` (the first
  page of a panic names the fault) and a device tree without `/chosen thor-camera`, so the camera inventory of v247
  does not start. It passed every check of `package.py`; it has not run on the phone at the time of writing.

## What was verified on 2026-11-29

- v249 on the phone: it boots, and its OS patch was refused (the base was not the phone's window: see "An OS patch"
  above). Its log is `work/flash-kit-v249/log-kit/logs-20261129-001526/`, read with the log kit for the other Mac
  (`collect-logs.sh`: raw and read-only, 11811 files).
- The phone's system window was read with the os-window kit: 25 of 1632 chunks differ from the image of 2026-11-14;
  the rebuilt file equals the phone's window in every chunk by the phone's own hashes.
- v250 (`images/v250-unified/`, sha256 `3f78639e…`, kernel UUID `A92F4B0F-…`): the patch of 4418 blocks run by the
  kernel's own code against clones of that window (applied, equal to the working copy, re-run writes nothing,
  refusals, interruption, torn write, buffers 1 to 256), the patch read from the built image by a copy of the
  transport's read, the adapter with one byte changed compared with v158 (imports, symbols, load commands). It passed
  every check of `package.py`; it has not run on the phone at the time of writing.
- v251 on the phone (log of 18:41, one boot of 2 h 29 min): the patch was applied (103 records, the system volume at
  transaction 473); no panic; the keyboard still lags and the text is not the native picture. What its log showed and
  v252 does about it is in `porting.toml` (`thor-v252`) and `thor/versions/v252.json`.
- v252 (`images/v252-unified/`, sha256 `4e12a8cd…`, kernel UUID `109C3C07-…`, checkpoint `thor-v252`, tree
  `e064050a`) and v252s (`images/v252s-unified/`, sha256 `eccca98e…`: the same kernel with `/chosen
  thor-display-modes = 1`): the patch run by the kernel's own code against clones of the window as v250 left it
  (applied, equal to the working copy, a second run writes nothing, the refusals, interruption and a torn write,
  buffers of 1 to 256 blocks), the patch read from the built image by a copy of the transport's read, the kernel built
  without a warning from its new code, every check of `package.py` for both images, the two flash scripts of the kit in
  their 16 stand-in situations.
- v252 on the phone (log of 20:02, one boot of 500 s): it boots and the patch was verified; the clusters are held and
  woken at the touch, but the picture is as before (the modes of the registry gave no mode: see "The display modes"
  above) and the keyboard still lags. What its log showed and v253 does about it is in `porting.toml` (`thor-v253`)
  and `thor/versions/v253.json`.
- v253 (`images/v253-unified/`, sha256 `0db5c2d4…`, kernel UUID `6DF28783-…`, checkpoint `thor-v253`, tree
  `badc5523`) and v253s (`images/v253s-unified/`, sha256 `be7d00ba…`: the same kernel with `/chosen
  thor-display-canvas = 2622`): the two new libraries under their host tests, the kernel built without a warning from
  its new code, the patch harness (16 of 16) with the kernel's code, the patch read from both built images by a copy of
  the transport's read (applied on the window as v250 left it, equal to the window as v251 left it; a wrong length
  refused with the window unchanged), every check of `package.py` for both images, the two flash scripts of the kit in
  their 16 stand-in situations. Neither image has run on the phone at the time of writing.

## What was verified on 2026-11-30

- v253 on the phone (installed at 09:57 from the kit's script, boot `1C27CD23-…`, log of 10:07, 10 to 323 s): the
  patch was verified (103 already new); the display library removed the canvas through cfprefsd (`the canvas of
  IOMobileFramebuffer was a size (1206x2622) and is now nothing (-1x-1): written through cfprefsd`); the window
  server's display is 1440x3200, backboardd logged `initial main screen size:{1440, 3200} scale:3`, every swap surface
  is the panel's own size and `PONG SCANOUT: native CPU vector copy active`. The user confirmed crisp fonts and no
  black border. THOR LOAD: with nothing touched 27 to 30 frames a second at 460 to 530 ms a second (v252: 1.2 to 1.7
  processor-seconds). The keyboard still lags and is shifted a little to the right. The canvas preference is gone for
  good: an older image (v252) also draws natively now; v253s restores the canvas of 1206x2622.
- What the sampler of v253 said of the keyboard (282 lines): with the keyboard up in Notes and in Settings the app's
  main thread spends 950 to 980 ms of every second in one loop (AssistantServices, UIKit, a notification, the
  dictation language of the keyboard language, ICU and the bundle's localizations); kbd is light (174 to 201 ms).
  Which notification and which functions of UIKit, the lines could not say: v254 is made to say it.
- v254 (`images/v254-unified/`, sha256 `39596ce5…`, kernel UUID `1443087D-…`, checkpoint `thor-v254`, tree
  `c3b6443f`): the library under its host test (a burning thread's stack with every frame by its place in its image;
  a storm of 350 to 400 posts a second reported with the place it is posted from; the screen, a window of the keyboard
  and its views reported as stand-ins of UIApplication, UIScreen and the views place them), the kernel strings checked
  against the built kernel and the parent's (71 carried, 4 new, 3 gone), the patch read from the built image by a copy
  of the transport's read (applied on the window as v250 left it), every check of `package.py`, the flash script of
  the kit in its 16 stand-in situations. It has not run on the phone at the time of writing; its look at the keyboard
  through UIKit was tried with stand-ins only.
- v254 on the phone (installed at 12:17, log of 12:30): no panic; the patch verified. Notes (four launches) and
  Settings (three) were killed by the watchdog 4 to 5.5 s after their launch (`scene-update watchdog transgression …
  exhausted real (wall clock) time allowance of 10.00 seconds`), Photos once: the main thread ran the round below from
  the first seconds of the application. The same reports exist for the session of v253 before, so the fault was not
  v254's. The sampler's frames, named in the cache, gave the whole round: a block of AssistantServices →
  `-[UIDictationConnection dictationConnnectionDidChangeAvailability:]` → `-[UIDictationController …]` posts a
  notification → `-[UISystemKeyboardDockController updateDockItemsVisibility]` → `+[UIDictationController
  dictationIsFunctional]` → `-[UIKeyboardInputModeController isDictationLanguageEnabled:]` →
  `updateEnabledDictationLanguages:` (the language is not in the dictionary `DictationLanguagesEnabled`) →
  `suggestedDictationLanguagesForDeviceLanguage` → `-[AFPreferences _languageCodeWithFallback:]` (ICU, and the error
  "No language code saved, but Assistant is enabled"): the phone's `com.apple.assistant.support` holds no
  `Language Code`. The notification counter worked (no storm by itself); the report of the keyboard's place never came
  (the processes died first); kbd has no UIApplication. In the user's photographs the keyboard is wider than the
  screen (the globe key and the right column are cut by the edges).
- v255 (`images/v255-unified/`, sha256 `a6f857bb…`, kernel UUID `82F06890-…`, checkpoint `thor-v255`, tree
  `6e3f759a`): the dictation guard `libpong-dictation-v255.dylib` (`thor/libraries/dictation255`) in SpringBoard and in
  every application (the executable under `/Applications` or in an application's container; not after a process's
  twelfth start): four hooks in UIKit keep the answers to `isDictationLanguageEnabled:`,
  `dictationIsAvailableForLanguage:` and `suggestedDictationLanguagesForDeviceLanguage` for 30 s and let one tell of a
  changed availability a second through, so the round ends; its first answers are `PONG DICTATION <process>[pid]:
  Pong Dictation: v255: …` (any process, 4000 lines a boot). Verified on the Mac: the guard's host test with stand-ins
  of the two classes of UIKit, the kernel strings against the built kernel and the parent's (75 carried, 5 new), every
  check of `package.py`, the loader test, the flash script in its 16 stand-in situations. It has not run on the phone
  at the time of writing.
- v255 on the phone (installed at 13:30, log of 13:41): no panic; the patch verified; the guard armed in twelve
  processes with **three of its four hooks** (`suggestedDictationLanguagesForDeviceLanguage` was looked for on the
  class: it is a method of the instance); in SpringBoard, Photos and Reminders the questions of UIKit came (all
  answered no) and a second tell came 3 to 4 ms after the last and was held back; the user could type letters again
  but not switch the keyboard to its numbers. Notes and Settings still died four seconds after their launch, while the
  main thread was idle and no question of dictation had come. A report of CrashReporter for Settings 492 (EXC_GUARD,
  namespace WEBKIT) shows the main thread in `-[PSWebContainerView init]` (the About pane Settings opens on again) →
  UIKit's `WebKitInitialize` → `+[WebView initialize]` of WebKitLegacy, which calls
  `os_fault_with_payload(31, 0, "WebView initialized")` when `os_variant_has_internal_dont_use("com.apple.WebKit")`
  answers yes in an application: WebKit's ban of the legacy WebView on an internal install, and this port is taken
  for one. **v256 took this fault for the cause of the deaths; that was wrong (see v256 on the phone below).**
- v256 (`images/v256-unified/`, sha256 `f128a461…`, kernel UUID `C28ACF5E-…`, checkpoint `thor-v256`, tree
  `ad71f5c8`): the kernel does not raise that one fault (`bsd/kern/kern_exit.c`: namespace WEBKIT, code 0, that text;
  `THOR OS FAULT V256: … is not raised` says when it comes) and WebKit goes on with its ordinary initialisation; the
  guard (`libpong-dictation-v255.dylib`, rebuilt) has six hooks (the dictionary of enabled languages and the speech
  listener's languages kept too) and reports every tell that reaches UIKit; the sampler (`libpong-sample-v254.dylib`,
  rebuilt) counts a fresh thread with nothing, looks at the keyboard from the sixth second after a line that says the
  look begins, and keeps its text whole. Verified on the Mac: both host tests, the kernel strings against the built
  kernel and the parent's (80 carried, 2 new), every check of `package.py`, the loader test, the flash script in its
  16 stand-in situations. Installed at 14:33.
- v256 on the phone (log of 16:03): no panic; the patch verified (103 already new); the guard with 6 of 6 hooks in
  every process; its tells are event-driven (four in Reminders around the appearance and the switching of the
  keyboard), not a stream; `THOR OS FAULT V256` never came, and no death waited for it. **The cause of the crash of
  Notes and Settings since v254 is the sampler's look at the keyboard: the library of v254 asked UIKit, on the main
  thread, for the application, its windows and the screen, and every process in which it began was dead one to ten
  milliseconds later by a signal 6 (an abort: the exit reason is namespace 2 code 6), without a report.** In the log of
  v256 every death of Preferences (nine times) and MobileNotes (once) came right after its line `keys: the first look
  begins at t=…ms`; in v254 and v255 the look ran at the fourth second and both died at 4.0 to 5.4 s after their
  launch each time they were given the sampler (22 deaths in the three logs); the look never completed in any process;
  with the sampler of v253, which had no look, both lived. A user fault (`os_fault_with_payload`) is not fatal in this
  kernel: it goes to the crash reporter for a backtrace only and the call returns, so the change of v256 only spares
  that report (its comment is corrected in v257). Which of the look's questions ends in the abort is not known.
- v257 (`images/v257-unified/`, sha256 `fb15c315…`, kernel UUID `6E4ADE08-…`, checkpoint `thor-v257`, tree
  `19e9df8b`): the look is gone. The sampler is `libpong-sample-v257.dylib` (`thor/libraries/sample257`): the thread
  sampler and the notification counter as before; in Reminders and Freeform only, four methods of the keyboard's own
  views are wrapped (`setFrame:` and `layoutSubviews` of `UIInputSetHostView`, `setFrame:` of
  `UIRemoteKeyboardWindow`, `layoutSubviews` of `UIKeyboardViewControllerView`) and a quarter of a second after UIKit's
  last change the view and the views below it are read (frame, bounds, the views below: nothing is asked of UIKit
  otherwise) and reported when they changed, at most 10 reports, with one line before the first read (`PONG SAMPLE
  <process>[pid]: Pong Sample: v257: keys: report N at t=…ms: after …: v <Class> {{x,y},{w,h}} {{x,y},{w,h}}`, then
  `keys:   v.<i>.<j> <Class> …`). The kernel names the library v257 in its three places of `bsd/kern/kern_exec.c` and
  gives it to Reminders too; the dictation guard is v256's. Verified on the Mac: the sampler's host test (three reports
  as the stand-ins place the views, none while nothing changed; a program without the classes has nothing wrapped), the
  kernel strings against the built kernel and the parent's (79 carried, 4 new, 3 gone), every check of `package.py`,
  the loader test (APPLIED, rc=0), the flash script in its 16 stand-in situations.
- v257 on the phone (installed at 16:59, log of 17:24): no panic; the patch verified; Settings lived the whole boot
  and Notes no longer died at its launch. **Notes died twice more, in the background: 0.3 s after the user left it
  with the gesture of the home screen (28 s after its launch), by the same abort (signal 6, namespace 2 code 6),
  without a report that says from where.** The passive report of the keyboard's host view never ran (Reminders and
  Freeform were not opened). **The sampler of the render server made lines only until the 58th second (2 samples) and
  that of SpringBoard until the 64th (1 sample), while the render server used 200 to 1000 ms in 95 later seconds:
  the library's own thread was among the four busiest, it suspended itself, and a thread that suspends itself stays
  suspended.** So no line has said what the render server does with its processor time since v254. **What a frame
  cost in v257:** 24 to 57 frames a second with the keyboard and during animations (104 in two light seconds); the
  GPU executes a frame of the render server in 2 to 6 ms on the average and 27 ms at most (`[gpu slow]`: the CP's
  own timeline), every one of 714 frames of the Metal bridge took 8 ms or more from commit to completion; the GPU
  driver cleans the CPU caches of 134 MB of imported surfaces (seven whole-screen surfaces) before every submit
  (2.9 ms) and invalidates them after it (2.8 ms) on the submitting thread (`[gpu phase]`): about 6 ms a frame of
  pure cost; a frame goes from the render server's enqueue to ready in 8.5 ms (the median; 15 ms in one of ten:
  `PONG TOUCH FRAME`); the touch comes to the enqueue in 20 ms (the median; 68 ms in one of ten).
- v258 (`images/v258-unified/`, sha256 `2b222d15…`, kernel UUID `3602E61D-…`, checkpoint `thor-v258`, tree
  `6f9aa87a`): the sampler is `libpong-sample-v258.dylib` (`thor/libraries/sample258`): (1) its own thread is never
  read; (2) an abort of the process says its frames: a handler of SIGABRT reads the registers it is handed and the
  frame records above them, and a handler of uncaught exceptions, chained over the handler in place (again in the
  first seconds, after UIKit takes it), the exception's name, reason and call stack; every frame by its place in its
  image, found in the list of dyld (the slide taken from the image's `__TEXT`), not with dladdr; then the death
  goes on as it would have; (3) in InputUI six methods of `UIKeyboardLayoutStar` are wrapped (`layoutSubviews`,
  `showKeyboardWithInputMode:renderConfig:inputTraits:screenTraits:splitTraits:`,
  `reloadKeyboardWithInputTraits:screenTraits:splitTraits:`, `changeToKeyplane:`,
  `_didChangeKeyplaneWithContext:`, `keyHitTest:`); (4) the passive report of the host view runs in Notes and
  Settings as well. **v258 took the system keyboard for drawn in InputUI (com.apple.InputUI hosts its scene; kbd is
  the input-method service and links no UIKit): wrong, as its own log showed (below): its tracer sat in InputUI and
  never ran.** What was read on this Mac holds: UIKit names a layout star from the reference size of the screen
  (GraphicsServices: MobileGestalt's `screen-dimensions`, `main-screen-scale`, `MainScreenCanvasSizes`; on this
  device MobileGestalt has no product identity, "invalid product id") and stretches it to the room the application
  gives. **The experiment:** `/chosen thor-gpu-cache-parallel = 1` starts the GPU driver's parallel cache worker
  (`drivers/PongAdreno`, NativeAdrenoPublish.cpp; the walk of V173 that was never used: the caller and a worker
  thread each take half of an imported surface of 16 MB or more); it had never run on the phone: a wrong frame or a
  stopped boot was to be laid at its door first. Verified on the Mac: the sampler's host test of four programs (the
  burning thread in at least ten seconds and the library's own thread never read; the storm; the keyboard's layout
  read after the stand-ins' work; the host views three times; a program without the classes; two programs that ended
  by an uncaught exception and by abort, both saying their frames and both still dying of SIGABRT), the kernel
  strings against the built kernel and the parent's (80 carried, 5 new, 3 gone), every check of `package.py`, the
  loader test (APPLIED, rc=0), the flash script in its 16 stand-in situations.
- v258 on the phone (installed at 18:49, log of 19:00 to 19:04): no panic; the patch verified; Notes and Settings
  lived at their launch. **The parallel walk of the GPU driver is right: the picture was fine, `PONG GPU CACHE
  WORKER: samples=111616 assisted=111616 … worker=1`, and `[gpu phase]` says publish 2.0 to 2.3 ms and acquire
  2.1 to 2.3 ms a frame (2.9 and 2.8 in v257).** **The keyboard is the application's own:** MobileNotes' stacks run
  in `-[UIKeyboardLayoutStar touchDown:executionContext:]` and `keyHitTest:`, and its window holds
  `UIRemoteKeyboardWindow` (480 wide) > `UIInputSetHostView` > `_UIKBCompatInputView` > `UIKeyboardAutomatic`
  (**414 wide**: at x = 33 when it comes and at x = 0 later: the drifting that ends in place) > the star. kbd's log
  names the input mode `en_US` all session: the Chinese keyboard was never asked for. **Notes died in the background
  by an abort: `NSInvalidUnarchiveOperationException`, the reason in Chinese (printed as question marks), the call
  stack in LinkServices, LinkMetadata and AppIntents on a dispatch queue.** **The frames:** 37 a second at the median
  in the seconds with touches (one in ten under 11; 88 at most); from the touch to the enqueue 34.5 ms at the median;
  the render server uses 422 ms a second at the median (1183 at most), SpringBoard 167 (2444 at most), all processes
  together 1759 a second on the average (6352 at most): the processor is the limit, in every process. **The sampler
  itself disturbed:** a capture took 13 ms or more in one of ten samples of the render server and 246 ms or more in
  one of ten of SpringBoard, 837 and 1097 ms at most.
- v259 (`images/v259-unified/`, sha256 `69e595cd…`, kernel UUID `A6A17EC9-…`, checkpoint `thor-v259`, tree
  `505e37cd`): the sampler is `libpong-sample-v259.dylib` (`thor/libraries/sample259`): (1) eight looks a second at
  each of the four busiest threads of a busy second, each a stop for two calls and a read of the thread's own frame
  records, tallied by place; a line a thread tells the time of the second it was looked in, its looks, its longest
  stop, the places with their counts and the stack of the first place; (2) the keyboard tracer sits in MobileNotes,
  Preferences, Reminders and Freeform, on the six methods of v258 of `UIKeyboardLayoutStar`, its class method
  `keyboardSizeForInputMode:screenTraits:keyboardType:` and
  `-[UIKBScreenTraits initWithScreen:orientation:allowFloating:ignoreRemoteKeyboard:]`; every read asks the object
  first, for these are Apple's objects and a selector one does not know ends the process (the selectors of the eight
  methods and of every read are in the classes of UIKitCore of the phone's shared cache); (3) the reason of an
  uncaught exception keeps its bytes outside the lower code page as `\xHH`. `/chosen thor-gpu-cache-parallel`
  stays 1; the driver is v258's. The host test caught two faults before the phone had them: the hook of the traits'
  initialiser did not hand back what UIKit made (the next message went to the number 1 and the stand-in crashed), and
  reads went to objects unasked. Verified on the Mac: the sampler's host test of four programs (the burning thread
  the busiest in at least eight seconds with eight looks in each and never a stop of a millisecond; the library's own
  thread never looked at; the storm; the keyboard read in the application after the stand-ins' work: the traits, the
  size for an input mode, the input mode at the show, the views with those below the star and below its keyplane
  view, the key hit, the change of keyplane; the host views three times; a program without the classes; a program
  that ended by an exception whose reason is in Chinese and one that ended by abort, both still dying of SIGABRT; the
  same 925 bytes on every passing run), the kernel strings against the built kernel and the parent's (82 carried, 4
  new, 3 gone), every check of `package.py`, the loader test (APPLIED, rc=0; the clone equals the phone's window of
  transaction 473 block for block), the flash script in its 16 stand-in situations. Nothing of it observed on the
  phone at the time of writing.

- v259 on the phone (installed at 20:52 after two attempts that wrote nothing: the transfer of the TWRP image was
  aborted over USB and the phone stayed in fastboot without answering until it was restarted; log of 21:08): no
  panic; the patch verified; **the tracer of the keyboard ended every process in which the keyboard first appeared:
  its first act was the question to GraphicsServices and MobileGestalt, which sent `count` to the canvas sizes (data):
  `NSInvalidArgumentException: -[__NSCFData count]: unrecognized selector`, from `+[UIKBScreenTraits
  traitsWithScreen:orientation:]`. Nine deaths (Preferences 112.9, 115.8, 483.4, 856.9 s; MobileNotes 120.3, 124.6,
  497.1, 834.9 s; Reminders 666.4 s). No line of the keyboard's traits, size, input mode, views or keys was had.**
  **The profiles, the first with stacks:** in the boot (43 to 59 s, 88 s) the hottest thread of backboardd is the
  reader of the log capture (`libpong-logcap-v247.dylib`: `read`, and `sysctlbyname` for every line), 195 to 631 ms of
  a second; in the seconds of interaction the commit thread of Core Animation uses 320 to 503 ms of a second and the
  Metal bridge's `metal2vulkan-queue-wait` and `metal2vulkan-scheduler` threads 80 to 200 ms each. The queue-wait
  thread's stack: `vk_common_WaitSemaphores`, `vk_sync_timeline_wait`, `darwin_sync_wait`, `dw_wait_fence_raw`,
  `IOConnectCallStructMethod` into the GPU driver, whose `NativeAdrenoRing::wait` is a loop without a sleep (it polls
  the fence and cleans and invalidates its memory on every turn: a thread waiting for the GPU spends processor time for
  the whole wait); the commit thread is also found in the bridge's lowering of a frame (`RenderLowering::draw`,
  `tu_CmdBeginRenderPass2`) and in `nmb_render_pipeline_new_with_options`, which reads the shader cache store from
  disk while a frame is drawn. Two faults of the sampler: the watches stayed through quiet seconds (one thread with
  224 looks) and after the first twenty busy seconds the reports had no thread (SpringBoard's six later samples). And
  one look every hundred milliseconds stood at the same phase of the 120 Hz frames each time: the commit thread was
  found waiting in its run loop in 137 of 152 looks while it used 408 ms of the second.
- v260 (`images/v260-unified/`, sha256 `e62faa06…`, kernel UUID `1A7FC2F1-…`, checkpoint `thor-v260`, tree
  `bd36c5f1`): the sampler is `libpong-sample-v260.dylib` (`thor/libraries/sample260`): (1) the question to
  GraphicsServices and MobileGestalt is asked once, after the first line that has to do with the keyboard; each answer
  is read through the readers that ask the object first, and used as it comes; the reading runs in the host test with
  the answers of the test (a dictionary, a number and data), where it caught the second fault: an `autorelease` sent
  to the answers breaks the pool; (2) a watch is told or given up at every busy tick and begun again at a quiet one,
  and the next busy second is told by a count of busy ticks: every told report has its threads; (3) sixteen looks a
  second at chance instants, the tenths from one deadline to the next; (4) the first 40 busy seconds are told, then one
  in four. `/chosen thor-gpu-cache-parallel` stays 1; the driver is v258's. Verified on the Mac: the sampler's host
  test of four programs (the burning thread with sixteen looks in each of at least eight seconds, none a stop of a
  millisecond; the keyboard read in the application after the stand-ins' work and the question once after it; a
  program without the classes; the exception in Chinese and the abort; the same 1021 bytes on three passing runs), the
  kernel strings against the built kernel and the parent's (83 carried, 4 new, 3 gone), every check of `package.py`,
  the loader test (APPLIED, rc=0; the clone equals the phone's window of transaction 473 block for block), the flash
  script in its 16 stand-in situations. The kit holds v258 (not v259) as the image to go back to. Nothing of it
  observed on the phone at the time of writing.

- v260 on the phone (installed at 21:51, log of 21:59; after two attempts of v259 that wrote nothing: an aborted USB
  transfer of TWRP leaves the phone in fastboot without answering until it is restarted): no death of Preferences,
  MobileNotes or Reminders in the whole boot; the patch verified. **The keyboard's lines came at last.** MobileGestalt:
  `main-screen-width 1440, main-screen-height 3200, main-screen-scale 3.000; MainScreenCanvasSizes` 16 bytes (1440x3200);
  GraphicsServices did not give `GSSystemGetScreenSize` to those processes. UIKit's traits: bounds 480 by 1066.667,
  keyboard width 480, idiom 0. **But `keyboardSizeForInputMode:screenTraits:keyboardType:` returns 414 by 226 for
  `en_US@sw=QWERTZ;hw=Automatic`, in every process: `UIKeyboardAutomatic` is 414 wide (bounds 414 by 243) around a
  `UIKeyboardImpl` and a star laid out for 480** (the star and its keyplane view 480 by 243; the keys: shift at 2.3,
  123 at 2.3 to 61, the globe "international" at 61.3 to 121.6, the space bar 121 to 359, return to 477.6), at x = 33
  when it comes and at x = 0 after a key is pressed: the misalignment and the drift the user sees. **The "123" key is
  found by the hit test (four times in Notes, once in Settings: the key `123` of class UIKBTree) and the page stays:**
  `_didChangeKeyplaneWithContext:` comes twice within 20 ms with the same name
  (`1699_PortraitTruffle_iPhone-Alphabetic-Keyboard_Capital-Letters`); `changeToKeyplane:` is never called. The globe
  is found once and the emoji keyboard comes (`iPhone-PortraitTruffle-Emoji`, its plane 176x… `Emoji-Keyboard_Letters`,
  480 by 288); "ABC" brings the letters back; the Chinese keyboard never appears. **The profiles (sixteen looks at
  chance instants): the four busiest threads of the render server between 220 and 420 s used 14.5 s of processor time,
  and of their 1778 looks 1740 found them in a wait** (mach_msg2, a condvar wait, a work queue wait) and 38 at work:
  `com.apple.coreanimation.commit` 8426 ms (525 idle looks, 31 at work), `metal2vulkan-queue-wait` 3010 ms (511, 0),
  `metal2vulkan-scheduler` 2989 ms (503, 3). A thread that waits does not use a processor: the time is spent inside
  these calls, in the kernel. In SpringBoard the main thread (3383 ms in 18 samples) is found waiting in 10 to 15
  looks of 16, as a thread that works a quarter of a second should be. The clusters run at their highest frequencies
  while frames come (`THOR CPU V251: request_khz=1804800/2457600/2995200`).
- v261 (`images/v261-unified/`, sha256 `b3d7492c…`, kernel UUID `0BA3D235-…`, checkpoint `thor-v261`, tree
  `a2a83461`): the sampler is `libpong-sample-v261.dylib` (`thor/libraries/sample261`, 127056 bytes: the kernel build
  takes at most 131072): (1) a thread's line tells the user's part and the kernel's part of its time apart; (2) once in
  every process, at the 12th tick, on the library's own thread, what a call into the kernel costs is measured (getpid,
  a sysctl, a mach message sent and received by itself, thread_info of itself, a sleep of 200 us, the wake of another
  thread with its answer: on this Mac getpid is under a microsecond, a message to itself 0.24 us, the wake of another
  thread and its answer 1.9 us); (3) the keyboard: the width that `+[UIKeyboard defaultSizeForInterfaceOrientation:]`
  and `+[UIKeyboardLayoutStar keyboardSizeForInputMode:screenTraits:keyboardType:]` return is raised, when it is
  smaller, to the screen's as MobileGestalt gives it; `-[UIKeyboardLayoutStar setKeyplaneName:]` is wrapped and says
  what the star was asked for, what it held and what it holds after; (4) nothing else changes. Verified on the Mac:
  the sampler's host test of four programs (the burning thread with sixteen looks in each of at least eight seconds,
  nearly all of its time the user's; the cost of a call measured once; the keyboard read after the stand-ins' work with
  the width raised from 414 to 480 and the keyplanes asked for; the same 1205 bytes on passing runs), the kernel strings
  against the built kernel and the parent's (84 carried, 4 new, 3 gone), every check of `package.py`, the loader test
  (APPLIED, rc=0; the clone equals the phone's window of transaction 473 block for block), the flash script in its 16
  stand-in situations. The kit holds v258 as the image to go back to. Nothing of it observed on the phone at the time
  of writing.

- v261 on the phone (flashed from another computer; the log is of 23:42): the patch verified. **The width fix works
  where it is:** in MobileNotes, Preferences, Reminders and Freeform the star returns 480 by 226 (returned) for a screen
  480 points wide and the numbers page comes (`numbers-and-punctuation` is asked for and held). In every other process
  the keyboard is as it was: only those four had the fix. **The Pinyin 10-key keyboard** (`zh_Hans-Pinyin@sw=
  Pinyin10-Simplified;hw=US`, star `iPhone-PortraitTruffle-Pinyin10-Simplified`, plane `33751_PortraitTruffle_iPhone-
  Pinyin10-Keyboard_Pinyin-Plane`) appeared in Settings at 373.9 s and was typed on; after the English layout was
  changed there (QWERTZ to QWERTY) the globe went between English and emoji in Notes, Reminders, Freeform and Settings
  and never to Chinese. **The two lists of the preferences disagree at the end of the boot:** `AppleKeyboards` names
  `zh_Hans-Pinyin@sw=Pinyin-Simplified` (the full keyboard), `en_US@sw=QWERTY` and emoji; `KeyboardsCurrentAndNext`
  holds `en_US@sw=QWERTY` twice and `zh_Hans-Pinyin@sw=Pinyin10-Simplified`; kbd logged `Failed to create language model
  for locale: zh_Hans`. In UIKitCore: `-[UIKeyboardInputModeController _setCurrentAndNextInputModePreference]` stores the
  current mode, the last used and the next to use; `-nextInputModeToUseForTraits:updatePreference:` takes the planned
  mode only when it differs from the current one, is among the active input modes, is allowed for the traits and has
  another language, and otherwise `-nextInputModeFromList:withFilter:withTraits:` takes the next of the active modes the
  user may select. **The profiles:** the render server's `com.apple.coreanimation.commit` used 34741 ms of user time and
  6650 of kernel time in 133 samples and was found in 82 % of its looks in mach_msg (its run loop), 11 % in condvar waits
  and 1 % in user code; the bridge's `metal2vulkan-scheduler` and `metal2vulkan-queue-wait` are 95 % kernel time. A
  thread that waits does not use a processor: either a look does not stop a thread where it works, or the time is not
  counted as it seems. **What a call costs on the phone:** sysctlbyname 3 to 6 us, a message sent and received by itself
  2 to 3, thread_info 4 to 8, a sleep of 200 us 250 of wall time and 5 to 20 of processor time, the wake of another
  thread and its answer 14 to 75 (this Mac: 0.4, 0.24, 0.5, 5, 1.9). All processes in seconds with a touch: 2709 ms a
  second (2128 in v260); frames a second: middle 43, a tenth of them under 12. **Heat:** after the Chinese keyboard was
  added, `nsurlsessiond`, `mobileassetd` and `STExtractionService` were busy for about four minutes (a core between
  them), and the clusters are held at their top frequencies while frames come. SpringBoard was ended by RunningBoard
  twice at boot (70.9 s and 78.9 s; not in v259 and v260). Notes ended in the background by
  `NSInvalidUnarchiveOperationException`.
- v262 (`images/v262-unified/`, sha256 `8257d174…`, kernel UUID `7AC7EB18-…`, checkpoint `thor-v262`, tree
  `d246095c`): (1) `libpong-kbdwidth-v262.dylib` (`thor/libraries/kbdwidth262`, 85600 bytes) in SpringBoard and in every
  application as the dictation guard is: `+[UIKeyboardLayoutStar keyboardSizeForInputMode:screenTraits:keyboardType:]`
  returns the width the screen traits give when UIKit made the keyboard narrower; (2) the sampler is
  `libpong-sample-v262.dylib` (`thor/libraries/sample262`, 127744 bytes; the kernel build takes 192 KiB now): once more
  in every process the cost of a change of thread (a thread that only runs in user mode stopped twenty times, the same
  with eight threads of the lowest priority running, another thread woken, and the user's and the kernel's part of the
  time read against known work); the globe's ask wrapped; forty lines of sizes; (3) nothing else changes. The CPU
  driver's software-generated interrupt was suspected and is right (the register is laid out as Linux's irq-gic-v3
  says). Verified on the Mac: the keyboard's width under its host test of two programs (396 bytes on three passing
  runs), the sampler's host test of four programs (the spinner stopped twenty times in a median of 4 to 8 us and found
  in user code; 1614 bytes on five passing runs), the kernel edits tried on copies of the three files before the
  build, the kernel strings against the built kernel and the parent's (85 carried, 8 new, 3 gone), every check of
  `package.py` (the host tests of five libraries), the loader test (APPLIED, rc=0; the clone equals the phone's window of
  transaction 473 block for block), the flash script in its 16 stand-in situations. The kit holds v258 as the image to
  go back to. Nothing of it observed on the phone at the time of writing.

- v262 (`images/v262-unified/`, sha256 `8257d174…`, kernel UUID `7AC7EB18-…`, checkpoint `thor-v262`, tree
  `d246095c`): `libpong-kbdwidth-v262.dylib` (85600 bytes) in SpringBoard and every application (the width that
  `+[UIKeyboardLayoutStar keyboardSizeForInputMode:screenTraits:keyboardType:]` returns raised to the screen's), the
  sampler of v262 (127744 bytes: the cost of a change of thread, the globe's lists, forty lines of sizes). Built at
  01:08 on 2026-12-01, not flashed at the time of writing. **Read again for stability, the log of v261 showed that the
  sampler of v259 to v262 ended SpringBoard**: pids 5 and 229 were killed at 70.87 s and 78.90 s by `EXC_GUARD`
  (`GUARD_TYPE_MACH_PORT`, `kGUARD_EXC_INVALID_NAME` on ports 0x660f and 0x1503), each within 50 us of the sampler's
  last report line; the desktop came 8.7 s later than in v260. The cause, read in `ipc_right.c` and reproduced on
  this Mac: a thread that ends between the listing of the threads and the watch leaves no right to keep
  (`mach_port_mod_refs` answers `KERN_INVALID_RIGHT`); the watch was made all the same, and when the thread was found
  gone and its tracked right let go, `mach_port_mod_refs(-1)` on the watch named a freed port. Also seen in v261:
  PosterBoard ran without the UI adapter from its fourth start and died at once (exit 133, the data store cannot be
  opened without the adapter): five deaths from 623 s on, the wallpaper lost; SpringBoard was restarted by
  SBRestartManager at 250.5 s (8 s of a frozen screen; the cause is not in the log).
- v263 (`images/v263-unified/`, sha256 `6d22e2dd…`, kernel UUID `00E6CDB8-…`, checkpoint `thor-v263`, tree
  `20a7cc7b`): (1) the sampler makes a watch only when the right could be kept (the first three such threads are told:
  `Pong Sample: v263: notice: a thread (id <n>) ended between the listing of the threads and its watch: no right could be
  kept, and no watch is made for it (<n> so far)`) and lets a right go with `mach_port_deallocate`;
  (2) `bsd/kern/kern_exec.c` gives PosterBoard the UI adapter at each of its first sixty-four starts (four before);
  (3) nothing else changes. Verified on the Mac: the sampler's host test runs the race on the sampler's own thread at
  its 11th tick under the guard exceptions iOS delivers (0 watches kept; the same 1849 bytes on eight passing runs),
  and with the watch of v262 the test's program is ended with status 77 and the code decoded
  (`0x20000200000015fb`: the shape of the two deaths of v261); the race came of its own in two runs on this Mac and
  was survived. The kernel edits tried on copies of the two files of the tree of thor-v262; the kernel strings against
  the built kernel and the parent's (90 carried, 5 new, 4 gone), every check of `package.py` (the host tests of five
  libraries), the loader test (APPLIED, rc=0; the clone equals the phone's window of transaction 473 block for
  block), the flash script in its 16 stand-in situations. Nothing of it observed on the phone at the time of writing.

- v264 (`images/v264-unified/`, sha256 `4d3ac040…`, kernel UUID `F0642C4F…`, checkpoint `thor-v264`, tree
  `62b7dcdc`): an experimental version on what the user widened the work to at 01:15 on 2026-12-01; v263 is the
  build to go back to.  (1) `/chosen thor-modem-keep = 1`: `drivers/PongPower` keeps the modem up after its watch
  (until v263 it was stopped three seconds after its services were up) and asks it to go online once (DMS Set
  Operating Mode: a seven-byte header, four bytes to follow, TLV 1 one byte long, 0: runtime control, not a write
  to the modem's storage), then asks its mode, the SIM and the network again (`THOR SERVE V264` lines, the
  network's answers in hexadecimal); the audio processor, which waited for the modem's stop, starts on a thread
  of its own.  (2) `/chosen thor-panel-brightness = 1`: nothing had reached the panel (backboardd logged 'no
  backlight found'); `iokit/Kernel/MiniIOMobileFramebuffer.cpp` has a service of the class `AppleARMBacklight`
  (no class of that name is in this kernel) attached to the framebuffer, and a thread of it writes the level iOS
  asks for as one DCS long write to the panel (`51`, eleven bits, the higher byte first: the way the phone's own
  Android tree writes it, read in that kernel's `dsi_panel_update_backlight` and in the panel's NOLP command
  set; the tree says `qcom,mdss-dsi-bl-max-level = <0x7ff>` and `bl-inverted-dbv`, which is the bytes' order,
  not the scale), never below the panel's minimum of 4; the command batches of the panel take a gate now.  The
  panel keeps its brightness until a level is asked for.  (3) `libpong-logcap-v264.dylib`
  (`thor/libraries/logcap/logcap264.c`: the file of v247 for every process but the desktop): SpringBoard is in
  stability mode, which keeps its last 40 lines and tells them at its death, passes on at most 80 lines with a
  word of stability (restart, watchdog, terminat, ...) and mirrors its os_log for 1800 s instead of 240 (in the
  log of v261 the desktop was restarted at 250.5 s and nothing of it was captured by then).  (4) `THOR LOAD
  V264`: the same numbers as THOR LOAD V252 once in ten seconds while the panel is off, at most 240 lines a
  boot.  Verified on the Mac: the host harness of the modem's serve code with an eighth group for the kept
  modem (the request to go online byte for byte on the wire, the times of the reads, which answers make the modem
  online, BYE, DEL_SERVER, HELLO four times: `thor/tests/serve/run.sh`, 66 checks), the host test of the log
  capture library (the desktop passes a line with a word of stability and its wallpaper line, not a line with
  'error' alone), the kernel edits tried on copies of the files, the kernel strings against the built kernel and
  the parent's (92 carried, 20 new, 4 gone), every check of `package.py`, the loader test, the flash script in
  its 16 stand-in situations.  The brightness and the report of the panel-off time are compiled and read, not
  run.  Nothing of v264 has run on the phone at the time of writing.

- v265 (`images/v265-unified/`, sha256 `91f6a83e…`, kernel UUID `3A5AABA3…`, checkpoint `thor-v265`, tree `90e7d295`): **v264
  did not boot.** Its first start on the phone (2026-12-01 09:21) ended about four seconds in with a kernel panic,
  `OSKext class: Kext com.apple.driver.AppleARMPlatform … class AppleARMBacklight is a duplicate; kext __kernel__
  already has a class by that name` (OSMetaClass.cpp:896): the kernel collection has a class of that name of its own in
  the kext `com.apple.driver.AppleARMPlatform` (it has no personality in the collection and is never started: backboardd
  logs 'no backlight found'), and v264 declared a class under the same name for the brightness of the panel. The
  check before v264 looked in the source tree only. v265 is v264 without it: `iokit/Kernel/MiniIOMobileFramebuffer.cpp`
  is the file of v263 again with one line more (its power path tells `thor_load.h` when the panel goes off and on),
  `/chosen` has no `thor-panel-brightness`, and the panel keeps its brightness. How backboardd is to be given a
  backlight of Apple's class is not settled (that class wants backlight functions, enable and update, which this port
  does not provide). Everything else is v264's, and nothing of it has run on the phone: `/chosen thor-modem-keep = 1`
  (the modem kept up and asked to go online), the log capture of v264 (SpringBoard in stability mode) and `THOR LOAD
  V264` while the panel is off. Verified on the Mac: the kernel strings against the built kernel and the parent's (107
  carried, 1 new, 5 gone), every check of `package.py`, the loader test, the flash script in its 16 stand-in
  situations.

- v266 (`images/v266-unified/`, sha256 `29f61ed6…`, kernel UUID `5B20EC9D…`, checkpoint `thor-v266`, tree `ced87cb7`): **the brightness
  again, the way the community's port did it.** `iokit/Kernel/MiniIOMobileFramebuffer.cpp` has the class
  `ThorPanelBacklight` (`/chosen thor-panel-brightness = 1`): a class of its own name whose published object
  answers, by `getMetaClass()`, that it is of Apple's class `AppleARMBacklight`, which CoreBrightness looks for and
  this port never starts (the collection has it in `com.apple.driver.AppleARMPlatform`, with no personality). This is
  `drivers/PongPower/PongBacklight.cpp` of the community (`README.backlight.md`; their services62 ended as v264 did,
  their services85 lost the desktop when the first backlight appeared, their services92: 'the user confirmed that the
  brightness control works'): the UI adapter in the image (v158, embedded in the kernel) guards CoreBrightness at its
  start for a service whose `PongPanel` is 'NT37705 Visionox / SM8475 DSI0', so the service carries that marker
  although this panel is another one. Its thread waits for Apple's class (30 s at most), publishes `IODisplayParameters`
  brightness {0, 2047}, the name `AppleARMBacklight`, `NativeSandboxGrantProcess` = backboardd (the kernel's grant
  stands in for the sandbox's verdict on setting the properties), the marker, and registers; `setProperties` takes
  `brightness`, `FadePeriod` (16.16 seconds, at most five) and the optional `backlight-level`; a level goes to the
  panel as one DCS long write `51 <level >> 8> <level & 0xff>` (eleven bits, the higher byte first: read in the kernel
  of the phone's Android family), never below 4 and 0 is 4 too, at most one command in 20 ms, along a fade, through
  the gated command path of the refresh switch; nothing is sent before iOS asks for a level. Everything else is
  v265's. Verified on the Mac: the kernel strings against the built kernel and the parent's (108 carried, 8 new), every
  check of `package.py`, the loader test, the flash script in its 16 stand-in situations; read in the collection with
  `llvm-objdump` and a scanner of `adrp`/`add`: Apple's class overrides thirteen of IOService's 168 virtual functions,
  has one of its own, and its `start` asks its provider for functions named `function-backlight_enable`,
  `function-backlight_enable1` and `function-backlight_update`. Nothing of v265 or v266 has run on the phone at the
  time of writing.

- v267 (`images/v267-unified/`, sha256 `56ea91e0…`, kernel UUID `A71EBCD2…`, checkpoint `thor-v267`, tree `b9675b6f`): **the lists of
  keyboards, four lanes for the GPU driver's cache maintenance, three faults of v264 to v266.** v266 ran on the phone
  (532 s): the brightness can be changed; the user wrote that the Chinese keyboard came the first time and could not
  be switched to again, that frames still drop and that it still gets hot. (1) `thor/libraries/kbdwidth267` is the
  keyboard's library (the width of v262 and, in SpringBoard, the lists): the stock `AppleKeyboards` named the iPhone's
  ten-key Pinyin layout, which this iPadOS has not got, and so did the order the globe follows
  (`KeyboardsCurrentAndNext` was the English keyboard twice at the end of the boot on v266); every name of a keyboard
  in the five values that begins with the ten-key Pinyin's identifier is made to begin with the Pinyin layout's
  identifier (through CoreFoundation's preferences; a value is written only when something in it changed), and the
  keyboard's settings notifications are posted. (2) `drivers/PongAdreno` (`submit/NativeAdrenoCacheLanes.h`,
  `/chosen thor-gpu-cache-lanes = 4`): the memories of a phase of a submit's cache maintenance (362 MB in 37 maps for
  the render server on v266, 5.9 ms for a publish and as much for an acquire) are taken one at a time by the caller
  and three thread calls; the work is the same, the wait of the submitting thread shorter. (3) `bsd/kern/thor_load.h`
  makes its deadline in seconds (it came every ten milliseconds); a step of a brightness fade is held at the panel's
  minimum and the first level after the boot is not faded (`iokit/Kernel/MiniIOMobileFramebuffer.cpp`, THOR BACKLIGHT
  V267 lines); `drivers/PongPower` asks the modem to go online until it is (v264 to v266 asked once and the modem
  refused with QMI error 52) and logs the answers in hexadecimal (THOR SERVE V267 lines). Verified on the Mac: the
  kernel strings against the built kernel and the parent's (104 carried, 15 new, 12 gone), every check of
  `package.py` (the host tests of five libraries), `thor/tests/serve` (71 checks), `thor/tests/cachelanes` (three
  builds, one under ThreadSanitizer), the loader test, the flash script in its 16 stand-in situations. Nothing of
  v267 has run on the phone at the time of writing.

- v268 (`images/v268-unified/`, sha256 `f96b0236…`, kernel UUID `36F14536…`, checkpoint `thor-v268`, tree `26e9975c`): **the lists of
  keyboards in backboardd first; the lanes in every phase; the idle seconds of the desktop looked at.** v267 ran on the
  phone (555 s) and its log told three things. (1) The lists were made right in SpringBoard at 63 s and the globe still took
  the emoji keyboard: the decision is the keyboard's own process's (kbd, started at 44 s), whose `UIInputSwitcher` takes
  the identifier of the controller's *next input mode to use* (read at its start, kept until a switch is made) and, when
  that identifier is not among the available modes, the next of its own list, the emoji keyboard. `bsd/kern/kern_exec.c`
  now puts `thor/libraries/kbdwidth267` (rebuilt under its name) into backboardd too (it starts at 31 s; no hook for the
  width is made there), and the library makes the lists there when it is loaded and again after 2, 5, 10 and 20 seconds.
  (2) `PONG GPU CACHE LANES V267: phases=0 refused=0`: the lanes were given only phases without a timing record and the
  driver keeps one for every submit; `drivers/PongAdreno` (7191d02) now runs them in every phase that keeps no sample,
  each lane with a number and a record of its own. (3) The desktop made ten frames a second while nobody touched the
  phone (backboardd a tenth of a second of processor time a second, `kernel_task` 150 ms, SpringBoard 20 ms): the thread
  sampler (rebuilt under its name) looks in backboardd and SpringBoard at twelve idle seconds each. The modem refused
  every request to go online with QMI error 52 and the parameter `01 00 00 00`: in the community's pong-baseband decoder
  (`PongModemStatus.h`) that is the physical initialization failure, 1 the RF software. Verified on the Mac: the kernel
  strings against the built kernel and the parent's (119 carried, 1 new), every check of `package.py` (the host tests of
  five libraries), `thor/tests/serve`, `thor/tests/cachelanes` (51 checks in each of three builds), the loader test, the
  flash script in its 16 stand-in situations. Nothing of v268 has run on the phone at the time of writing.

- v269 (`images/v269-unified/`, sha256 `77a9f813…`, kernel UUID `F970F406…`, checkpoint `thor-v269`, tree `b7fbcd91`): **a Metal device for
  two poster extensions; the switcher of the globe wrapped; the idle seconds looked at.** v268 ran on the phone (1238 s).
  (1) In the picker of the wallpapers AegirPoster (an abort, eight times) and KaleidoscopePoster (a memory fault, eight
  times) died again and again and PosterBoard aborted when the picker opened: neither extension is among the processes the
  Metal plugin gives a device to. The OS patch of v269 (the first change of the system volume since v251: 104 blocks, the
  commit and four superblocks of transaction 477) adds both to `PongAdrenoMetal.clients`; `bsd/kern/kern_exec.c` and the log
  capture library (rebuilt under its name) capture their lines. (2) The lists of keyboards were right from the start of
  v268 and the globe still took the emoji keyboard: the event is ended by UIKit's `UIInputSwitcher`, in the keyboard's own
  process, which takes the controller's next input mode only when its own list of available modes holds it. The thread
  sampler (rebuilt under its name) wraps `-[UIInputSwitcher inputModeIdentifierWithNextFlag:]` in kbd and where the
  keyboard is traced: a selectable keyboard that the list lacks is added and UIKit is asked again; its host test has a
  program for it. (3) The idle seconds of the desktop were never looked at on v268 (a condition written the wrong way
  round). Verified on the Mac: the kernel strings against the built kernel and the parent's (120 carried, 1 new), every
  check of `package.py` (the host tests of five libraries), `thor/tests/serve`, `thor/tests/cachelanes`, the OS patch applied
  to a clone of the phone's window with the loader's own code (APPLIED, equal to the changed copy), the loader test, the
  flash script in its 16 stand-in situations. Nothing of v269 has run on the phone at the time of writing.

- v270 (`images/v270-unified/`, sha256 `75c43d65…`, kernel UUID `3F8D8CC1…`, checkpoint `thor-v270`, tree `14a883c5`): **the panel is lit
  with its first frame; the live wallpaper of the lock screen at 10 frames a second; the switcher of the globe wrapped
  in InputUI and SpringBoard and looked for again.** v269 ran on the phone (498 s): its OS patch was applied (104
  records) and neither poster extension died again. (1) At a wake of the panel display on was sent as soon as backboardd
  asked for it, with a framebuffer that had been made black when the panel was put out: black for 112 to 122 ms, then
  the lock screen (104.769 s on, 104.891 s the first frame; again 308.49 and 308.60). `iokit/Kernel/MiniIOMobileFramebuffer.cpp`:
  a request to light the panel waits under the swap lock; the presenter lights it after the first frame it shows, or
  when no frame came within 400 ms as before; a request to put the panel out ends a wait; `THOR FB POWER V270` says
  for sixteen lights whether a frame came. (2) MercuryPosterExtension, the live wallpaper of the lock screen, renders
  every frame of its display link with 15.7 ms of the GPU (33 to 36 ms a submit) while the submits of the render
  server waited 15 to 25 ms behind them. The thread sampler (rebuilt under its name) goes into that process
  (`bsd/kern/kern_exec.c`, `kern_exit.c`) and holds the range of `-[CADisplayLink setPreferredFrameRateRange:]` at 10
  frames a second. (3) On v269 the hook of the globe's switcher was armed in kbd when the library was loaded and no
  class of UIKit was there (0 of 1 wrapped), and no tap on the globe is in the log at all. The sampler wraps the
  switcher in InputUI and SpringBoard too, looks again once a second in the first thirty seconds (a method is wrapped
  once), and says every touch-up of the globe key as the star of the keyboard hands it on. The host test has a program
  for the display link (`hosttest/MercuryPosterExtension.m`) and one whose class of the switcher is made at run time
  (`hosttest/late.m`: without the guard the hook calls itself and the program dies). Verified on the Mac: the kernel
  strings against the built kernel and the parent's (121 carried, 1 new), every check of `package.py` (the host tests
  of five libraries), the loader test, the flash script in its stand-in situations. Nothing of v270 has run on the
  phone at the time of writing.

- v271 (`images/v271-unified/`, sha256 `5012badf…`, kernel UUID `D42B94F3…`, checkpoint `thor-v271`, tree `1efb9377`): **a Metal device for
  PosterBoard and every poster extension; the error under an uncaught exception said; the lines of runningboardd captured.**
  Made while the phone was offline after v270 (which has not run yet). (1) PosterBoard ended with status 134 four times in
  498 s on v269, each time the picker of the wallpapers opened AegirPoster: `-[PBFHomeScreenPreviewImageBuilder _imageForView:]`
  makes a dictionary with `[device newCommandQueue]` at objects[1], and the device is nil (PosterBoard is not in
  `PongAdrenoMetal.clients`). The OS patch of v271 (147 blocks, transaction 483, made from the window as v269 left it)
  adds PosterBoard and the fifteen other poster extensions of the system. (2) Notes ends at every start by an exception of
  one sentence of reason, thrown while AppIntents encodes the substitutions of LinkServices: the thread sampler (rebuilt
  under its name) says the entries of the exception's userInfo after the call stack. (3) Nine watchdog reports of Settings
  over seven boots (`Failed to terminate gracefully after 5.0s`) show it suspended by runningboardd at the kill: the log
  capture (rebuilt under its name) goes into runningboardd in a mode of its own. Verified on the Mac: the kernel strings
  against the built kernel and the parent's (122 carried, 1 new), every check of `package.py` (the host tests of five
  libraries), the OS patch applied to a clone of the phone's window with the loader's own code (APPLIED, equal to the
  changed copy), the loader test, the flash script in its stand-in situations. Nothing of v270 or v271 has run on the phone.

- v272 (`images/v272-unified/`, sha256 `382e2cda…`, kernel UUID `517C4853…`, checkpoint `thor-v272`, tree `7a344ec4`): **the cache of prepared pages in the
  GPU driver.** The load lines of every log since v266: kernel_task about 150 ms and backboardd about 130 in a second of
  ten frames. In `drivers/PongAdreno` (commit 131e9b3a) a BO that is not contiguous wired system pages afresh at every allocation
  (32 to 64 MiB: 8 to 21 ms; the render server allocates three for every frame, on its render thread when the one spare
  was not there) and unwired them at every free. From v272 a freed BO's pages are zeroed, published and kept
  (`submit/NativeAdrenoPageCache.h`: six slots, at most 256 MiB by `/chosen thor-gpu-bo-cache`, only while the kernel's VM
  has headroom, back to the kernel after eight seconds without a taker), and the next BO of the same size takes them.  In XNU
  only the witness has one line more. Verified on the Mac: the kernel links and its strings against the parent's (123 carried,
  1 new), the host test of the table (three builds, 90 checks; two negative tests fail), `thor/tests/cachelanes`, every check of
  `package.py`, the loader test, the flash script in its stand-in situations. Not run on a phone; nothing of v270 or v271
  has either.

- v273 (`images/v273-unified/`, sha256 `c000e188…`, kernel UUID `CDD24DEF…`, checkpoint `thor-v273`, tree `8b592c9a`): **v270 to v272 with what independent
  reviews found mended, and a probe of the modem's file service.** v270, v271 and v272 were built while the phone
  was offline and never flashed: they must not be. (1) In the panel change of v270 the flag that says the panel is off was
  kept the wrong way round at a screen-off, so the next request to light the panel returned as a repeat of the last one (the
  panel dark until a reboot); the flag is what the command says, the lock of the power commands is looked up before another
  is made, and without it the waiting flag is cleared and the panel lit all the same. (2) In the cache of prepared pages of
  v272 the block was to be zeroed through an address that the descriptor of a system BO does not have: it is zeroed through
  the kernel's direct map of its pages with plain stores and published as new pages are, and the cache gives its blocks back
  when memory runs low. (3) Every client of the GPU finds a window of addresses while there is room: a process of the
  wallpaper asks for a quarter of what is free (until v272 for 384 MiB, and five leases filled the aperture in the picker on
  v269: the next mounts failed and the processes aborted); the hole is looked for where every client but the render server
  was put until v272, and SpringBoard's window is a reserve (`drivers/PongAdreno`, commit 6d82f771;
  `submit/NativeAdrenoClientWindow.h`, the host test `thor/tests/clientwindows`). (4) The kernel's diagnostic endpoint
  names five processes as the kernel keeps their names (`bsd/kern/kern_exit.c`: p_comm keeps sixteen letters; three names
  could never match and two poster extensions were named nowhere). (5) The two injected libraries, rebuilt under their
  names: what an uncaught exception says can no longer throw (the keys of a userInfo in the order of their letters by the
  library itself, only an NSError read as an error, at most three lines, names escaped), the later looks of the globe's
  switcher no longer write "again" over the process's name, and the log capture switches its mirroring off when the thread
  of its phases cannot be made. (6) `drivers/PongPower` (commit d2b325b4): the modem server announces a TFTP file service (QRTR
  service 4096, instance 1: what linux-msm/tqftpserv is on a Linux phone) as a probe: a request is said and refused, nothing
  is served. Carried unverified from v270 to v272: the panel lit with its first frame, the live wallpaper at 10 frames a
  second, the switcher of the globe in InputUI and SpringBoard, a Metal device for PosterBoard and every poster extension
  (the OS patch of v271, written by v273 on the phone's first boot), the error under an uncaught exception said, the lines
  of runningboardd captured. Verified on the Mac: the kernel strings against the built kernel and the parent's (124 carried,
  1 new), every check of `package.py` (the host tests of five libraries), `thor/tests/clientwindows` (three builds, 40
  checks), `thor/tests/pagecache` (three builds, 90 checks), `thor/tests/cachelanes`, `thor/tests/serve` (78 checks), the OS
  patch applied to a clone of the phone's window with the loader's own code, the loader test, the flash script in its
  stand-in situations. Nothing of v270 to v273 has run on the phone.

- v274 (`images/v274-unified/`, sha256 `d48a2b2b…`, kernel UUID `8A84D016…`, checkpoint `thor-v274`, tree `7539bdda`): **what the first session of v273
  on the phone showed, mended.** v273 was flashed on 2026-12-02 at 09:08 and held: the OS patch was applied (147 records at
  15.6 s), the panel was lit with its first frame after each of four screen-offs, none of 181 GPU mounts failed, and the modem
  asked for its file service seven times. (1) **A crash loop every ten seconds:** MessagesBlastDoorService was started every ten
  seconds and ended within 65 ms (“BlastDoor cannot run unsandboxed.”), 191 times in 37 minutes. (With the panel off the system
  used 1.2 to 1.5 s of processor time every ten seconds; the loop is a small part of that, and the heat with the panel on is
  elsewhere: the GPU at a fixed 900 MHz, the governor, the cost of a frame.) The rule of v251 never saw it (no core-generating
  signal reaches the kernel's record). A process that ends within its first second without success (a signal, or an exit
  of 128 or more) eight times, each within a minute of the one before, is not started for ten minutes (`THOR STORM V274: ...`);
  kbd and the six of v251 are never paused, a record gives way by the instant either rule last named it, and a pause that
  runs is never made shorter (after an independent reading; the rules' host test, `thor/tests/storm`, has 70 checks). After
  a second reading: the ten quiet minutes of the rule of v251 are counted from the last death, not from the slow loop's
  naming; SIGKILL and SIGTERM are no ends at once; a pause whose time is over ends when either rule takes the lock; the
  sentinel of the sandbox is another word at every boot. AegirPoster in the wallpaper picker is paused by the same
  rule after its eighth start. The stand-in sandbox publishes the sysctl
  `security.mac.sandbox.sentinel` (a UUID, another at every boot), which that helper reads before it asks the Sandbox for
  its state; what it asks of sysctl and of
  the Sandbox is said, so that the next log tells whether it runs (`PONG SYSCTL V274: ...`, `minisandbox:
  MessagesBlastDoorService asks request ...`). (2) **The globe's key:** on v269 and v273 a tap on it brought the emoji keyboard:
  `-[UIInputSwitcher handleSwitchingKeyEvent:]` takes the globe's path only when the switcher's list holds two keyboards or
  more, and fewer came of `reloadInputModes` on the phone. The sampler, rebuilt under its name (`drivers`' library, 146304 B),
  makes the list whole after the reload of `UIInlineInputSwitcher` and of `UIInputSwitcherView` (the HUD's switcher), from the
  selectable keyboards (its host test: 4076 bytes).
  (3) **The modem's file service** is served (`drivers/PongPower`, commit bd6914f0): TFTP over QRTR as tqftpserv serves it on a
  Linux phone; the files of /readwrite are kept in memory; /readonly is answered not found until the modem partition is read
  for it; blocks of 512 bytes; its harness has 219 checks. (4) The page cache of the GPU (`drivers/PongAdreno`, commit 00283baa) goes on reporting
  after its 24th line and counts its sizes. Not in v274: AegirPoster's abort in the wallpaper picker
  (CAMetalLayerInvalid: unsupported extended range format, 50 times in the session: the process is paused after eight starts,
  the abort remains), fairplayd.A2's exit every ten seconds, Notes' exception of AppIntents, dropped
  frames (compute-bound during a touch). Verified on the Mac: the kernel strings against the built kernel and the parent's (125
  carried, 10 new), every check of `package.py` (the host tests of five libraries; the sampler's 4076 bytes),
  `thor/tests/storm` (70 checks), `thor/tests/serve` (219 checks), `thor/tests/pagecache` (three builds, 41 checks), `thor/tests/clientwindows`,
  `thor/tests/cachelanes`, the OS patch seen as already new on a clone of the window as v273 left it, the loader test, the
  flash script in its stand-in situations. Nothing of v274 has run on the phone.

- v275 (`images/v275-unified/`, sha256 `1ed8272b…`, kernel UUID `AA01D779…`, checkpoint `thor-v275`, tree `94c78b3f`): **what v274's first
  session on the phone showed.** v274 was flashed on 2026-12-02 at 14:30 and held: the slow loop paused MessagesBlastDoorService
  after eight ends at once (four pauses of ten minutes), no GPU mount failed, the page cache went on reporting. (1) **The live
  wallpaper rests:** on the lock screen it ran at ten frames a second for 27 untouched minutes (v273's second session; the
  system used a third of a second of processor time a second for it). The kernel says how long nobody has touched the panel
  (`kern.thor_touch_idle_ms`), and a thread of the poster extension holds the display link at 2 frames a second after 15 s, at
  10 again at the first touch. (2) **The globe's switch itself is wrapped:** on v274 a tap on the globe in Settings reached the
  star and 0.8 s later the keyboard took the emoji keyplane; the list is made whole at the moment UIKit counts it, in the
  keyboard's process and in the applications, and the class and counts are said. (3) **The brightness after the panel's
  light is said:** on the wake at 1612.8 s the level was sent 16 ms before the panel was lit and the screen came up dark until
  the slider was moved; the service now says its first sixteen sends and the resend the light asks for, so the next log tells
  whether those sends fail. Not in v275: the heat with the panel on (the GPU at 900 MHz, the governor, the cost of a frame: 2.0
  to 3.6 s of processor time a second during a touch), dropped frames, the 50 ms tap delay, AegirPoster's abort itself, Notes'
  exception, audio. Verified on the Mac: the kernel strings against the built kernel and the parent's (135 carried, 3 new),
  the checks of `package.py` (five libraries; the sampler's 4191 bytes), the sampler's host test, the loader test, the flash
  script in its stand-in situations. Nothing of v275 has run on the phone.

- v276 (`images/v276-unified/`, sha256 `48a719f5…`, kernel UUID `F9ECE683…`, checkpoint `thor-v276`, tree `da673092`): **what v275's first session
  on the phone showed.** v275 held its two changes: the live wallpaper rested at 2 frames a second after 15 s without a touch
  ('wallpaper: nobody has touched the phone (91122 ms ...) ... made (2, 2, 2)') and the brightness after the panel's light was
  sent (751). (1) **The switcher's list is answered whole:** a tap on the globe in Settings took the emoji keyplane 0.8 s later
  and no wrapped method was called; in Notes the switch WAS called, twelve times at one tap, on a UIHUDInputSwitcher whose list
  was empty. The getter availableInputModes is wrapped now on UIInputSwitcher and the subclasses that override it: fewer than two
  keyboards are answered with the selectable ones (the emoji keyboard left out), built once per selectable list. (2) **The
  brightness service says the first sixteen dictionaries iOS writes** (the unlock's ask was never printed). (3) The log capture
  resolves its endpoint once (its emit was the largest single place of the render server's busiest threads), and the page cache's
  sizes line prints KiB. Not in v276: the heat with the panel on (a touch: 1.9 s of processor time a second, backboardd 443 ms and
  the kernel 376 ms of it), dropped frames, the globe key's lower-left key drawn half under the display's corner, the 50 ms tap
  delay, AegirPoster's abort, Notes' exception, audio. Verified on the Mac: the kernel strings against the built kernel and the
  parent's (138 carried, 1 new), the host tests of the sampler (4191 bytes), the log capture (7504), the page cache (three builds),
  the loader test, the flash script in its 16 stand-in situations. Nothing of v276 has run on the phone.

- v277 (`images/v277-unified/`, sha256 `d339497e…`, kernel UUID `49DA7E0B…`, checkpoint `thor-v277`, tree `37c88d19`): **what v276 broke.** v276
  ended Settings and Notes when the keyboard came (NSInternalInconsistencyException 'Subclass must implement', UIInputSwitcher.m:588:
  the library wrapped availableInputModes on UIInputSwitcher too and called its single original, the base class's assertion, for
  every subclass), and a wake at the 1555th second lit the panel with the resend silently unsent (three failed commands in a row
  stopped the panel's commands for the boot; the screen stayed at the minimum level until the slider). (1) **The getter is wrapped
  per class:** only where a class implements it itself, and the implementation it had is called for its class. (2) **A new ask
  clears the failures in a row**, and a resend that is not sent says why (`THOR BACKLIGHT V277: the resend of the light was not
  sent (asked <n>, level <n>, held <n>, in a row <n>)`). Carried: the brightness's sixteen dictionaries, the log capture's MIB,
  the page cache's KiB, the wallpaper's rest, the switch hook. Not in v277: the heat (a touch: 1.9 s of processor time a second),
  the frames, the globe key's position and whether the switch reaches its decision, the 50 ms tap delay. Verified on the Mac: the
  kernel strings (139 carried, 2 new), the sampler's host test (4191 bytes), the other host tests unchanged, the loader test, the
  flash script in its 16 stand-in situations. Nothing of v277 has run on the phone.

- v278 (`images/v278-unified/`, sha256 `4c790b4f…`, kernel UUID `1833FEE5…`, checkpoint `thor-v278`, tree `37c88d19`): **the classes of the
  globe's switch are said.** Two sessions (v275, v276) showed that a tap on the globe in Settings brings the emoji keyplane
  and calls no method this library wraps, while in Notes the switch is a UIHUDInputSwitcher whose list was empty. With the
  keyboard up, every process now says once, per class of UIKit whose name holds InputSwitcher, which of its methods hold
  Globe, Switch, Emoji or Internat (`switcher: in <process>: class <c> has <selectors…>`; at most four lines). No kernel
  edit: the kernel is the one of thor-v277. Carried from v277: the getter of the switcher's list wrapped per class, a new
  brightness ask clearing the failures in a row, the resend of the light said when it is not sent. Not in v278: the heat
  (a touch: 1.9 s of processor time a second), the frames, the globe key's position under the display corner, the 50 ms tap
  delay. Verified on the Mac: the kernel strings (141 carried, 0 new), the sampler's host test (4191 bytes), the other host
  tests unchanged, the loader test, the flash script in its 16 stand-in situations. Nothing of v278 has run on the phone.

- v279 (`images/v279-unified/`, sha256 `e01f25e0…`, kernel UUID `C80FFA9D…`, checkpoint `thor-v279`, tree `48691ab7`): **the modem's file service
  serves its configuration files.** The modem asks /readwrite/server_check.txt and then /readonly/firmware/image/modem_pr/mcfg/...;
  until they are served its radio software does not start and DMS stays OFFLINE (the K90 port, on another SM8750 phone, serves the
  firmware volume the same way and its DMS goes ONLINE). From v279 the storage driver loads a whole file of the modem firmware
  volume by path at run time (drivers/NativeUfs ThorModemFiles: one admission and one FAT walk per file, long names, subdirectories,
  a ten-second bound, nothing written), and the service keeps four files of it whole (4 MiB each) and answers /readonly/firmware/...
  from them with seek and rsize; a slot a transfer reads is never evicted (an independent review found the first draft could free
  a file under a reader). The host test stands in the reader with one 1536-byte file (231 checks). The globe's classes are still
  said as in v278. Not in v279: whether the modem's radio software starts is only known from the next session; the heat, the
  frames, the globe key's position, the 50 ms tap delay. Verified on the Mac: the kernel strings (140 carried, 4 new, 1 gone), the
  serve host test (231 checks), the other host tests unchanged, the loader test, the flash script in its 16 stand-in situations.
  Nothing of v279 has run on the phone.

- v279 (`images/v279-unified/`, sha256 `e01f25e0…`, kernel UUID `C80FFA9D…`, checkpoint `thor-v279`, tree `48691ab7`): **the modem's file service
  serves its configuration files.** The modem asks /readwrite/server_check.txt and then /readonly/firmware/image/modem_pr/mcfg/...;
  until they are served its radio software does not start and DMS stays OFFLINE (the K90 port, on another SM8750 phone, serves the
  firmware volume the same way and its DMS goes ONLINE). From v279 the storage driver loads a whole file of the modem firmware
  volume by path at run time (drivers/NativeUfs ThorModemFiles: one admission and one FAT walk per file, long names, subdirectories,
  a ten-second bound, nothing written), and the service keeps four files of it whole (4 MiB each) and answers /readonly/firmware/...
  from them with seek and rsize; a slot a transfer reads is never evicted (an independent review found the first draft could free
  a file under a reader). The host test stands in the reader with one 1536-byte file (231 checks). The globe's classes are still
  said as in v278. Not in v279: whether the modem's radio software starts is only known from the next session; the heat, the
  frames, the globe key's position, the 50 ms tap delay. Verified on the Mac: the kernel strings (140 carried, 4 new, 1 gone), the
  serve host test (231 checks), the other host tests unchanged, the loader test, the flash script in its 16 stand-in situations.
  Nothing of v279 has run on the phone.

**Reading a sampled frame:** `Image+0x<place>` of a PONG SAMPLE line is the place in the cached image; with the method
index of the cache on this Mac it becomes `-[Class selector] (+0xoff)`, or a function without a method, found by the
terminators before it. A thread seen for the first time has used nothing since the last look (v256), so the first
sample of a process says less than the later ones: read those for a rate. The places of a thread are those of the
second before the line that heads them; the places are tallied over sixteen looks at chance instants. The frames of an abort (`Pong Sample:
v275: abort: …`) are places in images too, without symbols: name them with the same method index, and the place of
a symbol of a library outside the shared cache with its binary on this Mac.

## Not here yet

The install and collect scripts for the phone, and the boot-stack budget tool, are records in `checkpoints/` (copies
from the old tree). Port them into this directory: v248 was installed with copies of the old tree's scripts.
