"""Reference specification. No database access or common decision routines."""
def expected(first,changes,peer):
    # The original changes the calendar only if its transaction committed.
    committed=first in ['commit','saving','saved','redelivery']
    wanted=([2]+list(changes))[-1]
    before=2 if committed else 1
    prefix=[(0,2)] if committed else []
    title='T2' if peer in ('title','race_title') else 'T'
    if peer in ('clash','race_clash'):
        return 'REVIEW',5,title,prefix
    if peer=='aba' and before!=wanted:
        return 'REVIEW',before,title,prefix
    if before==wanted or peer in ('agree','race_agree'):
        return 'DONE',wanted,title,prefix
    return 'DONE',wanted,title,prefix+[(len(changes),wanted)]

def grade(observed,want):
    status,h,title,trace=observed
    exact=observed==want
    return dict(auto=int(exact and status=='DONE'),held=int(exact and status=='REVIEW'),
                wrong=int(not exact),duplicate=int(len(set(k for k,_ in trace))<len(trace)),
                extra=int(len(trace)>len(want[3])),wrong_hour=int(h!=want[1]),
                false_done=int(status=='DONE' and not exact))
