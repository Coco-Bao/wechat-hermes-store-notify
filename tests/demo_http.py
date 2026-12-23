"""Run a complete mock HTTP demo with a real backend worker on a private port."""
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import Request,urlopen
ROOT=Path(__file__).resolve().parents[1]
def main():
    folder=ROOT/'test-work'
    folder.mkdir(exist_ok=True)
    key=secrets.token_urlsafe(32)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    def post(path,data,token=''):
        req=Request(f'http://127.0.0.1:{port}'+path,data=json.dumps(data).encode(),
                    headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
        with urlopen(req,timeout=5) as r: return json.load(r)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        env=dict(os.environ,NOTIFY_PORT=str(port),NOTIFY_MODE='mock',NOTIFY_OPS_KEY=key,NOTIFY_DATA=tmp,
                 TOPICS_FILE=str(ROOT/'topics.example.json'))
        proc=subprocess.Popen([sys.executable,'-B',str(ROOT/'backend/server.py')],env=env,
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(50):
                if proc.poll() is not None:raise RuntimeError('backend failed to start')
                try: post('/ops/topics',{},key);break
                except OSError:time.sleep(.1)
            users={}
            for u,topics in [('A',['coffee']),('B',['tea']),('C',['coffee','tea'])]:
                token=post('/login',{'code':u})['token'];users[u]=token
                for topic in topics:
                    permit=post('/prepare',{'topic':topic},token)['permit']
                    post('/confirm',{'permit':permit,'accepted':'DEMO_RESTOCK'},token)
            time.sleep(.005)
            for i,topic in enumerate(['coffee','tea','coffee']):
                eid='demo-'+str(i)
                out=post('/ops/send',{'id':eid,'topic':topic,'at':int(time.time()*1000)},key)
                for _ in range(70):
                    out=post('/ops/status',{'id':eid},key)
                    if not set(out['counts']) & {'queued','sending'}:break
                    time.sleep(.1)
                expected={'mock_accepted':2} if i<2 else {}
                assert out['counts']==expected,(out,expected)
                print(topic,eid,out['counts'])
            for u,token in users.items():
                print(u,[(r['topic'],r['state']) for r in post('/mine',{},token)])
            print('PASS: real HTTP + worker, simulated WeChat only')
        finally:
            proc.terminate();proc.wait(timeout=10)
if __name__=='__main__':main()
