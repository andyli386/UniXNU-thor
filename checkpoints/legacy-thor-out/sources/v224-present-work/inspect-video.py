from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request,urlopen
from urllib.parse import urlencode
import json, subprocess, shutil
bv='BV16HsS6BEfh'
headers={'User-Agent':'Mozilla/5.0','Referer':'https://www.bilibili.com/video/'+bv+'/'}
def get(path,**q):
    with urlopen(Request('https://api.bilibili.com'+path+'?'+urlencode(q),headers=headers),timeout=12) as r: return json.load(r)['data']
d=get('/x/web-interface/view',bvid=bv)
p=get('/x/player/playurl',bvid=bv,cid=d['cid'],qn=80,fnval=4048)
tracks=p['dash']['video']
track=max(tracks,key=lambda t:t['width']*t['height'])
print(track['width'],track['height'],track['frameRate'],flush=True)
with TemporaryDirectory() as td:
    vid=Path(td)/'video.mp4'
    u=track.get('baseUrl') or track['base_url']
    with urlopen(Request(u,headers=headers),timeout=15) as r,vid.open('wb') as f:shutil.copyfileobj(r,f)
    subprocess.run(['./inspect-frames',str(vid)],check=True)
