// Full physical-wire grammar, using a distinct credit per live sender/withdrawal.
for(unsigned mode=0;mode<8;++mode) {
    using Action=ThorPdLocator::Transfer;
    Trial t;
    t.s.locator.enabled=t.s.uim.enabled=t.s.fields.enabled=t.s.fields.pdState=t.s.postReplySelected=true;
    firstRealServer(t); t.drain(); t.wait(); t.drain();
    t.remote(14,2,0);t.wait();
    // Emulate a limited pool without changing the chosen root-status/UIM credit.
    if(mode==1)for(unsigned i=1;i<t.s.retiredCount;++i)t.s.locator.capacity[i]=128;
    if(mode==2)for(unsigned i=2;i<t.s.retiredCount;++i)t.s.locator.capacity[i]=0;
    if(mode==7)for(unsigned i=1;i<t.s.retiredCount;++i)t.s.locator.capacity[i]=256;
    t.remote(7,2,56);t.wait();t.wait();t.drain();
    memset(data,0,sizeof data);replyPayload(false,false);setword(12,2);data[33]=2;data[35]=0x21;
    data[37]=14;setword(20,21);data[46]=0x10;data[47]=4;
    setword(49,mode==3?0x0fffffff:0x1fffffff);piece(t,9,0,56,0,2,3);t.wait();
    unsigned start=t.s.txHead;t.drain();t.wait();
    auto &l=t.s.locator;
    if(mode>=1 && mode<=3){assert(!l.published);continue;}
    assert(l.published && l.flight==Action::Publish && l.end==start+72);
    assert(t.p.read(t.tx+start+4)==t.s.retiredIds[l.slot] && t.s.retiredIds[l.slot]!=t.s.peerIntent);
    assert(t.p.read(t.tx+start+52)==0x40 && t.p.read(t.tx+start+56)==0x101);
    assert(t.p.read(t.tx+start+64)==ThorPdLocator::Port);
    const unsigned ann=t.s.retiredIds[l.slot];t.drain();t.remote(mode==4?6:14,2,ann);t.wait();
    assert(l.flight==Action::None);
    if(mode==5){
        t.s.one.stop=true;t.wait();assert(l.deleteEnd);
    }else{
        memset(data,0,sizeof data);setword(0,1);setword(4,1);setword(12,85);setword(24,1);
        setword(28,ThorPdLocator::Port);uint8_t *q=data+32;
        q[1]=55;q[3]=0x21;q[5]=14;q[7]=1;q[8]=11;memcpy(q+10,"tms/servreg",11);
        setword(20,21);
        t.remote(7,2,56);t.wait();t.wait();t.drain();
        piece(t,9,0,28,28,2,4);t.wait();piece(t,12,28,28,0,2,4);t.wait();assert(l.pending==4);
        t.drain();start=t.s.txHead;t.wait();
        assert(!l.pending && l.responses==1 && l.flight==Action::Respond);
        assert(l.reply.size==252 && t.p.read(t.tx+start+8)==252 && t.p.read(t.tx+start+44)==85);
        assert(l.slot!=l.deleteSlot && t.s.retiredIds[l.slot]!=t.s.peerIntent);
        assert(t.p.read(t.tx+start+28)==ThorPdLocator::Port && t.p.read(t.tx+start+48)==0x21003702);
        t.drain();t.remote(14,2,t.s.retiredIds[l.slot]);t.wait();
        // A real UIM advertisement can still use the original v226 client and intent.
        t.remote(7,2,52);t.wait();t.wait();t.drain();service(1);setword(36,11);setword(40,0x101);setword(48,37);
        piece(t,9,0,52,0,2,5);t.wait();assert(t.s.uim.announced==5);
        t.drain();t.wait();assert(t.s.uim.end);t.drain();t.remote(14,2,t.s.peerIntent);t.wait();
        t.s.one.stop=true;t.wait();assert(l.deleteEnd);
    }
    assert(l.deleteSlot!=l.slot && t.p.read(t.tx+l.deleteEnd-72+48)==5);
    t.drain();t.remote(14,2,t.s.retiredIds[l.deleteSlot]);t.wait();
    assert(l.deleteDone==14);t.wait();assert(t.s.closeEnd);
    t.drain();t.remote(11,1);t.wait();t.remote(3,2);t.wait();t.drain();assert(t.tick()==R::Closed);
#ifdef EMIT_TRANSCRIPT
    if(!mode) {
        puts("START-LOCATOR");
        Published{&t.s,R::Closed,true}.reportChannel();
        puts("END-LOCATOR");
    }
#endif
}
puts("PASS complete PD locator publish, fragmented GET_DOMAIN_LIST, all seven domains, exhausted/isolated credits, UIM after PDM, DEL_SERVER and closed edge");

