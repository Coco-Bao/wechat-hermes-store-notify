const app=getApp()
const config=require('../../config')
Page({
  data:{rows:[], busy:false, message:'', demo:config.demo},
  async onShow(){
    this.setData({busy:true,message:''})
    try {
      const pending=wx.getStorageSync('pending-confirm')
      if (pending) {
        try { await app.api('/confirm',pending) }
        catch(e) { if(e.status!==400 && e.status!==409) throw e }
        wx.removeStorageSync('pending-confirm')
      }
      const topics=await app.api('/topics'), mine=await app.api('/mine')
      const rows=await Promise.all(topics.map(async t=>{
        const active=mine.some(s=>s.topic===t.id && s.state==='waiting')
        const p=active?{}:await app.api('/prepare',{topic:t.id})
        return {...t,active,permit:p.permit||''}
      }))
      this.setData({rows})
    } catch(e){this.setData({rows:[],message:e.message})}
    finally{this.setData({busy:false})}
  },
  async subscribe(e){
    if(this.data.busy)return
    const t=this.data.rows[e.currentTarget.dataset.index]
    this.setData({busy:true,message:''})
    try{
      const res=config.demo?{[t.template]:'accept'}:await new Promise((resolve,reject)=>
        wx.requestSubscribeMessage({tmplIds:[t.template],success:resolve,fail:reject}))
      if(res[t.template]!=='accept'){this.setData({message:'未獲得本次授權'});return}
      const data={permit:t.permit,accepted:t.template}
      wx.setStorageSync('pending-confirm',data)
      await app.api('/confirm',data)
      wx.removeStorageSync('pending-confirm')
      await this.onShow()
    }catch(err){this.setData({message:err.message||err.errMsg||'登記失敗，請刷新'})}
    finally{this.setData({busy:false})}
  }
})
