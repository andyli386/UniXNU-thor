from pathlib import Path
import difflib
import hashlib
import json
import sys


source, stage = map(Path, sys.argv[1:])
changes = {}


def replace_exact(text, old, new):
    if text.count(old) != 1:
        raise SystemExit("unexpected base text: " + old.splitlines()[0])
    return text.replace(old, new)


def prepare_header(text):
    text = replace_exact(text, """struct NativeAdrenoSubmitBuffer {
    uint64_t handle;
    uint64_t iova;
    size_t bytes;      /* Complete indirect-buffer range in bytes. */
};
""", """struct NativeAdrenoSubmitBuffer {
    uint64_t handle;
    uint64_t iova;
    size_t bytes;      /* Complete indirect-buffer range in bytes. */
};
/* Optional internal diagnostics, filled only on failure. Index refers to the
 * original submission records. An absent index identifies a batch-level check. */
struct NativeAdrenoSubmitReject {
    const char *check = nullptr;
    size_t index = SIZE_MAX;
    size_t mappingBytes = 0;
};
""")
    return replace_exact(text, "uint32_t *fence,uint64_t window_start=0,uint64_t window_bytes=0);",
        "uint32_t *fence,uint64_t window_start=0,uint64_t window_bytes=0,\n        NativeAdrenoSubmitReject *rejection=nullptr);")


def prepare_submit(text):
    start = text.index("IOReturn NativeAdrenoSubmit::submit(")
    end = text.index("IOReturn NativeAdrenoSubmit::observeFence(", start)
    body = text[start:end]
    body = replace_exact(body, """    uint32_t queue,uint32_t *fence,uint64_t window_start,uint64_t window_bytes)
{
    if(!fence)return kIOReturnBadArgument;*fence=0;
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    if(!buffers || !count || count>SubmitMaxBuffers)return kIOReturnBadArgument;
    if(window_bytes && window_start>UINT64_MAX-window_bytes)return kIOReturnBadArgument;
""", """    uint32_t queue,uint32_t *fence,uint64_t window_start,uint64_t window_bytes,
    NativeAdrenoSubmitReject *rejection)
{
    const auto reject = [rejection](const char *check, IOReturn status,
        size_t index=SIZE_MAX, size_t mappingBytes=0) {
        if (rejection) *rejection={check,index,mappingBytes};
        return status;
    };
    if(!fence)return reject("fence-output",kIOReturnBadArgument);
    *fence=0;
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    if(!buffers || !count || count>SubmitMaxBuffers)
        return reject("internal-count",kIOReturnBadArgument);
    if(window_bytes && window_start>UINT64_MAX-window_bytes)
        return reject("window-overflow",kIOReturnBadArgument);
""")
    body = replace_exact(body, """        if(!buffer.handle || !buffer.bytes || (buffer.bytes&3) || buffer.bytes>SubmitMaxIbBytes)
            return kIOReturnBadArgument;
""", """        if(!buffer.handle)return reject("vm-handle-zero",kIOReturnBadArgument,i);
        if(!buffer.bytes || (buffer.bytes&3))
            return reject("ib-alignment",kIOReturnBadArgument,i);
        if(buffer.bytes>SubmitMaxIbBytes)
            return reject("ib-size-limit",kIOReturnBadArgument,i);
""")
    body = replace_exact(body, """        if(status)return status;
        if(window_bytes && (iova<window_start || iova-window_start>=window_bytes ||
            bytes>window_bytes-(iova-window_start)))return kIOReturnBadArgument;
        if(!(permissions&ArmSmmu4KRead) || buffer.iova<iova ||
            buffer.iova-iova>bytes || buffer.bytes>bytes-(buffer.iova-iova))return kIOReturnBadArgument;
""", """        if(status)return reject("vm-describe",status,i);
        if(window_bytes && (iova<window_start || iova-window_start>=window_bytes ||
            bytes>window_bytes-(iova-window_start)))
            return reject("vm-aperture",kIOReturnBadArgument,i,bytes);
        if(!(permissions&ArmSmmu4KRead))
            return reject("vm-read-permission",kIOReturnBadArgument,i,bytes);
        if(buffer.iova<iova)
            return reject("ib-before-map",kIOReturnBadArgument,i,bytes);
        if(buffer.iova-iova>bytes)
            return reject("ib-start-past-map",kIOReturnBadArgument,i,bytes);
        if(buffer.bytes>bytes-(buffer.iova-iova))
            return reject("ib-end-past-map",kIOReturnBadArgument,i,bytes);
""")
    body = replace_exact(body, """    IOReturn swept=retireCompleted();
    if(swept)return swept;
""", """    IOReturn swept=retireCompleted();
    if(swept)return reject("retire-prior",swept);
""")
    body = replace_exact(body, """            while(i) {vm_->retireJobAfterCompletion(handles[--i]);++stats_.references_retired;}
            return status;
""", """            const uint64_t refused=handles[i];
            while(i) {vm_->retireJobAfterCompletion(handles[--i]);++stats_.references_retired;}
            for(size_t record=0;record<count;++record)
                if(buffers[record].handle==refused)return reject("vm-hold",status,record);
            return reject("vm-hold",status);
""")
    body = replace_exact(body, """        for(size_t i=0;i<handle_count;++i) {vm_->retireJobAfterCompletion(handles[i]);++stats_.references_retired;}
        return status;
""", """        for(size_t i=0;i<handle_count;++i) {vm_->retireJobAfterCompletion(handles[i]);++stats_.references_retired;}
        return reject("vm-publish",status);
""")
    body = replace_exact(body, """        while(handle_count) {vm_->retireJobAfterCompletion(handles[--handle_count]);++stats_.references_retired;}
        return status;
""", """        while(handle_count) {vm_->retireJobAfterCompletion(handles[--handle_count]);++stats_.references_retired;}
        return reject("ring-submit",status);
""")
    return text[:start] + body + text[end:]


def prepare_client(text):
    text = replace_exact(text, 'extern "C" int proc_selfpid(void);',
        '''extern "C" int proc_selfpid(void);
#if PONG_GUEST_22H374
extern "C" void proc_selfname(char *,int);
#endif''')
    anchor = "IOReturn NativeAdrenoUserClient::submitRecords(const void *input,uint32_t capacity,"
    start = text.index(anchor)
    end = text.index("int32_t NativeAdrenoUserClient::submitPriority()", start)
    body = text[start:end]
    body = replace_exact(body, """    if(capacity>NativeAdrenoAbiMaxBatchBuffers || !request->buffer_count || request->buffer_count>capacity ||
        request->reserved)return kIOReturnBadArgument;
    if(request->queue>=NativeAdrenoAbiMaxQueues || !queues_[request->queue].active)
        return kIOReturnBadArgument;
""", """    const auto reject = [capacity,request](const char *check, IOReturn status=kIOReturnBadArgument,
        size_t index=SIZE_MAX, const NativeAdrenoAbiSubmitBuffer *wire=nullptr, size_t mappingBytes=0) {
        if(status==kIOReturnBadArgument)
            reportBadSubmit(capacity==NativeAdrenoAbiMaxBatchBuffers?NativeAdrenoMethodSubmitBatch:
                NativeAdrenoMethodSubmit,check,request->queue,request->buffer_count,index,wire,mappingBytes);
        return status;
    };
    if(capacity>NativeAdrenoAbiMaxBatchBuffers || !request->buffer_count || request->buffer_count>capacity)
        return reject("wire-count");
    if(request->reserved)return reject("wire-reserved");
    if(request->queue>=NativeAdrenoAbiMaxQueues)return reject("queue-index");
    if(!queues_[request->queue].active)return reject("queue-inactive");
""")
    body = replace_exact(body, "if(!clock)return kIOReturnBadArgument;", 'if(!clock)return reject("wait-clock");')
    body = replace_exact(body, "if(waited)return waited;", 'if(waited)return reject("wait-fence",waited);')
    body = replace_exact(body, """        if(!wire.bytes || (wire.bytes&3))return kIOReturnBadArgument;
        Entry *entry=find(wire.handle);
        if(!entry || !entry->mapped_state)return kIOReturnBadArgument;
""", """        if(!wire.bytes || (wire.bytes&3))return reject("wire-length",kIOReturnBadArgument,i,&wire);
        Entry *entry=find(wire.handle);
        if(!entry)return reject("wire-handle-missing",kIOReturnBadArgument,i,&wire);
        if(!entry->mapped_state)return reject("wire-handle-unmapped",kIOReturnBadArgument,i,&wire);
""")
    body = replace_exact(body, """    const IOReturn status=submit_->submit(buffers,request->buffer_count,
        queue_base_+static_cast<uint32_t>(request->queue),&fence,window_start_,window_bytes_);
    if(status)return status;
""", """    NativeAdrenoSubmitReject failure;
    const IOReturn status=submit_->submit(buffers,request->buffer_count,
        queue_base_+static_cast<uint32_t>(request->queue),&fence,window_start_,window_bytes_,&failure);
    if(status==kIOReturnBadArgument) {
        NativeAdrenoAbiSubmitBuffer wire{};
        const bool hasRecord=failure.index<request->buffer_count;
        if(hasRecord)
            memcpy(&wire,static_cast<const uint8_t *>(input)+sizeof(header)+failure.index*sizeof(wire),sizeof(wire));
        return reject(failure.check?failure.check:"submit-unclassified",status,
            failure.index,hasRecord?&wire:nullptr,failure.mappingBytes);
    }
    if(status)return status;
""")
    logger = """/* Keep a bounded log for backboardd even when switcher telemetry was not armed.
 * Handles are connection-local tokens. No GPU addresses or command data are logged. */
static void reportBadSubmit(uint32_t method,const char *check,uint64_t queue,uint32_t count,
    size_t index=SIZE_MAX,const NativeAdrenoAbiSubmitBuffer *wire=nullptr,size_t mappingBytes=0)
{
#if PONG_GUEST_22H374
    char name[32]{};
    proc_selfname(name,sizeof(name));
    if(strcmp(name,"backboardd"))return;
    static unsigned reports;
    unsigned used=__atomic_load_n(&reports,__ATOMIC_RELAXED);
    do {
        if(used>=16)return;
    } while(!__atomic_compare_exchange_n(&reports,&used,used+1,true,__ATOMIC_RELAXED,__ATOMIC_RELAXED));
    IOLog("PONG GPU SUBMIT REJECT V160: pid=%d method=%u queue=%llu count=%u check=%s ib=%d handle=%llu bytes=%llu mapping_bytes=%llu\\n",
        proc_selfpid(),method,(unsigned long long)queue,count,check,index==SIZE_MAX?-1:(int)index,
        (unsigned long long)(wire?wire->handle:0),(unsigned long long)(wire?wire->bytes:0),
        (unsigned long long)mappingBytes);
#else
    (void)method;(void)check;(void)queue;(void)count;(void)index;(void)wire;(void)mappingBytes;
#endif
}
"""
    text = text[:start] + logger + body + text[end:]
    return replace_exact(text, """    if(input_size!=expected_in || output_size!=expected_out)return kIOReturnBadArgument;
    if((expected_in && !input) || (expected_out && !output))return kIOReturnBadArgument;
""", """    if(input_size!=expected_in || output_size!=expected_out) {
        if(method==NativeAdrenoMethodSubmit || method==NativeAdrenoMethodSubmitBatch)
            reportBadSubmit(method,input_size!=expected_in?"input-size":"output-size",UINT64_MAX,0);
        return kIOReturnBadArgument;
    }
    if((expected_in && !input) || (expected_out && !output)) {
        if(method==NativeAdrenoMethodSubmit || method==NativeAdrenoMethodSubmitBatch)
            reportBadSubmit(method,!input?"input-null":"output-null",UINT64_MAX,0);
        return kIOReturnBadArgument;
    }
""")


stages = {
    "submit/NativeAdrenoSubmit.h": prepare_header,
    "submit/NativeAdrenoSubmit.cpp": prepare_submit,
    "submit/NativeAdrenoUserClient.cpp": prepare_client,
}
patch_parts = []
for name, edit in stages.items():
    old = (source / name).read_text()
    current = edit(old)
    part = "".join(difflib.unified_diff(
        old.splitlines(keepends=True), current.splitlines(keepends=True),
        fromfile="a/" + name, tofile="b/" + name,
    ))
    patch_parts.append("diff --git a/" + name + " b/" + name + "\n" + part)
    output = stage / "sources" / name
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(current)
    changes[name] = {"before": hashlib.sha256(old.encode()).hexdigest(),
                     "after": hashlib.sha256(current.encode()).hexdigest()}
(stage / "gpu160-adreno.patch").write_text("".join(patch_parts))
(stage / "gpu160-adreno-files.json").write_text(json.dumps(changes, indent=2) + "\n")
