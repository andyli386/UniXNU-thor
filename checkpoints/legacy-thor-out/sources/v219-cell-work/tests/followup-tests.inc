// Replay v218's W_REUSE on peer intent 0 followed by its second allocation request.
auto agreed=[&](Trial &t,bool reuse=true) {
    t.s.followup.selected=true;channels(t);
    t.intents(2,30,0);t.wait();hello();inbound(t);bytes(t,0);
    t.remote(reuse?14:6,2,0);t.drain();t.wait();t.wait();
    assert(t.s.replyDone==(reuse?14:6) && !t.s.closeEnd && !t.s.followup.size);
};
auto secondGrant=[&](Trial &t,unsigned size=52) {
    const auto first=t.s.count, pos=t.s.txHead;
    t.remote(7,2,size);t.wait();t.wait();
    assert(t.s.followup.grantEnd==pos+24 && t.s.followup.size==size &&
           !t.s.followup.grantPending && t.s.one.grantEnd==64);
    assert(t.p.read(t.tx+pos)==0x10005 && t.p.read(t.tx+pos+4)==1 &&
           t.p.read(t.tx+pos+8)==size && t.p.read(t.tx+pos+12)==2);
    assert(t.p.read(t.tx+pos+16)==0x10008 && t.p.read(t.tx+pos+20)==1);
    for(unsigned i=first;i<t.s.count;i++)assert(t.s.log[i].followup);
};
auto service=[&](unsigned dest) {
    memset(data,0,sizeof data);
    setword(0,1);setword(4,4);setword(8,0);setword(12,0xfffffffe);setword(20,20);
    setword(24,dest);setword(28,0xfffffffe);setword(32,4);setword(36,9);setword(40,0x101);
    setword(44,0);setword(48,0x31);
};
for (unsigned split:{0u,1u,2u}) {
    Trial t;agreed(t,split!=1);secondGrant(t,split==2?64:52);
    auto first=t.s.count;auto initial=t.s.txHead;
    service(split?1:0xffffffff);piece(t,9,0,split?16:52,split?36:0,2,2);
    auto cursor=t.s.rxTail;t.wait();assert(t.s.rxTail==cursor && !t.s.followup.used);
    t.drain();t.wait();
    if(split) {
        assert(t.s.followup.used==16 && t.s.followup.remaining==36 && t.s.txHead==initial);
        piece(t,12,16,7,29,2,2);t.wait();
        piece(t,12,23,13,16,2,2);t.wait();
        piece(t,12,36,16,0,2,2);t.wait();
    }
    const auto &q=t.s.followup;
    assert(q.completed && q.control()==4 && q.peerServer(1,0) && q.word(36)==9 && q.word(40)==0x101 &&
           q.word(44)==0 && q.word(48)==0x31 && t.s.one.control()==2 && t.s.replyDone);
    assert(t.p.read(t.tx+initial)==0x10006 && t.p.read(t.tx+initial+4)==2);
    for(unsigned i=first;i<t.s.count;i++)assert(t.s.log[i].followup);
    t.wait();assert(t.s.closeEnd==initial+16);t.drain();
    t.remote(7,2,52);t.wait();assert(t.s.refusals==1 && !t.s.log[t.s.count-1].followup);
    t.drain();t.remote(11,1);t.wait();t.remote(3,2);t.wait();t.drain();assert(t.tick()==R::Closed);
}
for(unsigned which=0;which<16;which++){
    Trial t;agreed(t);secondGrant(t);t.drain();service(1);
    constexpr unsigned offset[]={0,4,8,12,16,20,24,28,32,36,44,48,48,48,4,28};
    constexpr unsigned value[]={2,2,1,0xffff,1,24,0,0xffff,7,0,9,0,0xfffffffe,0xffffffff,1,1};
    setword(offset[which],value[which]);
    if(which==14)setword(32,1);
    piece(t,9,0,52,0,2,2);t.wait();
    assert(t.s.followup.completed && !t.s.followup.peerServer(1,0) && t.s.txHead==t.s.followup.grantEnd+8);
}
for(unsigned bad=0;bad<7;bad++){
    Trial t;agreed(t);secondGrant(t);t.drain();service(1);
    const auto tail=t.s.rxTail, head=t.s.txHead;
    piece(t,bad==0?12:9,0,bad==1?53:(bad==4||bad==5?4:52),bad==4?49:0,bad==2?3:2,bad==3?1:2);
    if(bad==5)t.p.paramAt=t.p.snaps+2;
    if(bad==6)t.p.ready=false;
    assert(t.tick()==(bad>=5?R::Epoch:R::Blocked));
    assert(t.s.rxTail==tail && t.s.txHead==head && !t.s.followup.completed);
}
for(unsigned bad=0;bad<4;bad++){
    Trial t;agreed(t);
    if(bad==0)t.s.one.stop=true;
    else if(bad==1)t.remote(7,2,65);
    else if(bad==2){secondGrant(t);t.drain();t.remote(7,2,52);}
    else t.remote(3,2);
    t.wait();t.wait();assert(t.s.closeEnd && !t.s.followup.completed);
}
printf("PASS v218 captured peer RX_DONE_REUSE then second 52-byte request; independent intent2, no prior credit reuse, dual ACK modes, contiguous/fragmented response, control route and endpoint validation, short/malformed/torn data, oversized/third request, deadline/no peer and clean close\n");
