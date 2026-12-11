import json,subprocess,hashlib,os
from pathlib import Path
work=Path(__file__).resolve().parents[1]
base=work.parent/'v225-unified'
out=work/'build'; t=base/'build-tree'
h=t/'.cache/fakeroot/System/Library/Frameworks/Kernel.framework/Versions/A'
env=dict(os.environ,DEVELOPER_DIR='/Applications/Xcode.app/Contents/Developer')
sdk=subprocess.check_output(['xcrun','--sdk','iphoneos','--show-sdk-path'],text=True,env=env).strip()
sha=lambda b:hashlib.sha256(b).hexdigest()
for label,r in [('base',base),('candidate',work)]:
    d=r/'device/drivers/PongPower';o=out/('PongPlatformResources-'+label+'.o')
    flags=['-target','arm64-apple-ios18.0','-isysroot',sdk,'-mkernel','-ffreestanding','-fno-builtin','-fno-stack-protector','-mgeneral-regs-only','-fblocks','-O2','-DKERNEL=1','-DKERNEL_PRIVATE=1','-DXNU_KERNEL_PRIVATE=1','-DARM64_BOARD_CONFIG_PONG=1','-I'+str(h/'PrivateHeaders'),'-I'+str(h/'Headers'),'-I'+str(d),'-I'+str(t/'build/pong-power'),'-Wno-deprecated-declarations','-std=gnu++17','-fno-exceptions','-fno-rtti']
    ret=subprocess.run(['xcrun','clang++',*flags,'-c',str(d/'PongPlatformResources.cpp'),'-o',str(o)],capture_output=True,env=env)
    (out/('power-'+label+'.log')).write_bytes(ret.stderr)
    assert ret.returncode==0,ret.stderr[-3500:]
    print(label,sha(o.read_bytes()),flush=True)
    if label=='base':
        assert o.read_bytes()==(t/'build/pong-power/PongPlatformResources.o').read_bytes()
    else:
        assert '_pong_thor_wifi_pcie_host' in subprocess.check_output(['xcrun','nm','-gU',o],env=env,text=True)
