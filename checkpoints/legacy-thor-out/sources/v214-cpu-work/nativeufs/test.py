from pathlib import Path
import subprocess,tempfile
w=Path(__file__).resolve().parent
d=w.parents[1]/'v213-unified/device/drivers/NativeUfs'
for variant,src in [('old',d/'PongUfsTransport.cpp'),('new',w/'PongUfsTransport.cpp')]:
 s=src.read_text()
 begin=s.index('IOReturn PongUfsBlock::doAsyncReadWrite(')
 end=s.index('extern "C" bool pong_ufs_transport_start(',begin)
 with tempfile.TemporaryDirectory() as tmp:
  p=Path(tmp);(p/'block-method.inc').write_text(s[begin:end])
  subprocess.run(['xcrun','clang++','-arch','arm64','-std=c++17','-O1','-fsanitize=address,undefined',
                  '-I'+str(p),'-I'+str(d),str(w/'fault-replay.cc'),'-o',str(p/'test')],check=True)
  subprocess.run([str(p/'test'),variant],check=True)
