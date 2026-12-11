using R=Ch::Result;
auto start=[](Trial &t) {
    t.s.one.selected=true;t.localOpen();t.peerOpen(2);t.peerAck();t.drain();t.wait();
    assert(t.s.established && !t.s.closeEnd);
};
auto grant=[&](Trial &t,unsigned n=52) {
    t.remote(Ch::IntentReq,2,n);
    const auto before=t.s.txHead;t.wait();
    assert(t.s.one.size==n && t.s.one.grantPending && t.s.txHead==before+16);
    assert(t.p.read(t.tx+before)==0x10005 && t.p.read(t.tx+before+4)==1 &&
           t.p.read(t.tx+before+8)==n && t.p.read(t.tx+before+12)==1);
    t.wait();assert(t.s.one.grantEnd==before+24 && t.p.read(t.tx+before+16)==0x10008 && t.p.read(t.tx+before+20)==1);
};
uint8_t data[64]{};
auto setword=[&](unsigned off,uint32_t x){for(unsigned j=0;j<4;j++)data[off+j]=uint8_t(x>>(j*8));};
setword(0,1);setword(4,2);setword(20,20);setword(28,0xfffffffe);setword(32,2);
auto piece=[&](Trial &t,unsigned cmd,unsigned off,unsigned n,unsigned left,unsigned id=2,unsigned iid=1){
    const auto pos=t.p.read(t.desc+12);
    t.p.write(t.rx+pos,(id<<16)|cmd);t.p.write(t.rx+pos+4,iid);
    t.p.write(t.rx+pos+8,n);t.p.write(t.rx+pos+12,left);
    for(unsigned i=0;i<((n+7)&~7u);i+=4) {
        uint32_t w=0;for(unsigned j=0;j<4;j++)if(i+j<n)w|=uint32_t(data[off+i+j])<<(8*j);
        t.p.write(t.rx+pos+16+i,w);
    }
    t.p.write(t.desc+12,pos+16+((n+7)&~7u));
};
for(bool split:{false,true}) {
 Trial t;start(t);t.intents(2,30,1);t.wait();assert(t.s.retiredCount==30 && !t.s.closeEnd);
 grant(t);
 const auto head=t.s.txHead;
 if(split) {
    piece(t,9,0,11,41);t.wait();assert(!t.s.one.used);t.drain();t.wait();
    assert(t.s.one.used==11 && !t.s.one.completed && t.s.txHead==head);
    piece(t,12,11,7,34);t.wait();piece(t,12,18,34,0);
 } else { t.drain();piece(t,9,0,52,0); }
 t.wait();
 assert(t.s.one.completed && t.s.one.used==52 && t.s.one.control()==2);
 assert(t.p.read(t.tx+head)==0x10006 && t.p.read(t.tx+head+4)==1 && t.s.txHead==head+8);
 auto q=t.s.one;q.bytes[32]=3;assert(!q.control());q=t.s.one;q.bytes[20]=24;assert(!q.control());
 q=t.s.one;q.bytes[28]=11;assert(!q.control());q=t.s.one;q.bytes[0]=3;assert(!q.control());
 assert(!t.s.closeEnd);t.wait();t.drain();
 t.remote(11,1);t.wait();t.remote(3,2);t.wait();t.drain();assert(t.tick()==R::Closed);
}
for(unsigned bad=0;bad<5;bad++) {
 Trial t;start(t);grant(t);t.drain();
 piece(t,bad==0?12:9,0,bad==1?53:30,bad==2?30:0,bad==3?9:2,bad==4?4:1);
 auto tail=t.s.rxTail;assert(t.tick()==R::Blocked && t.s.rxTail==tail && !t.s.one.completed);
}
Trial partial;start(partial);grant(partial);partial.drain();piece(partial,9,0,52,0);
auto end=partial.p.read(partial.desc+12);partial.p.write(partial.desc+12,end-8);partial.wait();
assert(!partial.s.one.used);partial.p.write(partial.desc+12,end);partial.wait();assert(partial.s.one.completed);
Trial disabled;disabled.closing();disabled.remote(9,2,1);assert(disabled.tick()==R::Blocked);
Trial over;start(over);over.remote(7,2,65);over.wait();over.wait();assert(over.s.closeEnd && !over.s.one.size);
over.drain();over.wait();assert(over.s.refusals==1);
Trial timer;start(timer);timer.s.one.stop=true;timer.wait();assert(timer.s.closeEnd);
Trial inc;start(inc);grant(inc);inc.drain();piece(inc,9,0,1,51);inc.wait();piece(inc,12,1,3,47);
assert(inc.tick()==R::Blocked && inc.s.one.used==1);
Trial race;start(race);grant(race);race.drain();piece(race,9,0,52,0);
race.p.nameAt=race.p.snaps+2;assert(race.tick()==R::Epoch && !race.s.one.used);
printf("PASS single nonreusable GLINK credit, grant ordering, CID, size, reset, torn RX, fragmented and incomplete packets, QRTR v1 control checks, deadline/close, prior v215 closure\n");

