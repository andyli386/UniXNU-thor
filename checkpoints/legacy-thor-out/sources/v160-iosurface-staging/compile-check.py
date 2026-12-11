import json
import subprocess
from pathlib import Path

staged = Path(__file__).resolve().parent
obj = staged.parent / "v159-fence-modem/build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT"
src = "MiniIOSurface"
meta = json.loads((obj / f"{src}.cpo.json").read_text().strip().rstrip(","))
argv = meta["arguments"].copy()
argv[argv.index(meta["file"])] = str(staged / "src/iokit/Kernel" / f"{src}.cpp")
argv[argv.index("-o") + 1] = str(staged / f"{src}.cpo")
argv += ["-iquote", str(Path(meta["file"]).parent)]
out = staged / f"{src}.compile-log"
with out.open("w") as log:
    result = subprocess.run(argv, cwd=meta["directory"], stdout=log, stderr=log)
print(f"{src}: Apple ARM64 kernel compile exit {result.returncode}")
if result.returncode:
    for line in out.read_text().splitlines():
        if "error:" in line:
            print(line)
    raise SystemExit(result.returncode)
