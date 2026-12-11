from pathlib import Path
import difflib
p=Path(__file__).resolve().parent
rel='device/drivers/PongAdreno/submit/NativeAdrenoPublish.cpp'
old=(p.parent/'v215-unified'/rel).read_text()
def replace(s,needle,new):
 assert s.count(needle)==1, needle
 return s.replace(needle,new)
marker='/* memlog also enables bounded diagnostics'
new=replace(old,marker,'''extern "C" volatile uint64_t native_adreno_vm_phase_us[2][8];

// Read both endpoints inside the same g.lock acquisition. Startup VM maps
// have finished before publication; all live client BO maps share this gate.
struct BoMapPhases {
    uint64_t count, bytes, tables, handoff, preflight;

    static BoMapPhases read()
    {
        const volatile uint64_t *row=native_adreno_vm_phase_us[0];
        return {row[0],row[7],row[3],row[2],row[5]};
    }
    bool finish(IOReturn status,uint64_t expectedBytes)
    {
        const BoMapPhases end=read();
        if(status || end.count<=count || end.count-count!=1 ||
           end.bytes<bytes || end.bytes-bytes!=expectedBytes ||
           end.tables<tables || end.handoff<handoff || end.preflight<preflight)return false;
        tables=end.tables-tables;
        handoff=end.handoff-handoff;
        preflight=end.preflight-preflight;
        return true;
    }
};

'''+marker)
new=replace(new,'    unsigned drain_passes=0, drain_wake_rechecks=0;','''    unsigned drain_passes=0, drain_wake_rechecks=0;
    BoMapPhases mapPhases{};
    bool largeMap=false, mapPhaseValid=false;''')
needle='            status=connection->core_->dispatch(method,input,input_size,output,output_size,&g.clock);'
new=replace(new,needle,'''            timing.largeMap=method==NativeAdrenoMethodBoMap && timing.bytes>=32u*1024u*1024u;
            if(timing.largeMap)timing.mapPhases=BoMapPhases::read();
'''+needle+'''
            if(timing.largeMap)timing.mapPhaseValid=timing.mapPhases.finish(status,timing.bytes);''')
needle='        IOLog("PONG GPU MEM: %s %s pid=%d bytes=%llu spans=%zu elapsed_us=%llu lock_wait_us=%llu lock_hold_us=%llu prep_us=%llu status=0x%x\\n",'
new=replace(new,needle,'''        char phaseText[128];
        const char *suffix="";
        if(largeMap) {
            if(mapPhaseValid) {
                snprintf(phaseText,sizeof phaseText," map_phase_valid=1 tables_us=%llu handoff_us=%llu preflight_us=%llu",
                    (unsigned long long)mapPhases.tables,(unsigned long long)mapPhases.handoff,
                    (unsigned long long)mapPhases.preflight);
                suffix=phaseText;
            } else suffix=" map_phase_valid=0";
        }
'''+needle.replace('0x%x\\n','0x%x%s\\n'))
new=replace(new,'            static_cast<unsigned>(status));\n        if(!strcmp(operation,"free"))','            static_cast<unsigned>(status),suffix);\n        if(!strcmp(operation,"free"))')
(p/'NativeAdrenoPublish.cpp').write_text(new)
(p/'v216-map-phases.patch').write_text(''.join(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+rel,tofile='b/'+rel)))
