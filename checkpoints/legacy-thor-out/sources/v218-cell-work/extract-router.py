from pathlib import Path
import struct,hashlib,subprocess
p=Path('../v206-photos-intake-20261123-145559.vGFY5h/recovery-boot-inputs/vendor_boot_a.img')
b=p.read_bytes(); assert hashlib.sha256(b).hexdigest()=='2f60f54f1fb5a0858a754378af4d8c522e03a035b490f2abdf29520729fe1a43'
c=subprocess.run(['lz4','-qdc'],input=b[4096:4096+struct.unpack_from('<I',b,24)[0]],capture_output=True,check=True).stdout
i=0
while i<len(c) and c[i:i+6]==b'070701':
 fields=[int(c[j:j+8],16) for j in range(i+6,i+110,8)]
 name=c[i+110:i+109+fields[11]].decode(); start=(i+110+fields[11]+3)&~3; end=start+fields[6];i=(end+3)&~3
 if any(k in name.lower() for k in ['ipc_router','qrtr','ipcrtr']):print(name);Path('stock-'+Path(name).name).write_bytes(c[start:end])
