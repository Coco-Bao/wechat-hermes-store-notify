const app=getApp()
const labels={waiting:'等待到貨',cancelled:'已取消',queued:'待發送',sending:'正在提交',accepted:'微信已受理',mock_accepted:'模擬發送成功',unknown:'結果待核實',failed:'提交失敗',unavailable:'微信授權不可用',paused:'暫停發送'}
Page({data:{rows:[],message:''},async onShow(){
  try{const topics=await app.api('/topics'), rows=await app.api('/mine')
    this.setData({rows:rows.map(r=>({...r,label:labels[r.state]||r.state,title:topics.find(t=>t.id===r.topic).title})),message:rows.length?'':'暫無訂閱'})
  }catch(e){this.setData({message:e.message})}
},async cancel(e){try{await app.api('/cancel',{id:e.currentTarget.dataset.id});await this.onShow()}catch(err){this.setData({message:err.message})}}})
