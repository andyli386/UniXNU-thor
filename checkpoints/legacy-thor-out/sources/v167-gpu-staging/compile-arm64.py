import json
from pathlib import Path
import subprocess

out=Path(__file__).resolve().parent
base=out.parent/'v166-frame-sync'
origin=base/'device/drivers/PongAdreno'
stage=out/'smoke/drivers/PongAdreno'
report=json.loads((base/'build-tree/build/pong-adreno/build-report.json').read_text())
for name in ('NativeAdrenoSubmit.cpp','NativeAdrenoPublish.cpp','NativeAdrenoUserClient.cpp'):
    commands=[cmd for cmd in report['commands'] if any(Path(arg).name==name for arg in cmd)]
    assert len(commands)==1, name
    args=[arg.replace(str(origin),str(stage)) for arg in commands[0]]
    args[args.index('-o')+1]=str(out/(name+'.o'))
    result=subprocess.run(args,capture_output=True,text=True)
    (out/(name+'.compile.log')).write_text(result.stdout+result.stderr)
    if result.returncode:
        raise SystemExit(result.stderr[-6000:])
    print(f'Compiled {name}',flush=True)
report=subprocess.check_output(['/usr/bin/strings',str(out/'NativeAdrenoSubmit.cpp.o')],text=True)
assert 'PONG GPU SWEEP V167:' in report
print('PASS ARM64 fence-snapshot translation units and receipt',flush=True)
