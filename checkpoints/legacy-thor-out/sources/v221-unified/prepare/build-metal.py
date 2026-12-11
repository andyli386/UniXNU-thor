"""Rebuild the selected front end, link its pinned Rust archive and verify ABI/signature."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import runpy
import subprocess
import tempfile

prep = Path(__file__).resolve().parent
root = prep.parent
out = root.parent
old = out / "v220-unified/runtime/PongMetalBridge.dylib"
front = out / "v214-unified/prepare/metal"
ref = out / "v206-metal-analysis/candidate"
rust = out / "v209-metal-shadows"
name = old.name
source_name = "NativeBridgeMetalFrontend.mm"
manifest = json.loads((rust / "candidate-receipt.json").read_bytes())
old_archive = Path(manifest["rust_archive"]["path"])
def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def capture(args):
    return subprocess.check_output(args, text=True).splitlines()

def make(files, src, archive, generic_uses_first):
    files.mkdir(exist_ok=True)
    obj = files / "frontend.o"
    path = files / name
    sku = capture(["xcrun","--sdk","iphoneos","--show-sdk-path"])[0]
    opts = json.loads((ref / "commands.json").read_bytes())["compile"]
    opts = [v.replace(str(ref/source_name),str(src)).replace(str(ref/"PongMetalFrontend.o"),str(obj)) for v in opts]
    opts[opts.index("-isysroot")+1] = sku
    subprocess.run(opts + ["-I",str(ref)], check=True)
    link = [v.replace(str(ref/"PongMetalFrontend.o"),str(obj)).replace(str(old_archive),str(archive)) for v in manifest["link"]]
    link[link.index("-isysroot")+1] = sku
    link[-1] = str(path)
    inspect = runpy.run_path(str(prep / "metal-stub-order.py"))["bindings"]
    # The Apple linker can exchange the two identical libobjc/_objc_msgSend GOT
    # bindings. Choose a canonical, unmodified link and sign it once.
    for attempt in range(32):
        subprocess.run(link, check=True)
        if inspect(path) == generic_uses_first:
            break
    else:
        raise RuntimeError("Apple ld did not produce the selected Objective-C stub order")

    subprocess.run(["codesign","--force","--sign","-","--pagesize","4096",path],check=True,stdout=subprocess.DEVNULL)
    subprocess.run(["codesign","--verify","--strict",path],check=True)
    subprocess.run(["xcrun","dyld_info","-validate_only",path],check=True,stdout=subprocess.DEVNULL)
    assert capture(["xcrun","lipo","-archs",path]) == ["arm64"]
    for flag in ("-gjU","-gju"):
        assert sorted(capture(["xcrun","nm",flag,path])) == sorted(capture(["xcrun","nm",flag,old]))
    assert capture(["xcrun","otool","-L",path])[1:] == capture(["xcrun","otool","-L",old])[1:]
    build = capture(["xcrun","vtool","-show-build",path])[1:]
    assert build == capture(["xcrun","vtool","-show-build",old])[1:]
    return obj,path

def replay(control, output=None):
    assert digest(old) == "cf30d3fef8ded124ca9eaa526b0540d4cc999a4cfccfca810468e6db646bf26e"
    assert digest(old_archive) == manifest["rust_archive"]["sha256"] == "bb06c8781d89cd29497098fb6b6abfeba0473e222a2ffaad83d194f11866ed35"
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        src = front/source_name
        if control:
            obj, dll = make(folder, src, old_archive, runpy.run_path(str(prep/"metal-stub-order.py"))["bindings"](old))
            assert obj.read_bytes() == (front/"candidate.o").read_bytes()
            assert dll.read_bytes() == old.read_bytes()
        else:
            recipe = prep/"metal"
            meta = json.loads((recipe/"selection.json").read_bytes())
            if meta.get("objc"):
                item=meta["objc"]
                assert digest(src)==item["before"]
                local=folder/source_name
                shutil.copy2(src,local)
                patch=recipe/item["patch"]
                assert digest(patch)==item["patch_sha256"]
                subprocess.run(["git","apply","--check",str(patch)],cwd=folder,check=True)
                subprocess.run(["git","apply",str(patch)],cwd=folder,check=True)
                assert digest(local)==item["after"]
                src=local
            archive=recipe/"libpong_metal_bridge.a" if meta.get("rust") else old_archive
            if meta.get("rust"):
                item=meta["rust"]
                assert digest(archive)==item["archive_sha256"]
                source=rust/item["file"]
                assert digest(source)==item["before"]
                target=folder/item["file"]
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(source,target)
                patch=recipe/item["patch"]
                assert digest(patch)==item["patch_sha256"]
                subprocess.run(["git","apply","--check",str(patch)],cwd=folder,check=True)
                subprocess.run(["git","apply",str(patch)],cwd=folder,check=True)
                assert digest(target)==item["after"]
            obj,dll=make(folder,src,archive,True)
            if meta.get("objc"):
                assert digest(obj)==meta["objc"]["object_sha256"]
            else:
                assert obj.read_bytes()==(front/"candidate.o").read_bytes()
            assert digest(dll)!=digest(old)
            if output:
                shutil.copy2(dll,output)
            else:
                assert (recipe/name).read_bytes()==dll.read_bytes()
        print(json.dumps({"bridge_sha256":digest(dll),"object_sha256":digest(obj),"bytes":dll.stat().st_size,
                          "uuid":capture(["xcrun","dwarfdump","--uuid",dll])[0].split()[1]},sort_keys=True))

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["control","build","verify"])
    args=parser.parse_args()
    replay(args.action=="control", prep/"metal"/name if args.action=="build" else None)
