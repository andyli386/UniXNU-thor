"""Use the v158 production log writer with redirected paths and the exact BDA2 evidence."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import tempfile

base = Path(__file__).resolve().parent
tree = base.parent.parent
source = tree / "thor-runtime-uuid-commits/UniXNU-thor/userland/checkpoints/thor-v158-ui/ui_compat18-v158.c"
actual = base.parent / "recovery-v202-freeze-20261123T044901Z.eG5f9J/Data/mobile/Library/Logs/PongMotion-v147.txt"
fixture = actual.read_bytes()
assert len(fixture) == 131151 and hashlib.sha256(fixture).hexdigest() == "764d694d6e6be647e14348e021b2da4ace093f165591771e3ff7803548e6c7a2"
ui = source.read_text()
assert hashlib.sha256(source.read_bytes()).hexdigest() == "853cfbaae735af6be8966e98a642e458c99c0b248cfa81c6e60639bce8e3d3de"
writer = ui[ui.index("static void\nthor_motion_write("):ui.index("static void __attribute__((format(printf",ui.index("static void\nthor_motion_write("))]
old_path = '"/private/var/mobile/Library/Logs/PongMotion-v147.txt"'
assert writer.count(old_path) == 1
assert os.getuid() == 501
writer = writer.replace(old_path, '"PongMotion-v147.txt"')
notice = ui[ui.index("struct thor_motion_notice {"):].split("};",1)[0] + "};"
host = '''
#include "motion_log_rotation.h"
#include <stdbool.h>
#include <sys/sysctl.h>
static unsigned fallbacks;
static void pong_console_line(const char *line) { (void)line; ++fallbacks; }
''' + notice + '\n' + writer + '''
int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1],"rotate")) {
        errno = EBUSY;
        motion_prepare_receipt_log(".",501);
        return errno == EBUSY ? 0 : 45;
    }
    if (argc != 3) return 14;
    struct thor_motion_notice *note = calloc(1,sizeof(*note));
    strlcpy(note->text,argv[1],sizeof(note->text));
    thor_motion_write(note);
    return fallbacks == (unsigned)atoi(argv[2]) ? 0 : 13;
}
'''
with tempfile.TemporaryDirectory() as td:
    d=Path(td)
    exe=d/"SpringBoard"
    src=d/"host.c"
    src.write_text(host)
    subprocess.run(["cc","-Wall","-Wextra","-Werror","-fsanitize=address,undefined","-I",str(base),str(src),"-o",str(exe)],check=True)
    def run(*args):
        subprocess.run([str(exe),*args],cwd=d,check=True)
    path=d/"PongMotion-v147.txt"
    prev=d/"PongMotion-v147.previous.txt"
    def data(path,body):
        path.write_bytes(body);path.chmod(0o600)
    data(path,fixture)
    run("cadence TEST-old","1")
    assert path.read_bytes() == fixture
    old = path.open("ab",buffering=0)
    # Real old file descriptors must still reach the archived inode during process overlap.
    workers=[subprocess.Popen([str(exe),"rotate"],cwd=d) for _ in range(6)]
    assert all(p.wait()==0 for p in workers)
    old.write(b"overlap\n");old.close()
    assert prev.read_bytes()==fixture+b"overlap\n" and path.read_bytes()==b""
    boot=subprocess.check_output(["sysctl","-n","kern.bootsessionuuid"],text=True).strip().lower()
    for message in ["early_range TEST", "range_rate TEST", "cadence samples=8 TEST"]:
        run(message,"0")
    assert all(("boot="+boot+" "+m).lower() in path.read_text().lower() for m in ["early_range TEST","range_rate TEST","cadence samples=8 TEST"])
    active=path.read_bytes()
    run("rotate")
    assert path.read_bytes()==active and prev.read_bytes()==fixture+b"overlap\n"
    highwater=128*1024-2*48*448
    data(path,b"A"*highwater)
    run("rotate")
    assert path.stat().st_size==highwater
    data(path,b"B"*(highwater+1))
    run("rotate")
    assert path.read_bytes()==b"" and prev.read_bytes()==b"B"*(highwater+1)
    data(path,fixture);path.chmod(0o644)
    run("rotate");assert path.read_bytes()==fixture
    path.chmod(0o600)
    hard=d/"hard";os.link(path,hard)
    run("rotate");assert path.stat().st_nlink==2 and path.read_bytes()==fixture
    hard.unlink()
    prev.unlink();prev.symlink_to(hard)
    run("rotate");assert prev.is_symlink() and path.read_bytes()==fixture
    prev.unlink();path.rename(hard);path.symlink_to(hard)
    run("rotate");assert path.is_symlink() and hard.read_bytes()==fixture
    path.unlink();run("rotate");assert not path.exists() and not prev.exists()
print(json.dumps({"v158_writer":"production, path redirected", "actual_saturated_bytes":len(fixture),"old_current_receipts":0,"new_current_receipts":3,"boot_UUID_matched":True,"old_writer_after_exchange":"previous","concurrent_rotators":6,"unsafe_path_and_low_budget":"pass"}))
