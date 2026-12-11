from pathlib import Path
import json
import stat
import sys

out=Path(__file__).resolve().parent
old=out.parent/'v186-cellular'

def generate(source,destination,changes):
    data=(old/source).read_text()
    for previous,replacement in changes:
        if previous not in data: raise ValueError((source,previous))
        data=data.replace(previous,replacement)
    dest=out/destination
    dest.write_text(data)
    dest.chmod(stat.S_IMODE((old/source).stat().st_mode))

generate('build-kernel.sh','build-kernel.sh',[('v186-cellular','v187-cellular')])
generate('run-v186.sh','run-v187.sh',[('v186-kernel','v187-kernel'),('rebase-derived-v186','rebase-derived-v187'),('v185-cellular','v186-cellular'),('pack-v186.py','pack-v187.py'),('v186-patches/inputs.ready','v187-patches/inputs.ready')])
generate('pack-v186.py','pack-v187.py',[('v186','v187'),('v185','v186')])
generate('rebase-derived-v186.py','rebase-derived-v187.py',[('v185-cellular','v186-cellular')])
generate('rewind-xnu.py','rewind-xnu.py',[('(185, 184,','(186, 185, 184,')])
generate('v186-patches/apply-xnu.py','v187-patches/apply-xnu.py',[('v186','v187'),('v185','v186')])
generate('v186-patches/stage-component.py','v187-patches/stage-component.py',[('v186-patches','v187-patches')])
generate('verify-v186-kernel.py','verify-v187-kernel.py',[
    ('v186 did not build with the proven v185','v187 did not build with the proven v186'),
    ('185, 186):','185, 186, 187):'),
    ("latest_xnu = out / 'v186-patches/xnu.json'","latest_xnu = out / 'v187-patches/xnu.json'"),
    ('for v in (184,185,186))','for v in (184,185,186,187))'),
    ("extra_markers = (out / 'v186-patches/markers.txt')","extra_markers = (out / 'v187-patches/markers.txt').read_text().splitlines() + (out / 'v186-patches/markers.txt')"),
    ('Verified v186 linkage','Verified v187 linkage'),
])
generate('finish-package.py','finish-package.py',[
    ('v186','v187'),('v185','v186'),('range(170,187)','range(170,188)'),
    ("'version':186, 'reference_version':185","'version':187, 'reference_version':186"),
    ("runpy.run_path(str(out/'reviewed-code.py'), run_name='__main__')\nresult['reviewed_machine_code']=record(out/'reviewed-code.json')","result['baseline_source_inputs']=record(out.parent/'v186-cellular/release-v186.json')['source_inputs']"),
])
script=out/'device/scripts/build-xnu-ipados18.sh'
original=script.read_text()
last='if [ -s "$ROOT/../v186-patches/xnu.json" ]; then\n  python3 "$ROOT/../v186-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"\nfi'
assert original.count(last)==1 and 'v187-patches' not in original
script.write_text(original.replace(last,last+'\n'+last.replace('v186','v187')))
for name,content in [('linked-stages.json','[]\n'),('markers.txt',''),('linked-symbols.txt',''),('device.json','{}\n'),('source-commits.json','{}\n')]:
    path=out/'v187-patches'/name
    if not path.exists():path.write_text(content)
