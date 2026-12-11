"""Pin device observations, independent fixtures and regression outputs used for this build."""
from pathlib import Path
import shutil,hashlib,json
o=Path(__file__).resolve().parents[1];r=o/'v223-unified';p=r/'prepare';e=p/'evidence';w=o/'v223-pack-work'
def copy(group,src,dest=None):
    f=o/src
    assert f.is_file(),f
    shutil.copyfile(f,e/(group+'-'+(dest or f.name)))
def take(group,area,files):
    for name in files.split():copy(group,area+'/'+name)
take('radio','v223-radio-work','tests/post-reply-tests.inc tests/cross-verifier.py tests/verify.py build/cross.log build/verify.log')
for i in (0,1,2,3,4,7,8):take('radio','v223-radio-work','build/emitted-'+str(i)+'.txt')
take('wifi','v223-wifi-work','build/ref-test.log build/compile.log build/stock.log build/receipt.log tests/ref.cpp tests/receipt.py tests/compile-power.py')
take('display','v223-display-work','test.py fixture.in.cpp test.log compile-one.py compile-summary.log gate-profile.py first-frame.py v222-gate-profile.json v222-push-frames.json')
take('settings','v223-settings-work','check.sh test-pages.m test.log verify-image.log verify-image.py v222-navigation.json report-general.py test-report.py physical-general-v222.json test-report.log')
take('navcpu','v223-navcpu-fallback','0002-window-main-thread-cpu.patch test.m test.log chain.m chain.log image-abi.log release.py release.json release.log compile.log')
take('capture','v223-intake','intake.log radios-v222.json')
take('inputs','v223-pack-work','independent.py settings-control/compare.log settings-control/check.log')
s=json.loads((p/'scope.json').read_bytes())
if s.get('metal'):
    take('metal','v223-render-work','build-final.py final-rust-command.json final-rust-exit.json source-check.log checked-sources.json order-tests.log archive.json verify-archive.py physical-v222.json runloop-v222.json real-v222.py runloop.py verify-settings-runloop.py paired-v222.json')
s['evidence']={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(e.iterdir()) if f.is_file()}
(p/'scope.json').write_text(json.dumps(s,indent=2)+'\n')
