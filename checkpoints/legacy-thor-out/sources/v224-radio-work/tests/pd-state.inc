// The first two directory records in the actual v223 capture were SERVREG
// (0x42 / 0xb401) and SSCTL. The kernel now uses the first one's real address.
for(unsigned mode=0;mode<10;++mode) {
    Trial t;
    t.s.fields.enabled=t.s.fields.pdState=t.s.postReplySelected=true;
    firstRealServer(t);
    const auto before=t.s.txHead;
    // A request for SSCTL's announcement may already be in the incoming FIFO.
    bool interleave=(mode==0);
    if(interleave)t.remote(7,2,52);
    if(mode==6)t.s.followup.bytes[40]=2;
    if(mode==7)t.s.peerCapacity=59;
    if(mode==8)t.s.replyDone=6;
    if(mode==9)t.p.ready=false;
    if(mode==9){assert(t.tick()==R::Epoch);continue;}
    t.wait();assert(!t.s.fields.end);
    t.drain();t.wait();
    if(mode>=6){assert(t.s.txHead==before && !t.s.fields.end);continue;}
    auto &q=t.s.fields;
    assert(q.sourceIntent==2 && q.peerPort==2 && !q.peerNode && q.end==before+80);
    auto *at=reinterpret_cast<uint8_t*>(t.p.words.data())+t.tx+before;
    // LE headers and exact string, including all transport padding.
    uint8_t expected[80]{};
    auto w32=[&](unsigned pos,uint32_t v){for(unsigned n=0;n<4;++n)expected[pos+n]=uint8_t(v>>(8*n));};
    unsigned head[]={0x10009,0,60,0,1,1,1,16384,0,27,0,2};
    for(unsigned k=0;k<sizeof(head)/sizeof(head[0]);++k)w32(k*4,head[k]);
    const uint8_t prefix[]={0,2,0,0x21,0,20,0,1,17,0};
    memcpy(expected+48,prefix,sizeof(prefix));memcpy(expected+58,"msm/modem/root_pd",17);
    assert(!memcmp(at,expected,sizeof(expected)));
    unsigned id=3;
    if(interleave) {
        t.drain();t.wait();t.wait();t.drain();service(1);
        setword(36,43);setword(40,4610);setword(48,1);piece(t,9,0,52,0,2,id);t.wait();++id;
    }
    t.drain();t.remote(14,2,0);t.wait();
    t.remote(7,2,56);t.wait();t.wait();t.drain();
    memset(data,0,sizeof data);
    replyPayload(false,false);setword(12,2);data[33]=2;data[35]=0x21;
    unsigned len=14, state=0;
    if(mode==1){data[42]=1;data[44]=57;}
    else if(mode!=2) {
        len=21;data[37]=14;setword(20,len);data[46]=0x10;data[47]=4;
        state=mode==3 ? 0x0fffffff : 0x1fffffff;setword(49,state);
    }
    if(mode==4)data[33]=1;
    if(mode==5)data[52]=0xff;
    const unsigned bytes=32+((len+3)&~3u);
    piece(t,9,0,bytes-9,9,2,id);t.wait();piece(t,12,bytes-9,9,0,2,id);t.wait();
    if (mode>=4){assert(!q.responseIntent && !q.stateValid);}
    else {
        assert(q.responseIntent==id && q.stateValid==(state!=0) && q.state==state);
        assert(q.result==(mode==1) && q.error==(mode==1?57u:0u));
    }
    if(mode==0) {
        extraGrant(t,id+1);t.drain();service(1);setword(36,66);
        setword(40,0xb401);setword(48,2);
        piece(t,9,0,52,0,2,id+1);t.wait();
    }
    t.s.one.stop=true;t.wait();assert(t.s.closeEnd);
    t.drain();t.remote(11,1);t.wait();t.remote(3,2);t.wait();t.drain();assert(t.tick()==R::Closed);
#ifdef EMIT_TRANSCRIPT
    printf("\nSTART-PD-%u\n",mode);
    Published{&t.s,R::Closed,true}.reportChannel();
    printf("END-PD-%u\n",mode);
#endif
}
puts("PASS v223 SERVREG endpoint query: exact 80-byte frame, deferred request and interleaved SSCTL, fragmented response and following grants, UP/DOWN, absent optional state, error57, invalid enum/transaction/instance/credit/epoch");
