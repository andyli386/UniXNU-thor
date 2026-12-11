from pathlib import Path
root=Path(__file__).resolve().parent
code=(root/'verifier-parent.py').read_text()
def replace(a,b):
    global code
    assert code.count(a)==1,a
    code=code.replace(a,b)
replace("v209=runpy.run_path(str(root.parent/'v209-cellular-version/verify-receipt.py'))","out=next(p for p in root.parents if (p/'v209-cellular-version/verify-receipt.py').is_file())\nv209=runpy.run_path(str(out/'v209-cellular-version/verify-receipt.py'))")
replace('def analyze(lines,version):',(root/'followup.py').read_text()+'\n\ndef analyze(lines,version):')
replace('    validated_probe=False','    validated_probe=False\n    followup=None\n    follow_at=None\n    next_rx=FollowupRx()')
replace("        if line.startswith('THOR QRTR V218: '):","""        if line.startswith('THOR QRTR V219: '):
            if followup is not None or reply is None or probe is None or end or head or intent_head or request_head:
                raise ValueError('follow-up summary outside completed HELLO evidence')
            followup=parse(line.removeprefix('THOR QRTR V219: '),
                    'credit grant_end fragments bytes complete version type length src_node src_port dst_node dst_port confirm command control service instance node port valid_server'.split())
            follow_at=at
            continue
        if line.startswith('THOR IPCRTR V219: '):
            if end or head or intent_head or request_head or probe or reply:
                raise ValueError('late follow-up record')
            frames.append(dict(at_us=at,followup=True,**parse(line.removeprefix('THOR IPCRTR V219: '),frame_keys+['value','chunk','left'])))
            continue
        if line.startswith('THOR QRTR V218: '):""")
replace('len(frames)>38:raise ValueError(\'too many frames\')','UNUSED') if False else None
code=code.replace('len(frames)>38','len(frames)>46')
replace('if len(frames)>(38 if reply is not None else 36):','if len(frames)>(46 if followup is not None else 38 if reply is not None else 36):')
replace("        return dict(**detail,status=status,established=established,closed=closed,","") if False else None
replace("        return dict(**detail,status=status,established=established,clean_close=closed,","""            if followup is not None:
                detail['followup_rx']=followup
                if followup['valid_server']:
                    services='one-peer-announcement'
        return dict(**detail,status=status,established=established,clean_close=closed,""")
replace("        if f['op']=='retire':","""        if f.get('followup'):
            if followup is None:
                raise ValueError('follow-up transfer lacks its summary')
            dtx,drx=next_rx.step(f,frames[n-2] if n>=2 else {},frames[n] if n<len(frames) else {},
                                tx,remote,reply_done,rc,closeend)
            tx+=dtx
            rx+=drx
        elif f['op']=='retire':""")
replace("    if used and tail<grant:raise ValueError('data precedes grant consumption')","""    if used and tail<grant:raise ValueError('data precedes grant consumption')
    if followup is not None:
        if not reply_at<=follow_at<=end['at_us']:
            raise ValueError('follow-up summary outside HELLO and terminal receipts')
        next_rx.check_summary(followup,route,reply['local'],tail)""")
(root/'verify-channel-receipt.py').write_text(code)
