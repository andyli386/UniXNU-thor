int main() {
  std::vector<NativeAdrenoPhysicalSpan> spans;
  constexpr size_t n=4600;
  for(size_t i=0;i<n;++i){auto pa=(1+(i*3571)%n)*4096u;spans.push_back({i*4096,pa,4096,pa+0x10000000});}
  spans[45].aperture=spans[17].aperture;spans[45].physical=spans[17].physical;
  unsigned tests=0;
  auto run=[&](const auto &s,size_t a,size_t b,int exp,bool idx,NativeAdrenoCacheOperation op,int status) {
    testCTR=uint64_t(exp)<<16;
    std::vector<Ev> expected;events.clear();uint64_t batches0=0,batches1=0;
    auto r0=base::maintainPhysicalRange(s.data(),s.size(),a*4096,b*4096,op,batches0,idx);
    expected.swap(events);
    auto r1=candidate::maintainPhysicalRange(s.data(),s.size(),a*4096,b*4096,op,batches1,idx);
    assert(r0==status && r1==r0 && batches1==batches0 && events==expected && !pinned);++tests;
    if(!r1 && idx){
      size_t pos=0;
      for(size_t j=a;j<b;){
        size_t last=std::min(b,j+64);
        assert(events[pos++]==Ev(3,0));assert(events[pos++]==Ev(5,0));
        while(j<last){for(size_t off=0;off<4096;off+=size_t(4)<<exp)assert(events[pos++]==Ev(op,s[j].aperture+off));++j;}
        assert(events[pos++]==Ev(5,0));assert(events[pos++]==Ev(4,0));
      }
      assert(pos==events.size() && batches1==(b-a+63)/64);
    }
  };
  for(auto op:{NativeAdrenoClean,NativeAdrenoCleanInvalidate,NativeAdrenoInvalidate})
    for(int exp:{0,3,4,5,6,10,11,15})for(bool idx:{false,true})
      for(auto bounds:{std::pair<size_t,size_t>(0,0),{0,1},{21,85},{17,88},{4599,4600}})
        run(spans,bounds.first,bounds.second,exp,idx,op,bounds.second>bounds.first && exp>10?-1:0);
  for(size_t n:{4500u,4600u})run(spans,0,n,4,true,NativeAdrenoCleanInvalidate,0);
  spans[65].aperture=0;skipPage=spans[65].physical>>12;
  run(spans,0,128,4,false,NativeAdrenoCleanInvalidate,0);
  failPage=skipPage;skipPage=0;run(spans,0,128,4,false,NativeAdrenoCleanInvalidate,-1);
  std::vector<NativeAdrenoPhysicalSpan> merged{{0,4096,70*4096,0x20000000},{70*4096,0x400000,70*4096,0x30000000}};
  run(merged,67,135,4,false,NativeAdrenoCleanInvalidate,0);
  std::vector<NativeAdrenoPhysicalSpan> high{{0,4096,4096,UINTPTR_MAX-4095}};
  events.clear();uint64_t q=0;testCTR=4u<<16;
  assert(!base::maintainPhysicalRange(high.data(),1,0,4096,NativeAdrenoCleanInvalidate,q,true));
  auto old=events;assert(old.size()==4 && q==1);events.clear();q=0;
  assert(!candidate::maintainPhysicalRange(high.data(),1,0,4096,NativeAdrenoCleanInvalidate,q,true));
  assert(events==old && q==1);++tests;
  auto alternate=[&](auto fn){
    events.clear();q=0;ctrReads=0;varyCTR=true;
    assert(!fn(spans.data(),spans.size(),0,193*4096,NativeAdrenoCleanInvalidate,q,true));
    varyCTR=false;assert(ctrReads==4 && q==4);return events;
  };
  const auto a=alternate(base::maintainPhysicalRange);
  assert(a==alternate(candidate::maintainPhysicalRange));++tests;
  printf("%u exact old/new event and status comparisons passed; indexed ranges also matched a page/line/DSB oracle.\n",tests);
}
