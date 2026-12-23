# 门店微信小程序分组通知

店主在 Telegram 向公司已有的 Hermes 发出指令。客户从小程序订阅具体商品的下一次到货。后台按主题逐人发送同一张微信模板卡片，客户在服务通知中打开统一详情页。项目仅使用小程序和公司后端，首版支持 **到货事件、一次性订阅、一个店主授权范围**。无需公众号、企业微信、手机号或 CRM。适用模板和字段以公司微信账号实际权限为准。

## 先体验

详见同目录《测试与上线手册.md》。本地 mock 不用微信密钥，模拟授权和投递。先运行 tests/test_store.py，然后按手册用微信开发者工具导入本目录。真实模式需要企业小程序 AppID、AppSecret、批准的模板、HTTPS 后端和体验成员权限。

## 文件与技术选择

- miniprogram/：原生微信小程序 JavaScript、WXML、WXSS。提醒列表负责选择、授权和登记；我的提醒显示状态及取消；详情页展示事件与到货时间。
- backend/server.py：Python 3.10+ 标准库 HTTP 服务，监听回环地址，内置单个发送工作线程。建议在公司私有服务器用受管理的 HTTPS 反向代理接入。无 pip 依赖。
- backend/service.py：SQLite 会话、授权请求、订阅、到货事件及投递明细，事务内筛选和占用。单实例适合小范围试点；不要多进程或多机器共用此库。
- backend/wechat.py：自建服务端的 code2Session、stable_token 和 subscribe/send 调用。token 仅在工作进程缓存。
- hermes/store_notify/：基于公司本地 Hermes 代码快照所用 register(ctx) 工具接口实现的目录插件，工具名 store_topics、store_notify、store_status。没有单独启用第二个 Telegram Bot。
- topics.example.json：咖啡和茶两个主题复用同一模拟到货模板。title 是门店、规格和商品的短标题，id 是稳定业务标识。首次运行前准备正式主题；配置指纹绑定数据库，防止旧授权被悄悄改作其他用途。
- tests/：后台及 Hermes→HTTP 回归测试、小程序页面逻辑测试。全部测试使用模拟数据，临时数据库放在项目 test-work/ 下。

## 一次发送经过哪些状态

顾客点按钮之前预取本人当前主题的短时请求编号。微信授权 accept 后才登记，断网可重用同一编号。小程序不会把 openid 作为参数指定收件人。后台根据用户会话生成 waiting 订阅；用户可在 waiting 或 queued 阶段取消。

店主下令后，插件从 Hermes 会话上下文获取 Telegram 用户和会话身份，要求私聊且用户在允许名单中。模型提供主题、到货单号和发生时间。到货单号可以是门店自定的稳定编号，例如 RESTOCK-20261120-01；再次描述同一次到货须使用相同编号及时间。事件时间是 Unix 毫秒，界面按 UTC+8 展示。第一版由店主确认到货事实，无库存系统对接。为确保一次指令即可执行，建议原话包含三项，例如“中环店浅烘豆已于 11 月 20 日 15:00 到货，单号 R1120A，通知订阅这款豆的顾客”。Hermes 按本次实际年份与 UTC+8 解析，模糊时询问。

后台用主题和发生时间截取订阅，进入 queued → sending。成功时记 accepted，mock 成功为 mock_accepted；43101 记 unavailable；47003 令本条 failed，同一批剩余 queued 进入 paused；响应丢失或发送中重启记 unknown，不自动补发。暂停和未知明细只供核查，首版未提供恢复按钮。微信已受理不等于客户已读。模板有误时先修复配置，再用新的测试库和新授权验收，不能重置生产库重发。

## 接口合同

统一 POST UTF-8 JSON。除登录与公开事件外，客户端接口使用登录返回的 Bearer token。内部运营接口用独立 Bearer 服务凭据。微信前端只存短时业务会话，不含密钥。错误体为含 error 的 JSON 对象。

- /login：{code} → {token}。真实模式用微信临时 code；mock 按测试别名生成稳定身份，仅限本机。
- /topics、/mine：{} → 主题列表或当前用户的订阅记录。
- /prepare：{topic} → {permit}；/confirm：{permit,accepted} → {id}。accepted 须为该次获准的模板 ID。微信最终决定能否下发。
- /cancel：{id} → {cancelled:true}；/event：{id} → {id,title,time}。详情页为公开的历史到货记录，不含会员资料。
- /ops/topics：{} → 可用主题。/ops/send：{id,topic,at} → {id,counts}。/ops/status：{id} → 各状态计数。counts 为空对象表示没有匹配的待提醒订阅，不能扩大受众。
- 当前支持 thingN 对应 title、timeN 对应 time。若实际获批模板要求其他字段，先扩展服务端映射、校验及测试再启用。不能用到货模板发送任意促销正文。

## 部署边界

公开入口仅代理 /login、/topics、/mine、/prepare、/confirm、/cancel、/event。/ops/ 只允许来自店主 Hermes 的可信网络或同机回环地址。密钥保存在服务器环境，分别管理模拟与生产数据。部署者配置 HTTPS、请求速率限制、数据目录权限、密钥轮换、SQLite 一致性备份和进程自启。一个数据库只运行一个服务实例。可用同一 VM 部署后端与 Hermes，无需暴露 Hermes 管理面板。试点默认采自建 HTTPS 服务，未采用云函数，因此需要在小程序后台配置 request 合法域名。

官方说明：[小程序登录](https://developers.weixin.qq.com/miniprogram/dev/framework/open-ability/login.html)、[微信订阅授权](https://developers.weixin.qq.com/miniprogram/dev/api/open-api/subscribe-message/wx.requestSubscribeMessage.html)、[微信订阅消息发送](https://developers.weixin.qq.com/miniprogram/dev/OpenApiDoc/mp-message-management/subscribe-message/sendMessage.html)。
