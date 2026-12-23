import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from threading import Thread
from types import SimpleNamespace, ModuleType
from unittest.mock import patch
from urllib.request import urlopen,Request
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'hermes')]
from service import Service,Problem
from server import make_handler
from store_notify import register
KEY='integration-test-only-service-key-32'
class StoreTests(unittest.TestCase):
    def setUp(self):
        folder=ROOT/'test-work'
        folder.mkdir(exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(dir=folder)
        self.addCleanup(self.tmp.cleanup)
        self.topics=json.loads((ROOT/'topics.example.json').read_text(encoding='utf-8'))
        self.s=Service(Path(self.tmp.name),self.topics,KEY)
        self.tokens={u:self.s.handle('/login',{'code':u})['token'] for u in 'abc'}
    def act(self,user,path,**data):
        return self.s.handle('/'+path,data,self.tokens[user])
    def subscribe(self,user,topic):
        permit=self.act(user,'prepare',topic=topic)['permit']
        return self.act(user,'confirm',permit=permit,accepted='DEMO_RESTOCK')['id']
    def send(self,topic='coffee',eid='shop-1',at=None):
        return self.s.handle('/ops/send',dict(id=eid,topic=topic,at=at or self.now()),KEY,'test')
    def now(self):
        time.sleep(.004)
        return int(time.time()*1000)
    def drain(self):
        while self.s.step(): pass
    def test_two_groups_one_template(self):
        for user,topic in [('a','coffee'),('b','tea'),('c','coffee'),('c','tea')]:self.subscribe(user,topic)
        self.assertEqual(self.send()['counts'],{'queued':2})
        self.drain()
        self.assertEqual(self.act('b','mine')[0]['state'],'waiting')
        self.assertEqual(self.send('tea','shop-2')['counts'],{'queued':2})
        self.drain()
        self.assertEqual(self.send(eid='shop-3')['counts'],{})
        self.assertTrue(all(row['state']=='mock_accepted' for u in 'abc' for row in self.act(u,'mine')))
    def test_cancel_and_idempotency(self):
        sid=self.subscribe('a','coffee')
        t=self.now()
        self.send(at=t)
        self.act('a','cancel',id=sid)
        self.assertEqual(self.send(at=t)['counts'],{'skipped':1})
        self.assertFalse(self.s.step())
        with self.assertRaises(Problem):self.send('tea',at=t)
    def test_authorization_scope(self):
        p=self.act('a','prepare',topic='coffee')['permit']
        for u,t in [('b','DEMO_RESTOCK'),('a','rejected')]:
            with self.assertRaises(Problem):self.act(u,'confirm',permit=p,accepted=t)
        for _ in range(2): self.act('a','confirm',permit=p,accepted='DEMO_RESTOCK')
        self.assertEqual(len(self.act('a','mine')),1)
        with self.assertRaises(Problem):self.s.handle('/ops/send',{},self.tokens['a'])
        with self.assertRaises(Problem):self.act('b','cancel',id=p)
    def test_event_cutoff(self):
        t=self.now()
        time.sleep(.01)
        self.subscribe('a','coffee')
        self.assertEqual(self.send(at=t)['counts'],{})
    def test_platform_errors(self):
        for u in 'abc':self.subscribe(u,'coffee')
        self.send()
        self.s.live=True
        def send(*args):
            raise TimeoutError()
        self.s.wx=SimpleNamespace(access=lambda:'test',send=send)
        self.s.step()
        self.s.wx.send=lambda *args:{'errcode':47003}
        self.s.step()
        self.assertFalse(self.s.step())
        self.assertEqual(self.s.handle('/ops/status',{'id':'shop-1'},KEY)['counts'],{'failed':1,'unknown':1,'paused':1})
    def test_recovery(self):
        sid=self.subscribe('a','coffee')
        self.send()
        with self.s.db() as db:
            db.execute("UPDATE deliveries SET state='sending'")
            db.execute("UPDATE subs SET state='sending'")
        self.s=Service(Path(self.tmp.name),self.topics,KEY)
        self.assertFalse(self.s.step())
        self.assertEqual(self.act('a','mine')[0]['state'],'unknown')
    def test_hermes_over_http(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(self.s))
        th=Thread(target=server.serve_forever,daemon=True);th.start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        base='http://127.0.0.1:'+str(server.server_port)
        self.subscribe('a','coffee')
        registry={}
        register(SimpleNamespace(register_tool=lambda **k:registry.update({k['name']:k['handler']})))
        identity={'HERMES_SESSION_PLATFORM':'telegram','HERMES_SESSION_CHAT_ID':'42','HERMES_SESSION_USER_ID':'42'}
        runtime=ModuleType('gateway.session_context');runtime.get_session_env=identity.get
        with patch.dict(os.environ,STORE_API=base,STORE_OPERATORS='42',NOTIFY_OPS_KEY=KEY),patch.dict(sys.modules,{'gateway.session_context':runtime}):
            self.assertEqual(len(json.loads(registry['store_topics']({}))),2)
            data={'id':'T1','at':self.now(),'topic':'coffee'}
            self.assertEqual(json.loads(registry['store_notify'](data))['counts'],{'queued':1})
            self.drain()
            self.assertEqual(json.loads(registry['store_status']({'id':'T1'}))['counts'],{'mock_accepted':1})
            identity['HERMES_SESSION_CHAT_ID']='group'
            self.assertIn('error',json.loads(registry['store_notify'](data)))
if __name__=='__main__':unittest.main(verbosity=2)
