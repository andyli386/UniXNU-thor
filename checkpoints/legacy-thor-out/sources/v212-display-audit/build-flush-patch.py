from pathlib import Path
import hashlib,difflib
p=Path(__file__).resolve().parent
src=p.parent/'v206-metal-analysis/candidate/NativeBridgeMetalFrontend.mm'
s=src.read_text()
begin=s.index(' // Several exact kernel replies')
end=s.index('\n}\n// Publish only the active command',begin)
old=s[begin:end]
split=old.index(' for(const auto &range:ranges) {')
middle=old[old.index(' HostRanges confirmed='):split]
new=""" // The kernel returns page-aligned exact import extents for this phase.
 // Flush every uncovered byte, including a gap between two such extents.
"""+middle+""" size_t nextConfirmed=0;
 auto flush=[&](uintptr_t address,size_t bytes) {
  const uint64_t began=nowUs();
  sys_dcache_flush(reinterpret_cast<void *>(address),bytes);
  gSurfaceFlushBytes+=bytes;gTimeSurfaceFlush.add(began);
 };
 for(const auto &range:ranges) {
  uintptr_t cursor=range.first;
  const uintptr_t end=cursor+range.second;
  while(nextConfirmed<confirmed.size()) {
   const auto &covered=confirmed[nextConfirmed];
   const uintptr_t coveredEnd=covered.first+covered.second;
   if(coveredEnd<=cursor){++nextConfirmed;continue;}
   if(covered.first>=end)break;
   if(cursor<covered.first)flush(cursor,covered.first-cursor);
   if(coveredEnd>=end){cursor=end;break;}
   cursor=coveredEnd;
   ++nextConfirmed;
  }
  if(cursor<end)flush(cursor,end-cursor);
 }"""
changed=s[:begin]+new+s[end:]
rel='drivers/PongMetal/NativeBridgeMetalFrontend.mm'
patch=''.join(difflib.unified_diff(s.splitlines(True),changed.splitlines(True),'a/'+rel,'b/'+rel))
(p/'0002-flush-only-uncovered-phase-ranges.patch').write_text(patch)
(p/'NativeBridgeMetalFrontend.mm').write_text(changed)
start=s.index('static void flushSurfaces(')
(p/'flush-body.inc').write_text(changed[start:changed.index('\n}\n// Publish only',start)+3])
print('source',hashlib.sha256(src.read_bytes()).hexdigest(),'patch',hashlib.sha256(patch.encode()).hexdigest())
