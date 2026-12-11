"""Exercise the two actual firmware notifications and default/trial power admission."""
from pathlib import Path
import itertools
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
stubs = root.parent / "v210-display-pas-preflight"
power = root / "device/drivers/PongPower"
source = (power / "PongPlatformResources.cpp").read_text()
events = (power / "ThorModemAossPacket.h").read_text()

def function(text, signature):
    start = text.index(signature + "\n{")
    return text[start:text.index("\n}", start) + 2]

enum = events[events.index("enum ThorAossPrerequisite"):events.index("\n};", events.index("enum ThorAossPrerequisite"))+3]
case = (stubs/"host-main.cpp.in").read_text().replace("assert(argc==6);", "assert(argc==7); trial=atoi(argv[6]);")
case = case.replace("assert(checked==1 && reads==unsigned(held) && writes==unsigned(held&&cold));",
                    "assert(checked==unsigned(!trial) && reads==unsigned(held||trial) && writes==unsigned((held||trial)&&cold));")
case = case.replace("held&&cold&&acked", "(held||trial)&&cold&&acked")
shim = (stubs/"stubs.cpp.in").read_text() + "\nstatic bool trial; static bool pasProbeRequested() { return trial; }\n"
actual = function(source, "static void thorModemRequestLoadState(ThorAossPrerequisite event)")
prereq = function(events, "static bool thorModemMayRequest(unsigned &state, ThorAossPrerequisite event)")
with tempfile.TemporaryDirectory() as temp:
    d = Path(temp)
    src = d/"gate.cpp"
    exe = d/"gate"
    src.write_text("\n".join((shim,enum,prereq,actual,case)))
    subprocess.run(["xcrun","clang++","-arch","arm64","-std=c++17","-O1","-pthread","-fsanitize=address,undefined",src,"-o",exe],check=True)
    count = 0
    for inputs in itertools.product(range(2),range(3),range(2),range(2),range(2),range(2)):
        subprocess.run([exe,*map(str,inputs)],check=True)
        count += 1
print(f"{count} ARM64 ASan/UBSan admission scenarios passed")
