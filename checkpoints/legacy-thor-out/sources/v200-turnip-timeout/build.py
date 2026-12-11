"""Rebuild one Turnip TU against the verified v188 link inputs, sequentially."""
import difflib, hashlib, json, os, shutil, subprocess, sys, struct
from pathlib import Path

here=Path(__file__).resolve().parent
base=here.parent
v162=base/'v162-gpu-minimal'
v188=base/'v188-candidate'
baseline=v188/'runtime/libvulkan_freedreno.dylib'
original=v162/'src/tu_knl_darwin.cc'
oldobj=original.with_suffix('.cc.o')
old=v162/'build-commands.json'
compile_recipe=json.loads(old.read_text())['compile']
link_recipe=json.loads((v188/'runtime-build/build-commands.json').read_text())['turnip-patched']
cwd=Path(link_recipe['cwd'])
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def run(c,cwd=cwd):
    subprocess.run(c,cwd=cwd,check=True)
def out(*args):
    return subprocess.check_output(['xcrun',*map(str,args)],text=True).splitlines()
def sections(p):
    data=p.read_bytes()
    magic,_,_,_,count,_,_,_=struct.unpack_from('<8I',data)
    assert magic==0xfeedfacf
    off=32;result={}
    for _ in range(count):
        typ,size=struct.unpack_from('<2I',data,off)
        if typ==0x19:
            n=struct.unpack_from('<I',data,off+64)[0]
            for i in range(n):
                k=off+72+80*i
                name,seg,_,length,at=struct.unpack_from('<16s16sQQI',data,k)
                kind=struct.unpack_from('<I',data,k+64)[0]&255
                result[(seg,name)]=hashlib.sha256(bytes(length) if kind in (1,12,18) else data[at:at+length]).hexdigest()
        off+=size
    return result
def save(p,x):p.write_text(json.dumps(x,indent=2)+'\n')
assert sha(baseline)=='a5ebbbafde5cc5e133fe21cac989dc804eb7f6f25b6ba014a1efda14fc4ba2dc'
assert sha(oldobj)=='b66a347b0e9b5536ef65724ca3cf1a9126c41c1b30777de184012dc4a295c293'
source=original.read_text()
before='''   NativeAdrenoAbiBoFree release = {.handle = handle};
   kern_return_t kr = dw_call(NativeAdrenoMethodBoFree, &release, sizeof(release), NULL, 0);
   if (kr == kIOReturnBusy)
'''
assert source.count(before)==1
patched=source.replace(before,before.replace('kr == kIOReturnBusy)','kr == kIOReturnBusy || kr == kIOReturnTimeout)'))
(here/'0001-retry-deferred-bofree-timeouts.patch').write_text(''.join(difflib.unified_diff(source.splitlines(True),patched.splitlines(True),'a/src/freedreno/vulkan/tu_knl_darwin.cc','b/src/freedreno/vulkan/tu_knl_darwin.cc')))
recipe={}; result={}
for tag,content in [('control',source),('candidate',patched)]:
    dest=here/tag;dest.mkdir(exist_ok=True)
    src=dest/original.name;src.write_text(content)
    shutil.copyfile(v162/'src/tu_frame_diagnostic.h', dest/'tu_frame_diagnostic.h')
    obj=dest/oldobj.name
    cmd=next(x.copy() for x in compile_recipe if str(original) in x)
    cmd[1:1]=['-fmacro-prefix-map='+str(src)+'='+str(original),'-fmacro-prefix-map='+str(dest/'tu_frame_diagnostic.h')+'='+str(v162/'src/tu_frame_diagnostic.h')]
    for flag, value in [('-c',src),('-o',obj),('-MQ',obj),('-MF',str(obj)+'.d')]:
        cmd[cmd.index(flag)+1]=str(value)
    product=dest/baseline.name
    link=link_recipe['link'].copy();assert link.count(str(oldobj))==1
    link[link.index(str(oldobj))]=str(obj);link[link.index('-o')+1]=str(product)
    recipe[tag]={'compile':cmd,'link':link,'cwd':str(cwd)}
    save(here/'commands.json',recipe)
    run(cmd)
    if tag=='control':
        assert sections(obj)==sections(oldobj),'control object section mismatch'
    run(link)
    run(['/usr/bin/codesign','--force','--sign','-','--pagesize','4096',str(product)])
    run(['/usr/bin/codesign','--verify','--strict',str(product)])
    assert out('lipo','-archs',product)==['arm64']
    assert out('otool','-D',product)[1:]==out('otool','-D',baseline)[1:]
    assert out('otool','-L',product)[1:]==out('otool','-L',baseline)[1:]
    assert sorted(out('nm','-gjU',product))==sorted(out('nm','-gjU',baseline))
    result[tag]={'sha256':sha(product),'file_bytes':product.stat().st_size,'object_sha256':sha(obj),'uuid':out('dwarfdump','--uuid',product)[0].split()[1],'signature_and_abi':'passed'}
    if tag=='control':
        assert sections(baseline)==sections(product),'control library section mismatch'
        result[tag]['byte_identical_to_embedded']=sha(product)==sha(baseline)
    save(here/'build.json',result)
    print(tag,result[tag],flush=True)
