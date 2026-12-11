from pathlib import Path
import os,zlib,struct,gzip,json,tarfile,zipfile,collections
base=Path('/__THOR_ARCHIVE__/HOME/projects'); out=Path.cwd()
roots=[base/'thor-unixnu1030',base/'thor-unixnu1029',base/'thor-unixnu/evidence',base/'thor-unixnu/artifacts',base/'thor-unixnu/references',base/'thor-unixnu/bin',base/'thor-unixnu/runs',base/'thor-unixnu/reports',base/'thor-unixnu/out',base/'thor-unixnu/fullseq08-linux-inputs']
skip={'.git','__pycache__','DerivedData','build-tree','tree','node_modules','.cache','obj','objects','out-pong','ToolChain','Xcode.app','SDKs','Volumes','MacOSX.sdk','iPhoneOS.sdk','iPhoneOS18.0.sdk','kms','OpenCorePkg','MdePkg','MdeModulePkg','edk2','arch','mesa','usr','XNU','xnu'}
target=0xc141accf; magic=bytes.fromhex('d00dfeed')
stats=collections.Counter(); fstats=collections.Counter(); seen=set(); records={}; results=[]; archives=[]
def searchbuf(data,name):
 starts=[];k=0
 while True:
  i=data.find(magic,k)
  if i<0:break
  k=i+4
  if len(data)-i<40:continue
  n,bs,ss,rs,v,last,boot,ssiz,bsiz=struct.unpack_from('>9I',data,i+4)
  if not 40<=n<=len(data)-i or v not in (16,17) or not (rs<bs<n and ss<n and ss+ssiz<=n):continue
  b=data[i:i+n]; cr=zlib.crc32(b); inwhole=zlib.crc32(data) if i==0 else None
  k=i+n; stats["raw_or_embedded_fdt"]+=1
  records.setdefault((cr,len(b)),[name,i,inwhole])
  if cr==target or inwhole==target:
   dst=out/'v199-icc-provider-validation/exact-recovered-source.dtb'
   dst.write_bytes(data if inwhole==target else b); results.append([name,i,n,hex(cr),str(dst)])
def archive(path):
 try:
  with tarfile.open(path,'r|*') as tf:
   for e in tf:
    if not e.isfile() or not (40<=e.size<=6000000):continue
    if not rawname(e.name) and not 750000<=e.size<=1500000:continue
    stats["archive_members_scanned"]+=1
    searchbuf(tf.extractfile(e).read(),f'{path}::{e.name}')
 except (ValueError,OSError,tarfile.TarError) as exc: stats["archive_errors"]+=1
def rawname(s):
 n=s.lower().rsplit('/',1)[-1]
 return any(k in n for k in ('dtb','fdt','devicetree','device-tree')) or n in ('firmware.fdt','devtree') or n.endswith(('.dtbo','.bin'))
for root in roots:
 for parent,dirs,files in os.walk(root):
  dirs[:]=[d for d in dirs if d not in skip and not d.startswith('.git') and not d.endswith(('.dSYM','.framework'))]
  parent=Path(parent); recoverydir=all(s not in parent.parts for s in ('Data','esp','files')) and any(s.startswith(('recovery-','stock-fdt')) for s in parent.parts)
  for n in files:
   p=parent/n; l=n.lower()
   if l.endswith(('.tar.gz','.tgz','.zip','.tar','.tar.zst','.dtb.gz','.fdt.gz','.bin.gz')) and (p.parent==out or recoverydir or any(s in l for s in ('dtb','fdt','recovery','v118','evidence'))):
    archives.append(p)
   if not (rawname(n) or recoverydir or (p.suffix.lower() in ('','.raw','.img','.dump','.blob','.dat') and any(s in str(p).lower() for s in ('capture','recovery','stock','hardware','vendor','fdt','evidence','dump')))):continue
   try:
    st=p.stat()
    if not 40<=st.st_size<=6000000 or not p.is_file():continue
    if (st.st_dev,st.st_ino) in seen:continue
    seen.add((st.st_dev,st.st_ino));stats['file_headers_checked']+=1
    with p.open('rb') as stream:
     hdr=stream.read(4096)
     if magic not in hdr and not (p.suffix.lower() in ('.dtb','.bin','.img','.dtbo') and 600000<=st.st_size<=4000000):continue
     data=hdr+stream.read()
    searchbuf(data,str(p))
   except OSError:stats['read_errors']+=1
for a in sorted(set(archives)):
 try:
  size=a.stat().st_size
  if a.name.endswith(('.tar.gz','.tgz','.tar')) and size<140_000_000:
   archive(a);stats['archive_reviewed']+=1
  elif a.name.endswith(('.dtb.gz','.fdt.gz','.bin.gz')):
   with gzip.open(a) as f:searchbuf(f.read(6000000),str(a))
  else:fstats[str(a)]=size
 except OSError:stats['archive_errors']+=1
report={"scanned":dict(stats),"matching":results,"unique_trees":len(records),"known_trees":[[hex(k[0]),k[1],*v] for k,v in records.items()],"scoped_archives":[str(a) for a in sorted(set(archives))],"archives_not_expanded":dict(fstats),"roots":[str(p) for p in roots],"pruned_dirs":sorted(skip)}
(out/'v199-icc-provider-validation/source-search.json').write_text(json.dumps(report,indent=2))
print(dict(stats),'unique',len(records),'matches',results,'archives skipped',len(fstats))
