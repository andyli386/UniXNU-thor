from pathlib import Path
import difflib, subprocess, json
out=Path(__file__).resolve().parent
root=out.parent
v201=root/'v201-desktop-freeze/used-object-tree'
src=v201/'.cache/xnu-work/iokit/Kernel/MiniIOMobileFramebuffer.cpp'
before=src.read_text()
source=out/'MiniIOMobileFramebuffer.cpp'
text=source.read_text()
if 'const bool nativeCpuSample' not in text:
 a='\n\t}\n\tif (fThorObserveFrames) {\n\t\tgThorPresentWatchCall ='
 assert text.count(a)==1
 text=text.replace(a,'\n\t\tgThorPresentWatchCall =')
 a='if (fThorRetainedCadence) {\n\t\tfThorFrameReceiptQueue'
 assert text.count(a)==1
 text=text.replace(a,'if (fThorObserveFrames) {\n\t\tfThorFrameReceiptQueue')
 a='const bool cadenceReceipt = sampleFrame && fThorRetainedCadence && desktop && layers && !gpuFrame &&'
 assert text.count(a)==1
 text=text.replace(a,'// Software control: sample only recent input with the bounded async queue.\n\tconst bool nativeCpuSample = fThorObserveFrames && fThorNativeCpuCopy && layers == 1 && fThorFrameReceiptQueue;\n\tconst bool cadenceReceipt = sampleFrame && (fThorRetainedCadence || nativeCpuSample) && desktop && layers && !gpuFrame &&')
 source.write_text(text)
 name='iokit/Kernel/MiniIOMobileFramebuffer.cpp'
 (out/'0001-observe-native-presenter-independently.patch').write_text(''.join(difflib.unified_diff(before.splitlines(keepends=True),text.splitlines(keepends=True),'a/'+name,'b/'+name)))
# Derive compile flags from the real v201 compile receipt, with all artifacts
# in the checked-out snapshot instead of the original working object directory.
rec=next((v201/'build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT').glob('MiniIOMobileFramebuffer.cpo.json'))
db=json.loads(rec.read_text().strip().rstrip(','))
old=str(root/'v199-menu-display-cellular/build-tree')
args=[s.replace(old,str(v201)) for s in db['arguments']]
args[1:1]=['-iquote',str(src.parent)]
args[args.index(db['file'].replace(old,str(v201)))]=str(source)
args[args.index('-o')+1]=str(out/'MiniIOMobileFramebuffer.o')
for flag in ['-MF','-MJ','-MT','-MMD','-MD']:
 if flag in args:
  n=args.index(flag)
  del args[n:n + (2 if flag in ('-MF','-MJ','-MT') else 1)]
print('presenter compilation inputs normalized; real production target',args[-1],flush=True)
proc=subprocess.run(args,cwd=str(rec.parent),stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
(out/'clang.log').write_bytes(proc.stdout)
if proc.returncode: print(proc.stdout.decode(errors='replace')[-2000:]); raise SystemExit(proc.returncode)
print(subprocess.check_output(['file',str(out/'MiniIOMobileFramebuffer.o')],text=True),end='')
