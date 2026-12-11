import pathlib,struct
s=pathlib.Path('thor-out/v187-ramoops-staging')
syms={}
for l in (s/'v186.kernel.symbols').read_text().splitlines():
 a=l.split()
 if len(a)==3:
  try: syms[a[2]]=int(a[0],16)
  except ValueError: pass
def image(p):
 b=p.read_bytes();pos=32
 segs=[]
 for _ in range(struct.unpack_from('<I',b,16)[0]):
  c,z=struct.unpack_from('<II',b,pos)
  if c==0x19:
   name,va,vs,off,fs=struct.unpack_from('<16s4Q',b,pos+8)
   segs.append((va,fs,off,name.strip(b'\0')))
  pos+=z
 def code(va,n):
  off=next(off+va-start for start,fs,off,_ in segs if start<=va and va+n<=start+fs)
  return b[off:off+n]
 return code
kernel=pathlib.Path('thor-out/v186-cellular/kernel')
linked=image(kernel/'mach.development.pong'); packaged=image(kernel/'kernel-ipados18-thor.macho')
def func(name):
 v=syms[name]; n=min({a-v for a in syms.values() if v<a<v+65536}); orig=linked(v,n);assert orig==packaged(v,n), name
 return v,orig
for namet,targets in (('_arm_init',('_arm_vm_init','_pong_ramoops_console_init','_serial_init')),('_pong_ramoops_console_init',('_ml_io_map_wcomb','_CleanPoC_DcacheRegion_Force')),('_ml_io_map_wcomb',('_io_map',))):
 va,b=func(namet);print(f'{namet} 0x{va:x}, {len(b)} identical bytes in linked/packaged kernels')
 seen={}
 for i in range(0,len(b)-3,4):
  w=struct.unpack_from('<I',b,i)[0]
  if w>>26 not in (0b000101,0b100101): continue
  imm=w&0x03ffffff
  if imm&0x02000000:imm-=0x04000000
  dst=va+i+4*imm
  for name in targets:
   if syms[name]==dst:print(f'  0x{va+i:x} {w:08x}  {name}');seen[name]=True
 for name in targets:
  assert seen.get(name),name
