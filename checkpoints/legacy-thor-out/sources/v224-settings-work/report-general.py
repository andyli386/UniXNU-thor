"""Align the Settings > General tap with its selected boot's live UIKit and framebuffer events."""
import argparse
import ctypes
import json
import re
import runpy
import struct
from pathlib import Path
from uuid import UUID

OUT=Path(__file__).resolve().parent.parent
clock=runpy.run_path(str(OUT/'v206-cadence/console-clock.py'))
common=clock['common']
fields=lambda s: dict(re.findall(r'\b([a-z_]+)=([^\s]+)',s))
setting=re.compile(r'^PONG SETTINGS\[(\d+)\]: Pong Settings: (.*)$')
markers={
    0x147fb0:(b'currentSelection\0general\0','currentSelection general'),
    0x494c9a00:(b'PSGGeneralController\0','make General controller'),
    0x252dbb5f:(b'PSGGeneralController\0viewDidLoad\0','viewDidLoad'),
    0x252dbc27:(b'PSGGeneralController\0viewIsAppearing:\0','viewIsAppearing'),
}
def decompress(data):
    marker=data[:4]
    if marker==b'bv4-':
        n,=struct.unpack_from('<I',data,4)
        if len(data)<8+n:raise ValueError('truncated clear trace chunk')
        return data[8:8+n]
    if marker!=b'bv41':raise ValueError('unsupported trace compression')
    n,c=struct.unpack_from('<II',data,4)
    if not 0<n<=32*1024**2 or c>len(data)-12:raise ValueError('invalid compressed extent')
    result=ctypes.create_string_buffer(n)
    if decode(result,n,data[12:12+c],c,None,0x101)!=n:raise ValueError('decompression failed')
    return result.raw
def chunks(raw):
    pos=0
    while pos+16<=len(raw):
        tag,_,size=struct.unpack_from('<IIQ',raw,pos)
        pos+=16
        if size>len(raw)-pos:return  # only complete persisted chunks contribute
        yield tag,raw[pos:pos+size]
        pos+=(size+7)&~7
def catalog(data):
    _,offset,count,*_=struct.unpack_from('<8H',data)
    pos=24+offset
    result={}
    for _ in range(count):
        _,_,_,_,a,b,pid,_,_,images,_=struct.unpack_from('<HHHHQIIIIII',data,pos)
        pos+=40+16*images
        subcount,_=struct.unpack_from('<II',data,pos)
        pos+=8+((subcount*6+7)&~7)
        if pos>len(data):raise ValueError('overrun in process catalog')
        result[a,b]=pid
    return result
def firehose(data,pids,threads,numer,denom):
    a,b=struct.unpack_from('<QI',data)
    pid=pids.get((a,b))
    if pid not in threads:return
    size,=struct.unpack_from('<H',data,16);start_ticks,=struct.unpack_from('<Q',data,24)
    pos=32;end=min(len(data),16+size)
    while pos+24<=end and data[pos]:
        kind,_,_,fmt,tid,lo,hi,n=struct.unpack_from('<BBHIQIHH',data,pos);pos+=24
        if n>end-pos:return
        payload=data[pos:pos+n];pos+=n
        for _ in range((-n)&7):
            if pos>=end or data[pos]:break
            pos+=1
        if tid not in threads[pid] or kind!=4 or fmt not in markers:continue
        word,name=markers[fmt]
        if word not in payload:continue
        ticks=start_ticks+lo+(hi<<32)
        yield (pid,tid,(ticks*numer+denom*500)//(denom*1000),name)
def trace(root,boot,rows,threads):
    events=set();files=[]
    for path,record in rows.items():
        if not path.startswith('db/diagnostics/') or not path.endswith('.tracev3'):continue
        raw=common['recovered'](root,record)
        if len(raw)<224 or raw[144:160]!=boot.bytes:continue
        if struct.unpack_from('<IIQ',raw)!=(0x1000,17,208) or raw[88:94]!=b'22H374' or struct.unpack_from('<II',raw,136)!=(0x6102,24):
            raise ValueError('unsupported OS or clock header: '+path)
        numer,denom=struct.unpack_from('<II',raw,16)
        if not (numer and denom):raise ValueError('missing target timebase')
        files.append(path);pids={}
        for tag,data in chunks(raw):
            if tag==0x600b:pids=catalog(data)
            elif tag==0x600d:
                for sub,inner in chunks(decompress(data)):
                    if sub==0x6001:events.update(firehose(inner,pids,threads,numer,denom))
    return sorted(events),sorted(files)
def one(values):
    return values[0] if len(values)==1 else None
def delta(a,b):
    return b-a if a is not None and b is not None and a<=b else None
def timing(lines):
    taps=[];navigations=[];edges=[];cpus={};windows={};writes=[];prefetch=[]
    for _,line in lines:
        f=fields(line)
        if (m:=setting.fullmatch(line)):
            pid=int(m[1]);s=m[2]
            if s.startswith('nav touch='):
                taps.append((pid,int(f['touch']),int(f['ui_touch_us']),int(f['recv_us']),int(f['push_us'])))
            if s.startswith('Trace nav185 '):
                navigations.append((pid,int(f['tid']),int(f['start_us']),int(f['transition_end_us']),f['op'],f['result'],int(f['id'])))
            if s.startswith('Trace windowcpu223 observer='):
                if not re.fullmatch(r'Trace windowcpu223 observer=(armed|unavailable) budget=32',s):
                    raise ValueError('invalid window observer status')
                continue
            if s.startswith('Trace windowcpu223 '):
                key=(pid,int(f['id']),int(f['tid']),int(f['ui_touch_us']),int(f['push_us']))
                windows.setdefault(key,set()).add(tuple(int(f[k]) for k in ('window_us','main_cpu_us','send_wall_us','send_cpu_us','in_window')))
            if s.startswith('Trace warm223 '):prefetch.append(dict(pid=pid,**f))
            if s.startswith('navcpu223 '):
                key=(pid,int(f['touch']),int(f['recv_us']),int(f['push_us']))
                cpus.setdefault(key,set()).add(tuple(int(f[k]) for k in ('main_cpu_us','send_wall_us','send_cpu_us')))
        if line.startswith('PONG INPUT[') and 'Pong Touch: edge ' in line and f.get('sent')=='1':
            edges.append((int(f['event_us']),int(f['type']),f['finger'],f['contact'],line.split(']')[0]))
        if line.startswith('PONG TOUCH FRAME: '):writes.append((int(f['done_us']),f['fp']))
    return taps,navigations,sorted(edges),cpus,windows,sorted(writes),prefetch
def join(lines,events):
    taps,nav,edges,cpus,windows,writes,prefetch=timing(lines)
    general=[]
    for pid,seq,ui,received,push in sorted(taps,key=lambda x:x[3]):
        pair=one([n for n in nav if n[0]==pid and n[4]=='push' and abs(n[2]-push)<=1000])
        if not pair:continue
        _,tid,start,finish,_,result,nav_id=pair
        named=[(t,s) for p,th,t,s in events if p==pid and th==tid]
        selection=[t for t,s in named if s=='currentSelection general' and received<=t<=push]
        def moment(s,first,last):return min((t for t,k in named if k==s and first<=t<=last),default=None)
        make=moment('make General controller',received,push)
        load=moment('viewDidLoad',received,push)
        # Native paths for nested Settings items can leave General visible. Require the
        # root item's own selection plus a distinct matching lifecycle on the same thread.
        next_nav=min((q[2] for q in nav if q[0]==pid and q[2]>start),default=finish or push)
        upper=min(next_nav,finish) if finish else next_nav
        appearing=moment('viewIsAppearing',push,upper)
        if not selection or (make is None and load is None and appearing is None):continue
        release=one([e for e in edges if e[0]==ui and e[1]==3])
        down=None
        if release:
            previous=[e for e in edges if e[0]<ui and e[2:]==release[2:] and e[1] in (1,3)]
            if previous and previous[-1][1]==1:down=previous[-1][0]
        total=delta(received,push)
        if total is None:raise ValueError('push precedes event receipt')
        cpu=one(list(cpus.get((pid,seq,received,push),set())))
        cpu_stats=None
        if cpu:
            used,send,sendcpu=cpu
            if used < -1 or used>total+3 or send < -1 or send>total or sendcpu < -1 or sendcpu>send+3 or (send==-1 and sendcpu!=-1):
                raise ValueError('CPU intervals disagree with paired tap')
            cpu_stats=dict(main_cpu_us=used if used>=0 else None,delivery_wall_us=send if send>=0 else None,
                           delivery_cpu_us=sendcpu if sendcpu>=0 else None,
                           elapsed_minus_main_cpu_us=max(0,total-used) if used>=0 else None)
        window=one(list(windows.get((pid,nav_id,tid,ui,start),set())))
        window_stats=None
        if window:
            stamp,used,send,sendcpu,inside=window
            wall=delta(stamp,start)
            if stamp<received or wall is None or inside not in (0,1) or used < -1 or used>wall+3 or send < -1 or send>wall or sendcpu < -1 or sendcpu>send+3 or (send==-1 and sendcpu!=-1) or (inside and (send,sendcpu)!=(-1,-1)):
                raise ValueError('UIWindow CPU intervals disagree with paired touch and nav185')
            window_stats=dict(window_us=stamp,push_us=start,window_to_push_us=wall,
                              main_cpu_us=used if used>=0 else None,delivery_wall_us=send if send>=0 else None,
                              delivery_cpu_us=sendcpu if sendcpu>=0 else None,in_window=bool(inside),
                              elapsed_minus_main_cpu_us=max(0,wall-used) if used>=0 else None)
        before=[w for w in writes if w[0]<=ui]
        last_same=next((w[0] for w in reversed(writes) if before and ui<=w[0]<=push and w[1]==before[-1][1]),None)
        after=next((w[0] for w in writes if before and ui<=w[0]<=upper and w[1]!=before[-1][1]),None)
        general.append(dict(pid=pid,tid=tid,touch=seq,down_us=down,up_us=ui if release else None,
            ui_touch_us=ui,received_us=received,selection_us=min(selection),general_controller_us=make,
            view_did_load_us=load,push_us=push,view_is_appearing_us=appearing,
            transition_end_us=finish if result=='finished' else None,down_to_up_us=delta(down,ui),
            up_to_receive_us=delta(ui,received) if release else None,receive_to_push_us=total,
            down_to_push_us=delta(down,push),up_to_push_us=delta(ui,push) if release else None,
            down_to_view_is_appearing_us=delta(down,appearing),last_sample_matching_pretouch_us=last_same,
            first_sample_differing_from_pretouch_us=after,first_visible_general_pixel_us=None,
            cpu=cpu_stats,window_cpu=window_stats))
    return dict(general=general,prefetch=prefetch)
def report(root,boot):
    root=Path(root).resolve();m=json.loads((root/'manifest.json').read_bytes())
    if not m['verified_zero_writes'] or (root/'capture.status').read_text().strip()!='0':raise ValueError('capture incomplete')
    known=runpy.run_path(str(root/'history.py'))['inventory'](root,m['volumes']['Data']['files'])
    uid=str(boot).upper()
    if not any(uid in v for k,v in known.items() if k.startswith('corroborated_v')):raise ValueError('uncorroborated boot')
    rows=common['records_for'](root)
    lines,latest,later=clock['console'](root,rows,uid)
    threads={}
    for pid,tid,*_ in timing(lines)[1]:threads.setdefault(pid,set()).add(tid)
    allrows={r['path']:r for g in m['volumes']['Data'].values() if isinstance(g,list) for r in g if isinstance(r,dict) and r.get('path') and r.get('sha256')}
    events,files=trace(root,boot,allrows,threads)
    return dict(boot=uid,matched_trace_files=files,later_boots=later,**join(lines,events))
decoder=ctypes.CDLL('/usr/lib/libcompression.dylib')
decode=decoder.compression_decode_buffer
decode.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.c_int]
decode.restype=ctypes.c_size_t
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('capture',type=Path);parser.add_argument('boot',type=UUID)
    args=parser.parse_args()
    print(json.dumps(report(args.capture,args.boot),indent=2))
