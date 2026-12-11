from pathlib import Path
f=Path("test-close.py")
s=f.read_text()
replacements={
'release_descriptor=extract(': 'complete_close=extract("NativeAdrenoUserClient.cpp","IOReturn NativeAdrenoUserClient::completeCloseDescriptors(")\nrelease_descriptor=extract(',
'prepared_=false, quarantined_=false, system_=false;': 'prepared_=false, quarantined_=false, system_=false;',
'    unsigned device_references_=0;': '    unsigned device_references_=0;\n    bool write_combined_=false;',
'bool used=false; unsigned mapping_leases=0;': 'bool used=false; unsigned mapping_leases=0; IOMemoryDescriptor *closeDescriptor=nullptr;',
'    struct CloseDescriptors {IOMemoryDescriptor **entries; size_t capacity; size_t count=0;};\n': '',
'    IOReturn close() {assert(!liveObjects());open_=false;return 0;}': '    IOReturn close() {assert(!liveObjects() && !entries[0].closeDescriptor && !entries[1].closeDescriptor);open_=false;return 0;}',
'IOReturn releaseAll(const NativeAdrenoRingClock *,uint32_t,CloseDescriptors *detached=nullptr);': 'IOReturn releaseAll(const NativeAdrenoRingClock *,uint32_t,bool stageCloseDescriptors=false);\n    IOReturn completeCloseDescriptors(size_t &,size_t &);',
'source+=release_descriptor+"\\n"+release_list+"\\n"+close_client': 'source+=release_descriptor+"\\n"+release_list+"\\n"+complete_close+"\\n"+close_client',
'    assert(!core.liveObjects() && !g.slots[0]);': '    assert(!core.liveObjects() && g.slots[0]);',
'    assert(!status && connection.terminated);': '    assert(status==kIOReturnBusy && !connection.terminated);',
'    assert(!connection.live_ && !connection.closeActive_);': '    assert(connection.live_ && !connection.closeActive_ && g.slots[0]);\n    assert(!core.entries[0].closeDescriptor && core.entries[1].closeDescriptor==&imported);\n    imported.result=0;\n    assert(!connection.clientClose() && connection.terminated && !connection.live_ && !g.slots[0]);\n    assert(imported.completeCount==2 && imported.releaseCount==1);',
'    assert(imported.completeCount==1 && imported.releaseCount==0);\n    assert(partial': '    assert(imported.completeCount==2 && imported.releaseCount==1);\n    assert(partial',
'complete failure retaining reference, and partial teardown.': 'complete failure retaining reference and retry, and partial teardown.',
}
for before,after in replacements.items():
    assert before in s,before
    s=s.replace(before,after)
f.write_text(s)

