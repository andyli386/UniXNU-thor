from pathlib import Path
p=Path(__file__).resolve().parent
s=(p.parent.parent/'v216-map-receipt-work/test.py').read_text().replace('BoMapPhases','BoVmPhases').replace('BoVmPhases::read()','BoVmPhases::read(BoVmPhases::Map)').replace('before.finish(', 'before.finish(BoVmPhases::Map,').replace('mapPhaseValid','phaseValid').replace('mapPhases','phases').replace('b.phases.finish(', 'b.phases.finish(BoVmPhases::Map,').replace('.preflight','.lastPhase')
s=s.replace("assert part.index('BoVmPhases::read(BoVmPhases::Map)')", "assert 'timing.largeFree=method==NativeAdrenoMethodBoFree && timing.bytes>=16u*1024u*1024u' in part\nassert part.index('BoVmPhases::read(operation)')")
s=s.replace(' gBoTiming=false;', r'''
 {
  BoTiming first(NativeAdrenoMethodBoFree);first.largeFree=true;first.report(7);
  assert(logs.back().find("vm_unmap_unavailable=1")!=std::string::npos);
  assert(logs.back().find("tables_us=")==std::string::npos);
  BoTiming small(NativeAdrenoMethodBoFree);small.report(0);
  assert(logs.back().find("vm_")==std::string::npos);
  IOLockLock(&gate);
  auto& r=native_adreno_vm_phase_us[1];
  auto update=[&](unsigned count,uint64_t amount,uint64_t x) {
    r[0]+=count;r[7]+=amount;r[1]+=x;r[2]+=2*x;r[3]+=3*x;r[4]+=4*x;r[5]+=5*x;
  };
  for(unsigned k=0;k<8;k++) {
   auto f=BoVmPhases::read(BoVmPhases::Unmap);
   if(k==0){add(extent,1234);assert(!f.finish(BoVmPhases::Unmap,0,extent));}
   if(k==1){update(2,extent,1);assert(!f.finish(BoVmPhases::Unmap,0,extent));}
   if(k==2){update(1,extent-4096,2);assert(!f.finish(BoVmPhases::Unmap,0,extent));}
   if(k==3){update(1,extent,3);assert(!f.finish(BoVmPhases::Unmap,7,extent));}
   if(k==4){update(1,extent,0);assert(f.finish(BoVmPhases::Unmap,0,extent));assert(f.total==0);}
   if(k==5){update(1,extent,4);r[3]=0;assert(!f.finish(BoVmPhases::Unmap,0,extent));}
   if(k==6){update(1,extent,7);assert(f.finish(BoVmPhases::Unmap,0,extent));assert(f.total==105&&f.handoff==14&&f.tables==21&&f.lastPhase==35);}
   if(k==7){update(1,extent,0);r[1]=0;assert(!f.finish(BoVmPhases::Unmap,0,extent));}
  }
  IOLockUnlock(&gate);
  const auto count=logs.size();std::vector<std::thread> frees;
  for(unsigned k=0;k<8;k++)frees.emplace_back([k,&update]{
   for(unsigned i=0;i<16;i++){
    unsigned x=k*16+i+1;
    BoTiming f(NativeAdrenoMethodBoFree);f.bytes=extent;f.largeFree=true;
    f.lock();f.phases=BoVmPhases::read(BoVmPhases::Unmap);update(1,extent,x);
    f.phaseValid=f.phases.finish(BoVmPhases::Unmap,0,extent);f.unlock();
    assert(f.phaseValid&&f.phases.total==15*x&&f.phases.handoff==2*x&&f.phases.tables==3*x&&f.phases.lastPhase==5*x);
    tick.fetch_add(5000);f.report(0);
   }
  });
  for(auto& t:frees)t.join();
  assert(logs.size()==count+24);
  unsigned found=0;
  for(auto i=count;i<logs.size();i++){
   const char* detail=strstr(logs[i].c_str()," vm_us=");if(!detail)continue;
   unsigned long long vm=0,a=0,t=0,r=0;
   assert(sscanf(detail," vm_us=%llu acquire_us=%llu tables_us=%llu retire_us=%llu",&vm,&a,&t,&r)==4);
   assert(vm==5*t&&3*r==vm&&15*a==2*vm);found++;
  }
  assert(found==12);
 }
 gBoTiming=false;''')
s=s.replace('previous surrounding maps, small map, logging off, concurrent attribution and existing log quotas','previous surrounding maps, small map/free, logging off, concurrent map/free attribution, distinct rows, unchanged pair-of-log quotas, VM total, cache acquire, SMMU tables, retire')
(p/'test.py').write_text(s)
