from pathlib import Path
import re,hashlib,json,sqlite3,plistlib
from uuid import UUID
w=Path(__file__).resolve().parent
o=w.parent
def inspect(n):
    cap=sorted(o.glob(f'recovery-v{n}-history-*'))[-1]
    root=cap/'Data/mobile/Library'
    vals={};items={}
    for f in sorted((root/'Biome/streams/restricted/App.InFocus/local').glob('*')):
        data=f.read_bytes();items[f.name]={'sha256':hashlib.sha256(data).hexdigest(),'weather_mentions':len(re.findall(b'com.apple.weather',data,re.I))}
    uri=(root/'FrontBoard/applicationState.db').as_uri()+'?mode=ro'
    with sqlite3.connect(uri,uri=True) as conn:
        for name,k,v in conn.execute("SELECT application_identifier,key,value FROM kvs_debug WHERE application_identifier='com.apple.weather'"):
            vals[k]={'bytes':len(v),'sha256':hashlib.sha256(v).hexdigest()}
    return {'focus_segments':items,'frontboard_weather':vals}
res={str(n):inspect(n) for n in [225,226]}
res['same_focus']=res['225']['focus_segments']==res['226']['focus_segments']
res['changed_weather_keys']=[k for k in res['226']['frontboard_weather'] if res['226']['frontboard_weather'][k]!=res['225']['frontboard_weather'].get(k)]
print(json.dumps(res,indent=2))
