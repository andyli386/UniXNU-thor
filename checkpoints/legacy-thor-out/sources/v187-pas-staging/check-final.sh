#!/bin/bash
set -euo pipefail
cd /__THOR_ARCHIVE__/THOR_LEGACY
g=thor-out/v187-cellular; s=thor-out/v187-pas-staging
for phase in first final; do
    for ((i=0;i<180;i++)); do
        if [[ -s $g/kernel/kernel-ipados18-thor.macho && -s $g/kernel/mach.development.pong ]]; then
            if [[ $phase == first || -s $g/release-v187.json ]]; then break; fi
        fi
        sleep 5
    done
    /usr/bin/python3 "$s/verify-pas-optional-bindings.py" "$g/build-tree/build/pong-power/PongPlatformResources.o" "$g/kernel/mach.development.pong" "$g/kernel/kernel-ipados18-thor.macho" > "$s/weak-bindings-$phase.log"
done
