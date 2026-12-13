"""Exhaustive fixed-grid experiment. Run on Linux with Python 3.10+."""
import argparse, csv, itertools, json, locale, os, platform, sqlite3, sys, tempfile, time
from pathlib import Path
import multiprocessing as mp
from recovery import POLICIES,FIRST,EDITS,PEERS,SECOND,trial
from oracle import grade,expected
def format_trace(t):
    return ','.join(f'{k}/{v}' for k,v in t) or '-'
def runone(row):
    policy,first,edit,peer,second=row
    with tempfile.TemporaryDirectory() as d:
        actual,late=trial(d,policy,first,EDITS[edit],peer,second)
    ref=expected(first,EDITS[edit],peer)
    return dict(policy=policy,first=first,edit=edit,peer=peer,second=second,
                expected=ref[0],observed=actual[0],expected_hour=ref[1],hour=actual[1],
                expected_title=ref[2],title=actual[2],expected_log=format_trace(ref[3]),
                log=format_trace(actual[3]),late=late,**grade(actual,ref))

def write(path,rows):
    with open(path,'w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--jobs',type=int,default=4)
    p.add_argument('--out',type=Path,default=Path('recheck'))
    args=p.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    start=time.monotonic()
    matrix=list(itertools.product(POLICIES,FIRST,EDITS,PEERS,SECOND))
    with mp.get_context('fork').Pool(args.jobs) as pool:
        rows=pool.map(runone,matrix,chunksize=8)
    write(args.out/'trials.csv',rows)
    totals=[]
    for pol in POLICIES:
        part=[r for r in rows if r['policy']==pol]
        totals.append(dict(policy=pol,n=len(part),**{k:sum(r[k] for r in part) for k in
            ('auto','held','wrong','duplicate','extra','wrong_hour','false_done')}))
        print(totals[-1])
    write(args.out/'summary.csv',totals)
    provenance={'python':sys.version,'platform':platform.system(),'kernel':platform.release(),
                'arch':platform.machine(),'sqlite':sqlite3.sqlite_version,'jobs':args.jobs,
                'matrix_trials':len(rows),'checked_worker_exits':2*len(rows),
                'wall_seconds':round(time.monotonic()-start,3),
                'start_method':'fork','journal_mode':'delete','synchronous':'FULL'}
    (args.out/'environment.json').write_text(json.dumps(provenance,indent=2)+'\n')
    print(provenance)
if __name__=='__main__': main()
