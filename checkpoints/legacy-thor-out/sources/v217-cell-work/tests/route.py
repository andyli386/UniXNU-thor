from pathlib import Path
import runpy
prev=runpy.run_path(str(Path(__file__).with_name('qrtr-receipt.py')))
trace,analyze,version=map(prev.get,['trace','analyze','version'])
def rows(typ=4,src=0,port=8,node=0,service=13,instance=3,srcport=0xfffffffe):
    r=trace(typ=typ);t=r[-2][0]
    route=f'THOR QRTR V217: type={typ} src_node={src} src_port={srcport} dst_node=1 service={service} instance={instance} node={node} port={port}'
    return r[:-1]+[(t,route)]+r[-1:]
assert analyze(rows(),version)['qrtr_services']=='one-peer-announcement'
for args in [dict(src=1),dict(port=0),dict(service=0),dict(srcport=8),dict(port=0xfffffffe)]:
    assert analyze(rows(**args),version)['qrtr_services']=='unobserved'
h=rows(typ=2,port=0,service=0,instance=0);a=analyze(h,version)
assert a['route']['type']==2 and a['qrtr_services']=='unobserved'
for r in [rows(typ=2), h[:-1]+h[-2:], h[:-3]+[(h[-2][0],h[-2][1])]+h[-3:-2]+h[-1:],
          h[:-2]+[(h[-2][0],h[-2][1].replace('type=2','type=4'))]+h[-1:]]:
    try:analyze(r,version)
    except ValueError:pass
    else:raise AssertionError(r)
print('PASS v1 HELLO routing metadata, identified NEW_SERVER, node/port/service mismatch, incomplete, absent, duplicate or mismatched control report')
