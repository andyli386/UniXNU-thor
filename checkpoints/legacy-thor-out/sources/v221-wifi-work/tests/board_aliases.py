import pathlib,subprocess,tempfile,hashlib,struct
root=pathlib.Path(__file__).resolve().parents[1];slot=root.parent/'v174-firmware-evidence/stock-modem-a.fat16'
with tempfile.TemporaryDirectory(dir=root/'build',prefix='refs-') as d:
 dst=pathlib.Path(d)
 subprocess.run(['mcopy','-i',str(slot),'::/image/qca6490/bd*',d],check=True)
 files={p.name.lower():p.read_bytes() for p in dst.iterdir()}
 fixed=['bd_l1.elf','bd_l1gf.elf']
 for name in fixed:
    ref=files[name]; sha=hashlib.sha256(ref).hexdigest(); matches=[n for n,a in files.items() if a==ref]
    print(name,len(ref),sha,'same entire file',sorted(matches))
    if ref[:4]==b'\x7fELF':
      off=struct.unpack_from('<I',ref,28)[0]; ents,num=struct.unpack_from('<HH',ref,42)
      print('program headers',[(i,struct.unpack_from('<8I',ref,off+ents*i)[:6]) for i in range(num)])
 print('variants',sum(k.startswith('bdwlan.e') for k in files),'aliases',sum(k.startswith('bd_') for k in files))
