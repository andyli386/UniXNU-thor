from pathlib import Path
import shutil
import stat
import sys

out = Path(__file__).resolve().parent
old = out.parent/'v185-cellular'

def generate(source, dest, substitutions):
    data = (old/source).read_text()
    for before, after in substitutions.items():
        if before not in data:
            raise ValueError(f'{source}: {before}')
        data = data.replace(before, after)
    file = out/dest
    file.write_text(data)
    file.chmod(stat.S_IMODE((old/source).stat().st_mode))

generate('build-kernel.sh','build-kernel.sh',{'v185-cellular':'v186-cellular'})
generate('run-v185.sh','run-v186.sh',{'v185-kernel':'v186-kernel','rebase-derived-v185':'rebase-derived-v186','v184-cellular':'v185-cellular','pack-v185.py':'pack-v186.py','test -f "$out/isolation.ready"':'test -f "$out/isolation.ready"\ntest -f "$out/v186-patches/inputs.ready"'})
generate('pack-v185.py','pack-v186.py',{'v185':'v186','v184':'v185'})
generate('rebase-derived-v185.py','rebase-derived-v186.py',{'v184-cellular':'v185-cellular'})
generate('rewind-xnu.py','rewind-xnu.py',{'(184, 183,':'(185, 184, 183,'})
generate('v185-patches/apply-xnu.py','v186-patches/apply-xnu.py',{'v185':'v186','v184':'v185'})
generate('v185-patches/stage-component.py','v186-patches/stage-component.py',{'v185-patches':'v186-patches'})
generate('verify-v185-kernel.py','verify-v186-kernel.py',{
    "'v185 did not build with the proven v184 settings and exact source refs'":"'v186 did not build with the proven v185 settings and exact source refs'",
    '183, 184, 185):':'183, 184, 185, 186):',
    "latest_xnu = out / 'v185-patches/xnu.json'":"latest_xnu = out / 'v186-patches/xnu.json'",
    'for version in (184, 185):':'for version in (184, 185, 186):',
    "has_chunk_store(reference / bo_object)":"has_chunk_store(reference.parent / 'v184-cellular' / bo_object)",
    "old_settings = (reference / 'runtime/libpong-settings-v180.dylib').read_bytes()":"old_settings = (reference.parent / 'v184-cellular/runtime/libpong-settings-v180.dylib').read_bytes()",
    'for v in (184,185))':'for v in (184,185,186))',
    "extra_markers = (out / 'v185-patches/markers.txt')":"extra_markers = (out / 'v186-patches/markers.txt').read_text().splitlines() + (out / 'v185-patches/markers.txt')",
    'Verified v185 linkage':'Verified v186 linkage',
})
script = out/'device/scripts/build-xnu-ipados18.sh'
text = script.read_text()
stage = 'if [ -s "$ROOT/../v185-patches/xnu.json" ]; then\n  python3 "$ROOT/../v185-patches/apply-xnu.py" "$ROOT/.cache/xnu-work"\nfi'
assert text.count(stage) == 1 and 'v186-patches' not in text
script.write_text(text.replace(stage,stage+'\n'+stage.replace('v185','v186')))
print('Prepared v186 source replay, build, and verified FAT packaging entry points.')
