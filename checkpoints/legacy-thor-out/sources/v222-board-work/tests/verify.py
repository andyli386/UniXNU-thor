from hashlib import sha256
from pathlib import Path
import subprocess
import re
work=Path(__file__).resolve().parents[1]
out=work.parent
build=work/'build'
cnss=(out/'v221-wifi-work/deps/cnss/qmi.c').read_text()
section=cnss[cnss.index('static int cnss_get_bdf_file_name('):cnss.index('int cnss_wlfw_bdf_dnld_send_sync(')]
constants=cnss[cnss.index('#define BDF_FILE_NAME_PREFIX'):cnss.index('#define QDSS_TRACE_CONFIG_FILE')]
(build/'stock-selector.inc').write_text(constants+section)
core=(build/'ath11k/ath11k/core.c').read_text()
profile=(work/'device/drivers/PongWifi/ath11k/ThorBoardData.inc').read_text()
assert profile in core
(build/'production-selector.inc').write_text(profile)
cmd=['xcrun','clang','-O1','-g','-fsanitize=address,undefined','-I'+str(build),str(work/'tests/selector.c'),'-o',str(build/'selector')]
subprocess.run(cmd,check=True);subprocess.run([str(build/'selector')],check=True)
module=(out/'v221-intake/recovery-cnss2.ko').read_bytes()
assert sha256(module).hexdigest()=='f2fe7f48a7fc3d6ab2324422f296051123dbdbd2357b41963baa237f502b6ddf'
for label in ('bd_l1.elf','bd_l1gf.elf','bdwlang.e%02x','bdwlan.e%02x','bdwlan%02x.e%02x','regdb_xiaomi.bin'):
    assert label.encode()+b'\0' in module
print('Verified all six filename templates as NUL-terminated entries in the physical stock CNSS2 module.',flush=True)
for name,digest in [('bd_l1.elf','928c29dd3b54885ce1163a1089b74cd37ee469e7e06c804654fb07011a585784'),('bd_l1gf.elf','d034c653e84c294e91de1690f3047f02d5635659534c4d7fdc9bf8d568958156'),('regdb_xiaomi.bin','d2cf59dc04e6e92bfa67c682c76b617e0e8c622d9a84b924c2fc1d2b2169e0da')]:
    data=subprocess.check_output(['mcopy','-i',str(out/'v174-firmware-evidence/stock-modem-a.fat16'),'::/image/qca6490/'+name,'-'])
    assert sha256(data).hexdigest()==digest
    if name.endswith('.elf'): assert data[:4]==b'\x7fELF'
    print(name,len(data),digest)
