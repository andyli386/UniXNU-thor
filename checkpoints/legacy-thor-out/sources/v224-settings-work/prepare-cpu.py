"""Adapt Thor's busy-domain ramp to the measured Settings navigation burst."""
from pathlib import Path
import difflib,hashlib
w=Path(__file__).resolve().parent
base=w.parent/'v223-unified'
name=Path('device/drivers/ArmCpu/PongCpuPolicy.h')
src=(base/name).read_text();s=src
def edit(old,new):
    global s
    assert s.count(old)==1,old
    s=s.replace(old,new)
edit('static void worker(void *,wait_result_t)', '''// Only the governor worker touches this record. Start over on a newer input
// event; a quiet interval usually leaves the finger-up timestamp that UIKit saw.
struct InputSample {
    uint64_t touch=0,first=0,last=0;
    unsigned count=0,fast=0,load[3]{},initial[3]{},peak[3]{},cap[3]{};
};
static uint64_t micros(uint64_t ticks)
{
    uint64_t ns;absolutetime_to_nanoseconds(ticks,&ns);return ns/1000;
}
static void reportInputSample(const InputSample &s)
{
    IOLog("THOR CPU V224: touch_us=%llu first_us=%llu last_us=%llu n=%u fast=%u "
          "load=%u/%u/%u initial_khz=%u/%u/%u peak_khz=%u/%u/%u min_cap_khz=%u/%u/%u\\n",
          (unsigned long long)micros(s.touch),(unsigned long long)micros(s.first),(unsigned long long)micros(s.last),
          s.count,s.fast,s.load[0],s.load[1],s.load[2],s.initial[0],s.initial[1],s.initial[2],
          s.peak[0],s.peak[1],s.peak[2],s.cap[0],s.cap[1],s.cap[2]);
}
static void worker(void *,wait_result_t)''')
edit('''    // Sample the same idle counters at the original cadence and use the LUT/LMh
    // limits below for every vote. Idle domains receive no touch-only votes.
    constexpr unsigned sampleMs=32;''','''    // The main thread can start navigation well after sendEvent returns.
    // Sample a recent busy interval at the 120-Hz panel's frame scale. A
    // wakeup alone never requests a higher row, and base polling resumes
    // immediately when input expires or every sampled domain is lightly loaded.
    constexpr unsigned sampleMs=32, interactiveSampleMs=8;
    unsigned nextSampleMs=sampleMs,inputReports=0;
    InputSample inputSample{};''')
edit('clock_interval_to_absolutetime_interval(2*sampleMs,NSEC_PER_MSEC,&touchWindow);','clock_interval_to_absolutetime_interval(8*sampleMs,NSEC_PER_MSEC,&touchWindow);')
edit('        IOSleep(sampleMs);','        const unsigned intervalMs=nextSampleMs;\n        IOSleep(intervalMs);')
edit('        unsigned busy[8]{};bool valid[8]{};','''        nextSampleMs=sampleMs;
        if(touch!=inputSample.touch)inputSample=InputSample{};
        if(interactive && inputReports<48) {
            if(!inputSample.count){inputSample.touch=touch;inputSample.first=now;}
            inputSample.last=now;++inputSample.count;
            if(intervalMs==interactiveSampleMs)++inputSample.fast;
        } else if(inputSample.count) {
            reportInputSample(inputSample);++inputReports;inputSample=InputSample{};
        }
        unsigned busy[8]{};bool valid[8]{};''')
edit('            if(!sampled)continue;', '''            if(!sampled)continue;
            if(interactive && load>=80)nextSampleMs=interactiveSampleMs;''')
edit('            unsigned selected=40,last=40;', '''            if(inputSample.count) {
                const unsigned i=unsigned(&d-domains);
                if(!inputSample.cap[i])inputSample.initial[i]=d.khz[current];
                if(freq>inputSample.peak[i] && d.khz[current])inputSample.peak[i]=freq;
                if(load>inputSample.load[i])inputSample.load[i]=load;
                if(!inputSample.cap[i] || cap<inputSample.cap[i])inputSample.cap[i]=cap;
            }
            unsigned selected=40,last=40;''')
edit('            if(d.khz[selected]<freq && ++d.down<4)continue;', '''            // Hardware already clamps a limited domain; stop requesting a
            // row above its reported ceiling without waiting for four samples.
            // An ordinary reduction still needs four consecutive lower votes.
            if(d.khz[selected]<freq && !(thorDemandDefault && cap<freq) && ++d.down<4)continue;''')
edit('governor=load source=thor-default sample_ms=32 down_samples=4', 'governor=load source=thor-default sample_ms=32 down_samples=4 touch_window_ms=256 busy_sample_ms=8')
(w/name).parent.mkdir(parents=True,exist_ok=True)
(w/name).write_text(s)
patch=w/'0001-sample-busy-cpu-domains-after-input.patch'
patch.write_text(''.join(difflib.unified_diff(src.splitlines(True),s.splitlines(True),'a/'+str(name),'b/'+str(name))))
print('patch',hashlib.sha256(patch.read_bytes()).hexdigest())
