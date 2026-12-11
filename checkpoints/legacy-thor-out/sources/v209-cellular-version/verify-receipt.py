#!/usr/bin/env python3
"""Validate recovered V209 VERSION transcripts and report the independent signed PAS4 lifecycle."""
import argparse
import json
from pathlib import Path
import re
import runpy
from uuid import UUID

root=Path(__file__).resolve().parent.parent
clock=runpy.run_path(str(root/'v206-cadence/console-clock.py'))
pas_verify=runpy.run_path(str(root/'v207-cellular-shutdown/verify-trial.py'))['verify']
prefix='THOR GLINK V209: '
outcomes={'agreed','timeout','epoch','blocked','unsupported','no-cold','evidence-missing','budget'}
fields_frame='frame op cmd version features tx_head rx_tail'.split()
fields_end='final offer peer_version peer_features sent_ack matching_ack frames managed tx_head rx_tail blocked_cmd tx_tail rx_head'.split()

def parse(line,keys):
    fields={}
    for word in line[len(prefix):].split():
        key,sep,value=word.partition('=')
        if not sep or key in fields or key not in keys:raise ValueError('malformed or duplicate V209 field')
        if key not in ('op','final'):
            if not re.fullmatch(r'(0|[1-9][0-9]*|0x[0-9a-fA-F]+)',value):raise ValueError('malformed unsigned count')
            value=int(value,0)
            if value>0xffffffff:raise ValueError('value exceeds uint32')
        fields[key]=value
    if set(fields)!=set(keys):raise ValueError('missing V209 fields')
    return fields

def decode(lines):
    frames=[];end=None
    for t,l in lines:
        if not l.startswith(prefix):continue
        if end:raise ValueError('receipt after terminal result')
        if l.startswith(prefix+'frame='):
            frames.append(dict(at_us=t,**parse(l,fields_frame)))
        elif l.startswith(prefix+'final='):
            end=dict(at_us=t,**parse(l,fields_end))
        else:raise ValueError('unrecognized V209 receipt')
    out=dict(frames=frames,final=end,version_agreed=False,channel_established='not established by this trial',
             cellular_registration='not tested by this trial')
    if not frames and not end:return dict(out,status='not-observed')
    if not end:return dict(out,status='incomplete',error='missing final receipt')
    if end['final'] not in outcomes or end['frames']>16:raise ValueError('bad terminal state or budget')
    if len(frames)!=end['frames'] or [f['frame'] for f in frames]!=list(range(1,len(frames)+1)):
        return dict(out,status='incomplete',error='missing or noncontiguous frame receipts')
    tx=rx=offers=sent_ack=matched=version=features=0
    expected='offer'
    for f in frames:
        op,cmd,v,mask=(f[k] for k in ('op','cmd','version','features'))
        if v!=1 or cmd not in (0,1):raise ValueError('frame is not a transferred V1 negotiation header')
        if op=='tx':
            if mask or expected!=('ack' if cmd else 'offer'):raise ValueError('unexpected local offer/ACK')
            tx+=8;sent_ack+=cmd;offers+=1-cmd
            expected='rx'
        elif op=='rx':
            if expected!='rx' or not offers:raise ValueError('peer frame out of sequence')
            rx+=8
            if cmd==0:
                version,features=v,mask;expected='ack'
            elif not version or not sent_ack:
                raise ValueError('peer ACK before initial remote VERSION was consumed')
            elif mask:
                expected='offer'
            else:
                matched=1;expected='done'
        else:raise ValueError('unknown transfer direction')
        if f['tx_head']!=tx or f['rx_tail']!=rx:raise ValueError('unexpected frame ring cursors')
    if frames and expected in ('ack','offer'):raise ValueError('missing committed response to consumed frame')
    wanted=dict(offer=offers,sent_ack=sent_ack,matching_ack=matched,peer_version=version,peer_features=features,
                managed=int(bool(frames)),tx_head=tx,rx_tail=rx)
    if any(end[k]!=v for k,v in wanted.items()) or offers>3 or sent_ack>3:raise ValueError('terminal state disagrees with transcript')
    if any(end[k]>=16384 or end[k]%8 for k in ('tx_tail','rx_head')) or end['tx_tail']>tx or end['rx_head']<rx:
        raise ValueError('invalid remote FIFO cursor')
    if (end['final']=='blocked')!=(end['blocked_cmd']!=65535) or end['blocked_cmd']>65535:
        raise ValueError('invalid blocked command')
    agreed=bool(offers and version==1 and sent_ack and matched==1 and tx and end['tx_tail']==tx)
    if end['final']=='agreed' and not agreed:raise ValueError('agreement lacks bilateral exchange or remote TX drain')
    if end['final']=='blocked' and end['blocked_cmd']<2:raise ValueError('blocked command is a VERSION header')
    if frames and end['final'] in ('no-cold','evidence-missing'):
        raise ValueError('pre-bind failure contradicts committed frames')
    if not frames and end['final'] in ('blocked','unsupported','budget'):
        raise ValueError('post-bind terminal state without committed frames')
    return dict(out,status='agreed' if end['final']=='agreed' else 'observed',version_agreed=end['final']=='agreed')

def verify(capture,boot):
    if (capture/'capture.status').read_text().strip()!='0':raise ValueError('acquisition incomplete')
    rows=clock['common']['records_for'](capture);lines,latest,later=clock['console'](capture,rows,boot)
    if not latest or set(latest.values())!={boot} or later:raise ValueError('target does not match latest recovered Darwin boot')
    return report_lines(lines,boot)

def report_lines(lines,boot):
    pas=pas_verify(lines)
    try:
        report=decode(lines)
        if report['frames'] and not (pas['auth_confirmed'] and pas['ready_observed']):
            raise ValueError('active frames without secure PAS authentication and READY from the same boot')
    except ValueError as exc:
        report=dict(status='invalid',version_agreed=False,error=str(exc))
    report['pas4']={k:pas[k] for k in ('auth_confirmed','ready_observed','stop_ack_confirmed','stop_clear_confirmed',
                                       'shutdown_confirmed','aoss_off_confirmed','graceful_stop_confirmed')}
    report['boot']=boot
    return report

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('capture',type=Path);ap.add_argument('boot',type=UUID)
    args=ap.parse_args()
    try: result=verify(args.capture,str(args.boot).upper())
    except (ValueError,OSError,KeyError) as e:result={'status':'invalid','boot':str(args.boot).upper(),'error':str(e)}
    print(json.dumps(result,indent=2));raise SystemExit(0 if result['status']=='agreed' else 3 if result['status']=='invalid' else 2)
