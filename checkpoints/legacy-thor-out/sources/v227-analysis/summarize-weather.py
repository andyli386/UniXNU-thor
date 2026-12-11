import json,collections,re
from pathlib import Path
j=json.load(open("weather-decode.json"))
print("files",[(i[0],i[4:])for i in j["files"]if len(i)>2])
a=collections.defaultdict(list)
processes=collections.Counter()
for x in open("weather-oslogs.tsv"):
 t,p,_,lt,fmt,s=x.rstrip().split('\t',5)
 if float(t)<1025:continue
 if re.search(r'weather',s,re.I):a[p].append((float(t),s[:440]))
 processes[p]+=1
print("weather by pid",[(p,len(v),min(v)[0],max(v)[0])for p,v in a.items()]);print("records from 1025",processes)
with open('weather-focus-candidates.tsv','w') as f:
 for t,p,s in sorted((t,p,s)for p,v in a.items()for t,s in v): print(f'{t:.6f}\t{p}\t{s}',file=f)
