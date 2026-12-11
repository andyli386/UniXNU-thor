static void flushSurfaces(NSMutableSet *surfaces,const HostRanges &kernelSynced) {
 if(!surfaces.count)return;
 std::vector<std::pair<uintptr_t,size_t>> ranges;
 ranges.reserve(surfaces.count);
 for(NBTexture *texture in surfaces)if(texture.surface)
  ranges.emplace_back(reinterpret_cast<uintptr_t>(IOSurfaceGetBaseAddress(texture.surface)),IOSurfaceGetAllocSize(texture.surface));
 std::sort(ranges.begin(),ranges.end());
 const auto last=std::unique(ranges.begin(),ranges.end());
 gSurfaceFlushDuplicates+=(uint64_t)(ranges.end()-last);
 // Views can describe overlapping subranges of the same live mapping.
 // Merge only covered virtual ranges inside this one maintenance phase;
 // aliases at different VAs and subsequent commands still get maintenance.
 // This removes repeated large cache walks without skipping coherency.
 size_t merged=0;
 for(auto it=ranges.begin();it!=last;++it) {
  if(!it->first || !it->second || it->second>UINTPTR_MAX-it->first)continue;
  if(merged) {
   auto &previous=ranges[merged-1];const uintptr_t end=previous.first+previous.second;
   if(it->first<=end){previous.second=std::max(end,it->first+it->second)-previous.first;continue;}
  }
  ranges[merged++]=*it;
 }
 ranges.resize(merged);
 // The kernel returns page-aligned exact import extents for this phase.
 // Flush every uncovered byte, including a gap between two such extents.
 HostRanges confirmed=kernelSynced;
 std::sort(confirmed.begin(),confirmed.end());
 size_t count=0;
 for(const auto &range:confirmed) {
  if(!range.first || !range.second || range.second>UINT64_MAX-range.first)continue;
  if(count) {
   auto &previous=confirmed[count-1];
   const uint64_t end=previous.first+previous.second;
   if(range.first<=end){previous.second=std::max(end,range.first+range.second)-previous.first;continue;}
  }
  confirmed[count++]=range;
 }
 confirmed.resize(count);
 size_t nextConfirmed=0;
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
 }
}
