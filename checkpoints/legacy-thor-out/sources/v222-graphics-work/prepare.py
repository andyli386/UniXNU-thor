from pathlib import Path
import difflib
p = Path(__file__).resolve().parent
rel = Path('device/drivers/PongAdreno/submit/NativeAdrenoUserClient.cpp')
baseline = (p.parent / 'v221-unified' / rel).read_text()
a = '        if(r->after!=1) {\n            const bool enroll=r->after==2'
b = '            if(r->after!=1) {\n                const bool enroll=r->after==2'
assert baseline.count(a) == baseline.count(b) == 1
changed = baseline.replace(a, '''        // Containment covers this cache walk only. A separately imported BO
        // inside the range can be used later without the caller's wrapper.
        if(exact && r->after!=1) {
            const bool enroll=r->after==2''').replace(b, '''            // Only a request for this full extent opts the BO into future
            // explicit ownership. Nested imports keep their implicit walks.
            if(exact && r->after!=1) {
                const bool enroll=r->after==2''')
dst = p / rel
dst.parent.mkdir(parents=True, exist_ok=True)
dst.write_text(changed)
diff = difflib.unified_diff(baseline.splitlines(True),changed.splitlines(True),fromfile='a/'+str(rel),tofile='b/'+str(rel))
(p/'0001-exact-host-ownership-enrollment.patch').write_text(''.join(diff))
