"""Server-side WeChat adapter. Transport errors during send have unknown outcome."""
import json
import time
from urllib.parse import urlencode
from urllib.request import urlopen, Request

class WeChat:
    def __init__(self, appid, secret, state):
        self.appid, self.secret, self.state = appid, secret, state
        self.token, self.until = '', 0

    def call(self, path, query, body=None):
        url = 'https://api.weixin.qq.com/' + path + '?' + urlencode(query)
        data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
        with urlopen(Request(url, data=data, headers={'Content-Type':'application/json'}), timeout=12) as r:
            return json.load(r)

    def login(self, code):
        result = self.call('sns/jscode2session', dict(appid=self.appid, secret=self.secret,
                           js_code=code, grant_type='authorization_code'))
        return result.get('openid')

    def access(self):
        if time.time() >= self.until:
            r = self.call('cgi-bin/stable_token', {}, dict(grant_type='client_credential',
                          appid=self.appid, secret=self.secret))
            self.token = r['access_token']
            self.until = time.time() + max(0, r['expires_in'] - 180)
        return self.token

    def send(self, token, user, topic, event):
        fields = {key:{'value':event[source]} for key,source in topic['fields'].items()}
        return self.call('cgi-bin/message/subscribe/send', {'access_token':token}, {
            'touser':user,'template_id':topic['template'],'data':fields,
            'page':'pages/detail/index?id='+event['id'],'miniprogram_state':self.state})
