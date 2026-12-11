"""Verify what the selected artifacts can correlate before arming any new role."""
from pathlib import Path
import hashlib,json,re,subprocess
p=Path(__file__).resolve().parent;out=p.parent
fb=(out/'v227-unified/build-tree/.cache/xnu-work/iokit/Kernel/MiniIOMobileFramebuffer.cpp').read_text()
gpu=(out/'v227-unified/device/drivers/PongAdreno/submit/NativeAdrenoPublish.cpp').read_text()
frontend=(out/'v227-metal-work/candidate/NativeBridgeMetalFrontend.mm').read_text()
old=(out/'v159-metal-staging/v159-frontend.patch').read_text()
stages=(out/'v159-metal-staging/translator/crates/metal2vulkan-runtime/src/stage_trace.rs').read_text()
assert 'gSwitcherTraceSealed = true;' in fb and 'gSwitcherTraceSealed = false;' not in fb
assert '950ull * NSEC_PER_MSEC' in fb and '8ull * NSEC_PER_SEC' in fb
assert '(phase != 1 && phase != 2)' in fb and 'now >= gSwitcherHardEnd' in fb
assert 'record.event=64;' in frontend and 'switcherEvent(65,' not in frontend and 'record.event=65' not in frontend
assert 'event == 65' in gpu and 'thor_switcher_gpu_event(event, proc_selfpid(), record->value)' in gpu
assert 'static const bool on=getenv("SHENG_GPU_TRACE")!=nullptr;' in frontend and 'if(!frameTraceOn())return;' in frontend[frontend.index('- (void)tracePhase:(uint32_t)phase {'):][:200]
assert 'switcherEvent(65,stageFields)' in old and 'begins[]={0,1,2,3,4,5,7,8}' in old and 'ends[]={1,2,3,4,5,6,8,9}' in old
assert '[1u16,3,4,5,6,8,9,12,13,14,15]' in stages and 'SubmitEnd = 9' in stages and 'PollArmed = 12' in stages
r=out/'v227-unified/runtime';chosen=json.loads((r/'final-inputs.json').read_text())['payloads']; result={}
for n in ['libvulkan_freedreno.dylib','PongMetalBridge.dylib']:
 h=hashlib.sha256((r/n).read_bytes()).hexdigest();assert h==chosen[n]['sha256'];result[n]=h
exports=subprocess.check_output(['nm','-gU',r/'libvulkan_freedreno.dylib'],text=True)
assert ' _tu_darwin_frame_diagnostic' in exports and ' _tu_darwin_switcher_trace_armed' not in exports
print(json.dumps({'runtime_sha256':result,'frontend_release_receipt':64,'frontend_selective_stage_event':False,
                  'turnip_selective_query_export':False,'kernel_singleton_report_seals':True,
                  'old_stage_intervals_include_submit_end_to_poll_armed':False,
                  'missing_join':'batch identity of PollArmed, role activation, presented surface, native fence set'},indent=2))
