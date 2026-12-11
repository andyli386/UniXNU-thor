import subprocess,re,pathlib,sys
paths=['v222-unified/runtime/libpong-ui.dylib','v223-uicpu-build/'+(sys.argv[1] if len(sys.argv)>1 else 'control')+'/libpong-ui.dylib']
A,B=({b:int(a,16) for a,b in re.findall(r'^([0-9a-f]+) [tT] (.*)$',subprocess.check_output(['nm','-n',p],text=True),re.M)} for p in paths)
print("missing",set(A)-set(B));print("extra",set(B)-set(A))
diff=None
for k,v in A.items():
 if k not in B:continue
 d=B[k]-v
 if d!=diff:diff=d;print(hex(v),d,k[:100])
L,R=(set(subprocess.check_output(['strings','-a',p],text=True,errors='replace').splitlines()) for p in paths)
print('ref-only strings',sorted(k for k in L-R if len(k)>8 and any(c in k for c in ' :_') )[:50])
print('new-only strings',sorted(k for k in R-L if len(k)>8 and any(c in k for c in ' :_') )[:50])
