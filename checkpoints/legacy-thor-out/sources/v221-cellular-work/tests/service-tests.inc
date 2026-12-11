// v220 accepted service 0x42, instance 0xb401 on node 0 / port 2 and
// then refused another peer-originated 52-byte allocation while closing.
auto firstRealServer=[&](Trial &t,bool enabled=true) {
    agreed(t);t.s.serviceWindow=enabled;secondGrant(t);t.drain();service(1);
    setword(36,0x42);setword(40,0xb401);setword(48,2);
    piece(t,9,0,52,0,2,2);t.wait();assert(t.s.followup.peerServer(1,0));
};
auto extraGrant=[&](Trial &t,unsigned intent,unsigned size=52) {
    auto &q=t.s.services[intent-3];const auto before=t.s.txHead,read=t.s.rxTail,count=t.s.count;
    t.remote(7,2,size);t.wait();
    assert(!q.size && t.s.rxTail==read && t.s.txHead==before && t.s.count==count);
    t.drain();t.wait();t.wait();
    assert(q.size==size && q.grantEnd==before+24 && t.s.grantTail[intent-3]==before);
    assert(t.p.read(t.tx+before+12)==intent && t.p.read(t.tx+before+20)==1);
    for(unsigned i=count;i<t.s.count;++i)assert(t.s.log[i].serviceIntent==intent);
};
for(unsigned variant=0;variant<3;++variant) {
    Trial t;firstRealServer(t);
    for(unsigned intent=3;intent<=5;++intent) {
        extraGrant(t,intent);const auto pos=t.s.txHead;const auto count=t.s.count;
        service(1);setword(36,variant==2?0x42:intent);setword(48,variant==2?2:17+intent);
        bool split=variant==1;
        piece(t,9,0,split?9:52,split?43:0,2,intent);
        auto cursor=t.s.rxTail;t.wait();assert(cursor==t.s.rxTail);
        t.drain();t.wait();
        if(split){piece(t,12,9,5,38,2,intent);t.wait();piece(t,12,14,15,23,2,intent);t.wait();piece(t,12,29,23,0,2,intent);t.wait();}
        const auto &q=t.s.services[intent-3];assert(q.peerServer(1,0) && q.fragments==(split?4u:1u) && t.s.txHead==pos+8);
        assert(t.p.read(t.tx+pos)==0x10006 && t.p.read(t.tx+pos+4)==intent);
        for(unsigned i=count;i<t.s.count;++i)assert(t.s.log[i].serviceIntent==intent);
    }
    t.remote(7,2,52);t.wait();const auto end=t.s.closeEnd;assert(end);t.drain();t.wait();
    assert(t.s.refusals==1 && !t.s.log[t.s.count-1].serviceIntent);
    t.drain();t.remote(11,1);t.wait();t.remote(3,2);t.wait();t.drain();assert(t.tick()==R::Closed);
}
for(unsigned variant=0;variant<9;++variant) {
    Trial t;firstRealServer(t,variant!=0);
    if(variant==0) {t.wait();assert(t.s.closeEnd && !t.s.services[0].size);continue;}
    if(variant==1){t.s.one.stop=true;t.wait();assert(t.s.closeEnd);continue;}
    if(variant==2){t.remote(7,2,65);t.wait();t.wait();assert(t.s.closeEnd && !t.s.services[0].size);continue;}
    if(variant==3){t.remote(3,2);t.wait();t.wait();assert(t.s.closeEnd && t.s.remoteClose);continue;}
    extraGrant(t,3);t.drain();service(1);
    if(variant==4)setword(8,6);
    if(variant==5){setword(4,5);setword(32,5);}
    if(variant==6)setword(44,3);
    piece(t,9,0,52,0,2,variant==7?2:3);
    const auto tail=t.s.rxTail,head=t.s.txHead;
    if(variant==7){assert(t.tick()==R::Blocked);assert(t.s.rxTail==tail && t.s.txHead==head);continue;}
    if(variant==8){t.p.ready=false;assert(t.tick()==R::Epoch);assert(t.s.rxTail==tail && t.s.txHead==head);continue;}
    t.wait();assert(t.s.services[0].completed && !t.s.services[0].peerServer(1,0));
    t.wait();assert(t.s.closeEnd && !t.s.services[1].size);
}
printf("PASS v220 captured peer NEW_SERVER(0x42/0xb401/0:2), requests through local intent 5, full/4-piece, gate and old disabled behavior, previous DONE-consumed cursor, unique grant IDs, duplicates bounded, refused oversize, foreign/data route, timeout/epoch/stale intent, clean close; session bytes %zu, event bytes %zu\\n",sizeof(Ch::Session),sizeof(Ch::Record));
