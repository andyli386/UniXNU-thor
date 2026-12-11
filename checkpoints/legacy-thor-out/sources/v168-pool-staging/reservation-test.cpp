
#include <array>
#include <atomic>
#include <cassert>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <thread>
#define PONG_GUEST_22H374 1
constexpr size_t MAXTHREADNAMESIZE=64;
static thread_local const char *fakeName="";
static int current_thread(){return 0;}
static void thread_get_thread_name(int,char *out){strncpy(out,fakeName,MAXTHREADNAMESIZE-1);}

struct NativeAdrenoSystemPages { unsigned id=0; };
static struct Global { NativeAdrenoSystemPages *prepared_spares[4]{}; } g;
#define IODelete(pointer, type, count) delete pointer
static bool gBoTiming=false;
struct BoTiming {static bool take(unsigned &, unsigned){return false;}};
static constexpr int kIOReturnSuccess=0;
static constexpr unsigned kRenderSpareRefillDelayMs=0;
static void reportRenderSpareRequest(bool,int,bool,bool) {}
static std::atomic<unsigned> scheduled;
static void scheduleRenderSpare(unsigned) { ++scheduled; }
static bool isRenderSpareRoomThread()
{
#if PONG_GUEST_22H374
    char name[MAXTHREADNAMESIZE]={};
    thread_get_thread_name(current_thread(),name);
    return !strcmp(name,"metal2vulkan-room");
#else
    return false;
#endif
}

static bool takeRenderSpare(NativeAdrenoSystemPages &pages,bool room,bool &reserved)
{
    NativeAdrenoSystemPages *claimed=nullptr;
    // Refill publishes slot zero first. Keep it available to a demand
    // allocation when the background room thread empties the shared slots.
    // An exchange claims each shared slot exactly once across both roles.
    for(size_t index=1;index<sizeof(g.prepared_spares)/sizeof(g.prepared_spares[0]);++index) {
        claimed=__atomic_exchange_n(&g.prepared_spares[index],nullptr,__ATOMIC_ACQ_REL);
        if(claimed)break;
    }
    if(!claimed && room) {
        reserved=__atomic_load_n(&g.prepared_spares[0],__ATOMIC_ACQUIRE)!=nullptr;
        return false;
    }
    if(!claimed)
        claimed=__atomic_exchange_n(&g.prepared_spares[0],nullptr,__ATOMIC_ACQ_REL);
    if(!claimed)return false;
    pages=*claimed;
    *claimed={};
    IODelete(claimed,NativeAdrenoSystemPages,1);
    static unsigned reported;
    if(gBoTiming && BoTiming::take(reported,24)) {
        reportRenderSpareRequest(true,kIOReturnSuccess,room,false);
    }
    scheduleRenderSpare(kRenderSpareRefillDelayMs);
    return true;
}

static void fill(unsigned mask) {
    for (unsigned index=0;index<4;++index) {
        delete __atomic_exchange_n(&g.prepared_spares[index],nullptr,__ATOMIC_ACQ_REL);
        if(mask&(1u<<index)) g.prepared_spares[index]=new NativeAdrenoSystemPages{index+1};
    }
}
static unsigned take(bool room,bool expectedReserve=false) {
    bool reserved=false;
    NativeAdrenoSystemPages page;
    const bool claimed=takeRenderSpare(page,room,reserved);
    assert(reserved==expectedReserve);
    assert(claimed==(page.id!=0));
    return page.id;
}
static void refillOne() {
    for(unsigned index=0;index<4;++index) {
        if(!g.prepared_spares[index]) {
            g.prepared_spares[index]=new NativeAdrenoSystemPages{index+1};
            return;
        }
    }
    assert(false);
}
int main() {
    fakeName="metal2vulkan-room";assert(isRenderSpareRoomThread());
    fakeName="metal2vulkan-room-extra";assert(!isRenderSpareRoomThread());
    fakeName="";assert(!isRenderSpareRoomThread());
    for(unsigned mask=0;mask<16;++mask) {
        for(bool room:{false,true}) {
            fill(mask);
            unsigned expected=0;
            for(unsigned slot=1;slot<4;++slot) {
                if(mask&(1u<<slot)){expected=slot+1;break;}
            }
            if(!expected && !room && (mask&1))expected=1;
            assert(take(room,!expected && room && (mask&1))==expected);
        }
    }
    // v167 burst through the last publication before the demand miss.
    fill(15);
    assert(take(true));
    refillOne();
    assert(take(true));
    assert(take(false));
    assert(take(true));
    assert(take(false)==1);
    refillOne();
    assert(!take(true,true));
    assert(take(false)==1);

    for(unsigned repeat=0;repeat<96;++repeat) {
        fill(15);
        std::array<unsigned,8> claims{};
        std::array<std::thread,8> workers;
        for (unsigned index=0;index<workers.size();++index) {
            workers[index]=std::thread([index,&claims]{
                const bool room=index<4;
                bool reserved=false;
                NativeAdrenoSystemPages page;
                (void)takeRenderSpare(page,room,reserved);
                assert(!room || page.id!=1);
                claims[index]=page.id;
            });
        }
        for(auto &worker:workers)worker.join();
        unsigned mask=0;
        for(auto claim: claims){
            if(!claim)continue;
            assert(!(mask&(1u<<(claim-1))));
            mask|=1u<<(claim-1);
        }
        assert(mask==15);
    }
    fill(0);
    std::puts("PASS exact-role identification, all 16 occupancy masks, and v167 demand-miss replay");
    std::puts("PASS concurrent room and demand claims never duplicate or take room reserve");
}
