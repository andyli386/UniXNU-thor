#!/usr/bin/env python3
import difflib
import json
from pathlib import Path
import shutil
import subprocess

root = Path('/__THOR_ARCHIVE__/THOR_LEGACY')
old = root / 'thor-out/v158-metal-staging/bridge'
out = root / 'thor-out/v159-metal-staging'
headers = root / 'UniXNU-pong/drivers/PongMetal'
new = out / 'bridge'
new.mkdir(exist_ok=True)
source = 'NativeBridgeMetalFrontend.mm'
original = (old / source).read_text()
updated = original


def replace(old_text, new_text):
    global updated
    if updated.count(old_text) != 1:
        raise ValueError(f'Expected one exact source match for {old_text[:100]!r}')
    updated = updated.replace(old_text, new_text)


replace(
    'static bool (*gFrameTransport)(uint32_t,const void *,uint32_t);',
    '''static bool (*gFrameTransport)(uint32_t,const void *,uint32_t);
static bool (*gSwitcherTraceArmed)();
static std::atomic<uint64_t> gSwitcherTraceUntil{0};
static uint64_t nowUs();''',
)
replace(
    'static void frameRuntime(uint32_t event,uint64_t id,uint64_t a,uint64_t b){frameEvent(event,id,a,b);}',
    '''static bool switcherEvent(uint32_t event,const uint64_t (&fields)[12]) {
 if(!gFrameTransport)return false;
 NativeGpuTraceRecord record{};
 record.event=event;
 static_assert(sizeof(fields)==sizeof(record.value),"switcher event fields");
 memcpy(record.value,fields,sizeof(fields));
 return gFrameTransport(NativeGpuTraceMethod,&record,sizeof(record));
}
static void frameRuntime(uint32_t event,uint64_t id,uint64_t a,uint64_t b) {
 // The normal diagnostic hook has other callers. Only the command/batch link
 // accompanies a compositor capture, while the kernel independently gates it.
 if(event==45 && gSwitcherTraceArmed && nowUs()<gSwitcherTraceUntil.load(std::memory_order_relaxed)) {
  (void)switcherEvent(event,{id,a,b});
  return;
 }
 frameEvent(event,id,a,b);
}''',
)
replace(
    ''' // Transport only after all ownership calls and normal handler dispatch.
 for(size_t i=0;i<releaseSamples.count;++i) {''',
    ''' // Transport only after all ownership calls and normal handler dispatch.
 uint64_t stageUs[9]={};
 bool stageQueried=false,hasStages=false;
 for(size_t i=0;i<releaseSamples.count;++i) {''',
)
replace(
    '''  memcpy(record.value,fields,sizeof(fields));
  (void)gFrameTransport(NativeGpuTraceMethod,&record,sizeof(record));
 }
}
- (void)commit {''',
    '''  memcpy(record.value,fields,sizeof(fields));
  if(!gFrameTransport(NativeGpuTraceMethod,&record,sizeof(record)) || failed || entry.status)continue;
  if(!stageQueried) {
   stageQueried=true;
   uint64_t stages[12]={};
   hasStages=nmb_command_buffer_stage_summary(_handle,stages);
   if(hasStages) {
    const unsigned ends[]={1,2,3,4,5,6,8,9};
    const unsigned begins[]={0,1,2,3,4,5,7,8};
    for(size_t i=0;i<8;++i) {
     const uint64_t begin=stages[begins[i]],end=stages[ends[i]];
     stageUs[i]=begin && end>=begin?(end-begin)/1000:UINT64_MAX;
    }
    stageUs[8]=stages[11];
   }
  }
  if(hasStages) {
   const uint64_t stageFields[12]={entry.sid,traceNumber,entry.tick,stageUs[0],stageUs[1],
       stageUs[2],stageUs[3],stageUs[4],stageUs[5],stageUs[6],stageUs[7],stageUs[8]};
   (void)switcherEvent(65,stageFields);
  }
 }
}
- (void)commit {''',
)
replace(
    '''   if(writerBeginUs && !displayHandoffs.empty())submitUs=nowUs();
   if(nmb_command_buffer_commit(_handle))return;''',
    '''   if(writerBeginUs && !displayHandoffs.empty()) {
    if(gSwitcherTraceArmed && gSwitcherTraceArmed()) {
     // The E30 link precedes the Rust commit. The short process-local hint
     // limits E45 sends on async producer threads between accepted queries.
     gSwitcherTraceUntil.store(nowUs()+250000,std::memory_order_relaxed);
     if(!frameTraceOn()) {
      const uint64_t runtime=nmb_command_buffer_diagnostic_id(_handle);
      if(runtime)(void)switcherEvent(30,{traceNumber,runtime,1,
         static_cast<uint32_t>(self.status),encodedWork.passes,self.commitIndex,(uintptr_t)_handle});
     }
    }
    submitUs=nowUs();
   }
   if(nmb_command_buffer_commit(_handle))return;''',
)
replace(
    '''  if(library)gFrameTransport=(bool (*)(uint32_t,const void *,uint32_t))dlsym(library,"tu_darwin_frame_diagnostic");
  if(frameTraceOn()) {
   nmb_gpu_diagnostic_hook(frameRuntime);''',
    '''  if(library) {
   gFrameTransport=(bool (*)(uint32_t,const void *,uint32_t))dlsym(library,"tu_darwin_frame_diagnostic");
   if(producerTimingOn())gSwitcherTraceArmed=(bool (*)())dlsym(library,"tu_darwin_switcher_trace_armed");
  }
  if(frameTraceOn() || gSwitcherTraceArmed)nmb_gpu_diagnostic_hook(frameRuntime);
  if(frameTraceOn()) {''',
)
(new / source).write_text(updated)
shutil.copyfile(old / 'PongSurfaceHandoff.h', new / 'PongSurfaceHandoff.h')
(out / 'v159-frontend.patch').write_text(''.join(difflib.unified_diff(
    original.splitlines(keepends=True), updated.splitlines(keepends=True),
    'a/' + source, 'b/' + source,
)))
recipe = json.loads((old / 'build-command.json').read_text())
args = recipe['compile']
for i,arg in enumerate(args):
    if arg == str(old / source):
        args[i] = str(new / source)
    elif arg == str(old / 'PongMetalFrontend.o'):
        args[i] = str(new / 'PongMetalFrontend.o')
    elif arg.startswith('-I'):
        args[i] = '-I' + str(headers)
(out / 'frontend-compile-v159.json').write_text(json.dumps(args, indent=2) + '\n')
subprocess.run(args, check=True)
