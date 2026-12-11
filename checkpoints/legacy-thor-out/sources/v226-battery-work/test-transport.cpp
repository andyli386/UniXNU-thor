// Synthetic peers exercise actual Qualcomm GLINK OPEN, intents, request and reply frames.
#include "QcomGlink.h"
#include "ThorBatteryReading.h"
#include <cassert>
#include <cstdio>
#include <cstring>

using ThorGauge::Cycle;
struct Peer {
    QcomGlink glink{};
    QcomGlinkChannel *channel = nullptr;
    uint8_t storage[4*1024] = {};
    Cycle cycle{};
    unsigned replies = 0;
    uint32_t request[6] = {};
    bool haveRequest = false;
};
static void apReceive(void *ctx, QcomGlinkChannel *,const uint8_t *p,uint32_t n) {
    auto *peer = static_cast<Peer *>(ctx);
    if (peer->cycle.answer(p,n)) ++peer->replies;
}
static void dspReceive(void *ctx, QcomGlinkChannel *,const uint8_t *p,uint32_t n) {
    auto *peer = static_cast<Peer *>(ctx);
    assert(n==sizeof peer->request && !peer->haveRequest);
    memcpy(peer->request,p,n);
    peer->haveRequest=true;
}
static uint8_t txData[16384],rxData[16384];
static uint32_t txHead,txTail,rxHead,rxTail;
static Peer ap,dsp;
int main() {
    QcomGlinkFifo tx{&txHead,&txTail,txData,sizeof txData},rx{&rxHead,&rxTail,rxData,sizeof rxData};
    qcom_glink_init(&dsp.glink,rx,tx,nullptr,nullptr);
    QcomGlinkClient d{nullptr,dspReceive},a{nullptr,apReceive};
    dsp.channel=qcom_glink_channel(&dsp.glink,"PMIC_RTR_ADSP_APPS",1024,4,dsp.storage,&d,&dsp,1);
    assert(qcom_glink_poll(&dsp.glink)>=0);
    const uint32_t cursor[4]={txTail,txHead,rxTail,rxHead};
    assert(ThorGauge::initialVersion(cursor,sizeof txData,sizeof rxData,ThorGauge::read32(rxData)));
    qcom_glink_init(&ap.glink,tx,rx,nullptr,nullptr);
    ap.channel=qcom_glink_channel(&ap.glink,"PMIC_RTR_ADSP_APPS",1024,4,ap.storage,&a,&ap,0);
    const uint32_t readings[]={1,9911,1,1};
    bool sentWrong=false;
    for(unsigned i=0;i<1000 && ap.replies<4;i++) {
        assert(qcom_glink_poll(&ap.glink)>=0);
        assert(qcom_glink_poll(&dsp.glink)>=0);
        if (dsp.haveRequest) {
            assert(dsp.request[0]==32778 && dsp.request[1]==1 && dsp.request[3]==0 && dsp.request[5]==0);
            const auto f=ap.cycle.cursor;
            uint32_t answer[6]={dsp.request[0],1,dsp.request[2],dsp.request[4],readings[f],0};
            const bool wrong=!sentWrong;
            if (wrong) ++answer[0];
            if(qcom_glink_send(&dsp.glink,dsp.channel,answer,sizeof answer)==0) {
                if(wrong) sentWrong=true;
                else dsp.haveRequest=false;
            }
        }
        if (ap.channel->up && !ap.cycle.sent && ap.cycle.cursor<ThorGauge::FieldCount) {
            uint32_t request[6];ap.cycle.request(request);
            if(qcom_glink_send(&ap.glink,ap.channel,request,sizeof request)==0) ap.cycle.sent=true;
        }
    }
    assert(sentWrong && ap.replies==4 && ap.cycle.measured() && ap.cycle.percent()==99);
    assert(ap.glink.version_agreed && dsp.glink.version_agreed);
    puts("passed: real VERSION/OPEN/ACK/intents -> four GETs, incorrect owner ignored, 9911 -> 99%");
}
