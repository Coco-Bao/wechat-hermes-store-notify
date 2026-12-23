"""Install on the store operator's Hermes profile only."""
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

def register(ctx):
    actions=[
        ('store_topics','topics','查詢本店訂閱主題及模板',{}),
        ('store_notify','send','僅在本人明確要求發送且確認到貨時執行。使用真實穩定到貨單號及發生時間；缺失時詢問，不編造。',{
            'id':{'type':'string','description':'真實到貨單號，同一事件重用'},
            'topic':{'type':'string','description':'store_topics 返回的主題 ID'},
            'at':{'type':'integer','description':'到貨時刻 Unix 毫秒，不得用重試時間代替'}}),
        ('store_status','status','查詢到貨單的投遞計數',{'id':{'type':'string'}})]
    def handler(route):
        def run(args, **kwargs):
            from gateway.session_context import get_session_env
            uid=get_session_env('HERMES_SESSION_USER_ID')
            chat=get_session_env('HERMES_SESSION_CHAT_ID')
            if (not uid or get_session_env('HERMES_SESSION_PLATFORM')!='telegram' or
                str(chat)!=str(uid) or str(uid) not in os.getenv('STORE_OPERATORS','').split(',')):
                return json.dumps({'error':'僅限已授權 Telegram 用戶私聊'},ensure_ascii=False)
            base=os.environ['STORE_API'].rstrip('/')
            if not (base.startswith('https://') or base.startswith('http://127.0.0.1:')):
                return '{"error":"invalid service URL"}'
            req=Request(base+'/ops/'+route,data=json.dumps(args).encode(),headers={
                'Content-Type':'application/json','Authorization':'Bearer '+os.environ['NOTIFY_OPS_KEY'],
                'X-Operator':str(uid)})
            try:
                with urlopen(req,timeout=15) as r: return r.read().decode()
            except HTTPError as e: return e.read().decode()
            except OSError: return '{"error":"service unavailable; query status before retry"}'
        return run
    for name,route,description,props in actions:
        schema={'name':name,'description':description,'parameters':{'type':'object','properties':props,
                'required':list(props),'additionalProperties':False}}
        ctx.register_tool(name=name,toolset='store_notify',schema=schema,handler=handler(route),description=description)
