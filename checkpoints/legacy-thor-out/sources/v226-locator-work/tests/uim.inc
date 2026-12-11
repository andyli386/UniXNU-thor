// Replay the verified UP exchange and a later UIM announcement.
for(unsigned mode=0;mode<13;++mode) {
    Trial t;
    t.s.uim.enabled=t.s.fields.enabled=t.s.fields.pdState=t.s.postReplySelected=true;
    firstRealServer(t);t.drain();t.wait();t.drain();
    assert(t.s.fields.end);
    t.remote(mode==10?6:14,2,0);t.wait();
    t.remote(7,2,56);t.wait();t.wait();t.drain();
    memset(data,0,sizeof data);replyPayload(false,false);setword(12,2);data[33]=2;data[35]=0x21;
    data[37]=14;setword(20,21);data[46]=0x10;data[47]=4;setword(49,mode==9?0x0fffffff:0x1fffffff);
    piece(t,9,0,56,0,2,3);t.wait();assert(t.s.fields.responseIntent==3);
    extraGrant(t,4);t.drain();service(1);setword(36,mode==11?3:11);setword(40,mode==12?0x102:0x101);setword(48,37);
    piece(t,9,0,52,0,2,4);t.wait();
    auto &u=t.s.uim;
    unsigned before=t.s.txHead;t.wait();assert(!u.end);t.drain();t.wait();
    if(mode>=9){assert(!u.end);continue;}
    assert(u.announced==4 && u.end==before+56 && u.peerPort==37 && !u.peerNode);
    uint32_t expected[]={0x10009,0,40,0,1,1,1,0x4001,0,7,0,37,0x2f000300,0};
    for(unsigned i=0;i<14;++i)assert(t.p.read(t.tx+before+4*i)==expected[i]);
    t.drain();t.remote(14,2,0);t.wait();assert(u.done==14);
    // Two slots, one populated with a single variable-size application, the second empty.
    memset(data,0,sizeof data);setword(0,1);setword(4,1);setword(12,mode==3?36:37);setword(24,1);setword(28,0x4001);
    uint8_t *q=data+32;q[0]=2;q[1]=mode==4?2:3;q[3]=0x2f;
    q[7]=2;q[8]=4;
    unsigned body=14;
    if(mode==1){q[10]=1;q[12]=57;}
    else if(mode!=2) {
        q[14]=0x10;q[15]=38;uint8_t *v=q+17;
        v[8]=2;v[9]=mode==6?3:1;v[14]=1;
        v[21]=mode==5?77:3;v[32]=0;
        body=55;
    }
    q[5]=body-7;setword(20,body);
    const unsigned n=32+((body+3)&~3u);
    if(mode==7){t.remote(7,2,505);t.wait();t.wait();assert(t.s.closeEnd);continue;}
    if(mode==8){t.p.ready=false;assert(t.tick()==R::Epoch);continue;}
    t.remote(7,2,n);t.wait();t.wait();t.drain();
    piece(t,9,0,37,n-37,2,5);t.wait();piece(t,12,37,n-37,0,2,5);t.wait();
    if(!mode)assert(u.statusValid && u.response==5 && u.slots==2 && u.present==1 && u.absent==1);
    if(mode==1 || mode==2)assert(!u.statusValid && u.response==5 && u.error==(mode==1?57u:0u));
    if(mode>=3)assert(!u.response && !u.statusValid);
    t.s.one.stop=true;t.wait();assert(t.s.closeEnd);
    t.drain();t.remote(11,1);t.wait();t.remote(3,2);t.wait();t.drain();assert(t.tick()==R::Closed);
#ifdef EMIT_TRANSCRIPT
    printf("\nSTART-UIM-%u\n",mode);
    Published{&t.s,R::Closed,true}.reportChannel();
    printf("END-UIM-%u\n",mode);
#endif
}
puts("PASS v226 GET_CARD_STATUS 13 scenarios, exact request, split reply, nested AID bounds, no synthesized presence, endpoint binding, error, without live root or reuse, oversized allocation and lost READY");
