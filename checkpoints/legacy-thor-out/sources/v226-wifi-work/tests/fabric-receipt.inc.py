fabric_v226=re.compile(r'THOR WLAN V226: fabric=([a-z-]+) before='+word+' active='+word+' after='+word+' owned='+word+' aggre0='+word+' aggre1='+word+' tbu='+word+r' restored=([01])')
def verify(lines, stock_verified_at):
    lines=list(lines)
    records=[(t,s) for t,s in lines if s.startswith('THOR WLAN V226:')]
    if not records:return verify_pipe(lines,stock_verified_at)
    if len(records)!=1:raise ValueError('duplicate fabric evidence')
    t,s=records[0]
    m=fabric_v226.fullmatch(s)
    if not m:raise ValueError('invalid fabric record')
    state=m[1];before,active,after,owned,a0,a1,tbu,restored=[int(i,0) for i in m.groups()[1:]]
    mask=0x81800
    if max(before,active,after,owned,a0,a1,tbu)>absent:raise ValueError('invalid register')
    noio={'not-run','map-unavailable','vote-unavailable'}
    used={'fabric-voted','vote-unconfirmed','restore-unconfirmed'}
    if state not in noio|used:raise ValueError('unknown fabric state')
    retained=state=='restore-unconfirmed'
    ref=verify_pipe(lines,stock_verified_at,retained)
    pipe=ref.get('pipe_parent',{})
    if not pipe or t<max(ts for ts,s in lines if s.startswith('THOR WLAN V225:')):raise ValueError('missing/late PIPE receipt')
    selected=pipe['state']=='external-selected'
    if (state!='not-run')!=selected:raise ValueError('fabric access before external PIPE mux restore')
    if state in noio:
        if (before,active,after,owned,a0,a1,tbu,restored)!=(absent,absent,absent,0,absent,absent,absent,0):raise ValueError('unexpected MMIO')
    else:
        if before==absent or owned != mask & ~before:raise ValueError('fabric ownership')
        if bool(restored)!=(after!=absent and not (after^before)&mask):raise ValueError('fabric rollback')
        voted=active!=absent and active&mask==mask
        if state=='fabric-voted' and not voted:raise ValueError('aggregate votes missing')
        if state=='vote-unconfirmed' and voted:raise ValueError('unexpected AP votes')
        if not voted and (a0,a1,tbu)!=(absent,absent,absent):raise ValueError('sampled branches with votes missing')
        if retained!=bool(owned and not restored):raise ValueError('fabric retention error')
        if retained and (ref['bus']!='child-restore-failed' or ref['reference_restored'] or ref['bus_restored']):raise ValueError('parent(s) released')
    ref['fabric']=dict(at_us=t,state=state,before=hex(before),active=hex(active),after=hex(after),owned=hex(owned),cbcr=list(map(hex,(a0,a1,tbu))),restored=bool(restored))
    return ref
