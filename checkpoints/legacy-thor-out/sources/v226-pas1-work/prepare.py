import difflib,hashlib,subprocess
from pathlib import Path
p=Path(__file__).resolve().parent;root=p.parent/'v225-unified';rel=Path('device/drivers/PongPower')
out=[]
for n in ['PongPlatformResources.cpp','ThorPas4Kernel.inc','ThorPas1Boot.h','ThorPas1Kernel.inc','ThorActiveTcs.h','ThorAdspArcRead.h','ThorAdspProxy.h']:
 f=rel/n;orig=root/f
 out.extend(difflib.unified_diff(orig.read_text().splitlines(True) if orig.exists() else [],(p/f).read_text().splitlines(True),'a/'+str(f) if orig.exists() else '/dev/null','b/'+str(f)))
dst=p/'0001-start-thor-pas1-after-verified-pas4-stop.patch';dst.write_text(''.join(out))
subprocess.run(['git','apply','--check',str(dst)],cwd=root,check=True)
print(hashlib.sha256(dst.read_bytes()).hexdigest(),dst.name)
