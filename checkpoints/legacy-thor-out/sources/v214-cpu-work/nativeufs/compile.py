"""Replay the production UFS compiler command on pristine and candidate translation units."""
from pathlib import Path
import subprocess,hashlib,ast
w=Path(__file__).resolve().parent
release=w.parents[1]/'v213-unified'
device=release/'device'
tree=release/'build-tree'
driver=device/'drivers/NativeUfs'
script=device/'scripts/build-pong-ufs-ipados18-macos.py'
mod=ast.parse(script.read_text())
expr=next(n.value for n in ast.walk(mod) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='command' for t in n.targets))
framework=tree/'.cache/fakeroot/System/Library/Frameworks/Kernel.framework/Versions/A'
sdk=subprocess.check_output(['xcrun','--sdk','iphoneos','--show-sdk-path'],text=True).strip()
trace_enabled='CONFIG_XNU_PONG_EARLY_TRACE=y' in (device/'configs/pong_ipados18_defconfig').read_text().splitlines()
for label,source in [('old',driver/'PongUfsTransport.cpp'),('new',w/'PongUfsTransport.cpp')]:
 obj=w/(label+'-PongUfsTransport.o'); env=dict(DEVICE=device,tree=tree,framework=framework,sdk=sdk,source=source,obj=obj,trace_enabled=trace_enabled)
 cmd=eval(compile(ast.fix_missing_locations(ast.Expression(expr)),'production-builder','eval'),env)
 cmd[cmd.index('-c'):cmd.index('-c')]=['-I'+str(driver)]
 with (w/(label+'-compile.log')).open('w') as log:subprocess.run(cmd,check=True,stdout=log,stderr=subprocess.STDOUT)
 print(label,hashlib.sha256(obj.read_bytes()).hexdigest(),flush=True)
