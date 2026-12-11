from pathlib import Path
import difflib
import hashlib
import json
import shutil
import subprocess

out = Path(__file__).resolve().parent
base = out.parent / 'v167-frame-pipeline'
origin = base / 'device/drivers/PongAdreno'
target = out / 'smoke/drivers/PongAdreno'
shutil.copytree(origin, target, ignore=shutil.ignore_patterns('.git'), symlinks=True)
for sibling in ('PongPower', 'ArmDTPlatform'):
    (target.parent / sibling).symlink_to(origin.parent / sibling, target_is_directory=True)

def replace(body, old, new):
    assert body.count(old) == 1, old
    return body.replace(old, new)

def edit_submit(body):
    old = '''bool NativeAdrenoSubmit::rangeOutstanding(uint32_t first,uint32_t count) const
{
    for(const auto &job:jobs_)if(job.active && job.queue-first<count)return true;
    return false;
}'''
    new = '''bool NativeAdrenoSubmit::rangeOutstanding(uint32_t first,uint32_t count,uint32_t *oldest) const
{
    if(oldest)*oldest=0;
    bool found=false;
    for(const auto &job:jobs_) {
        if(!job.active || job.queue-first>=count)continue;
        if(!oldest)return true;
        if(!found || job.fence-*oldest>0x80000000u)*oldest=job.fence;
        found=true;
    }
    return found;
}'''
    return replace(body,old,new)

def edit_client(body):
    old = '''bool NativeAdrenoUserClient::ownRangeOutstanding() const
{
    return (scoped_ || used_) && submit_->rangeOutstanding(queue_base_,NativeAdrenoAbiMaxQueues);
}'''
    new = '''bool NativeAdrenoUserClient::ownRangeOutstanding(uint32_t *oldest) const
{
    if(scoped_ || used_)return submit_->rangeOutstanding(queue_base_,NativeAdrenoAbiMaxQueues,oldest);
    if(oldest)*oldest=0;
    return false;
}'''
    return replace(body,old,new)

def edit_publish(body):
    body=replace(body,'    unsigned drain_passes=0;\n','    unsigned drain_passes=0, drain_irq_recheck_skips=0;\n')
    body=replace(body,r'deferred=%u\n",',r'deferred=%u irq_recheck_skips=%u\n",')
    body=replace(body,'deferred_unwire?1u:0u);','deferred_unwire?1u:0u,drain_irq_recheck_skips);')
    old = '''                if(!status && !timing.unmapped_system && connection->core_->ownRangeOutstanding())
                    status=kIOReturnTimeout;
                if(status!=kIOReturnTimeout || g.clock.now_us(g.clock.cookie)-began>=500000)break;
                timing.unlock();
                if(g.clock.idle)g.clock.idle(g.clock.cookie);else IOSleep(1);
                timing.lock();'''
    new = '''                uint32_t pending=0;
                if(!status && !timing.unmapped_system && connection->core_->ownRangeOutstanding(
                    g.clock.idle_if_fence_pending?&pending:nullptr))status=kIOReturnTimeout;
                if(status!=kIOReturnTimeout || g.clock.now_us(g.clock.cookie)-began>=500000)break;
                timing.unlock();
                if(pending && g.clock.idle_if_fence_pending) {
                    // Close the completion-before-registration window. This
                    // check only governs sleep; the next locked pass retires.
                    if(!g.clock.idle_if_fence_pending(g.clock.cookie,pending))
                        ++timing.drain_irq_recheck_skips;
                } else if(g.clock.idle)g.clock.idle(g.clock.cookie);
                else IOSleep(1);
                timing.lock();'''
    return replace(body,old,new)

edits = {
    'NativeAdrenoPublish.cpp':edit_publish,
    'NativeAdrenoSubmit.cpp':edit_submit,
    'NativeAdrenoSubmit.h':lambda body:replace(body,
        '    bool rangeOutstanding(uint32_t first,uint32_t count) const;',
        '    /* If requested, snapshot the oldest in-range fence under the device gate. */\n'
        '    bool rangeOutstanding(uint32_t first,uint32_t count,uint32_t *oldest=nullptr) const;'),
    'NativeAdrenoUserClient.cpp':edit_client,
    'NativeAdrenoUserClient.h':lambda body:replace(body,'    bool ownRangeOutstanding() const;',
        '    bool ownRangeOutstanding(uint32_t *oldest=nullptr) const;'),
}
manifest = {'before': {}, 'after': {}}
def digest(data):
    return hashlib.sha256(data).hexdigest()

diff=[]
for name, edit in edits.items():
    relative = 'submit/' + name
    before = (origin / relative).read_text()
    after = edit(before)
    diff.extend(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                     'a/' + relative, 'b/' + relative))
    manifest['before'][relative] = digest(before.encode())
    manifest['after'][relative] = digest(after.encode())
file = out / 'gpu168-bofree-irq-recheck.patch'
file.write_text(''.join(diff))
manifest['patch'] = digest(file.read_bytes())
command = ['/usr/bin/git','apply','--whitespace=error']
subprocess.run([*command,'--check',str(file)],cwd=target,check=True)
subprocess.run([*command,str(file)],cwd=target,check=True)
for relative, expected in manifest['after'].items():
    assert digest((target / relative).read_bytes()) == expected
(out / 'source-hashes.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('PASS isolated v167 source patch and digests',flush=True)
