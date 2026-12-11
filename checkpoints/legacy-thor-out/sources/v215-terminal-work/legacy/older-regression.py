"""Run the v210 regression fixture against the v214 runtime headers."""
from pathlib import Path
import sys
here=Path(__file__).resolve().parents[1]; base=here.parent/'v210-app-stall'
tool=base/('test-'+sys.argv[1]+'.py')
src=tool.read_text().replace("for f in here.glob('*.h'):","for f in (Path("+repr(str(here/'candidate'))+")).glob('*.h'):").replace("for h in here.glob('*.h'):","for h in (Path("+repr(str(here/'candidate'))+")).glob('*.h'):")
src=src.replace("'-I',here,c", "'-I',Path("+repr(str(here/'candidate'))+"),c")
exec(compile(src,str(tool),'exec'),{'__name__':'__main__','__file__':str(tool)})
