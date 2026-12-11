import re, statistics as st, collections, sys
path = sys.argv[1] if len(sys.argv) > 1 else 'timeline.tsv'
fr = []
pat = re.compile(r'swap=(\d+) touch_us=(\d+) enqueue_us=(\d+) ready_us=(\d+) start_us=(\d+) done_us=(\d+) fp=([0-9a-f]+) white=(\d+) dark=(\d+) samples=(\d+) sample_us=(\d+) cpu=(\d+)/(\d+)')
gaps = []
for line in open(path, errors='replace'):
    p = line.rstrip('\n').split('\t', 1)
    if len(p) != 2: continue
    m = pat.search(p[1])
    if m:
        v = m.groups()
        fr.append(dict(t=int(p[0]), swap=int(v[0]), touch=int(v[1]), enq=int(v[2]), ready=int(v[3]), start=int(v[4]), done=int(v[5]), cpu=(int(v[11]), int(v[12])), samples=int(v[9]), samus=int(v[10]), fp=v[6], white=int(v[7]), dark=int(v[8])))
    elif 'PONG TOUCH FRAME GAP' in p[1]:
        g = re.search(r"swap=(\d+) gap_us=(\d+)", p[1])
        if g: gaps.append((int(g[1]), int(g[2]), int(p[0])))
print('frames', len(fr), 'gaps', len(gaps))
def q(xs, f):
    xs = sorted(xs); return xs[min(len(xs)-1, int(f*len(xs)))]
for name, fn in (('wait enq->ready', lambda f: f['ready']-f['enq']), ('copy start->done', lambda f: f['done']-f['start']), ('queue t->enq', lambda f: f['enq']-f['touch'] if 0 < f['enq']-f['touch'] < 10**7 else None)):
    xs = [y for y in (fn(f) for f in fr) if y is not None]
    print(f"{name:18s} n={len(xs)} mean={st.mean(xs):8.0f} p50={q(xs,.5):6d} p90={q(xs,.9):6d} p99={q(xs,.99):6d} max={max(xs):6d} (us)")
iv = []
for a, b in zip(fr, fr[1:]):
    if b['swap'] == a['swap']+1: iv.append(b['done']-a['done'])
if iv:
    print('done->done intervals n=%d mean=%.0f p50=%d p90=%d p99=%d max=%d' % (len(iv), st.mean(iv), q(iv,.5), q(iv,.9), q(iv,.99), max(iv)))
    b = collections.Counter()
    for x in iv:
        b['<9ms' if x < 9000 else '<17' if x < 17000 else '<34' if x < 34000 else '<67' if x < 67000 else '>=67'] += 1
    print(dict(b))
c = collections.Counter(f['cpu'] for f in fr); print('cpu pairs', c.most_common(8))
print('slowest waits:')
for f in sorted(fr, key=lambda f: -(f['ready']-f['enq']))[:int(sys.argv[2]) if len(sys.argv) > 2 else 12]:
    d = f['enq']-f['touch']
    print(f"  swap={f['swap']} t={f['t']/1e6:.3f} wait={f['ready']-f['enq']:6d} copy={f['done']-f['start']:5d} q={d if 0 < d < 10**7 else -1:8d} cpu={f['cpu']}")
print('slowest copies:', [(f['swap'], f['done']-f['start']) for f in sorted(fr, key=lambda f: -(f['done']-f['start']))[:6]])
print('gap samples:', gaps[:12])
