// Reproduce the two verified v221 endpoints, including the reusable HELLO intent.
auto advertiseSsctl=[&](Trial &t,unsigned serviceId=43,unsigned instance=4610) {
    firstRealServer(t);extraGrant(t,3);t.drain();service(1);setword(36,serviceId);
    setword(40,instance);setword(48,1);piece(t,9,0,52,0,2,3);t.wait();
};
auto startQuery=[&](Trial &t,bool queued) {
    t.s.fields.enabled=true;advertiseSsctl(t);
    auto &q=t.s.fields;const auto before=t.s.txHead,cursor=t.s.rxTail;
    if(queued)t.remote(7,2,124);
    t.wait();assert(!q.end);
    t.drain();t.wait();assert(q.end==before+64 && q.sendTail==before && q.sourceIntent==3 &&
                             !q.peerNode && q.peerPort==1 && t.s.rxTail==cursor);
    const unsigned expected[]={0x10009,0,44,0,1,1,1,0x4000,0,12,0,1,0x1f000100,0x01000500,0x00220002,0};
    for(unsigned i=0;i<16;i++)assert(t.p.read(t.tx+before+i*4)==expected[i]);
    assert(t.s.log[t.s.count-1].qmi);
};
auto replyPayload=[&](bool failure,bool extended) {
    memset(data,0,sizeof data);
    const unsigned len=extended?90:14;
    setword(0,1);setword(4,1);setword(8,0);setword(12,1);setword(16,0);
    setword(20,len);setword(24,1);setword(28,0x4000);
    data[32]=2;data[33]=1;data[35]=31;data[37]=uint8_t(len-7);
    data[39]=2;data[40]=4;data[42]=failure;data[44]=failure?94:0;
    if (extended) {data[46]=0x10;data[47]=32;data[81]=0x11;data[82]=32;data[116]=0x91;data[117]=3;}
};
for(unsigned v=0;v<4;v++){
    Trial t;const bool early=v&1;const bool extended=v&2;
    startQuery(t,early);
    if(!early){t.drain();t.remote(14,2,0);t.wait();assert(t.s.fields.done==14);t.remote(7,2,124);}
    t.drain();t.wait();t.wait();t.drain();assert(t.s.services[1].size==124);
    replyPayload(v==3,extended);const unsigned length=extended?124:48;
    piece(t,9,0,19,length-19,2,4);t.wait();piece(t,12,19,length-19,0,2,4);t.wait();
    auto &q=t.s.fields;
    assert(q.responseIntent==4 && q.bodyLength==(extended?90:14) && q.tlvCount==(extended?4:1));
    assert(q.result==unsigned(v==3) && q.error==unsigned(v==3?94:0));
    if(early){t.wait();assert(!t.s.closeEnd);t.remote(6,2,0);t.drain();t.wait();assert(q.done==6);}
    t.wait();assert(t.s.closeEnd);
    t.drain();t.remote(11,1);t.wait();t.remote(3,2);t.wait();t.drain();assert(t.tick()==R::Closed);
}
for(unsigned v=0;v<7;v++) {
    Trial t;t.s.fields.enabled=(v!=0);
    advertiseSsctl(t,v==1?3:43,v==2?0x1201:4610);
    if(v==3)t.s.replyDone=6;
    if(v==4)t.s.one.stop=true;
    if(v==5)t.remote(3,2);
    if(v==6)t.remote(7,2,161);
    t.drain();t.wait();assert(!t.s.fields.end);
}
for(unsigned v=0;v<19;v++){
    Trial t;startQuery(t,false);replyPayload(false,true);
    auto &packet=t.s.services[1];packet.size=packet.used=124;packet.completed=true;
    switch(v) {
    case 0:setword(0,3);break;case 1:setword(4,4);break;case 2:setword(8,8);break;
    case 3:setword(12,3);break;case 4:setword(16,1);break;case 5:setword(20,150);break;
    case 6:setword(24,2);break;case 7:setword(28,0xffff);break;case 8:data[32]=4;break;
    case 9:data[33]=2;break;case 10:data[35]=34;break;case 11:data[37]=85;break;
    case 12:data[39]=0x10;break;case 13:data[40]=5;break;case 14:data[42]=1;break;
    case 15:data[44]=4;break;case 16:data[116]=2;break;case 17:data[117]=4;break;
    case 18:packet.completed=false;break;
    }
    memcpy(packet.bytes,data,124);
    assert(!ThorSsctlFields::match(t.s.fields,packet,4,1) && !t.s.fields.responseIntent);
}
for (unsigned v=0;v<5;v++) {
    Trial t;startQuery(t,false);const auto tail=t.s.rxTail,head=t.s.txHead;
    if(v<3){t.remote(6,v==0?3:2,v==1?1:0);if(v<2)t.drain();
        assert(t.tick()==(v<2?R::Blocked:R::Waiting));
        assert(!t.s.fields.done && t.s.rxTail==tail && t.s.txHead==head);}
    if(v==3){t.s.one.stop=true;t.wait();assert(t.s.closeEnd && !t.s.fields.responseIntent);}
    if(v==4){t.p.ready=false;assert(t.tick()==R::Epoch && t.s.txHead==head);}
}
printf("PASS v221 SSCTL(0x2b/0x1202/0:1) query: exact 44-byte QMI request, peer reuse and RX_DONE drain, pending peer request, fragment and >64-byte replies, result/error and unknown TLVs, 19 corrupt packets, timeout, close, epoch and disabled path\n");
#include "post-reply-tests.inc"
