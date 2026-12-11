"""Apply one verified v226 patch and register its build and release identity."""
from pathlib import Path
import argparse,hashlib,json,shutil,subprocess
root=Path(__file__).resolve().parents[1]/"v226-unified"
prep=root/"prepare"
parser=argparse.ArgumentParser()
parser.add_argument("src",type=Path)
parser.add_argument("dest")
parser.add_argument("sha")
parser.add_argument("subdir")
parser.add_argument("obj")
parser.add_argument("change")
parser.add_argument("--object-sha")
parser.add_argument("--selector")
parser.add_argument("--token",action="append",default=[])
args=parser.parse_args()
assert hashlib.sha256(args.src.read_bytes()).hexdigest()==args.sha
assert Path(args.dest).name==args.dest and not Path(args.subdir).is_absolute()
dest=prep/args.dest
scope=prep/"scope.json"
import fcntl
lock=(prep/".scope.lock").open("a")
fcntl.flock(lock,fcntl.LOCK_EX)
s=json.loads(scope.read_bytes())
assert not dest.exists()
shutil.copy2(args.src,dest)
subprocess.run(["patch","--dry-run","--fuzz=0","--batch","-s","-p1","-i",str(dest)],cwd=root/args.subdir,check=True)
subprocess.run(["patch","--fuzz=0","--batch","-s","-p1","-i",str(dest)],cwd=root/args.subdir,check=True)
s["patches"].append(dict(file=args.dest,directory=args.subdir,sha256=args.sha))
s["changes"].append(args.change)
if args.obj!="-" and args.obj not in s["changed_objects"]:s["changed_objects"].append(args.obj)
if args.object_sha:s["independent_driver_objects"][args.obj]=args.object_sha
if args.selector:s["added_selectors"][args.selector]=1
for t in args.token:
    if t not in s["kernel_new_strings"]:s["kernel_new_strings"].append(t)
scope.write_text(json.dumps(s,indent=2)+"\n")
print(args.dest,args.obj)
