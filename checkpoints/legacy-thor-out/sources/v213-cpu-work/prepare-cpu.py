from pathlib import Path
import difflib
here=Path(__file__).resolve().parent
source=here.parent/'v212-integrated/device/drivers/ArmCpu/PongCpuPolicy.h'
original=source.read_text()
s=original
def change(old,new):
    global s
    assert s.count(old)==1
    s=s.replace(old,new)
change('extern "C" uint64_t pong_cpu_idle_mach(unsigned int);','''extern "C" uint64_t pong_cpu_idle_mach(unsigned int);
extern "C" uint64_t pong_touch_last_event_time(void) __attribute__((weak_import));''')
change('    uint64_t stamp=mach_absolute_time();','''    // A recent input can shorten the ramp on an already saturated domain.
    // Sample the same idle counters at the original cadence and use the LUT/LMh
    // limits below for every vote. Idle domains receive no touch-only votes.
    constexpr unsigned sampleMs=32;
    uint64_t touchWindow=0;
    if(thorDemandDefault && &pong_touch_last_event_time)
        clock_interval_to_absolutetime_interval(2*sampleMs,NSEC_PER_MSEC,&touchWindow);
    uint64_t stamp=mach_absolute_time();''')
change('        IOSleep(32);\n        const uint64_t now=', '''        IOSleep(sampleMs);
        const uint64_t touch=touchWindow ? pong_touch_last_event_time() : 0;
        const uint64_t now=''')
change('        if(!elapsed)continue;','''        if(!elapsed)continue;
        const bool interactive=touch && touch<=now && now-touch<touchWindow;''')
change('            if(load>=90)requested=uint64_t(freq)*2;','''            if(load>=90)requested=interactive ? d.cap_khz : uint64_t(freq)*2;''')
(here/'PongCpuPolicy.h').write_text(s)
rel='drivers/ArmCpu/PongCpuPolicy.h'
(here/'07-cpu-interactive.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),s.splitlines(True),'a/'+rel,'b/'+rel)))
