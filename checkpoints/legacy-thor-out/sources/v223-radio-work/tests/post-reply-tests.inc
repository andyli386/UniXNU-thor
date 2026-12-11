// Replay v222's exact SSCTL error 57 and reuse acknowledgement, followed
// by a peer-requested buffer. The peer may send its DONE at either edge.
for(unsigned mode=0;mode<9;++mode) {
    Trial t;t.s.postReplySelected=true;
    startQuery(t,false);t.drain();
    const bool late=mode==1;
    t.remote(7,2,48);t.wait();t.wait();
    if(!late){t.remote(14,2,0);t.drain();t.wait();}
    t.drain();replyPayload(true,false);data[44]=57;
    if(mode==2)data[33]=2;
    piece(t,9,0,48,0,2,4);t.wait();
    const auto reply=t.s.fields.responseIntent;
    if(mode==2)assert(!reply);else assert(reply==4 && t.s.fields.error==57);
    if(mode==3)t.s.one.stop=true;
    if(mode==4){t.remote(7,2,65);t.wait();}
    if(mode==5){t.p.ready=false;assert(t.tick()==R::Epoch);continue;}
    if(mode==6){t.remote(3,2);t.wait();t.drain();t.wait();assert(t.s.remoteClose && t.s.closeEnd);continue;}
    const unsigned packets=(mode==0?8:mode==1?2:mode==7||mode==8?1:0);
    for(unsigned n=0;n<packets;++n) {
        const unsigned id=n+5;
        extraGrant(t,id);t.drain();service(1);
        setword(36,n==0?3:n==1?11:2);setword(48,n+43);
        if(mode==7)setword(8,8);
        if(mode==8){setword(4,5);setword(32,5);}
        piece(t,9,0,16,36,2,id);t.wait();piece(t,12,16,12,24,2,id);t.wait();
        piece(t,12,28,16,8,2,id);t.wait();piece(t,12,44,8,0,2,id);t.wait();
        assert(t.s.services[id-3].completed);
        if(late && !n){t.remote(14,2,0);t.wait();assert(t.s.fields.done==14);}
    }
    if(mode==1)t.s.one.stop=true;
    t.wait();assert(t.s.closeEnd);
    t.drain();t.wait();
    t.remote(11,1);t.wait();t.remote(3,2);t.wait();t.drain();assert(t.tick()==R::Closed);
#ifdef EMIT_TRANSCRIPT
    printf("\nSTART-DIR-%u\n",mode);
    Published{&t.s,R::Closed,true}.reportChannel();
    printf("END-DIR-%u\n",mode);
#endif
}
printf("PASS post-QMI directory: live v222 error57, 8 new grants, peer RX_DONE drain per slot, late completion while accepting control data, four-fragment servers, foreign/corrupt endpoint and non-server close, stale READY, timeout, remote close, 65-byte refusal\n");
