"""Rebuild v211 source and the WAIT_ANY fix with identical SDK and link inputs."""
import difflib
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

root = Path(__file__).resolve().parent
out = root.parent
baseline = out / 'v200-turnip-timeout/candidate'
recipe = json.loads((baseline.parent / 'commands.json').read_text())['candidate']
library_name = 'libvulkan_freedreno.dylib'
source_name = 'tu_knl_darwin.cc'
sdk = subprocess.check_output(['xcrun','--sdk','iphoneos','--show-sdk-path'],text=True).strip()
source = (baseline / source_name).read_text()
expected = out / 'v211-cpu-demand/runtime' / library_name
before = '''            if (darwin_sync_wait(device, s, 0) == VK_SUCCESS ||
                (s->state == DARWIN_SYNC_FENCE &&
                 dw_wait_fence_locked_free(device, s->fence, 0) == VK_SUCCESS))
               return VK_SUCCESS;'''
after = '''            VkResult result = darwin_sync_wait(device, s, 0);
            if (result != VK_TIMEOUT)
               return result;'''
assert source.count(before) == 1
candidate = source.replace(before, after)
rel = 'src/freedreno/vulkan/' + source_name
patch = difflib.unified_diff(source.splitlines(True), candidate.splitlines(True), 'a/'+rel, 'b/'+rel)
(root / '0001-propagate-wait-any-errors.patch').write_text(''.join(patch))

def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def listing(*args):
    return subprocess.check_output(['xcrun', *map(str, args)], text=True).splitlines()

def compile_and_link(folder, content):
    dest = root / folder
    dest.mkdir(exist_ok=True)
    (dest / source_name).write_text(content)
    shutil.copyfile(baseline/'tu_frame_diagnostic.h', dest/'tu_frame_diagnostic.h')
    for stage in ('compile','link'):
        cmd = [part.replace(str(baseline) + '/', str(dest) + '/') for part in recipe[stage]]
        cmd[cmd.index('-isysroot')+1] = sdk
        subprocess.run(cmd, cwd=recipe['cwd'], check=True)
    lib = dest / library_name
    subprocess.run(['codesign','--force','--sign','-','--pagesize','4096',lib], check=True)
    subprocess.run(['codesign','--verify','--strict',lib], check=True)
    assert listing('lipo','-archs',lib) == ['arm64']
    assert listing('otool','-D',lib)[1:] == listing('otool','-D',expected)[1:]
    def dependencies(p):
        return [line.partition(', current version')[0] for line in listing('otool','-L',p)[1:]]
    assert dependencies(lib) == dependencies(expected)
    assert sorted(listing('nm','-gju',lib)) == sorted(listing('nm','-gju',expected))
    platform = ' '.join(' '.join(listing('vtool','-show-build',lib)[1:]).split())
    assert 'platform IOS minos 18.0' in platform, platform
    assert sorted(listing('nm','-gjU',lib)) == sorted(listing('nm','-gjU',expected))
    return {'library':lib.name,'sha256':digest(lib),
            'uuid':listing('dwarfdump','--uuid',lib)[0].split()[1], 'bytes':lib.stat().st_size,
            'source_sha256':digest(dest/source_name)}

assert digest(expected) == digest(baseline/library_name) == '777a99d6a9619629147ce96ef2aec6985c81a53427cf7fdbcc07179c0d07a9de'
control = compile_and_link('control',source)
assert control['source_sha256'] == digest(baseline/source_name)
new = compile_and_link('candidate',candidate)
assert new['sha256'] != control['sha256']
report = {'control':control,'candidate':new,'source_identical_control':True,'control_matches_v211_bytes':control['sha256'] == digest(expected),'deployed_sha256':digest(expected),'sdk':sdk,'abi_and_signature_verified':True}
(root/'build.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
