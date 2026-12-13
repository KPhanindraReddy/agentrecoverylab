"""Controlled loopback HTTP ordering check. A handler holds the original POST
until a pipe signal. The connection closes without a reply after the commit.
Recovery uses the local storage interface to the same service.
"""
import argparse,csv,http.client,multiprocessing as mp,socket,tempfile
from pathlib import Path
from http.server import BaseHTTPRequestHandler,HTTPServer
from recovery import init, intend, original, recover, observe, db
from run import write,format_trace

def serve(conn,root,policy):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a): pass
        def do_POST(self):
            assert self.path=='/meeting'
            payload=self.rfile.read(int(self.headers['Content-Length']))
            assert payload==b'rev=0&hour=2'
            conn.send('buffered')
            assert conn.poll(10) and conn.recv()=='release'
            verdict=original(root,policy)
            self.connection.shutdown(socket.SHUT_RDWR)
            self.connection.close()
            conn.send(verdict)
    with HTTPServer(('127.0.0.1',0),Handler) as httpd:
        httpd.timeout=10
        conn.send(httpd.server_port)
        httpd.handle_request()

def case(root,policy,order):
    init(root)
    parent,child=mp.Pipe()
    p=mp.get_context('fork').Process(target=serve,args=(child,root,policy))
    p.start()
    try:
        assert parent.poll(10)
        cli=http.client.HTTPConnection('127.0.0.1',parent.recv(),timeout=10)
        cli.request('POST','/meeting',body=b'rev=0&hour=2')
        assert parent.poll(10) and parent.recv()=='buffered'
        intend(root,(1,))
        if order!='early': recover(root,policy)
        if order=='expiry':
            with db(root/'service.db') as s: s.execute('DELETE FROM final')
        parent.send('release')
        try:
            cli.getresponse()
        except http.client.RemoteDisconnected:
            disconnect=1
        else:
            raise RuntimeError('reply should have been dropped')
        finally: cli.close()
        assert parent.poll(10)
        late=parent.recv()
        if order=='early': recover(root,policy)
        obs=observe(root)
        return dict(policy=policy,order=order,disconnected=disconnect,late=late,
                    outcome=obs[0],hour=obs[1],trace=format_trace(obs[3]),
                    exact=int(obs==('DONE',1,'T',[])))
    finally:
        p.join(10)
        if p.is_alive(): p.terminate(); p.join()
        assert p.exitcode==0
        parent.close()
        child.close()

def rows():
    for i in range(1,11):
        for policy in ('cas','bump','seal'):
            for timing in ('early','late','expiry'):
                with tempfile.TemporaryDirectory() as t:
                    yield dict(repeat=i,**case(Path(t),policy,timing))
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--out',type=Path,default=Path('recheck'))
    out=a.parse_args().out
    out.mkdir(parents=True,exist_ok=True)
    write(out/'http.csv',list(rows()))
