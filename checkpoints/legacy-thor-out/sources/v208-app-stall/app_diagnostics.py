"""Collect persisted app transition evidence and crash reports in the same read-only APFS session."""
from pathlib import Path
import re
import uuid

CRASH_ROOTS=('mobile/Library/Logs/CrashReporter','logs/CrashReporter','Library/Logs/DiagnosticReports')
CONTEXT_ROOTS=('mobile/Library/FrontBoard','mobile/Library/Biome/streams/public/App.InFocus',
               'mobile/Library/Biome/streams/restricted/App.InFocus')
TRACE_ROOTS=tuple('db/diagnostics/'+name for name in ('Persist','HighVolume','Special','Signpost','timesync'))

def latest_boot(core_files):
    result={}
    for row in core_files:
        if row['path'] not in ('logs/PongConsole.txt','logs/PongConsole-v172.txt') or 'sha256' not in row:
            continue
        edge=row['crash_replay']['recovered']
        if not edge or edge['offset']!=0:continue
        raw=(Path('Data')/row['path']).read_bytes()[:edge['length']]
        markers=re.findall(rb'^Pong console capture BEGIN boot=([A-Fa-f0-9-]{36}) pid=\d+ first=\d+\n',raw,re.M)
        if markers:result[row['path']]=uuid.UUID(markers[-1].decode())
    return set(result.values()).pop() if len(set(result.values()))==1 else None

def selected_files(volume,container,boot):
    names=set()
    for folder in (*CRASH_ROOTS,*CONTEXT_ROOTS):
        hit=volume.lookup(folder)
        if not hit:continue
        todo=[(folder,hit[0])]
        seen=set()
        while todo:
            path,oid=todo.pop()
            if oid in seen:continue
            seen.add(oid)
            for name,child,kind in volume.dir_entries(oid):
                if name in ('.','..') or '/' in name:continue
                rel=path+'/'+name
                if kind==4:
                    todo.append((rel,child))
                elif kind==8 and (folder not in CRASH_ROOTS or name.lower().endswith(
                          ('.ips','.ips.synced','.panic','.hang','.spin','.crash','.diag','.diag.synced'))):
                    names.add(rel)
    trace_index={}
    for folder in TRACE_ROOTS:
        hit=volume.lookup(folder)
        if not hit:continue
        rows=[]
        for name,oid,kind in volume.dir_entries(hit[0]):
            if kind!=8 or name in ('.','..') or '/' in name:continue
            ino=volume.inode(oid)
            belongs=False
            if boot:
                first=next((p for logical,count,p in volume.extents(ino.private_id) if logical==0 and count and p),None)
                hdr=container.blocks.raw(first,1) if first else b''
                belongs=boot.bytes in hdr or boot.bytes_le in hdr
            rows.append(dict(name=name,bytes=ino.size,matching_header=belongs))
            if belongs or (folder.endswith('/timesync') and ino.size<65536):
                names.add(folder+'/'+name)
        trace_index[folder]=rows
    names.update(('db/diagnostics/version.plist','db/diagnostics/logd.0.log',
                  'mobile/Library/SpringBoard/RecentAppLayouts.pb.lzfse'))
    return sorted(names),trace_index
