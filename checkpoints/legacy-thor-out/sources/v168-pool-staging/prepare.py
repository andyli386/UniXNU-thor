import difflib
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

out = Path(__file__).resolve().parent
base = out.parent / "v167-frame-pipeline/device/drivers/PongAdreno"
stage = out / "smoke/drivers/PongAdreno"
rel = "submit/NativeAdrenoPublish.cpp"
before = (base / rel).read_text()

def change(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)

after = change(before, """static void reportRenderSpareRequest(bool consumed,IOReturn status)
{
    const auto thread=current_thread();
    const char *role="other";
#if PONG_GUEST_22H374
    char name[MAXTHREADNAMESIZE]={};
    thread_get_thread_name(thread,name);
    if(!strcmp(name,"metal2vulkan-room"))role="room";
#endif
    IOLog("PONG GPU PREWARM: 64 MiB %s pid=%d status=0x%x role=%s tid=%llu\\n",
        consumed?"consumed":"direct miss",proc_selfpid(),static_cast<unsigned>(status),
        role,static_cast<unsigned long long>(thread_tid(thread)));
}

static bool takeRenderSpare(NativeAdrenoSystemPages &pages)
{
    NativeAdrenoSystemPages *claimed=nullptr;
    for(auto &slot:g.prepared_spares) {
        claimed=__atomic_exchange_n(&slot,nullptr,__ATOMIC_ACQ_REL);
        if(claimed)break;
    }
    if(!claimed)return false;
""", """static bool isRenderSpareRoomThread()
{
#if PONG_GUEST_22H374
    char name[MAXTHREADNAMESIZE]={};
    thread_get_thread_name(current_thread(),name);
    return !strcmp(name,"metal2vulkan-room");
#else
    return false;
#endif
}

static void reportRenderSpareRequest(bool consumed,IOReturn status,bool room,bool reserved)
{
    IOLog("PONG GPU PREWARM: 64 MiB %s pid=%d status=0x%x role=%s tid=%llu reserved=%u\\n",
        consumed?"consumed":"direct miss",proc_selfpid(),static_cast<unsigned>(status),
        room?"room":"other",static_cast<unsigned long long>(thread_tid(current_thread())),
        reserved?1u:0u);
}

static bool takeRenderSpare(NativeAdrenoSystemPages &pages,bool room,bool &reserved)
{
    NativeAdrenoSystemPages *claimed=nullptr;
    // Refill publishes slot zero first. Keep it available to a demand
    // allocation when the background room thread empties the shared slots.
    // An exchange claims each shared slot exactly once across both roles.
    for(size_t index=1;index<sizeof(g.prepared_spares)/sizeof(g.prepared_spares[0]);++index) {
        claimed=__atomic_exchange_n(&g.prepared_spares[index],nullptr,__ATOMIC_ACQ_REL);
        if(claimed)break;
    }
    if(!claimed && room) {
        reserved=__atomic_load_n(&g.prepared_spares[0],__ATOMIC_ACQUIRE)!=nullptr;
        return false;
    }
    if(!claimed)
        claimed=__atomic_exchange_n(&g.prepared_spares[0],nullptr,__ATOMIC_ACQ_REL);
    if(!claimed)return false;
""")
after = change(after, """        reportRenderSpareRequest(true,kIOReturnSuccess);""",
                      """        reportRenderSpareRequest(true,kIOReturnSuccess,room,false);""")
after = change(after, """                const bool reused=eligible && takeRenderSpare(pages);""",
                      """                const bool room=eligible && isRenderSpareRoomThread();
                bool reserved=false;
                const bool reused=eligible && takeRenderSpare(pages,room,reserved);""")
after = change(after, """                        reportRenderSpareRequest(false,prepared);""",
                      """                        reportRenderSpareRequest(false,prepared,room,reserved);""")
after = change(after, """PONG GPU PREWARM: policy slots=%zu refill_delay_ms=%u\\n""",
                      """PONG GPU PREWARM V168: policy slots=%zu refill_delay_ms=%u demand_reserve=1\\n""")
patch = out / "gpu168-demand-spare.patch"
patch.write_text("".join(difflib.unified_diff(
    before.splitlines(keepends=True), after.splitlines(keepends=True),
    "a/" + rel, "b/" + rel)))
shutil.copytree(base, stage, symlinks=True, dirs_exist_ok=True)
assert (stage / rel).read_text() == before
with tempfile.TemporaryDirectory(dir=out) as directory:
    temp = Path(directory)
    (temp / rel).parent.mkdir(parents=True)
    shutil.copy2(base / rel, temp / rel)
    subprocess.run(["/usr/bin/git","apply","--check",str(patch)], cwd=temp, check=True)
    subprocess.run(["/usr/bin/git","apply",str(patch)], cwd=temp, check=True)
    shutil.copy2(temp / rel, stage / rel)
assert (stage / rel).read_text() == after
sha = lambda data: hashlib.sha256(data).hexdigest()
(out / "source-hashes.json").write_text(json.dumps({
    "before":{rel:sha(before.encode())}, "after":{rel:sha(after.encode())},
    "patch":sha(patch.read_bytes())}, indent=2)+"\n")
print("PASS exact v167 baseline and v168 patch application")
