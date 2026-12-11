from pathlib import Path
import hashlib,subprocess,os
root=Path(__file__).resolve().parents[1]
out=root.parent
v=out/'v221-unified'
env=dict(os.environ,DEVELOPER_DIR='/Applications/Xcode.app/Contents/Developer')
run=lambda args:subprocess.check_output(list(map(str,args)),env=env,text=True)
sdk=run(['xcrun','--sdk','iphoneos','--show-sdk-path']).strip()
t=v/'build-tree'
h=t/'.cache/fakeroot/System/Library/Frameworks/Kernel.framework/Versions/A'
config=(v/'device/configs/pong_ipados18_defconfig').read_text().splitlines()
flags=['xcrun','--sdk','iphoneos','clang++','-target','arm64-apple-ios18.0','-isysroot',sdk,
'-mkernel','-ffreestanding','-fno-builtin','-fno-exceptions','-fno-rtti','-fno-stack-check','-std=gnu++17','-fblocks','-O2',
'-DKERNEL=1','-DKERNEL_PRIVATE=1','-DXNU_KERNEL_PRIVATE=1','-DXNU_PONG_EARLY_TRACE='+str(int('CONFIG_XNU_PONG_EARLY_TRACE=y' in config)),'-DXNU_PONG_UFS_DATA='+str(int('CONFIG_XNU_OWNER_DATA_UFS=y' in config)),'-I'+str(v/'device/mac-build/storage-abi18/include'),'-I'+str(t/'.cache/xnu-work/EXTERNAL_HEADERS'),'-I'+str(h/'PrivateHeaders'),'-I'+str(h/'Headers'),'-Wall','-Wextra','-Werror','-Wno-deprecated-declarations','-Wno-unused-parameter','-Wno-reorder-init-list','-Wno-c99-designator','-Wno-unnecessary-virtual-specifier']
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
for label,base in [('base',v),('candidate',root)]:
    dest=root/'build'/('PongUfsTransport-'+label+'.o')
    run(flags+['-c',base/'device/drivers/NativeUfs/PongUfsTransport.cpp','-o',dest])
    print(label, sha(dest), run(['/usr/bin/file',dest]).strip())
    if label=='base':
        print('base packaged',sha(t/'build/native-ufs/PongUfsTransport.o'))
        assert dest.read_bytes()==(t/'build/native-ufs/PongUfsTransport.o').read_bytes()
