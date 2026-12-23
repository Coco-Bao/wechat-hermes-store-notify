const config = require('./config')
function post(path, data, token) {
  return new Promise((resolve, reject) => wx.request({
    url: config.base + path, method: 'POST', data,
    header: {Authorization: 'Bearer ' + (token || '')},
    success: r => r.statusCode === 200 ? resolve(r.data) : reject(Object.assign(new Error(r.data.error || '服務請求失敗'), {status:r.statusCode})),
    fail: () => reject(new Error('連接失敗，請檢查服務與網絡'))
  }))
}
App({
  async login() {
    if (!this.loginTask) {
      this.loginTask = (async () => {
        let code
        if (config.demo) {
          code = wx.getStorageSync('demo-user') || ('demo-' + Date.now())
          wx.setStorageSync('demo-user', code)
        } else {
          code = (await new Promise((resolve,reject)=>wx.login({success:resolve,fail:reject}))).code
        }
        this.token = (await post('/login',{code})).token
      })().finally(()=>{this.loginTask=null})
    }
    return this.loginTask
  },
  async api(path,data={}) {
    if (!this.token) await this.login()
    try { return await post(path,data,this.token) }
    catch(e) {
      if (e.status !== 401) throw e
      await this.login()
      return post(path,data,this.token)
    }
  }
})
