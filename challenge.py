"""Break the late-delivery assumption and check model predictions after two exits."""
from pathlib import Path
import argparse, csv, tempfile, re
from recovery import (trial,init,crash,first_worker,original,recover,observe,
                      db,intend,EDITS,SECOND)
from oracle import expected,grade
from run import write,format_trace

def boundaries():
    for policy in ('cas','bump','seal'):
        for timing in ('after','expired','before'):
            for name,edits in EDITS.items():
                for cut in SECOND:
                    with tempfile.TemporaryDirectory() as temp:
                        root=Path(temp)
                        init(root)
                        crash(first_worker,root,policy,'queued')
                        intend(root,edits)
                        # The old call can land before the server knows of the correction.
                        if timing=='before': late=original(root,policy)
                        crash(recover,root,policy,cut)
                        recover(root,policy)
                        if timing=='expired':
                            with db(root/'service.db') as s: s.execute('DELETE FROM final')
                        if timing!='before': late=original(root,policy)
                        seen=observe(root)
                        want=expected('queued',edits,'none')
                        yield dict(policy=policy,timing=timing,edit=name,second=cut,late=late,
                                   trace=format_trace(seen[3]),expected_log=format_trace(want[3]),
                                   final_hour=seen[1],desired=want[1],**grade(seen,want))

def one_hour(sentence):
    names={'one':1,'two':2,'three':3,'four':4,'1':1,'2':2,'3':3,'4':4}
    found={names[k] for k in re.findall(r'\b(?:one|two|three|four|[1-4])\b',sentence.lower())}
    return found.pop() if len(found)==1 else None

def probe(path):
    for model in ['135','360','135few','360few','rule']:
        rows=list(csv.DictReader((path/('135.csv' if model=='rule' else model+'.csv')).open()))
        for r in rows:
            h=int(r['truth'])
            answer=one_hour(r['utterance']) if model=='rule' else int(r['prediction'])
            values=dict(probe=model,template=r['template'],target=h,extracted=answer)
            if answer is None:
                yield dict(**values,observed_hour='',trace='',outcome='ASK')
                continue
            with tempfile.TemporaryDirectory() as d:
                # All predicted hours are new explicit revisions, even 2 pm.
                obs,_=trial(d,'seal','queued',(answer,),'none','decided')
            assert obs==expected('queued',(answer,),'none')
            yield dict(**values,observed_hour=obs[1],trace=format_trace(obs[3]),
                       outcome='RIGHT' if obs==expected('queued',(h,),'none') else 'WRONG')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--input',type=Path,default=Path('results'))
    p.add_argument('--out',type=Path,default=Path('recheck'))
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    write(a.out/'boundary.csv',list(boundaries()))
    write(a.out/'coupled.csv',list(probe(a.input)))
