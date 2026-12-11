#include "ThorModemAoss.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <sys/mman.h>
#include <unistd.h>

static ThorAossSnapshot fixture()
{
    ThorAossSnapshot s{};
    s.words[0] = 0x4d41494c;
    s.words[1] = 1;
    s.words[13] = 0x100;
    s.words[14] = 0x100;
    return s;
}

static void expect(const ThorAossSnapshot &s, const char *state)
{
    assert(std::strcmp(thorAossStatus(s,s).state, state) == 0);
}

static int oldStep(const ThorAossSnapshot &s)
{
    uint32_t mailbox[kThorAossRamBytes/sizeof(uint32_t)]{};
    std::memcpy(mailbox,s.words,sizeof s.words);
    QcomQmp q{};
    qcom_qmp_init(&q,mailbox,sizeof mailbox,nullptr,nullptr);
    return qcom_qmp_step(&q);
}

int main()
{
    auto s = fixture();
    expect(s,"inactive");
    assert(oldStep(s) == QcomQmpLinkWait);
    s.words[3] = kThorAossUp;
    expect(s,"handshake-pending");
    s.words[5] = kThorAossUp;
    for (unsigned i=9;i<=12;++i) s.words[i] = kThorAossUp;
    expect(s,"open-observed");
    assert(oldStep(s) == QcomQmpOpen);
    auto state = thorAossStatus(s,s);
    assert(state.aopUp==5 && state.appsUp==0xf && state.box==0x100 && state.boxBytes==0x100);
    const long page = sysconf(_SC_PAGESIZE);
    void *p = mmap(nullptr, page, PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANON,-1,0);
    assert(p!=MAP_FAILED);
    std::memcpy(p,&s,sizeof s);
    assert(mprotect(p,page,PROT_READ)==0);
    expect(*static_cast<ThorAossSnapshot *>(p),"open-observed");
    assert(munmap(p,page)==0);

    for (unsigned i=0;i<15;++i) {
        auto second = s;
        second.words[i] ^= 1u;
        assert(std::strcmp(thorAossStatus(s,second).state,"unstable")==0);
    }
    s = fixture();
    s.words[0]=0;
    expect(s,"bad-magic");
    assert(oldStep(s)==QcomQmpBadDescriptor);
    s=fixture();
    s.words[1]=2;
    expect(s,"bad-version");
    assert(oldStep(s)==QcomQmpBadDescriptor);

    constexpr uint32_t badBoxes[][2] = {
        {0x38,0x100}, {0x3d,0x100}, {0x400,0x68}, {0x3a0,0x68},
        {0x100,0x64}, {0xfffffffc,0x68}, {0x100,0xffffffff}
    };
    for (auto &box : badBoxes) {
        s=fixture();
        s.words[14]=box[0];
        s.words[13]=box[1];
        expect(s,"bad-ap-box");
        assert(oldStep(s)==QcomQmpBadDescriptor);
    }
    s=fixture();
    s.words[14]=0x400 - 0x68;
    s.words[13]=0x68;
    expect(s,"inactive");
    assert(oldStep(s)==QcomQmpLinkWait);
    std::puts("PASS read-only AOSS v1, actual 0x400 window, PoNG bounds and channel predicate, 15 changing words, seven malformed edge cases");
}
