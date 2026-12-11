from scanout_windows import scanrows,analyze,route
def row(t,hw,w,*,enq=None,touch=0,st='sampled',mux='0xb8000000/0xb8000000',raster='',active='0x2',swap=None,phase=2):
    if enq is None:enq=w
    if swap is None:swap=enq
    return f'THOR SCANOUT V187: at_us={t} touch_us={touch} state={st} active={active} fetch=0x30000 flush=0 src={mux} auto=0x80000001 frame={hw} te=0 swap={swap} phase={phase} enqueued={enq} written={w}{raster}'
def result(*lines):return analyze(list(scanrows(lines)))
a=row(1000000,11,3);b=row(1500000,71,40,touch=1400000)
d=result(a,b);assert d['same_route']['hardware_hz']==120 and d['same_route']['swap_hz']==74 and d['same_route_new_input_in_interval']['pairs']==1
for inter in [row(1500000,71,4,st='no-new-write'),row(1500000,71,4,st='power-raced'),row(1500000,71,4,st='clock-gated'),row(1500000,71,4,mux='0xb8000000/0xfca00000'),row(1500000,71,4,active='0x1')]:
    assert result(a,inter,row(2000000,131,9))['same_route']['pairs']==0
assert result(a,row(2000000,131,9))['same_route']['pairs']==0
assert result(a,row(1500000,10,4))['same_route']['pairs']==0
assert result(a,row(1500000,71,2))['same_route']['pairs']==0
assert result(row(1000000,0xfffffff0,2),row(1500000,44,3))['same_route']['physical_scans']==60
assert result(a,row(1500000,11,3))['same_route']['hardware_hz']==0
assert result(a,row(1500000,71,4,touch=1600000))['same_route_new_input_in_interval']['pairs']==0
assert result(a.replace('0x2 fetch','invalid fetch'),b)['records']==1
a=row(1000000,11,3,raster=' raster=2 skipped=1');b=row(1500000,71,8,raster=' raster=6 skipped=2')
d=result(a,b)['same_route'];assert d['cpu_base_rasterized']==4 and d['cpu_base_skips']==1
assert result(a,row(1500000,71,9,raster=' raster=1 skipped=3'))['same_route']['pairs']==0
assert result(a,row(1500000,71,8))['same_route'].get('cpu_base_rasterized') is None
d=result(row(1000000,11,3,swap=4,enq=4,phase=4),row(1500000,0,3,st='no-new-write',enq=4,swap=4,phase=4))
assert d['no_new_write_with_pending'][0]['phase']=='surface-reader' and d['same_route']['pairs']==0
assert d['physical_unique_frames'] is None and not d['panel_release_proven']
print('PASS per-boot interval classification, clock and route gaps, reset, wrap, stale time, truncated capture, new counters and stalled producer')
