#include <cassert>
#include <cstdint>
#include <cstddef>
#include <cstring>
#include <vector>
#include <iterator>
using kern_return_t=int;
struct ReleaseSample {
    uint64_t beginUs,endUs,tick;
    uint32_t sid;
    kern_return_t status;
};
struct ReleaseSamples {
    ReleaseSample samples[8];
    size_t count=0;
};
struct NativeGpuTraceRecord {
    uint64_t sequence,us;
    uint32_t event,pid;
    uint64_t value[12];
};

constexpr uint32_t NativeGpuTraceMethod=0x7102;
static_assert(sizeof(NativeGpuTraceRecord)==120);
bool ok=true; std::vector<NativeGpuTraceRecord> sent;
bool gFrameTransport(uint32_t method,const void *p,uint32_t n) {
 assert(method==0x7102 && n==120); if(!ok)return false;
 sent.push_back(*static_cast<const NativeGpuTraceRecord *>(p));return true;
}
void accept(ReleaseSample entry,ReleaseSamples *accepted,bool failed) {
 NativeGpuTraceRecord record{};record.event=64;
  if(gFrameTransport(NativeGpuTraceMethod,&record,sizeof(record)) && accepted && !failed && !entry.status)
   accepted->samples[accepted->count++]=entry;
}
struct Cmd { uint64_t traceNumber=3913; };
void report(const ReleaseSamples &accepted,uint64_t (&stages)[12]) {
 Cmd cmd;auto commandBuffer=&cmd;
   auto elapsed=[&](unsigned end,unsigned begin)->long long {
    return stages[begin] && stages[end]>=stages[begin]?static_cast<long long>((stages[end]-stages[begin])/1000):-1;
   };
   // E64 already reported these releases. Reuse the existing rate-limited
   // stage lookup after writer release and handler dispatch.
   for(size_t i=0;i<accepted.count;++i) {
    const auto &entry=accepted.samples[i];
    NativeGpuTraceRecord record{};
    record.event=65;
    const uint64_t fields[]={entry.sid,commandBuffer->traceNumber,entry.tick,
     uint64_t(elapsed(1,0)),uint64_t(elapsed(2,1)),uint64_t(elapsed(3,2)),uint64_t(elapsed(4,3)),
     uint64_t(elapsed(5,4)),uint64_t(elapsed(6,5)),uint64_t(elapsed(8,7)),uint64_t(elapsed(9,8)),stages[11]};
    static_assert(sizeof(fields)==sizeof(record.value),"producer stage fields");
    memcpy(record.value,fields,sizeof(fields));
    (void)gFrameTransport(NativeGpuTraceMethod,&record,sizeof(record));
   }

}
int main() {
 ReleaseSamples set; ReleaseSample a={1,2,333,109,0}, b={1,2,444,108,0};
 accept(a,nullptr,false);assert(set.count==0);
 ok=false;accept(a,&set,false);assert(set.count==0);
 ok=true;accept(a,&set,true);assert(set.count==0);
 a.status=5;accept(a,&set,false);assert(set.count==0);a.status=0;
 accept(a,&set,false);accept(b,&set,false);assert(set.count==2);
 uint64_t st[12]={1000,3000,6000,10000,15000,21000,28000,40000,49000,59000,0,15};
 sent.clear();report(set,st);assert(sent.size()==2 && sent[0].event==65 && sent[1].event==65);
 uint64_t v[]={109,3913,333,2,3,4,5,6,7,9,10,15};assert(!memcmp(v,sent[0].value,sizeof(v)));
 assert(sent[1].value[0]==108 && sent[1].value[2]==444);
 st[0]=0;st[8]=1;sent.clear();report(set,st);
 assert(sent[0].value[3]==UINT64_MAX && sent[0].value[9]==UINT64_MAX);
 st[1]=17;st[2]=17; sent.clear();report(set,st);assert(sent[0].value[4]==0);
 sent.clear();ReleaseSamples empty;report(empty,st);assert(sent.empty());
}
