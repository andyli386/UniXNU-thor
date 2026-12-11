static void appendSystemSpan(NativeAdrenoPhysicalSpan *spans,size_t &count,
    size_t offset,uint64_t physical,size_t bytes)
{
    if(count && physical==spans[count-1].physical+spans[count-1].bytes)
        spans[count-1].bytes+=bytes;
    else spans[count++]={offset,physical,bytes};
}

IOReturn NativeAdrenoMemory::prepareSystem(size_t bytes,NativeAdrenoSystemPages *out)
{
    return prepareSystem(bytes,out,nullptr);
}

IOReturn NativeAdrenoMemory::prepareSystem(size_t bytes,NativeAdrenoSystemPages *out,bool (*mayContinue)())
{
    if(!out || out->descriptor || !bytes || (bytes&4095) || bytes>256u*1024u*1024u)return kIOReturnBadArgument;
    const bool measure=bytes>=32u*1024u*1024u;
    const uint64_t began=measure?mach_absolute_time():0;
    const IOOptionBits options=IOOptionBits(kIODirectionInOut)|IOOptionBits(kIOMemoryMapperNone)|
        IOOptionBits(kIOMemoryPageable)|IOOptionBits(kIOMapWriteCombineCache);
    IOBufferMemoryDescriptor *descriptor=IOBufferMemoryDescriptor::inTaskWithOptions(nullptr,options,bytes,4096);
    if(!descriptor)return kIOReturnNoMemory;
    if(mayContinue && !mayContinue()) {descriptor->release();return kIOReturnAborted;}
    IOReturn status=descriptor->prepare();
    uint64_t checkpoint=measure?mach_absolute_time():0;
    const uint64_t wireTicks=checkpoint-began;
    uint64_t walkTicks=0,cacheTicks=0,wcTicks=0;
    size_t physicalSpans=0;
    if(status){descriptor->release();return status;}
    if(descriptor->getLength()!=bytes){(void)descriptor->complete();descriptor->release();return kIOReturnUnsupported;}
    /* Darwin24's VM zeroes newly wired pages through the cached physical
     * aperture. On Pong that aperture is a block mapping, not a PV-tracked
     * alias (__ARM_PTE_PHYSMAP__ is off). A WC memory entry does not make a
     * dirty zero-fill line disappear from that alias. Publish and invalidate
     * it BEFORE a client can write commands through its WC view; cleaning it
     * during the first submit can otherwise overwrite those new commands.
     * This one-time handoff stays outside the shared GPU gate. No kernel VA
     * or second physical pager is created for the BO. */
    // Scattered 64 MiB BOs may have 16,384 separate physical spans.
    // Queue a bounded number of spans so the cache helper can share each
    // barrier across pages even when the physical addresses are disjoint.
    // The exact physical spans of a prepared descriptor are stable until
    // complete(). Save the large walk outside the shared device gate.
    const size_t capacity=bytes/4096;
    auto *saved=measure?IONewData(NativeAdrenoPhysicalSpan,capacity):nullptr;
    size_t savedCount=0;
    NativeAdrenoPhysicalSpan spans[64];
    for(size_t offset=0;offset<bytes && !status;) {
        // VM wiring is synchronous. Check again after it and between cache
        // batches to stop background work when input or pressure intervenes.
        if(mayContinue && !mayContinue()) {status=kIOReturnAborted;break;}
        const size_t batchStart=offset;
        size_t count=0;
        while(offset<bytes && count<sizeof spans/sizeof spans[0]) {
            IOByteCount length=0;
            const addr64_t physical=descriptor->getPhysicalSegment(offset,&length,kIOMemoryMapperNone);
            if(!physical || (physical&4095) || length<4096) {status=kIOReturnUnsupported;break;}
            if(length>bytes-offset)length=bytes-offset;
            length&=~IOByteCount(4095);
            spans[count++]={offset-batchStart,physical,size_t(length)};
            if(saved)appendSystemSpan(saved,savedCount,offset,physical,size_t(length));
            offset+=size_t(length);
        }
        if(status)break;

        if(measure) {
            const uint64_t now=mach_absolute_time();
            walkTicks+=now-checkpoint;checkpoint=now;
            physicalSpans+=count;
        }
        status=NativeAdrenoMaintainPhysicalSpans(spans,count,0,offset-batchStart,NativeAdrenoCleanInvalidate);
        if(status)break;
        if(measure) {
            const uint64_t now=mach_absolute_time();
            cacheTicks+=now-checkpoint;checkpoint=now;
        }
        uint32_t reset=0;
        status=NativeAdrenoReassertWriteCombined(spans,count,&reset);
        if(measure) {
            const uint64_t now=mach_absolute_time();
            wcTicks+=now-checkpoint;checkpoint=now;
        }
    }
    if(measure && !status) {
        // One bounded receipt per large allocation, outside the device gate.
        static uint32_t receipts;
        if(__atomic_load_n(&receipts,__ATOMIC_RELAXED)<48 &&
           __atomic_fetch_add(&receipts,1,__ATOMIC_RELAXED)<48) {
            uint64_t wireNs,walkNs,cacheNs,wcNs;
            absolutetime_to_nanoseconds(wireTicks,&wireNs);
            absolutetime_to_nanoseconds(walkTicks,&walkNs);
            absolutetime_to_nanoseconds(cacheTicks,&cacheNs);
            absolutetime_to_nanoseconds(wcTicks,&wcNs);
            IOLog("PONG GPU BO PREP: bytes=%zu spans=%zu wire_us=%llu walk_us=%llu cache_us=%llu wc_us=%llu\n",
                bytes,physicalSpans,wireNs/1000,walkNs/1000,cacheNs/1000,wcNs/1000);
        }
    }
    if(status) {
        if(saved)IODeleteData(saved,NativeAdrenoPhysicalSpan,capacity);
        (void)descriptor->complete();descriptor->release();
        return status;
    }
    *out={descriptor,bytes,saved,savedCount,saved?capacity:0};
    return kIOReturnSuccess;
}
void NativeAdrenoMemory::discardSystem(NativeAdrenoSystemPages *pages)
{
    if(!pages)return;
    // Unadopted pages and detached retired pages are no longer visible to clients.
    if(pages->descriptor) {
        (void)pages->descriptor->complete();
        pages->descriptor->release();
    }
    if(pages->spans)IODeleteData(pages->spans,NativeAdrenoPhysicalSpan,pages->span_capacity);
    *pages={};
}
