from pathlib import Path
p=Path(__file__).resolve().parent/'verify-channel-receipt.py'
t=(p.parent.parent/'v215-unified'/p.name).read_text()
def sub(a,b):
 global t
 assert t.count(a)==1,a
 t=t.replace(a,b)
sub('    for at,line in lines:', '''    probe=None
    for at,line in lines:
        if line.startswith('THOR QRTR V216: '):
            if probe or end:raise ValueError('duplicate/late RX summary')
            probe=parse(line.removeprefix('THOR QRTR V216: '),'credit grant_end fragments bytes complete version type length port command control'.split())
            continue
        if line.startswith('THOR IPCRTR V216: '):
            if end or head or intent_head or request_head or probe:raise ValueError('late QRTR event')
            f=dict(at_us=at,**parse(line.removeprefix('THOR IPCRTR V216: '),frame_keys+['value','chunk','left']))
            if (f['op'],f['cmd']) not in {('tx',5),('tx',6),('rx',9),('rx',12)}:raise ValueError('unexpected QRTR event')
            frames.append(f)
            continue''')
t=t.replace('len(frames)>28','len(frames)>36')
sub("    def report(", "    if probe and len(frames)>36:raise ValueError('oversized trace')\n    def report(")
sub("return dict(status=status,established=established,clean_close=closed,", "return dict(**({'one_rx':probe} if probe is not None else {}),status=status,established=established,clean_close=closed,")
sub('    ackend=openend=closeend=0','''    credit=grant=asked=used=frags=remaining=0
    done=False
    ackend=openend=closeend=0''')
sub('cmd not in (2,3,4,5,7,8,11)','cmd not in (2,3,4,5,6,7,8,9,11,12)')
sub("not (closeend and ack and ackend) or rc or","not ((closeend or probe) and ack and ackend) or rc or")
sub("            tx+=size\n            if cmd==8:", '''            tx+=16 if cmd==5 else size
            previous=frames[n-2] if n>=2 else {}
            if cmd==5:
                if (not probe or not ack or not ackend or closeend or rc or credit or id!=1 or
                    (previous.get('op'),previous.get('cmd'))!=('rx',7) or
                    f['value']!=asked or not 0<asked<=64 or f['left'] or f['chunk']):raise ValueError('unproven local credit')
                credit=asked
            elif cmd==8 and f.get('value')==1:
                if (not probe or id!=1 or not credit or grant or
                    (previous.get('op'),previous.get('cmd'))!=('tx',5)):raise ValueError('unproven grant')
                grant=tx
            elif cmd==6:
                if (not probe or id!=1 or done or not used or remaining or
                    previous.get('cmd') not in (9,12) or previous['op']!='rx' or
                    f['value']!=1 or f['chunk'] or f['left']):raise ValueError('unproven RX_DONE')
                done=True
            elif cmd==8:''')
sub("            if cmd==7:\n                if", """            if cmd in (9,12):
                nbytes=f['chunk']; left=f['left']
                if (not probe or not grant or id!=remote or rc or done or f['value']!=1 or
                    not 0<nbytes<=credit-used or left>credit-used-nbytes or frags>=4 or
                    (left and frags+1==4) or (cmd!=9 if not frags else cmd!=12 or nbytes+left!=remaining)):
                    raise ValueError('invalid GLINK fragment')
                rx+=8+((nbytes+7)//8)*8
                used+=nbytes;frags+=1;remaining=left
                if not left and (n==len(frames) or (frames[n]['op'],frames[n]['cmd'])!=('tx',6)):return report('partial')
            elif cmd==7 and not closeend:
                if (not probe or id!=remote or not ack or not ackend or rc or credit or
                    not 0<f.get('value',0)<=64):raise ValueError('invalid receiver-side request')
                asked=f['value']
                if n==len(frames) or (frames[n]['op'],frames[n]['cmd'])!=('tx',5):return report('partial')
            elif cmd==7:
                if""")
sub("    if end['at_us']<last:", '''    if probe:
        if (probe['credit'],probe['grant_end'],probe['fragments'],probe['bytes'],probe['complete'])!=(credit,grant,frags,used,int(done)):
            raise ValueError('summary contradicts transport')
        valid=(done and used==52 and probe['version']==1 and probe['length']==20 and
               probe['port'] in (0xfffffffe,0xffff) and 2<=probe['type']<=11 and probe['type']==probe['command'])
        if (probe['control']!=(probe['type'] if valid else 0) or
            (used<32 and any(probe[k] for k in ('version','type','length','port'))) or
            (used<36 and probe['command'])):raise ValueError('unproven QRTR classification')
    if end['at_us']<last:''')
sub("    if ack and tail<openend or ca and tail<closeend:", "    if used and tail<grant:raise ValueError('data precedes grant consumption')\n    if ack and tail<openend or ca and tail<closeend:")
p.write_text(t)
