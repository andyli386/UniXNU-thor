from pathlib import Path
import difflib
import json
import subprocess

stage = Path(__file__).resolve().parent
base = stage.parent / 'v162-switcher-rfs' / 'build-tree'
rel = 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
path = base / '.cache/xnu-work' / rel
original = path.read_text()
source = original

def edit(old, new):
    global source
    if source.count(old) != 1:
        raise RuntimeError(f'Source mismatch: {old[:80]}')
    source = source.replace(old, new)

edit('''	struct Phase {
		uint32_t frame, read, writeLine;
	};''', '''	struct Phase {
		uint32_t frame, read, writeLine;
		uint32_t revision, mux, doneBank, doneMask, doneLevel, doneEnable;
	};''')

edit('''	bool readPhase(Phase &phase) const {''', '''	void readPpDone(vm_offset_t intf, Phase &phase) const {
		// The vendor revision register is relative to MDSS; its SDE
		// TOP interrupt bank starts at MDP (+0x1000), not MDSS +0.
		const vm_offset_t mdp = map->mdss + 0x1000;
		constexpr unsigned IntfMux = 0x25c;
		phase.revision = thorDpuRead(map->mdss);
		phase.mux = thorDpuRead(intf + IntfMux);
		phase.doneBank = phase.doneMask = phase.doneLevel = phase.doneEnable = 0;
		if ((phase.revision & 0xffff0000u) != 0x80010000u) return;

		// Cape's vendor INTF_MUX selects a primary PP in bits 3:0
		// and uses 0x10000 for split-link PP0/PP1. Read only when
		// the second selector repeats the primary or is disconnected.
		constexpr uint32_t Selectors = 0x000f000fu;
		const unsigned primary = phase.mux & 0xf;
		const unsigned secondary = (phase.mux >> 16) & 0xf;
		if ((phase.mux & ~Selectors) || primary >= 6 ||
		    (secondary != primary && secondary != 0xf)) return;

		// PP0..3 are in INTR bits 8..11; PP4..5 are in INTR2 bits
		// 30..31. A latched level is only a snapshot. Neither register
		// is acknowledged, and no level authorizes buffer retirement.
		const bool highBank = primary >= 4;
		const uint32_t mask = 1u << (highBank ? 26 + primary : 8 + primary);
		const uint32_t pending = thorDpuRead(mdp + (highBank ? 0x0c : 0x14));
		const uint32_t enabled = thorDpuRead(mdp + (highBank ? 0x08 : 0x10));
		if (thorDpuRead(intf + IntfMux) != phase.mux) return;
		phase.doneBank = highBank ? 2 : 1;
		phase.doneMask = mask;
		phase.doneLevel = pending & mask;
		phase.doneEnable = enabled & mask;
	}

	bool readPhase(Phase &phase) const {''')

edit('''		phase.writeLine = thorDpuRead(intf + 0x2b0) & 0xffff;
		return phase.frame == thorDpuRead(intf + kThorIntfFrameCount);''', '''		phase.writeLine = thorDpuRead(intf + 0x2b0) & 0xffff;
		readPpDone(intf, phase);
		return phase.frame == thorDpuRead(intf + kThorIntfFrameCount);''')

edit('''			    sample.before.writeLine, sample.after.writeLine);
		}
		IOLog("THOR DPU PHASE: window=%u samples=%u rejected=%u\\n", window, count, missed);''', '''			    sample.before.writeLine, sample.after.writeLine);
			IOLog("THOR DPU V163 PP_DONE: window=%u swap=%u mode=level-only qualified=0 "
			    "rev=%#x/%#x mux=%#x/%#x bank=%u/%u mask=%#x/%#x pending=%#x/%#x enabled=%#x/%#x\\n",
			    window, sample.swap, sample.before.revision, sample.after.revision,
			    sample.before.mux, sample.after.mux, sample.before.doneBank,
			    sample.after.doneBank, sample.before.doneMask, sample.after.doneMask,
			    sample.before.doneLevel, sample.after.doneLevel, sample.before.doneEnable,
			    sample.after.doneEnable);
		}
		IOLog("THOR DPU PHASE: window=%u samples=%u rejected=%u\\n", window, count, missed);''')

target = stage / path.name
target.write_text(source)
patch = stage / 'thor-v163-dpu-pp-done.patch'
patch.write_text(''.join(difflib.unified_diff(original.splitlines(keepends=True),
    source.splitlines(keepends=True), 'a/' + rel, 'b/' + rel)))
subprocess.run(['/usr/bin/git', 'apply', '--check', '--whitespace=error',
    str(patch)], cwd=base / '.cache/xnu-work', check=True)

metadata = base / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo.json'
report = json.JSONDecoder().raw_decode(metadata.read_text().strip())[0]
args = report['arguments']
args.extend(('-I', str(path.parent)))
args[args.index(str(path))] = str(target)
args[args.index('-o') + 1] = str(stage / 'MiniIOMobileFramebuffer.cpo')
for flag in ('-MF', '-MJ', '-MT'):
    if flag in args:
        args[args.index(flag) + 1] = str(stage / ('compile-pp-done' + flag.replace('-', '.')))
with (stage / 'compile.log').open('w') as log:
    result = subprocess.run(args, cwd=report['directory'], stdout=log, stderr=subprocess.STDOUT)
raise SystemExit(result.returncode)
