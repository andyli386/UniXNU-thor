"""Correlate same-boot, same-fence CP samples and zero-time wait entries without identifying unspecified user callers."""
import collections,hashlib,json,re
from pathlib import Path
w=Path(__file__).resolve().parent
o=w.parent
cap=sorted(o.glob('recovery-v226-history-*'))[-1]
boot=json.loads((w/'capture-v226.json').read_text())['boot']
lines=(cap/f'v226-{boot}'/'timeline.tsv').read_text().splitlines()
by=collections.defaultdict(dict)
def ints(text):return {k:int(v) for k,v in re.findall(r'(\w+)=(\d+)(?=\s|$)',text)}
for line in lines:
    if (m:=re.search(r'(\[gpu slow\]|\[gpu retire detail\]|PONG GPU WAIT V167):? (.+)',line)):
        fields=ints(m[2])
        by[fields['fence']][m[1]]=fields
output=[]
for fence,rec in sorted(by.items()):
    W=rec.get('PONG GPU WAIT V167'); C=rec.get('[gpu retire detail]'); S=rec.get('[gpu slow]')
    if not (W and C and S) or W['request_ns']!=0 or W['pid']!=41 or not S['stamps']:continue
    cpu=W['first_poll_us'];cp=C['cp_end_us']
    row=dict(fence=fence, hw_us=S['gpu_us'], cp_to_first_poll_us=cpu-cp, submit_to_first_poll_us=cpu-W['submit_us'], cp_to_irq_candidate_us=C['first_irq_us']-cp if C['first_irq_us'] else None, zero_wait_call_us=W['return_us']-W['entry_us'])
    output.append(row)
assert [v['fence'] for v in output]==[3632,5616,5627,5726]
refs={'frontend':o/'v226-gpu-work/candidate/NativeBridgeMetalFrontend.mm','runtime':o/'v223-render-work/translator/crates/metal2vulkan-runtime/src/command_buffer/completion.rs','qos':o/'v223-render-work/translator/crates/metal2vulkan-runtime/src/exit_guard.rs','backend':o/'v212-turnip-waitany/candidate/tu_knl_darwin.cc','timeline':o/'v159-turnip-staging/mesa-prepared/src/vulkan/runtime/vk_sync_timeline.c'}
print(json.dumps(dict(boot=boot,source_sha256={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in refs.items()},samples=output,callsite_attribution=None),indent=2))
