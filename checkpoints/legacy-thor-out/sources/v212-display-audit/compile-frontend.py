from pathlib import Path
import json,subprocess
p=Path(__file__).resolve().parent
base=p.parent/'v206-metal-analysis/candidate'
old=(base/'NativeBridgeMetalFrontend.mm').as_posix();new=(p/'NativeBridgeMetalFrontend.mm').as_posix()
args=json.loads((base/'commands.json').read_text())['compile']
args=[s.replace(old,new).replace(str(base/'PongMetalFrontend.o'),str(p/'PongMetalFrontend.o')) for s in args]+['-I',str(base)]
sdk=subprocess.check_output(["xcrun","--sdk","iphoneos","--show-sdk-path"],text=True).strip()
args[args.index("-isysroot")+1]=sdk
subprocess.run(args,check=True)
