import tempfile
import unittest
from pathlib import Path
import recovery as r
from oracle import expected,grade

class Test(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)

    def test_abort_without_receipt(self):
        r.init(self.root)
        r.crash(r.first_worker,self.root,'seal','effect')
        with r.db(self.root/'service.db') as s:
            self.assertEqual(r.snapshot(s),(1,'T',0,'base'))
            self.assertFalse(list(s.execute('SELECT * FROM keys')))
            self.assertFalse(list(s.execute('SELECT * FROM effects')))

    def test_keeps_title(self):
        out,_=r.trial(self.root,'seal','saving',(3,4),'race_title','decided')
        self.assertEqual(out,('DONE',4,'T2',[(0,2),(2,4)]))

    def test_observable_duplicate(self):
        out,_=r.trial(self.root,'replay','commit',(),'none','decided')
        self.assertEqual(out,('DONE',2,'T',[(0,2)]*3))
        self.assertEqual(grade(out,expected('commit',(),'none'))['duplicate'],1)

    def test_same_hour_peer(self):
        out,_=r.trial(self.root,'seal','planned',(3,),'race_agree','recorded')
        self.assertEqual(out,('DONE',3,'T',[]))

    def test_silent_stale_write(self):
        out,late=r.trial(self.root,'cas','queued',(1,),'none','recorded')
        self.assertEqual((out,late),(('DONE',2,'T',[(0,2)]),'written'))

    def test_noop_closed(self):
        out,late=r.trial(self.root,'seal','queued',(1,),'none','recorded')
        self.assertEqual((out,late),(('DONE',1,'T',[]),'closed'))

    def test_noop_version_bump(self):
        out,late=r.trial(self.root,'bump','queued',(1,),'none','observed')
        self.assertEqual((out,late),(('DONE',1,'T',[]),'stale'))

    def test_expiry(self):
        out,late=r.trial(self.root,'seal','queued',(1,),'none','staged',expire=True)
        self.assertEqual(late,'written')
        self.assertEqual(out[1],2)

    def test_same_key_changed_payload(self):
        r.init(self.root)
        r.original(self.root,'key')
        with r.db(self.root/'service.db') as s:
            with self.assertRaises(ValueError): r.effect(s,'key',0,4)

    def test_aba(self):
        out,_=r.trial(self.root,'seal','planned',(3,),'aba','decided')
        self.assertEqual(out,('REVIEW',1,'T',[]))

    def test_no_lost_peer(self):
        out,_=r.trial(self.root,'seal','commit',(4,),'race_clash','decided')
        self.assertEqual(out,('REVIEW',5,'T',[(0,2)]))

    def test_damaged_store(self):
        r.init(self.root)
        (self.root/'client.db').write_bytes(b'not a database'*32)
        with self.assertRaises(r.sqlite3.DatabaseError): r.recover(self.root,'seal')
        with r.db(self.root/'service.db') as s:
            self.assertEqual(r.snapshot(s),(1,'T',0,'base'))

if __name__=='__main__': unittest.main()
