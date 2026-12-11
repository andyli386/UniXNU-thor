// The captured modem HELLO has a broadcast destination and AP node 1 is
// independently obtained from this Thor's stock AF_QIPCRTR socket.
auto hello=[&](unsigned dest=0xffffffff) {
    memset(data,0xa5,sizeof data);
    setword(0,1);setword(4,2);setword(8,0);setword(12,0xfffffffe);
    setword(16,0);setword(20,20);setword(24,dest);setword(28,0xfffffffe);setword(32,2);
};
auto channels=[&](Trial &t,unsigned local=1) {
    t.s.localNode=local;start(t);
};
auto credits=[&](Trial &t) {
    const auto base=t.rx+t.p.read(t.desc+12);
    t.intents(2,4,41);
    const unsigned sizes[]={12,140,52,52};
    for(unsigned i=0;i<4;i++)t.p.write(base+8+i*8,sizes[i]);
    t.wait();
    assert(t.s.creditFrame && t.s.peerCapacity==52 && t.s.peerIntent==43);
};
auto inbound=[&](Trial &t){
    grant(t);t.drain();piece(t,9,0,52,0);t.wait();
    assert(t.s.one.completed && !t.s.replyEnd);
    assert(t.p.read(t.tx+t.s.txHead-8)==0x10006);
};
auto bytes=[&](Trial &t,unsigned id) {
    const auto pos=t.s.txHead;
    t.drain();t.wait();
    const unsigned words[]={0x10009,id,52,0,1,2,1,0xfffffffe,0,20,0,0xfffffffe,2,0,0,0,0,0};
    static_assert(sizeof(words)==72,"wire length");
    assert(t.s.replyEnd==pos+sizeof(words) && t.s.txHead==t.s.replyEnd && !t.s.closeEnd);
    for(unsigned i=0;i<18;i++)assert(t.p.read(t.tx+pos+i*4)==words[i]);
};
for(unsigned ack:{6u,14u}) {
    Trial t;channels(t);credits(t);hello(ack==6?1:0xffffffff);inbound(t);
    t.wait();assert(!t.s.replyEnd); // peer has not drained AP RX_DONE
    bytes(t,43);
    for(unsigned i=0;i<3;i++){t.wait();assert(!t.s.replyDone && t.s.txHead==t.s.replyEnd);}
    t.remote(ack,2,43);const auto pending=t.s.rxTail;t.wait();
    assert(!t.s.replyDone && t.s.rxTail==pending);
    t.drain();t.wait();assert(t.s.replyDone==ack && t.s.rxTail==pending+8);
    t.wait();assert(t.s.closeEnd==t.s.replyEnd+8);t.drain();
    t.remote(11,1);t.wait();t.remote(3,2);t.wait();t.drain();assert(t.tick()==R::Closed);
}
for(unsigned bad=0;bad<10;bad++) {
    Trial t;channels(t,bad==0?0xffffffff:1);
    if(bad!=0 && bad!=1)credits(t);
    if(bad==1){const auto pos=t.rx+t.p.read(t.desc+12);t.intents(2,1);t.p.write(pos+8,51);t.wait();}
    hello();
    if(bad==2)setword(8,1);
    if(bad==3)setword(8,0xffffffff);
    if(bad==4)setword(12,0xffff);
    if(bad==5)setword(24,3);
    if(bad==6)setword(28,0xffff);
    if(bad==7)setword(16,1);
    if(bad==8){setword(4,4);setword(32,4);}
    if(bad==9)setword(8,0xfffffffe);
    inbound(t);t.drain();t.wait();
    assert(t.s.closeEnd && !t.s.replyEnd && !t.s.replyDone);
}
for(unsigned bad=0;bad<4;bad++) {
    Trial t;channels(t);credits(t);hello();inbound(t);
    if(bad!=0)bytes(t,43);
    t.remote(6,bad==2?3:2,bad==3?42:43);t.drain();
    if(bad==1){t.wait();t.remote(6,2,43);t.wait();} // second ACK after close request
    const auto rx=t.s.rxTail;
    assert(t.tick()==R::Blocked && t.s.rxTail==rx && t.s.replyDone==(bad==1?6u:0u));
}
for(unsigned when=0;when<2;when++) {
    Trial t;channels(t);credits(t);hello();inbound(t);
    if(when)bytes(t,43);
    t.s.one.stop=true;t.drain();t.wait();
    assert(t.s.closeEnd && !t.s.replyDone && bool(t.s.replyEnd)==bool(when));
    t.drain();t.remote(11,1);t.wait();t.remote(3,2);t.wait();t.drain();assert(t.tick()==R::Closed);
}
for(unsigned fault=0;fault<4;fault++) {
    Trial t;channels(t);credits(t);hello();inbound(t);t.drain();
    const auto tx=t.s.txHead;
    if(fault==0)t.p.ready=false;
    if(fault==1)t.p.time=false;
    if(fault==2)t.p.changeAt=t.p.snaps+2;
    if(fault==3)t.p.unstableAt=t.p.snaps+2;
    assert(t.tick()==(fault==1?R::Timeout:fault==3?R::Waiting:R::Epoch));
    assert(!t.s.replyEnd && t.p.read(t.desc+4)==tx);
}
{
    Trial t;channels(t);credits(t);hello();inbound(t);
    t.drain();t.remote(3,2);t.wait();t.wait();assert(t.s.remoteClose && t.s.closeEnd && !t.s.replyEnd);
}
{
    Trial t;channels(t);
    const auto pos=t.rx+t.p.read(t.desc+12);
    t.intents(2,1,0);t.p.write(pos+8,52);t.wait();
    assert(t.s.peerCapacity==52 && t.s.peerIntent==0);hello();inbound(t);bytes(t,0);
}
printf("PASS actual AP/peer address pair, 72 GLINK bytes, zero reserved union/padding, eligible advertised intent (including ID 0), both directions' RX_DONE, REUSE, stale, wrong ID/CID, missing, duplicate, fragmented legacy, timeout/epoch and peer close\n");
