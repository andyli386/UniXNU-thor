from pathlib import Path
import json,subprocess,hashlib,os,shutil,runpy
work=Path(__file__).resolve().parent
v=work.parents[1]/'v226-unified'; src=v/'device/drivers/PongPower'; t=v/'build-tree'; old=t/'build/pong-power'
h=t/'.cache/fakeroot/System/Library/Frameworks/Kernel.framework/Versions/A'
env=dict(os.environ,DEVELOPER_DIR='/Applications/Xcode.app/Contents/Developer')
sdk=subprocess.check_output(['xcrun','--sdk','iphoneos','--show-sdk-path'],text=True,env=env).strip()
late=runpy.run_path(str(v/'device/scripts/build-pong-power-native.py'))['late_init']
digest=lambda b:hashlib.sha256(b).hexdigest()
result={}
for label in ('base','candidate'):
    own=work/label/'drivers/PongPower';out=work/'cross'/label;out.mkdir(exist_ok=True,parents=True)
    for f in (work/'base/drivers/PongPower').iterdir():
        assert f.read_bytes()==(src/f.name).read_bytes(),f
    for f in ('QcomSmem.c','ThorBatterySource.cpp'):
        flags=['-target','arm64-apple-ios18.0','-isysroot',sdk,'-mkernel','-ffreestanding','-fno-builtin','-fno-stack-protector','-mgeneral-regs-only','-fblocks','-O2','-DKERNEL=1','-DKERNEL_PRIVATE=1','-DXNU_KERNEL_PRIVATE=1','-DARM64_BOARD_CONFIG_PONG=1','-I'+str(h/'PrivateHeaders'),'-I'+str(h/'Headers'),'-I'+str(own),'-I'+str(src),'-I'+str(old),'-Wno-deprecated-declarations']
        cpp=f.endswith('.cpp')
        dest=out/(Path(f).stem+'.o')
        subprocess.run(['xcrun','clang++' if cpp else 'clang',*flags,*(['-std=gnu++17','-fno-exceptions','-fno-rtti'] if cpp else []),'-c',str(own/f),'-o',str(dest)],check=True,env=env)
        binaries=[dest]
        if cpp: binaries.append(late(dest,f,'ThorBatteryStaticInit'))
        for obj in binaries:
            if label=='base': assert obj.read_bytes()==(old/obj.name).read_bytes(),obj
            result.setdefault(label,{})[obj.name]=digest(obj.read_bytes())
print(json.dumps(result,indent=2))
