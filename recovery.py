"""Single-task crash-recovery test bed. Never connects to an external service.
Each trial owns a private directory and one calendar row. Request keys are
revision numbers scoped to this private task, not global identifiers.
"""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

POLICIES = ('replay', 'key', 'read', 'cas', 'bump', 'seal')
FIRST = ('planned','queued','row','effect','commit','saving','saved','redelivery')
SECOND = ('observed','staged','decided','recorded')
EDITS = {'keep':(), 'change':(3,), 'twice':(3,4), 'restore':(1,)}
PEERS = ('none','title','agree','clash','aba','race_title','race_agree','race_clash')
EXIT=83

@contextmanager
def db(path):
    conn=sqlite3.connect(path,timeout=5,isolation_level=None)
    try:
        conn.execute('PRAGMA synchronous=FULL')
        yield conn
    finally:
        conn.close()

def init(root):
    with db(root/'client.db') as c:
        c.executescript("""
        CREATE TABLE intent(rev INTEGER PRIMARY KEY,h INTEGER);
        INSERT INTO intent VALUES(0,2);
        CREATE TABLE local(key TEXT PRIMARY KEY,val TEXT);
        """)
    with db(root/'service.db') as s:
        s.executescript("""
        CREATE TABLE event(h INTEGER,title TEXT,version INTEGER,writer TEXT);
        INSERT INTO event VALUES(1,'T',0,'base');
        CREATE TABLE effects(seq INTEGER PRIMARY KEY,rev INTEGER,h INTEGER);
        CREATE TABLE keys(rev INTEGER PRIMARY KEY,h INTEGER);
        CREATE TABLE final(rev INTEGER,h INTEGER,verdict TEXT);
        """)
        assert s.execute('pragma journal_mode').fetchone()[0]=='delete'

def intend(root,changes):
    with db(root/'client.db') as c:
        c.execute('BEGIN IMMEDIATE')
        for hour in changes:
            c.execute('INSERT INTO intent SELECT MAX(rev)+1,? FROM intent',(hour,))
        c.commit()

def snapshot(s):
    return s.execute('SELECT * FROM event').fetchone()

def peer_edit(s,kind,desired):
    """One scripted external edit. An ABA returns to the previously visible hour."""
    if kind=='none': return
    assert not s.in_transaction
    s.execute('BEGIN IMMEDIATE')
    if kind=='title':
        s.execute("UPDATE event SET title='T2',version=version+1")
    else:
        old=snapshot(s)[0]
        for h in {'clash':[5],'agree':[desired],'aba':[5,old]}[kind]:
            s.execute("UPDATE event SET h=?,version=version+1,writer='peer'",(h,))
    s.commit()

def die(at,where):
    if at==where:
        os._exit(EXIT)   # no finally blocks, cleanup handlers or SQLite close

def effect(s,policy,rev,h,first=None):
    if policy!='replay':
        prior=s.execute('SELECT h FROM keys WHERE rev=?',(rev,)).fetchone()
        if prior is not None:
            if prior[0]!=h: raise ValueError('request key reused with changed payload')
            return 'duplicate_key'
    s.execute("UPDATE event SET h=?,version=version+1,writer='agent'",(h,))
    die(first,'row')
    s.execute('INSERT INTO effects(rev,h) VALUES (?,?)',(rev,h))
    if policy!='replay': s.execute('INSERT INTO keys VALUES(?,?)',(rev,h))
    die(first,'effect')
    return 'written'

def original(root,policy,at=None):
    """Original call, also used for late delivery of the same request."""
    with db(root/'service.db') as s:
        s.execute('BEGIN IMMEDIATE')
        if policy=='seal' and s.execute('SELECT 1 FROM final').fetchone():
            result='closed'
        elif policy in ('cas','bump','seal') and snapshot(s)[2]!=0:
            result='stale'
        else:
            result=effect(s,policy,0,2,at)
        s.commit()
    return result

def first_worker(root,policy,at):
    die(at,'planned')
    # Queue membership is set by the fault driver. The client cannot inspect it.
    die(at,'queued')
    original(root,policy,at)
    die(at,'commit')
    die(at,'redelivery')
    with db(root/'client.db') as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute("INSERT INTO local VALUES ('ack','0')")
        die(at,'saving')
        c.commit()
    die(at,'saved')
    raise AssertionError('bad first cut')

def recover(root,policy,at=None,race='none'):
    with db(root/'client.db') as c:
        rev,h=c.execute('SELECT rev,h FROM intent ORDER BY rev DESC LIMIT 1').fetchone()
        local=dict(c.execute('SELECT * FROM local'))
        if 'outcome' in local: return
    with db(root/'service.db') as s:
        seen=snapshot(s)
        # A single deterministic interleaving inserted by the test driver.
        peer_edit(s,race,h)
        die(at,'observed')
        while True:
            s.execute('BEGIN IMMEDIATE')
            prior=s.execute('SELECT * FROM final').fetchone() if policy=='seal' else None
            if prior:
                assert prior[:2]==(rev,h)
                verdict=prior[-1]
            else:
                if policy in ('cas','bump','seal') and snapshot(s)[2]!=seen[2]:
                    s.rollback()
                    seen=snapshot(s)
                    continue
                verdict='DONE'
                if policy in ('replay','key'):
                    if local.get('ack')!=str(rev):
                        effect(s,policy,rev,h)
                elif seen[0]!=h:
                    if seen[3]=='peer': verdict='REVIEW'
                    else: effect(s,policy,rev,h)
                if policy=='bump' and snapshot(s)[2]==0:
                    # Close just the initial version without emitting a notification.
                    s.execute('UPDATE event SET version=version+1')
                if policy=='seal':
                    s.execute('INSERT INTO final VALUES(?,?,?)',(rev,h,verdict))
            die(at,'staged')
            s.commit()
            break
    die(at,'decided')
    with db(root/'client.db') as c:
        c.execute("INSERT OR REPLACE INTO local VALUES ('outcome',?)",(verdict,))
    die(at,'recorded')

def crash(fn,*args):
    pid=os.fork()
    if pid==0:
        try:
            fn(*args)
        except BaseException:
            import traceback
            traceback.print_exc()
        os._exit(91)
    _,status=os.waitpid(pid,0)
    if os.waitstatus_to_exitcode(status)!=EXIT:
        raise RuntimeError(f'worker failed or crash was missed: {fn.__name__} {status}')

def observe(root):
    with db(root/'service.db') as s, db(root/'client.db') as c:
        h,title,v,writer=snapshot(s)
        trace=list(s.execute('SELECT rev,h FROM effects ORDER BY seq'))
        result=c.execute("SELECT val FROM local WHERE key='outcome'").fetchone()[0]
    return (result,h,title,trace)

def trial(root,policy,first,edits,peer,second,expire=False):
    root=Path(root)
    assert policy in POLICIES and first in FIRST and peer in PEERS and second in SECOND
    init(root)
    crash(first_worker,root,policy,first)
    intend(root,edits)
    if not peer.startswith('race_'):
        with db(root/'service.db') as s: peer_edit(s,peer,edits[-1] if edits else 2)
    race=peer[5:] if peer.startswith('race_') else 'none'
    crash(recover,root,policy,second,race)
    recover(root,policy)
    if expire:
        with db(root/'service.db') as s: s.execute('DELETE FROM final')
    late=original(root,policy) if first in ('queued','redelivery') else '-'
    return observe(root),late
