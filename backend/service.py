import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path
from wechat import WeChat

ROOT = Path(__file__).resolve().parents[1]
def need(ok, message, status=400):
    if not ok:
        raise Problem(status, message)
class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status

def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()

class Service:
    def __init__(self, directory, topics, key, live=False):
        need(len(key)>=32,'运营密钥至少32字符')
        self.key, self.live = key, live
        self.topics = {t['id']:t for t in topics}
        need(len(self.topics)==len(topics)>0,'主题编号重复或为空')
        for t in topics:
            need(re.fullmatch(r'[a-z0-9_-]+',t['id']) and t['fields'] and
                 set(t['fields'].values()) <= {'title','time'} and t['template'] and
                 0<len(t['title'])<=20,'检查主题配置和标题长度')
            for field, source in t['fields'].items():
                need(re.fullmatch(('thing' if source=='title' else 'time')+r'[0-9]+',field),'首版支持 thing 和 time 字段')
        self.wx = None
        if live:
            need(all(not t['template'].startswith('DEMO') for t in topics),'请配置真实模板')
            state=os.environ.get('WX_STATE','trial')
            need(state in ('trial','formal','developer'),'WX_STATE 无效')
            self.wx=WeChat(os.environ['WX_APPID'],os.environ['WX_SECRET'],state)
        directory.mkdir(exist_ok=True,parents=True)
        self.file=directory/'store.sqlite'
        with self.db() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT);
            CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,u TEXT,expiry REAL);
            CREATE TABLE IF NOT EXISTS permits(id TEXT PRIMARY KEY,u TEXT,topic TEXT,expiry REAL);
            CREATE TABLE IF NOT EXISTS subs(id TEXT PRIMARY KEY,u TEXT,topic TEXT,at REAL,state TEXT);
            CREATE UNIQUE INDEX IF NOT EXISTS pending ON subs(u,topic) WHERE state='waiting';
            CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,topic TEXT,at INTEGER,title TEXT,time TEXT,actor TEXT);
            CREATE TABLE IF NOT EXISTS deliveries(event TEXT,sub TEXT UNIQUE,state TEXT,code TEXT, PRIMARY KEY(event,sub));
            """)
            fingerprint=digest(json.dumps([live,os.getenv('WX_APPID') if live else 'mock',topics],sort_keys=True))
            db.execute("INSERT OR IGNORE INTO settings VALUES('configuration',?)",(fingerprint,))
            need(db.execute("SELECT v FROM settings WHERE k='configuration'").fetchone()[0]==fingerprint,
                 '数据库与环境或主题配置不匹配，请迁移后使用')
            db.execute("UPDATE deliveries SET state='unknown' WHERE state='sending'")
            db.execute("UPDATE subs SET state='unknown' WHERE state='sending'")

    @contextmanager
    def db(self):
        conn=sqlite3.connect(self.file,timeout=15)
        conn.row_factory=sqlite3.Row
        try:
            conn.execute('BEGIN IMMEDIATE')
            yield conn
            conn.commit()
        finally:
            conn.close()

    def handle(self, path, data, bearer='', actor=''):
        now=time.time()
        if path=='/login':
            code=data.get('code','')
            need(isinstance(code,str) and 0<len(code)<=256,'登录凭证无效')
            user=self.wx.login(code) if self.live else 'mock-'+digest(code)
            need(user,'微信登录失败',401)
            token=secrets.token_urlsafe(32)
            with self.db() as db:
                db.execute('DELETE FROM sessions WHERE expiry<?',(now,))
                db.execute('INSERT INTO sessions VALUES(?,?,?)',(digest(token),user,now+86400))
            return {'token':token}
        with self.db() as db:
            if path=='/event':
                row=db.execute('SELECT id,title,time FROM events WHERE id=?',(data.get('id'),)).fetchone()
                need(row,'找不到事件',404)
                return dict(row)
            if path.startswith('/ops/'):
                need(hmac.compare_digest(bearer.encode(),self.key.encode()),'无运营权限',403)
                if path=='/ops/topics': return list(self.topics.values())
                if path=='/ops/send': return self.enqueue(db,data,actor,now)
                if path=='/ops/status': return self.status(db,data.get('id'))
                raise Problem(404,'未知运营接口')
            session=db.execute('SELECT u FROM sessions WHERE token=? AND expiry>?',(digest(bearer),now)).fetchone()
            need(session,'请重新登录',401)
            user=session['u']
            if path=='/topics': return list(self.topics.values())
            if path=='/mine':
                return [dict(r) for r in db.execute('SELECT id,topic,state FROM subs WHERE u=? ORDER BY at DESC',(user,))]
            if path=='/prepare':
                topic=data.get('topic')
                need(topic in self.topics,'主题无效')
                need(not db.execute("SELECT 1 FROM subs WHERE u=? AND topic=? AND state='waiting'",(user,topic)).fetchone(),'已订阅')
                permit=secrets.token_urlsafe(18)
                db.execute('DELETE FROM permits WHERE expiry<?',(now,))
                db.execute('INSERT INTO permits VALUES(?,?,?,?)',(permit,user,topic,now+1800))
                return {'permit':permit}
            if path=='/confirm':
                pid=data.get('permit')
                old=db.execute('SELECT id FROM subs WHERE id=? AND u=?',(pid,user)).fetchone()
                if old: return {'id':pid}
                p=db.execute('SELECT * FROM permits WHERE id=? AND u=? AND expiry>?',(pid,user,now)).fetchone()
                need(p and data.get('accepted')==self.topics[p['topic']]['template'],'授权无效或登记已过期')
                db.execute("INSERT INTO subs VALUES(?,?,?,?, 'waiting')",(pid,user,p['topic'],now))
                return {'id':pid}
            if path=='/cancel':
                sid=data.get('id')
                changed=db.execute("UPDATE subs SET state='cancelled' WHERE id=? AND u=? AND state IN ('waiting','queued')",(sid,user)).rowcount
                need(changed,'当前状态无法取消',409)
                db.execute("UPDATE deliveries SET state='skipped' WHERE sub=? AND state='queued'",(sid,))
                return {'cancelled':True}
            raise Problem(404,'未知接口')

    def enqueue(self,db,data,actor,now):
        eid,topic,at=data.get('id',''),data.get('topic'),data.get('at')
        need(isinstance(eid,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,64}',eid),'需要唯一到货单号')
        need(topic in self.topics and isinstance(at,int) and 0<at<=int(now*1000),'主题或到货时间无效')
        old=db.execute('SELECT topic,at FROM events WHERE id=?',(eid,)).fetchone()
        if old:
            need((topic,at)==tuple(old),'同单号与原事件不一致',409)
            return self.status(db,eid)
        title=self.topics[topic]['title']
        local=datetime.fromtimestamp(at/1000,timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')
        db.execute('INSERT INTO events VALUES(?,?,?,?,?,?)',(eid,topic,at,title,local,actor))
        db.execute("""INSERT INTO deliveries SELECT ?,id,'queued','' FROM subs
                      WHERE topic=? AND state='waiting' AND at<=?""",(eid,topic,at/1000))
        db.execute("UPDATE subs SET state='queued' WHERE id IN (SELECT sub FROM deliveries WHERE event=?)",(eid,))
        return self.status(db,eid)

    def status(self,db,eid):
        need(db.execute('SELECT 1 FROM events WHERE id=?',(eid,)).fetchone(),'未知任务',404)
        return {'id':eid,'counts':dict(db.execute('SELECT state,count(*) FROM deliveries WHERE event=? GROUP BY state',(eid,)))}

    def step(self):
        with self.db() as db:
            row=db.execute("""SELECT e.*,s.id AS sid,s.u FROM deliveries d JOIN events e ON e.id=d.event
              JOIN subs s ON s.id=d.sub WHERE d.state='queued' ORDER BY d.rowid LIMIT 1""").fetchone()
            if not row: return False
            db.execute("UPDATE deliveries SET state='sending' WHERE sub=?",(row['sid'],))
            db.execute("UPDATE subs SET state='sending' WHERE id=?",(row['sid'],))
        state,code='unknown','transport'
        try:
            token=self.wx.access() if self.live else ''
        except Exception:
            self.finish(row,'queued','token-unavailable')
            return False
        try:
            result=self.wx.send(token,row['u'],self.topics[row['topic']],row) if self.live else {'errcode':0}
            code=result.get('errcode')
            if code==0: state='accepted' if self.live else 'mock_accepted'
            elif code==43101: state='unavailable'
            elif code is not None: state='failed'
        except Exception:
            pass
        self.finish(row,state,str(code))
        return True

    def finish(self,row,state,code):
        with self.db() as db:
            db.execute('UPDATE deliveries SET state=?,code=? WHERE sub=?',(state,code,row['sid']))
            db.execute('UPDATE subs SET state=? WHERE id=?',(state,row['sid']))
            if code=='47003':
                db.execute("UPDATE subs SET state='paused' WHERE id IN (SELECT sub FROM deliveries WHERE event=? AND state='queued')",(row['id'],))
                db.execute("UPDATE deliveries SET state='paused',code='47003' WHERE event=? AND state='queued'",(row['id'],))
