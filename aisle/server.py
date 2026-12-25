"""Loopback only. No model endpoints on the demo server."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse
import json
from .domain import gold, dump
from .environment import initial, apply
from .gold import exhaustive, WORLDS
from .planning import choose

def run(data):
    deadline=int(data['deadline'])
    fee=int(data['fee'])
    bits=data['bits']
    if bits not in WORLDS or not 8<=deadline<=16 or not 0<=fee<=10:
        raise ValueError
    c=gold(deadline,fee)
    s=initial(c)
    rows=[]
    while not s['terminal']:
        action=choose(c,s)
        rows.append(dict(state=s,action=action))
        s=apply(c,s,action,dict(zip('XY',map(lambda v:v=='1',bits))))
    rows.append(dict(state=s,action=None))
    return dict(config=c,trace=rows,reference=exhaustive(deadline,fee))

class Handler(BaseHTTPRequestHandler):
    def respond(self,data,mime):
        self.send_response(200)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'")
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        path='/index.html' if self.path=='/' else self.path
        if path not in ('/index.html','/ui.js','/style.css'):
            return self.send_error(404)
        self.respond(Path('app'+path).read_bytes(),{'html':'text/html','js':'text/javascript','css':'text/css'}[path.split('.')[-1]])
    def do_POST(self):
        if self.path!='/run' or self.headers.get_content_type()!='application/json':
            return self.send_error(400)
        try:
            n=int(self.headers['Content-Length'])
            if not 0<n<=32768:
                raise ValueError
            result=run(json.loads(self.rfile.read(n)))
            self.respond(dump(result).encode(),'application/json')
        except (ValueError,KeyError,TypeError,IndexError):
            self.send_error(400)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--port',type=int,default=8765)
    args=p.parse_args()
    try:
        server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    except OSError:
        p.error('端口不可用，尝试 python -m aisle.server --port 8766')
    print(f'AisleGuard http://127.0.0.1:{server.server_port}/',flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
