import difflib
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

here = Path(__file__).resolve().parent
baseline = here.parent.parent / 'v201-metal-resource-wait/candidate'
staged = here.parent.parent / 'v203-display-120hz/runtime/PongMetalBridge.dylib'
source_name = 'NativeBridgeMetalFrontend.mm'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def replace_once(text, search, replacement):
    assert text.count(search) == 1, search
    return text.replace(search, replacement)

old = (baseline / source_name).read_text()
new=(here/source_name).read_text()
assert sha(here/source_name)=='299d3347eff469749886c71d2adca3639ef915d098e74b47dbf5c3fcdd21d06f'
(here / 'v203-to-v204-submission.patch').write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+source_name,'b/'+source_name)))
recipe=json.loads((baseline.parent/'commands.json').read_text())['candidate']
assert sha(baseline/'PongMetalBridge.dylib')==sha(staged)=='7d2006f963e9907778fbffe422797e7e99ba0a82c12340ae90f669f003ef489c'
def tool(*cmd):
 return subprocess.check_output(['xcrun',*map(str,cmd)],text=True).splitlines()
products={}
for variant,content in [('control',old),('candidate',new)]:
 dest=here/variant
 dest.mkdir(exist_ok=True)
 shutil.copy2(baseline/'PongSurfaceHandoff.h',dest/'PongSurfaceHandoff.h')
 path=dest/source_name
 path.write_text(content)
 compile=[v.replace(str(baseline),str(dest)) for v in recipe['compile']]
 link=[v.replace(str(baseline),str(dest)) for v in recipe['link']]
 (dest/'commands.json').write_text(json.dumps({'compile':compile,'link':link},indent=2)+'\n')
 subprocess.run(compile,check=True)
 subprocess.run(link,check=True)
 lib=dest/'PongMetalBridge.dylib'
 subprocess.run(['/usr/bin/codesign','--force','--sign','-','--pagesize','4096',lib],check=True)
 subprocess.run(['/usr/bin/codesign','--verify','--strict',lib],check=True)
 assert tool('lipo','-archs',lib)==['arm64']
 assert sorted(tool('nm','-gjU',lib))==sorted(tool('nm','-gjU',staged))
 assert tool('otool','-L',lib)[1:]==tool('otool','-L',staged)[1:]
 obj=dest/'PongMetalFrontend.o'
 if variant=='control':
  assert sha(obj)==sha(baseline/'PongMetalFrontend.o') and sha(lib)==sha(staged)
 products[variant]={'sha256':sha(lib),'uuid':tool('dwarfdump','--uuid',lib)[0].split()[1],'source_sha256':sha(path),'object_sha256':sha(obj),'bytes':lib.stat().st_size}
 print(variant,products[variant],flush=True)
(here/'products.json').write_text(json.dumps(products,indent=2)+'\n')
