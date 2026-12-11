#include <algorithm>
#include <initializer_list>

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#define XNU_PONG_ADRENO_PLATFORM 1
#define NSEC_PER_SEC 1000000000ULL
static uint64_t checks;
#define CHECK(c) do { ++checks; if (!(c)) { std::fprintf(stderr,"line %d: %s\n",__LINE__,#c); std::abort(); } } while (0)
struct Pace {
    unsigned fRefreshHz=120, fStatOnBeat=0, fSoftwareBeatsAlreadyDue=0;
    uint64_t now=0, fBeat=0, fReady=0, fStatBeatWait=0;
    bool fThorSoftware120Cadence=true;
    unsigned arg=1;
    bool present=true;
    bool PE_parse_boot_argn(const char *key, void *val, size_t n) {
        CHECK(std::strcmp(key,"pong_ui_software")==0 && n==sizeof(unsigned));
        if (present) std::memcpy(val,&arg,n);
        return present;
    }
    void configure(bool nativeThorWorkspace,bool fGpuOnly,unsigned gThorNativeGpuCopy) {
        bool fThorNativeCpuCopy=false;
	fThorNativeCpuCopy = nativeThorWorkspace && !fGpuOnly && gThorNativeGpuCopy == 0;
	uint32_t softwareUI = 0;
	fThorSoftware120Cadence = fThorNativeCpuCopy && fRefreshHz == 120 &&
	    PE_parse_boot_argn("pong_ui_software", &softwareUI, sizeof(softwareUI)) && softwareUI == 1;
	fSoftwareBeatsAlreadyDue = 0;

    }
    static void nanoseconds_to_absolutetime(uint64_t ns,uint64_t *v) { *v=ns; }
    uint64_t mach_absolute_time() {return now;}
    void clock_delay_until(uint64_t v) { CHECK(v>=now); now=v; }

    uint64_t old(uint64_t ready,bool pace=true,bool desktop=true,bool surface=true) {
        now=ready;
        uint64_t began=now;
        bool surfaces[]={surface};
    	if (pace) {
		uint64_t period, aim, next;

		nanoseconds_to_absolutetime(NSEC_PER_SEC / fRefreshHz, &period);
		aim = period * 3 / 8;
		next = fReady;
		fReady = began;
		if (fBeat == 0 || began - next > period * 3 / 2) {
			fBeat = began;
		} else {
			for (next = fBeat + period; next < began; next += period) {
			}
			if (next - began > aim) {
				next -= (next - began - aim) / 8;
			} else {
				next += (aim - (next - began)) / 8;
			}
			clock_delay_until(next);
			fBeat = next;
			fStatOnBeat++;
			fStatBeatWait += mach_absolute_time() - began;
			began = mach_absolute_time();
		}
	}

        return began;
    }

    uint64_t fix(uint64_t ready,bool pace=true,bool desktop=true,bool surface=true) {
        now=ready;
        uint64_t began=now;
        bool surfaces[]={surface};
    	if (pace) {
		uint64_t period, aim, next;

		nanoseconds_to_absolutetime(NSEC_PER_SEC / fRefreshHz, &period);
		aim = period * 3 / 8;
		next = fReady;
		fReady = began;
		if (fBeat == 0 || began - next > period * 3 / 2) {
			fBeat = began;
#if XNU_PONG_ADRENO_PLATFORM
		} else if (fThorSoftware120Cadence && desktop && surfaces[0] &&
		    began >= fBeat && began - fBeat >= period) {
			/* The ready frame has reached its software deadline. Reanchor to
			 * this presentation so a missed tick cannot delay it another period. */
			fBeat = began;
			++fSoftwareBeatsAlreadyDue;
#endif
		} else {
			for (next = fBeat + period; next < began; next += period) {
			}
			if (next - began > aim) {
				next -= (next - began - aim) / 8;
			} else {
				next += (aim - (next - began)) / 8;
			}
			clock_delay_until(next);
			fBeat = next;
			fStatOnBeat++;
			fStatBeatWait += mach_absolute_time() - began;
			began = mach_absolute_time();
		}
	}

        return began;
    }

};
int main() {
    constexpr uint64_t p=NSEC_PER_SEC/120, base=5*NSEC_PER_SEC;
    for(unsigned hz:{60u,90u,120u}) for(bool native:{false,true})
    for(unsigned copy:{0u,1u}) for(bool only:{false,true})
    for(unsigned arg:{0u,1u,2u}) for(bool present:{false,true}) {
        Pace a; a.fRefreshHz=hz; a.arg=arg; a.present=present;
        a.configure(native,only,copy);
        CHECK(a.fThorSoftware120Cadence==(native&&!only&&!copy&&hz==120&&present&&arg==1));
    }
    for (int delta=-2500; delta<=static_cast<int>(p/2); delta+=1000) {
        Pace a,b;
        a.fBeat=b.fBeat=base; a.fReady=b.fReady=base;
        uint64_t arrival=base+p+delta;
        uint64_t old=a.old(arrival), fix=b.fix(arrival);
        if(delta>=0){
            CHECK(old>arrival); CHECK(fix==arrival); CHECK(b.fBeat==arrival);
            CHECK(b.fSoftwareBeatsAlreadyDue==1 && b.fStatOnBeat==0 && b.fStatBeatWait==0);
            // Early next frame still waits on the new phase.
            CHECK(b.fix(arrival+p/3)>arrival+p/3); CHECK(b.fStatOnBeat==1);
        } else { CHECK(old==fix); CHECK(b.fSoftwareBeatsAlreadyDue==0); }
    }
    for(int delta: {-1,0,1,1000}) {
        Pace a,b;
        a.fBeat=b.fBeat=a.fReady=b.fReady=base;
        auto ready=base+p+delta;
        auto old=a.old(ready),fix=b.fix(ready);
        if(delta>=0){ CHECK(fix==ready); } else { CHECK(fix==old); }
        std::printf("ready minus beat = %d ns: old %llu ns, new %llu ns wait\n",
            delta,(unsigned long long)(old-ready),(unsigned long long)(fix-ready));
    }
    for(bool software:{false,true}) for(bool desktop:{false,true})
    for(bool surface:{false,true}) for(bool pace:{false,true}) {
        if(software&&desktop&&surface&&pace) continue;
        Pace a,b; a.fThorSoftware120Cadence=b.fThorSoftware120Cadence=software;
        uint64_t arrival=base;
        uint32_t rng=29;
        for(unsigned i=0;i!=2000;i++){
            rng=1664525u*rng+1013904223u;
            arrival += rng%(2*p)+1;
            arrival=std::max(arrival, a.now+1300000);
            CHECK(a.old(arrival,pace,desktop,surface)==b.fix(arrival,pace,desktop,surface));
            CHECK(a.fBeat==b.fBeat&&a.fStatBeatWait==b.fStatBeatWait&&a.fReady==b.fReady);
        }
    }
    Pace a,b;
    CHECK(b.fix(base)==base); // first after reset
    CHECK(b.fix(base+100*p)==base+100*p); // idle never waits
    CHECK(b.fSoftwareBeatsAlreadyDue==0&&b.fStatOnBeat==0);
    uint64_t now=base+101*p, saved=0;
    for(unsigned i=0;i<90;i++,now+=p+1000000) {
        const auto old=a.old(std::max(a.now+1500000,now));
        const auto fix=b.fix(std::max(b.now+1500000,now));
        CHECK(fix==now);
        saved+=old-fix;
    }
    std::printf("Synthetic regular 9.333ms arrivals/1.5ms write: old added delay total=%llu us, candidate=0 us, %llu checks\n",
        (unsigned long long)(saved/1000), (unsigned long long)checks);
}
