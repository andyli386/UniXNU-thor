# Build the v303 dialer system package

Run from the Thor project root on macOS with APFS. The v302 kernel and v303 system change have separate inputs. The fresh v302 build needs the recorded v301 parent, firmware and private inputs. Keep these inputs, the OS windows, all signed binaries and installation receipts outside Git.

Use a new work name and output directory for each build. The release tool requires the exact baseline and staged OS windows recorded for v303. It rebuilds the app and compares its contents with the staged app. Changes to either input require a new reviewed system variant. It applies the generated delta to a private clone of the baseline and tests the inverse on a second clone.

~~~bash
set -eu
source src/UniXNU-thor/thor/env.sh
name=v303-rebuild
work="$THOR_WORK/$name"
recipe="$THOR_REPO/thor/versions/v302.json"
"$THOR_PY" -I "$THOR_REPO/thor/bootstrap.py" "$recipe" --name "$name"
bash "$THOR_REPO/thor/build-kernel.sh" "$work"
"$THOR_PY" -I "$THOR_REPO/thor/package.py" "$recipe" --work "$work"
"$THOR_PY" -I "$THOR_REPO/thor/system303/release.py" --parent "$work" \
    --baseline work/v303-bringup/os-v302-physical.img \
    --staged work/v303-bringup/os-v303-system.img \
    --output "$THOR_IMAGES/$name"
~~~

The new boot image does not update the installed system. The system delta must match the exact OS baseline. Never write a raw OS window to an entire partition. The RAM sender defaults to the original v303 release. For another release, compile it with THOR_RAM_IMAGE and THOR_RAM_SHA256 from that release. The sender and the separate recovery tools require an explicit THOR_SERIAL. The offline release command never invokes them.

Use sim-dialer.sh only on a host with an iPhone 18 Pro simulator type and iOS 27 runtime. It creates and removes its own temporary device. Host behavior and simulator results do not establish handset behavior.
