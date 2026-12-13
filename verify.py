"""Compare a new run against recorded traces and verify the main claims."""
import csv, gzip, io, pathlib, sys, collections
from oracle import grade, expected
from recovery import EDITS, POLICIES
from itertools import product
from recovery import FIRST, PEERS, SECOND
P=pathlib.Path
recorded=P('results')
other=P(sys.argv[1]) if len(sys.argv)>1 else None

def raw(path):
    if path.exists(): return path.read_bytes()
    return gzip.decompress(path.with_suffix('.csv.gz').read_bytes())
def rows(file):
    data=raw(recorded/file)
    if other is not None: assert data==raw(other/file),file
    return list(csv.DictReader(io.StringIO(data.decode())))
def parse(s):
    return [] if s=='-' else [tuple(map(int,x.split('/'))) for x in s.split(',')]
trials=rows('trials.csv')
axes=('policy','first','edit','peer','second')
assert sorted(tuple(x[k] for k in axes) for x in trials)==sorted(product(POLICIES,FIRST,EDITS,PEERS,SECOND))
for t in trials:
    spec=expected(t['first'],EDITS[t['edit']],t['peer'])
    obs=t['observed'],int(t['hour']),t['title'],parse(t['log'])
    ref=t['expected'],int(t['expected_hour']),t['expected_title'],parse(t['expected_log'])
    assert ref==spec
    assert all(v==int(t[k]) for k,v in grade(obs,spec).items())
for s in rows('summary.csv'):
    subset=[x for x in trials if x['policy']==s['policy']]
    assert len(subset)==int(s['n'])==1024
    for k in ['auto','held','wrong','duplicate','extra','wrong_hour','false_done']:
        assert sum(int(t[k]) for t in subset)==int(s[k])
    if s['policy'] in ('seal','bump'):
        assert (int(s['auto']),int(s['held']),int(s['wrong']))==(672,352,0)
failures=[r for r in trials if r['policy']=='cas' and int(r['wrong'])]
assert len(failures)==4 and all((r['first'],r['edit'],r['peer'])==('queued','restore','none') for r in failures)
assert sum(int(r['wrong']) for r in failures)==4
extra=rows('boundary.csv')
assert len(extra)==144
for timing,pol in product(['before','after','expired'],['cas','seal','bump']):
    sample=[r for r in extra if r['policy']==pol and r['timing']==timing]
    assert len(sample)==16
    count=12 if timing=='before' else (4 if pol=='cas' or (pol=='seal' and timing=='expired') else 0)
    assert sum(int(r['wrong']) for r in sample)==count
http=rows('http.csv')
assert len(http)==90 and all(int(t['disconnected']) for t in http)
for r in http:
    assert int(r['exact'])==int((r['order']!='early' and r['policy']=='bump') or (r['order']=='late' and r['policy']=='seal'))
coupled=rows('coupled.csv')
for model,correct in [('135',23),('135few',43),('360',31),('360few',46),('rule',24)]:
    part=[q for q in coupled if q['probe']==model]
    assert len(part)==48
    assert sum(q['outcome']=='RIGHT' for q in part)==correct
    if model!='rule':
        with open(recorded/(model+'.csv')) as f: data=list(csv.DictReader(f))
        assert len(data)==48
        for x,y in zip(part,data):
            assert x['target']==y['truth'] and x['extracted']==y['prediction']
            assert x['observed_hour']==y['prediction']
            assert int(y['prediction'])==max(range(1,5),key=lambda n:float(y['score_'+str(n)]))
    else: assert sum(x['outcome']=='ASK' for x in part)==24
print('Checks passed for 6144 primary trials, 144 boundary trials, 90 HTTP trials and 240 intent decisions.')
