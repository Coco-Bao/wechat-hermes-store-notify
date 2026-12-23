import json
import os
import sqlite3
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from service import Service, Problem, ROOT

def make_handler(service):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=8192: raise Problem(400,'请求大小无效')
                payload=json.loads(self.rfile.read(size))
                if not isinstance(payload,dict): raise Problem(400,'需要 JSON 对象')
                auth=self.headers.get('Authorization','')
                result=service.handle(self.path,payload,auth.removeprefix('Bearer ') if auth.startswith('Bearer ') else '',
                                      self.headers.get('X-Operator','service')[:80])
                status=200
            except Problem as e:
                status,result=e.status,{'error':str(e)}
            except sqlite3.IntegrityError:
                status,result=409,{'error':'记录已存在，请刷新'}
            except (ValueError,TypeError):
                status,result=400,{'error':'请求值无效'}
            except Exception:
                status,result=503,{'error':'服务暂时不可用'}
            out=json.dumps(result,ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type','application/json; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(out)))
            self.end_headers()
            self.wfile.write(out)
    return Handler

def main():
    mode=os.environ.get('NOTIFY_MODE','mock')
    if mode not in ('mock','live'): sys.exit('NOTIFY_MODE must be mock or live')
    config=Path(os.getenv('TOPICS_FILE',str(ROOT/'topics.example.json')))
    key=os.environ['NOTIFY_OPS_KEY']
    # Bind before recovering in-flight deliveries; run one process per database.
    http=ThreadingHTTPServer(('127.0.0.1',int(os.getenv('NOTIFY_PORT','8765'))),BaseHTTPRequestHandler)
    svc=Service(Path(os.getenv('NOTIFY_DATA',str(ROOT/'data'/mode))),json.loads(config.read_text(encoding='utf-8-sig')),key,mode=='live')
    http.RequestHandlerClass=make_handler(svc)
    def worker():
        while True:
            try: busy=svc.step()
            except Exception:
                print('worker error; check database',file=sys.stderr,flush=True)
                busy=False
            time.sleep(.15 if busy else 2)
    threading.Thread(target=worker,daemon=True).start()
    print(f'Store Notify {mode} listening on {http.server_address}',flush=True)
    http.serve_forever()
if __name__=='__main__': main()
