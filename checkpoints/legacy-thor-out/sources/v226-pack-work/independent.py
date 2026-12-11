"""Rebuild stock and combined radio objects in a separate source overlay, without USB or FAT."""
from pathlib import Path
import argparse,hashlib,json,shutil,subprocess,tempfile
work=Path(__file__).resolve().parent
out=next(p for p in work.parents if (p/'v225-unified/package-v225.py').is_file())
base=out/'v225-unified'
r=out/'v226-unified'
p=r/'prepare'
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(cmd):return subprocess.run(cmd,check=True,text=True,capture_output=True).stdout.strip()
parser=argparse.ArgumentParser()
parser.add_argument('mode',choices=['baseline','combined'])
a=parser.parse_args()
scope=json.loads((p/'scope.json').read_bytes())
sdk=run(['xcrun','--sdk','iphoneos','--show-sdk-path'])
device=base/'device'
tree=base/'build-tree'
h=tree/'.cache/fakeroot/System/Library/Frameworks/Kernel.framework/Versions/A'
cfg=(device/'configs/pong_ipados18_defconfig').read_text().splitlines()
power_flags=['xcrun','clang++','-target','arm64-apple-ios18.0','-isysroot',sdk,'-mkernel','-ffreestanding','-fno-builtin','-fno-stack-protector','-mgeneral-regs-only','-fblocks','-O2','-DKERNEL=1','-DKERNEL_PRIVATE=1','-DXNU_KERNEL_PRIVATE=1','-DARM64_BOARD_CONFIG_PONG=1','-I'+str(h/'PrivateHeaders'),'-I'+str(h/'Headers'),'-I'+str(tree/'build/pong-power'),'-I'+str(tree/'package'),'-Wno-deprecated-declarations','-std=gnu++17','-fno-exceptions','-fno-rtti']
ufs_flags=['xcrun','--sdk','iphoneos','clang++','-target','arm64-apple-ios18.0','-isysroot',sdk,'-mkernel','-ffreestanding','-fno-builtin','-fno-exceptions','-fno-rtti','-fno-stack-check','-std=gnu++17','-fblocks','-O2','-DKERNEL=1','-DKERNEL_PRIVATE=1','-DXNU_KERNEL_PRIVATE=1','-DXNU_PONG_EARLY_TRACE='+str(int('CONFIG_XNU_PONG_EARLY_TRACE=y' in cfg)),'-DXNU_PONG_UFS_DATA='+str(int('CONFIG_XNU_OWNER_DATA_UFS=y' in cfg)),'-I'+str(device/'mac-build/storage-abi18/include'),'-I'+str(tree/'.cache/xnu-work/EXTERNAL_HEADERS'),'-I'+str(h/'PrivateHeaders'),'-I'+str(h/'Headers'),'-Wall','-Wextra','-Werror','-Wno-deprecated-declarations','-Wno-unused-parameter','-Wno-reorder-init-list','-Wno-c99-designator','-Wno-unnecessary-virtual-specifier']
with tempfile.TemporaryDirectory() as td:
    root=Path(td).resolve()
    drivers=root/'device/drivers';drivers.mkdir(parents=True)
    for group in ('PongPower','NativeUfs'):
        shutil.copytree(device/'drivers'/group,drivers/group)
    shutil.copy2(device/'drivers/PongProbe.h',drivers/'PongProbe.h')
    selected=[]
    if a.mode=='combined':
        for one in scope['patches']:
            patch=p/one['file'];assert digest(patch)==one['sha256']
            names=[row[6:].split('\t')[0] for row in patch.read_text().splitlines() if row.startswith('+++ b/')]
            if not any(path.startswith(('device/drivers/PongPower/','device/drivers/NativeUfs/')) for path in names):continue
            assert one['directory']=='.' and all(path.startswith(('device/drivers/PongPower/','device/drivers/NativeUfs/')) for path in names),names
            subprocess.run(['patch','--batch','--fuzz=0','-s','-p1','-i',str(patch)],cwd=root,check=True)
            selected.extend(names)
        for name in set(selected):
            assert digest(root/name)==digest(r/name),name
    result={}
    specs=[('PongPower','pong-power','PongPlatformResources',power_flags),('NativeUfs','native-ufs','PongUfsTransport',ufs_flags)]
    for src,arch,name,flags in specs:
        actual=root/(name+'.o'); relative=arch+'/'+name+'.o'
        run([*flags,'-I'+str(drivers/src),'-c',drivers/src/(name+'.cpp'),'-o',actual])
        size=actual.stat().st_size;sha=digest(actual)
        if a.mode=='baseline':assert sha==digest(tree/'build'/relative),(relative,sha,digest(tree/'build'/relative))
        result[relative]=sha
    print(json.dumps(dict(objects=result,patched_files=sorted(set(selected))),indent=2))
