from pathlib import Path
import difflib
here=Path(__file__).resolve().parent
p=here/'PongCpuPolicy.h'
original=p.read_text()
assert 'THOR CPU V213' not in original
s=original
def change(old,new):
 global s
 assert s.count(old)==1
 s=s.replace(old,new)
change('struct Domain {','''struct TouchVote {
    uint64_t at=0,touch=0;
    unsigned count=0,load=0,prior=0,normal=0,selected=0,readback=0,cap=0,limit=0;
    bool pending=false;
};
struct Domain {''')
change('    bool live=false;', '''    bool live=false;
    TouchVote vote{};''')
change('static void worker(void *,wait_result_t)','''static void reportTouchVote(Domain &d)
{
    auto &v=d.vote;
    uint64_t atNs,touchNs;
    absolutetime_to_nanoseconds(v.at,&atNs);
    absolutetime_to_nanoseconds(v.touch,&touchNs);
    IOLog("THOR CPU V213: cpu=%u touch_us=%llu vote_us=%llu age_us=%llu busy=%u "
          "prior_row=%u prior_khz=%u normal_row=%u normal_khz=%u "
          "request_row=%u request_khz=%u readback=%u cap_khz=%u lmh=0x%x\\n",
          d.first,(unsigned long long)(touchNs/1000),(unsigned long long)(atNs/1000),
          (unsigned long long)((atNs-touchNs)/1000),v.load,v.prior,d.khz[v.prior],
          v.normal,d.khz[v.normal],v.selected,d.khz[v.selected],v.readback,v.cap,v.limit);
    v.pending=false;
}
static void worker(void *,wait_result_t)''')
change('    uint64_t touchWindow=0;\n    if(thorDemandDefault && &pong_touch_last_event_time)\n        clock_interval_to_absolutetime_interval(2*sampleMs,NSEC_PER_MSEC,&touchWindow);','''    uint64_t touchWindow=0,receiptSpacing=0;
    if(thorDemandDefault && &pong_touch_last_event_time) {
        clock_interval_to_absolutetime_interval(2*sampleMs,NSEC_PER_MSEC,&touchWindow);
        clock_interval_to_absolutetime_interval(15000,NSEC_PER_MSEC,&receiptSpacing);
    }''')
change('            unsigned load=0;bool sampled=false;', '''            if(d.vote.pending && !interactive)reportTouchVote(d);
            unsigned load=0;bool sampled=false;''')
change('            if(d.regs[0x30c/4]&4) {','''            const unsigned limit=d.regs[0x30c/4];
            if(limit&4) {''')
change('            if(thorDemandDefault) {','''            // Record only a real upward write whose old policy would have
            // selected a strictly lower permitted row. Defer I/O until quiet.
            auto &v=d.vote;
            if(interactive && load>=90 && d.khz[selected]>freq && !v.pending &&
               v.count<8 && (!v.count || now-v.at>=receiptSpacing)) {
                for(unsigned i=0;i<selected;++i) {
                    if(d.khz[i]<uint64_t(freq)*2)continue;
                    v.at=now;v.touch=touch;v.load=load;v.prior=current;
                    v.normal=i;v.selected=selected;v.readback=d.regs[0x320/4];
                    v.cap=cap;v.limit=limit;++v.count;v.pending=true;
                    break;
                }
            }
            if(thorDemandDefault) {''')
p.write_text(s)
rel='drivers/ArmCpu/PongCpuPolicy.h'
(here/'08-cpu-touch-receipt.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),s.splitlines(True),'a/'+rel,'b/'+rel)))
