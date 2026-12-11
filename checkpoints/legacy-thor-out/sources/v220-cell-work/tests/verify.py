from pathlib import Path
import subprocess, re, difflib, hashlib
root=Path(__file__).resolve().parents[1]
out=root.parent
base=out/'v219-unified'
image=out/'v174-firmware-evidence/stock-modem-a.fat16'
build=root/'build'
results=[]
for name,device in [('base',base),('candidate',root)]:
    ufs=device/'device/drivers/NativeUfs'
    s=(ufs/'ModemFirmwareAccess.h').read_text()
    def cut(a,b):return s[s.index(a):s.index(b)]
    read='static void modemFirmwareResetReads' if name=='candidate' else 'static bool modemFirmwareSlotRead'
    (build/'probe.inc').write_text(cut('struct ModemFirmwareProbe','static int modemFirmwareGptVerifyLocked')+cut(read,'static int modemFirmwareAdmit')+'static int modemFirmwareAdmit(ModemFirmwareProbe &){return 0;}\n'+cut('struct ModemFirmwareLoadCounts','static int modemFirmwareLoad('))
    exe=build/('replay-'+name)
    flags=['-DBATCHED'] if name=='candidate' else []
    subprocess.run(['xcrun','clang++','-arch','arm64','-std=c++17','-Wall','-Wno-deprecated-declarations','-Wno-unused-variable','-Wno-unused-function','-g','-O1','-fsanitize=address,undefined',*flags,'-I'+str(ufs),'-I'+str(build),str(root/'tests/replay.cpp'),'-o',str(exe)],check=True)
    for mode in ['normal','mirror','short','long','cycle','fragmented','digest','io','boundaries']:
        res=subprocess.check_output([str(exe),str(image),mode],text=True)
        print(name,mode,res.strip().splitlines()[-1],flush=True)
        if mode=='fragmented':
            assert re.search(r'writes=(\w+)',res).group(1)==results[-1][0]
        if mode=='normal':
            results.append(re.search(r'writes=(\w+) runs=(\d+) file=(\d+) zero=(\d+) commands=(\d+) blocks=(\d+) largest=(\d+) yields=(\d+)',res).groups())
assert results[0][:4]==results[1][:4],results
assert int(results[1][4])*2<int(results[0][4])
assert int(results[1][5])<int(results[0][5])
print('identical output and >50% fewer UFS commands verified')
