"""Local, bounded HTTP services for the fixture; no credentials exported in reports."""
from __future__ import annotations
import argparse,json,os,socket,sys
from http.server import BaseHTTPRequestHandler,HTTPServer
from pathlib import Path
from durable import *
def main():
    p=argparse.ArgumentParser();p.add_argument('config',type=Path);a=p.parse_args()
    cfg=load_json(a.config.read_bytes());kind=cfg['kind'];path=Path(cfg['db']);wid=cfg['witness']
    need(kind in ('witness','authority') and hexid(wid) and hexid(cfg['admin'],64) and hexid(cfg['witnessKey'],64))
    if kind=='authority':
        need(hexid(cfg['bridge'],64) and hexid(cfg['witnessToken'],64))
        core=Core(path,lambda cmd,args:witness_call(cfg['witnessUrl'],cfg['witnessToken'],cfg['witnessKey'],cmd,args),wid,cfg.get('fault'))
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup();self.connection.settimeout(2)
        def log_message(self,*args):pass
        def do_POST(self):
            try:
                n=int(self.headers.get('Content-Length','0'));need(0<n<=65536)
                body=load_json(self.rfile.read(n))
                if kind=='witness':
                    need(self.path=='/witness' and same(self.headers.get('Authorization'),'Bearer '+cfg['admin']))
                    exact(body,'cmd args nonce');need(hexid(body['nonce'],64));result=witness_action(path,wid,body['cmd'],body['args'],cfg['witnessKey']);out={'result':result,'nonce':body['nonce'],'mac':mac(cfg['witnessKey'],{'request':body,'result':result})}
                elif self.path=='/admin':
                    need(same(self.headers.get('Authorization'),'Bearer '+cfg['admin']));exact(body,'cmd args');need(body['cmd']!='decision');out=core.action(body['cmd'],body['args'])
                elif self.path=='/decision':
                    need(same(self.headers.get('X-Fixture-Bridge'),cfg['bridge']))
                    auth=self.headers.get('Authorization','');need(auth.startswith('Bearer ') and hexid(auth[7:],64))
                    out=core.action('decision',body,auth[7:])
                else:need(False)
                data=canonical(out);status=200
            except Exception:
                status=403;data=b'{}'
            try:
                self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
            except (OSError,TimeoutError):pass
    server=HTTPServer(('127.0.0.1',0),Handler)
    ready=Path(cfg['ready'])
    # Exclusive file, readiness emitted only after listening socket exists.
    with ready.open('x',encoding='utf8') as f:json.dump({'port':server.server_port},f)
    server.serve_forever(poll_interval=.1)
if __name__=='__main__':main()
