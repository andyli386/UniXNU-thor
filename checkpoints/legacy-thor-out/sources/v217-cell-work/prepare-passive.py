from pathlib import Path
root=Path(__file__).resolve().parent
base=root.parent/'v216-unified'
rel=Path('device/drivers/PongPower')
def replace(file,old,new):
    p=root/rel/file
    src=(base/rel/file).read_text()
    assert src.count(old)==1
    p.write_text(src.replace(old,new))
replace('ThorMssVersionKernel.inc','                  q.used>=36?q.word(32):0,q.control());','''                  q.used>=36?q.word(32):0,q.control());
            // Route and endpoint metadata only after receipt of an entire classified message.
            // HELLO and the other control types carry no server announcement here.
            if (const unsigned kind=q.control()) {
                const bool server=kind==4;
                IOLog("THOR QRTR V217: type=%u src_node=%u src_port=%u dst_node=%u service=%u instance=%u node=%u port=%u\\n",
                      kind,q.word(8),q.word(12),q.word(24),server?q.word(36):0,server?q.word(40):0,
                      server?q.word(44):0,server?q.word(48):0);
            }''')
p=root/'verify-channel-receipt.py'
s=(base/'verify-channel-receipt.py').read_text().replace('    probe=None','    route=None\n    probe=None',1)
s=s.replace("        if line.startswith('THOR QRTR V216: '):","""        if line.startswith('THOR QRTR V217: '):
            if route is not None or probe is None or end:raise ValueError('route outside received packet')
            route=parse(line.removeprefix('THOR QRTR V217: '),
                        'type src_node src_port dst_node service instance node port'.split())
            continue
        if line.startswith('THOR QRTR V216: '):""",1)
s=s.replace("""        return dict(**({'one_rx':probe} if validated_probe else {}),status=status,established=established,clean_close=closed,
                    qrtr_services='unobserved',sim_and_registration='untested',""","""        detail={}
        services='unobserved'
        if validated_probe:
            detail['one_rx']=probe
            if route is not None:
                detail['route']=route
                if (route['type']==4 and route['service'] and route['src_node']==route['node']!=0xffffffff
                    and route['port'] not in (0,0xffff,0xfffffffe,0xffffffff)
                    and route['src_port'] in (0xffff,0xfffffffe)):
                    services='one-peer-announcement'
        return dict(**detail,status=status,established=established,clean_close=closed,
                    qrtr_services=services,sim_and_registration='untested',""",1)
s=s.replace("    if end['at_us']<last:", """        if route is not None and (not valid or not done or route['type']!=probe['control'] or
            (route['type']!=4 and any(route[k] for k in ('service','instance','node','port')))):
            raise ValueError('route has no matching full control message')
    if end['at_us']<last:""",1)
p.write_text(s)
p=root/'tests/verify.py'
s=(root.parent/'v216-cell-work/tests/verify.py').read_text().replace("v215-unified","v216-unified").replace("b'THOR QRTR V216: credit='","b'THOR QRTR V216: credit=',b'THOR QRTR V217: type='").replace("0001-bounded-qrtr-receive.patch","0001-qrtr-route-receipt.patch")
p.write_text(s)
