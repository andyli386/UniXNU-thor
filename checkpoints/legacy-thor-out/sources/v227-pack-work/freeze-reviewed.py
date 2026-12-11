from pathlib import Path
import json,shutil
w=Path(__file__).resolve().parent;o=w.parent;r=o/'v227-unified';p=r/'prepare'
script=(o/'v226-pack-work/check-display-objects.py').read_text().replace('v226',':candidate:').replace('v225','v226').replace(':candidate:','v227');(w/'check-display-objects.py').write_text(script)
e=w/'evidence.json';d=json.loads(e.read_bytes())
for group,files in {'metal':['verify-sealed.py','sealed.log','verify-plane.py','planes.log','reuse.log','check-reuse.py'],'dpu':['stage.py','test-raster.py','test-raster.log','scanout_windows.py','scanout-v226.json'],'input':['prepare.py','compile.py','compile.log','check-observer.py','test.log'],'pack':['check-display-objects.py','check-rebuilt.py']}.items():
    src={'metal':'v227-metal-work','dpu':'v227-dpu-work','input':'v227-input-work','pack':'v227-pack-work'}[group]
    d.setdefault(group,{}).update({n:src+'/'+n for n in files})
e.write_text(json.dumps(d,indent=2)+'\n')
