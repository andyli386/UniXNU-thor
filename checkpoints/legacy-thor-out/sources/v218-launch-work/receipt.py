from pathlib import Path
import difflib,json,subprocess,os
p=Path(__file__).resolve().parent
out=p/'receipt'
out.mkdir(exist_ok=True)
rel='device/drivers/PongAdreno/submit/NativeAdrenoPublish.cpp'
old=(p.parent/'v217-unified'/rel).read_text()
new=old
def change(a,b):
    global new
    assert new.count(a)==1, a
    new=new.replace(a,b)
new=new.replace('BoMapPhases','BoVmPhases')
change('uint64_t count, bytes, tables, handoff, preflight;', '''enum Operation { Map, Unmap };
    uint64_t count, bytes, tables, handoff, lastPhase, total;''')
change('static BoVmPhases read()', 'static BoVmPhases read(Operation operation)')
change('const volatile uint64_t *row=native_adreno_vm_phase_us[0];\n        return {row[0],row[7],row[3],row[2],row[5]};','''const volatile uint64_t *row=native_adreno_vm_phase_us[operation];
        const uint64_t tables=row[3],handoff=row[2],lastPhase=row[5];
        const uint64_t total=operation==Unmap?row[1]+handoff+tables+row[4]+lastPhase:0;
        return {row[0],row[7],tables,handoff,lastPhase,total};''')
change('bool finish(IOReturn status,uint64_t expectedBytes)','bool finish(Operation operation,IOReturn status,uint64_t expectedBytes)')
change('const BoVmPhases end=read();','const BoVmPhases end=read(operation);')
change('end.preflight<preflight','end.lastPhase<lastPhase || end.total<total')
change('preflight=end.preflight-preflight;', 'lastPhase=end.lastPhase-lastPhase;\n        total=end.total-total;')
change('BoVmPhases mapPhases{};\n    bool largeMap=false, mapPhaseValid=false;', '''BoVmPhases phases{};
    bool largeMap=false,largeFree=false,phaseValid=false;''')
new=new.replace('if(mapPhaseValid)', 'if(phaseValid)').replace('mapPhases.tables','phases.tables').replace('mapPhases.handoff','phases.handoff').replace('mapPhases.preflight','phases.lastPhase')
change('        if(!strcmp(operation,"free"))\n            IOLog(','''        if(!strcmp(operation,"free")) {
            suffix="";
            if(largeFree) {
                if(phaseValid) {
                    snprintf(phaseText,sizeof phaseText," vm_us=%llu acquire_us=%llu tables_us=%llu retire_us=%llu",
                        (unsigned long long)phases.total,(unsigned long long)phases.handoff,
                        (unsigned long long)phases.tables,(unsigned long long)phases.lastPhase);
                    suffix=phaseText;
                } else suffix=" vm_unmap_unavailable=1";
            }
            IOLog(''')
change('bofree_v177_rechecks=%u\\n",','bofree_v177_rechecks=%u%s\\n",')
change('deferred_unwire?1u:0u,drain_wake_rechecks);','deferred_unwire?1u:0u,drain_wake_rechecks,suffix);\n        }')
change('if(timing.largeMap)timing.mapPhases=BoVmPhases::read();','''timing.largeFree=method==NativeAdrenoMethodBoFree && timing.bytes>=16u*1024u*1024u;
            const auto operation=timing.largeFree?BoVmPhases::Unmap:BoVmPhases::Map;
            if(timing.largeMap || timing.largeFree)timing.phases=BoVmPhases::read(operation);''')
change('if(timing.largeMap)timing.mapPhaseValid=timing.mapPhases.finish(status,timing.bytes);','''if(timing.largeMap || timing.largeFree)timing.phaseValid=timing.phases.finish(operation,status,timing.bytes);''')
change('// Read both endpoints inside the same g.lock acquisition. Startup VM maps\n// have finished before publication; all live client BO maps share this gate.','''// Live map and unmap updates serialize with both snapshots on the same g.lock.
    // Each row counts completed VM transactions. A free can succeed without any unmap.'''.replace('\n    //','\n//'))
(out/'NativeAdrenoPublish.cpp').write_text(new)
(p/'v218-free-phase-receipt.patch').write_text(''.join(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+rel,tofile='b/'+rel)))
report=json.loads((p.parent/'v217-unified/build-tree/build/pong-adreno/build-report.json').read_text())
cmd=next(c for c in report['commands'] if any(x.endswith('/NativeAdrenoPublish.cpp') for x in c)).copy()
cmd.insert(cmd.index('-c'),'-I'+str((p.parent/'v217-unified'/rel).parent))
cmd[cmd.index('-c')+1]=str(out/'NativeAdrenoPublish.cpp');cmd[cmd.index('-o')+1]=str(out/'NativeAdrenoPublish.o')
subprocess.run(cmd,env=dict(os.environ,DEVELOPER_DIR='/Applications/Xcode.app/Contents/Developer'),check=True)
