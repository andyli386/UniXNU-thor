from pathlib import Path
import ctypes,struct,runpy,json,uuid,re,collections
import sys
root=Path(sys.argv[1])
com=runpy.run_path('v204-freeze-repair-final/verify-captured-trial.py');rows=com['records_for'](root)
rows.update({r['path']:r for group in json.loads((root/'manifest.json').read_text())['volumes']['Data'].values() if isinstance(group,list) for r in group if isinstance(r,dict) and r.get('sha256') and r.get('path')})
target=uuid.UUID(json.loads((root/'manifest.json').read_text())['volumes']['Data']['app_diagnostics_darwin_boot']).bytes
fn=ctypes.CDLL('/usr/lib/libcompression.dylib').compression_decode_buffer
fn.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.c_int]
fn.restype=ctypes.c_size_t
summary={}
terms=[b'pxpixelsizeareaiszero',b'pxcreatecontext',b'photolibraryd',b'photoserror',b'cplerror',b'com.apple.mobileslideshow',b'process:photos',b'photoanalysisd']
for path,row in rows.items():
 if not path.endswith('.tracev3'):continue
 raw=com['recovered'](root,row)
 if target not in raw[:224]:continue
 num,den=struct.unpack_from('<II',raw,16);scale=num/den/1e9
 pos=0;pids={};firs,last=1e10,0;ns=0;public=collections.Counter();pstat={};near=collections.Counter();examples=[];chunks=0
 while pos+16<=len(raw):
  tag,sub,n=struct.unpack_from('<IIQ',raw,pos);pos+=16
  data=raw[pos:pos+n];pos+=(n+7)&~7
  if len(data)!=n:break
  if tag==0x600b:
   _,off,proc_count,*_=struct.unpack_from('<8H',data);cur=24+off;pids={}
   for j in range(proc_count):
    _,_,_,_,a,b,pid,_,_,cnt,_=struct.unpack_from('<HHHHQIIIIII',data,cur);cur+=40+16*cnt
    nsubs,_=struct.unpack_from('<II',data,cur);cur+=8+((nsubs*6+7)&~7);pids[a,b]=pid
  if tag!=0x600d:continue
  chunks+=1
  if data.startswith(b'bv41'):
   expanded,packed=struct.unpack_from('<II',data,4);buf=ctypes.create_string_buffer(expanded);src=data[12:12+packed];assert fn(buf,expanded,src,packed,None,0x101)==expanded;clear=buf.raw
  elif data.startswith(b'bv4-'):
   exp,=struct.unpack_from('<I',data,4);clear=data[8:8+exp]
  else:raise Exception('bad compression')
  q=0
  while q+16<=len(clear):
   itag,isub,ilen=struct.unpack_from('<IIQ',clear,q);q+=16
   d=clear[q:q+ilen];q+=(ilen+7)&~7
   if itag!=0x6001:continue
   a,b=struct.unpack_from('<QI',d);upto,=struct.unpack_from('<H',d,16);t0,=struct.unpack_from('<Q',d,24);a0=32;end=min(len(d),16+upto);pid=pids.get((a,b))
   while a0+24<=end and d[a0]:
    at,lt,fl,fmt,tid,lo,hi,sz=struct.unpack_from('<BBHIQIHH',d,a0);a0+=24
    if a0+sz>end:break
    body=d[a0:a0+sz];a0+=sz
    for pad in range((-sz)&7):
     if a0<end and d[a0]==0:a0+=1
     else:break
    t=(t0+lo+(hi<<32))*scale;firs=min(firs,t);last=max(last,t);ns+=1
    if any(x in body.lower() for x in (b'sbhomescreenwindow',b'sbmainswitcherwindow',b'first frame',b'firstframe',b'scene-ready',b'scene ready',b'scene ready',b'app-launch',b'scene-update', b'homegesture', b'homescreen', b'appswitcher', b'sbfluid', b'sbswitcher', b'tospringboard', b'backgrounded', b'foreground to background')):
     strs=[x.decode("ascii","replace") for x in re.findall(rb"[\x20-\x7e]{4,}",body)]
     if strs or pid in (5,6,41,455,458):print(f"{t:.6f}\t{pid}\t{lt}\t{tid}\t{fmt:x}\t"+" | ".join(strs))
 print("TRACE",path,firs,last,ns,file=__import__('sys').stderr)
