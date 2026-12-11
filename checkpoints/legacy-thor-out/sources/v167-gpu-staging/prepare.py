import difflib
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

out = Path(__file__).resolve().parent
base = out.parent / 'v166-frame-sync'
source = base / 'device/drivers/PongAdreno'
target = out / 'smoke/drivers/PongAdreno'
shutil.copytree(source, target, ignore=shutil.ignore_patterns('.git'), symlinks=True)
for sibling in ('PongPower', 'ArmDTPlatform'):
    (target.parent / sibling).symlink_to(source.parent / sibling, target_is_directory=True)

def replace(body, old, new):
    assert body.count(old) == 1, old
    return body.replace(old, new)

def edit_cpp(body):
    body = replace(body, '    vm_=vm;ring_=ring;attached_=true;stats_={};current_context_=UINT32_MAX;\n',
                   '    vm_=vm;ring_=ring;attached_=true;stats_={};current_context_=UINT32_MAX;\n'
                   '    retire_sweep_reads_=retire_sweep_slots_=0;\n')
    body = replace(body, '        IOLog("[gpu acquire] handoffs=%u duplicate-retirements-skipped=%u\\n",native_adreno_acquire_batches[0],native_adreno_acquire_batches[1]);\n',
                   '        IOLog("[gpu acquire] handoffs=%u duplicate-retirements-skipped=%u\\n",native_adreno_acquire_batches[0],native_adreno_acquire_batches[1]);\n'
                   '        IOLog("PONG GPU SWEEP V167: fence_reads=%llu active_slots=%llu\\n",\n'
                   '            static_cast<unsigned long long>(retire_sweep_reads_),\n'
                   '            static_cast<unsigned long long>(retire_sweep_slots_));\n')
    old = """    for(auto &job:jobs_) {
        if(!job.active)continue;
        // The acquire cache is keyed by the CP-completed value. Advance
        // the ring's validated completion on every successful sweep, even
        // when no client has issued a direct wait since the last acquire.
        const NativeAdrenoRingFence state=ring_->wait(job.fence,nullptr,0,nullptr);
        if(state==NativeAdrenoRingFencePoisoned)return poison();
        if(state!=NativeAdrenoRingFenceComplete)continue;
        const IOReturn status=release(job,"sweep");
"""
    new = """    uint32_t oldest=0;
    size_t active=0;
    for(const auto &job:jobs_) {
        if(!job.active || !job.fence)continue;
        ++active;
        if(!oldest || job.fence<oldest)oldest=job.fence;
    }
    if(!oldest)return kIOReturnSuccess;

    // A single CP timestamp read covers every earlier fence on this ring.
    // Keep that watermark fixed while releasing jobs and performing cache
    // acquire. New completions need their own authoritative observation.
    uint32_t completed=0;
    const auto state=ring_->wait(oldest,nullptr,0,&completed);
    ++retire_sweep_reads_;
    retire_sweep_slots_+=active;
    if(state==NativeAdrenoRingFencePoisoned)return poison();
    if(state!=NativeAdrenoRingFenceComplete)return kIOReturnSuccess;
    for(auto &job:jobs_) {
        if(!job.active || !job.fence || job.fence>completed)continue;
        const IOReturn status=release(job,"sweep");
"""
    return replace(body, old, new)

def edit_header(body):
    body = replace(body, '    uint64_t admission_yields_=0;\n',
                   '    uint64_t admission_yields_=0;\n    uint64_t retire_sweep_reads_=0,retire_sweep_slots_=0;\n')
    return replace(body, '''    /* Retires (without waiting) every job whose fence the CP has already passed, so completed work never pins buffers or
     * job slots just because nobody called wait(). */''', '''    /* Retires jobs up to one observed CP timestamp without sleeping. Jobs
     * completing during the sweep remain pinned until the next observation. */''')

patch = ''
manifest = {'before': {}, 'after': {}}
def digest(data):
    return hashlib.sha256(data).hexdigest()
for name, edit in (('NativeAdrenoSubmit.cpp', edit_cpp), ('NativeAdrenoSubmit.h', edit_header)):
    relative = 'submit/' + name
    before = (source / relative).read_text()
    after = edit(before)
    patch += ''.join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                          'a/' + relative, 'b/' + relative))
    manifest['before'][relative] = digest(before.encode())
    manifest['after'][relative] = digest(after.encode())
file = out / 'gpu167-fence-snapshot.patch'
file.write_text(patch)
manifest['patch'] = digest(file.read_bytes())
subprocess.run(['/usr/bin/git','apply','--check','--whitespace=error',str(file)],cwd=target,check=True)
subprocess.run(['/usr/bin/git','apply','--whitespace=error',str(file)],cwd=target,check=True)
for relative, expected in manifest['after'].items():
    assert digest((target / relative).read_bytes()) == expected
(out / 'source-hashes.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('Patch applied to isolated v166 source.')
