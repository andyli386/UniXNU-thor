from pathlib import Path
import hashlib,os,subprocess,json,sys,shutil,re
root=Path(__file__).resolve().parent
out=root.parent
project=out.parent
chk=project/'pub-thor-branches-20261117/v176-source-checkpoint/userland/checkpoints/thor-v158-ui'
common=out/'v158-frame-cellular/device/userland'
recipe=json.loads((chk/'recipe.json').read_text())
sdk=subprocess.check_output(['xcrun','--sdk','iphoneos','--show-sdk-path'],text=True).strip()
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(args):return subprocess.run(args,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True).stdout
def build(label,opt,flags,timing=None,touch=None,stack=None):
    d=root/label;d.mkdir(exist_ok=True)
    obj=d/'metal-smoke18.o'
    args=['xcrun','--sdk','iphoneos','clang++','-target','arm64-apple-ios18.0','-isysroot',sdk,opt,'-fblocks','-fobjc-arc','-DPONG_THOR_SETTINGS_WATCHDOG=1',*flags,'-c',str(common/'metal_smoke18.mm'),'-o',str(obj)]
    run(args)
    stage=d/'libpong-ui.dylib'
    ss=recipe['arguments']
    args=[str(touch or common/'touch.c') if x.endswith('v119-display-route/runtime/touch.c') else str(stack or common/'settings_watch_stack18.c') if x.endswith('v134-native-cadence/runtime/settings_watch_stack18.c') else str(obj) if x.endswith('v98-native-gpu/runtime/metal-smoke18.o') else str(timing) if timing and x.endswith('settings-navigation-timing.c') else x.replace('$IPHONEOS_SDK',sdk).replace('$CHECKPOINT',str(chk)).replace('$COMMON_USERLAND',str(common)).replace('$OUTPUT',str(stage)) for x in ss]
    try:run(args)
    except subprocess.CalledProcessError as e:print(e.stderr,flush=True);raise
    run(['codesign','--force','--sign','-','--pagesize','4096',stage]);run(['codesign','--verify','--strict',stage])
    (d/'command.json').write_text(json.dumps(args,indent=2))
    print(label,stage.stat().st_size,sha(stage),run(['dwarfdump','--uuid',stage]).strip(),flush=True)
    return stage
if __name__=='__main__':build('control','-Os',[])
