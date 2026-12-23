# 門店微信小程序分組通知

店主在 Telegram 向公司已有的 Hermes 發出指令。客戶從小程序訂閱具體商品的下一次到貨。後台按主題逐人發送同一張微信模板卡片，客戶在服務通知中打開統一詳情頁。項目僅使用小程序和公司後端，首版支持 **到貨事件、一次性訂閱、一個店主授權範圍**。無需公眾號、企業微信、手機號或 CRM。適用模板和字段以公司微信賬號實際權限為準。

## 先體驗

詳見同目錄《測試與上線手冊.md》。本地 mock 不用微信密鑰，模擬授權和投遞。先運行 tests/test_store.py，然後按手冊用微信開發者工具導入本目錄。真實模式需要企業小程序 AppID、AppSecret、批准的模板、HTTPS 後端和體驗成員權限。

## 文件與技術選擇

- miniprogram/：原生微信小程序 JavaScript、WXML、WXSS。提醒列表負責選擇、授權和登記；我的提醒顯示狀態及取消；詳情頁展示事件與到貨時間。
- backend/server.py：Python 3.10+ 標準庫 HTTP 服務，監聽迴環地址，內置單個發送工作線程。建議在公司私有服務器用受管理的 HTTPS 反向代理接入。無 pip 依賴。
- backend/service.py：SQLite 會話、授權請求、訂閱、到貨事件及投遞明細，事務內篩選和佔用。單實例適合小範圍試點；不要多進程或多機器共用此庫。
- backend/wechat.py：自建服務端的 code2Session、stable_token 和 subscribe/send 調用。token 僅在工作進程緩存。
- hermes/store_notify/：基於公司本地 Hermes 代碼快照所用 register(ctx) 工具接口實現的目錄插件，工具名 store_topics、store_notify、store_status。沒有單獨啓用第二個 Telegram Bot。
- topics.example.json：咖啡和茶兩個主題複用同一模擬到貨模板。title 是門店、規格和商品的短標題，id 是穩定業務標識。首次運行前準備正式主題；配置指紋綁定數據庫，防止舊授權被悄悄改作其他用途。
- tests/：後台及 Hermes→HTTP 迴歸測試、小程序頁面邏輯測試。全部測試使用模擬數據，臨時數據庫放在項目 test-work/ 下。

## 一次發送經過哪些狀態

顧客點按鈕之前預取本人當前主題的短時請求編號。微信授權 accept 後才登記，斷網可重用同一編號。小程序不會把 openid 作為參數指定收件人。後台根據用戶會話生成 waiting 訂閱；用戶可在 waiting 或 queued 階段取消。

店主下令後，插件從 Hermes 會話上下文獲取 Telegram 用戶和會話身份，要求私聊且用戶在允許名單中。模型提供主題、到貨單號和發生時間。到貨單號可以是門店自定的穩定編號，例如 RESTOCK-20261120-01；再次描述同一次到貨須使用相同編號及時間。事件時間是 Unix 毫秒，界面按 UTC+8 展示。第一版由店主確認到貨事實，無庫存系統對接。為確保一次指令即可執行，建議原話包含三項，例如“中環店淺烘豆已於 11 月 20 日 15:00 到貨，單號 R1120A，通知訂閱這款豆的顧客”。Hermes 按本次實際年份與 UTC+8 解析，模糊時詢問。

後台用主題和發生時間截取訂閱，進入 queued → sending。成功時記 accepted，mock 成功為 mock_accepted；43101 記 unavailable；47003 令本條 failed，同一批剩餘 queued 進入 paused；響應丟失或發送中重啓記 unknown，不自動補發。暫停和未知明細只供核查，首版未提供恢復按鈕。微信已受理不等於客戶已讀。模板有誤時先修復配置，再用新的測試庫和新授權驗收，不能重置生產庫重發。

## 接口合同

統一 POST UTF-8 JSON。除登錄與公開事件外，客戶端接口使用登錄返回的 Bearer token。內部運營接口用獨立 Bearer 服務憑據。微信前端只存短時業務會話，不含密鑰。錯誤體為含 error 的 JSON 對象。

- /login：{code} → {token}。真實模式用微信臨時 code；mock 按測試別名生成穩定身份，僅限本機。
- /topics、/mine：{} → 主題列表或當前用戶的訂閱記錄。
- /prepare：{topic} → {permit}；/confirm：{permit,accepted} → {id}。accepted 須為該次獲準的模板 ID。微信最終決定能否下發。
- /cancel：{id} → {cancelled:true}；/event：{id} → {id,title,time}。詳情頁為公開的歷史到貨記錄，不含會員資料。
- /ops/topics：{} → 可用主題。/ops/send：{id,topic,at} → {id,counts}。/ops/status：{id} → 各狀態計數。counts 為空對象表示沒有匹配的待提醒訂閱，不能擴大受眾。
- 當前支持 thingN 對應 title、timeN 對應 time。若實際獲批模板要求其他字段，先擴展服務端映射、校驗及測試再啓用。不能用到貨模板發送任意促銷正文。

## 部署邊界

公開入口僅代理 /login、/topics、/mine、/prepare、/confirm、/cancel、/event。/ops/ 只允許來自店主 Hermes 的可信網絡或同機迴環地址。密鑰保存在服務器環境，分別管理模擬與生產數據。部署者配置 HTTPS、請求速率限制、數據目錄權限、密鑰輪換、SQLite 一致性備份和進程自啓。一個數據庫只運行一個服務實例。可用同一 VM 部署後端與 Hermes，無需暴露 Hermes 管理面板。試點默認採自建 HTTPS 服務，未採用雲函數，因此需要在小程序後台配置 request 合法域名。

官方說明：[小程序登錄](https://developers.weixin.qq.com/miniprogram/dev/framework/open-ability/login.html)、[微信訂閱授權](https://developers.weixin.qq.com/miniprogram/dev/api/open-api/subscribe-message/wx.requestSubscribeMessage.html)、[微信訂閱消息發送](https://developers.weixin.qq.com/miniprogram/dev/OpenApiDoc/mp-message-management/subscribe-message/sendMessage.html)。
