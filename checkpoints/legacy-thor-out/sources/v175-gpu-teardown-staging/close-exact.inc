static bool gBoTiming;
static unsigned takeGpuCloseReceipt()
{
    static unsigned issued;
    unsigned previous=__atomic_load_n(&issued,__ATOMIC_RELAXED);
    while(previous<32) {
        if(__atomic_compare_exchange_n(&issued,&previous,previous+1,true,
            __ATOMIC_RELAXED,__ATOMIC_RELAXED))return previous+1;
    }
    return 0;
}

IOReturn AGXDeviceUserClient::clientClose()
{
    const unsigned receipt=gBoTiming && name_[0]?takeGpuCloseReceipt():0;
    const uint64_t entered=receipt?g.clock.now_us(g.clock.cookie):0;
    if(receipt)IOLog("PONG GPU CLOSE V175: id=%u phase=begin client=%s slot=%u\n",
        receipt,name_,slot_);
    if(handoffOnly_ && handoffTask_) {pong_scanout_disconnect(handoffTask_);handoffTask_=nullptr;}
    IOLockLock(g.lock);
    closing_=true;
    IOLockUnlock(g.lock);
    const IOReturn unmap=dropViews(0);
    if(receipt)IOLog("PONG GPU CLOSE V175: id=%u phase=views status=0x%x elapsed_us=%llu\n",
        receipt,static_cast<unsigned>(unmap),
        static_cast<unsigned long long>(g.clock.now_us(g.clock.cookie)-entered));
    if(unmap)return unmap;
    IOLockLock(g.lock);
    IOReturn status=kIOReturnSuccess, drainStatus=kIOReturnNotReady;
    uint64_t drainTime=0, releaseTime=0;
    bool releaseAttempted=false;
    AGXDeviceUserClient *mailbox=nullptr;
    if(gMailboxOwner==this) {mailbox=gMailboxOwner;gMailboxOwner=nullptr;}
    if(live_) {
        const uint64_t peak=core_->windowPeak();
        /* This client's unmaps alter the same table used by every other
         * client. Drain globally, yielding the gate between polls. Waiting
         * for two seconds inside releaseAll used to block every GPU caller
         * and could still unmap while another client's work was in flight. */
        const uint64_t began=g.clock.now_us(g.clock.cookie);
        for(;;) {
            status=pong_adreno_native_healthy()?g.submit->waitAll(&g.clock,0):kIOReturnNotReady;
            if(status!=kIOReturnTimeout || g.clock.now_us(g.clock.cookie)-began>=500000)break;
            IOLockUnlock(g.lock);
            if(g.clock.idle)g.clock.idle(g.clock.cookie);else IOSleep(1);
            IOLockLock(g.lock);
        }
        const uint64_t drained=receipt?g.clock.now_us(g.clock.cookie):0;
        if(receipt) {
            drainStatus=status;
            drainTime=drained-began;
        }
        if(!status) {
            releaseAttempted=true;
            status=core_->releaseAll(&g.clock,0);
            if(receipt)releaseTime=g.clock.now_us(g.clock.cookie)-drained;
        }
        /* A failed teardown leaves the objects live and the slot taken: nothing is forced or reused. */
        if(!status) {
            live_=false;
            if(kernel_)g.kernel_client=false;else if(slot_<NativeAdrenoMaxClients)g.slots[slot_]=false;
            ++g.closed;native_adreno_metal_diag.closes=native_adreno_metal_diag.closes+1;
            if(NativeAdrenoClientRecord *record=clientRecord(name_)) {
                record->closes=record->closes+1;record->slot=0xff;
                if(peak>>20>record->peak_mib)record->peak_mib=uint32_t(peak>>20);
            }
        }
    }
    IOLockUnlock(g.lock);
    if(receipt)IOLog("PONG GPU CLOSE V175: id=%u phase=end drain_status=0x%x status=0x%x "
        "drain_us=%llu release_attempted=%u release_us=%llu elapsed_us=%llu\n",
        receipt,static_cast<unsigned>(drainStatus),static_cast<unsigned>(status),
        static_cast<unsigned long long>(drainTime),releaseAttempted?1u:0u,
        static_cast<unsigned long long>(releaseTime),
        static_cast<unsigned long long>(g.clock.now_us(g.clock.cookie)-entered));
    if(mailbox)mailbox->release();
    if(!status)terminate();
    return status;
}
