"""Run the Settings lifecycle regression on a booted iOS simulator. Supply its UDID and a host output directory."""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

here = Path(__file__).resolve().parent
base = here.parents[1] / "libraries/settings/base"
device, output = sys.argv[1:]
out = Path(output).resolve()
out.mkdir(parents=True, exist_ok=True)
app = out / "PromptCheck.app"
app.mkdir(exist_ok=True)
shutil.copy2(here / "Info.plist", app / "Info.plist")
source = (base / "sim_status.m").read_text()
start = source.index("static NSData *readSlots(void)")
end = source.index("@interface ThorPlanInstallLock", start)
source = source[:start] + """
static BOOL fixtureLocked;
static NSData *readSlots(void) {
    if (!fixtureLocked) return nil;
    const uint8_t slots[22] = {1,2,1,0,0,2,2,0,0,1,3,10,2,3};
    return [NSData dataWithBytes:slots length:sizeof slots];
}
""" + source[end:]
start = source.index("static id<ThorSystemPINClient> thorNewPINClient(void) {")
end = source.index("static char entryKey", start)
source = source[:start] + 'static id<ThorSystemPINClient> thorNewPINClient(void) { return (id)[NSClassFromString(@"FixturePhone") new]; }\n' + source[end:]
start = source.index("static NSData *readServingState(void) {")
end = source.index("static NSString *describeServingState", start)
source = source[:start] + """static NSData *fixtureNetwork;
static NSData *readServingState(void) { return fixtureNetwork; }
""" + source[end:]
start = source.index("static BOOL reportsNoCellularModule(void) {")
end = source.index("static id<ThorSystemPINClient> thorNewPINClient", start)
source = source[:start] + """static _Atomic(bool) fixtureNoRadio;
static BOOL reportsNoCellularModule(void) { return fixtureNoRadio; }
""" + source[end:]
(out / "fixture.m").write_text(source)
subprocess.run(["xcrun", "--sdk", "iphonesimulator", "clang", "-target",
                os.uname().machine + "-apple-ios18.0-simulator", "-fblocks", "-I", str(out),
                "-I", str(base), "-framework", "UIKit", "-framework", "CoreGraphics", "-framework", "Foundation", "-lobjc",
                str(here / "check.m"), "-o", str(app / "PromptCheck")], check=True)
subprocess.run(["codesign", "-s", "-", "--force", str(app)], check=True)
def sim(*args):
    return subprocess.check_output(["xcrun", "simctl", *args], text=True, timeout=120).strip()
bundle = "dev.thor.promptcheck"
sim("install", device, str(app))
data = Path(sim("get_app_container", device, bundle, "data"))
result = data / "Documents/result"
result.unlink(missing_ok=True)
sim("launch", device, bundle)
for _ in range(90):
    if result.is_file():
        break
    time.sleep(1)
record = result.read_text()
(out / "result.txt").write_text(record + "\n")
print(record, flush=True)
if record.splitlines()[-1] != "PASS":
    raise SystemExit(1)
