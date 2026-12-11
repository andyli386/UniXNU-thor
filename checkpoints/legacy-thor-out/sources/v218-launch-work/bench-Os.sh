#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
support=(base/ArmSmmu4K.c base/ArmSmmu4KContext.c base/ArmSmmu4KProgram.c base/ArmSmmu4KStreams.c base/ArmSmmu4KAudit.c base/ArmSmmu4KMmio.c base/ArmSmmu4KTableMemory.c tests/permission-ref.c)
options=(-Os -ffreestanding -fno-builtin -fno-stack-protector -mgeneral-regs-only -fno-asynchronous-unwind-tables)
clang "${options[@]}" -Ibase -c base/ArmSmmu4KLive.c -o build/base-Os.o
clang "${options[@]}" -Icandidate $(cat build/names) -c candidate/ArmSmmu4KLive.c -o build/candidate-Os.o
clang -Os -Ibase tests/paired.c build/base-Os.o build/candidate-Os.o "${support[@]}" -o build/paired-Os
build/paired-Os > build/paired-Os.log
