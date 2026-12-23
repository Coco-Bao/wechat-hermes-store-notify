const app=getApp()
const labels={waiting:'等待到货',cancelled:'已取消',queued:'待发送',sending:'正在提交',accepted:'微信已受理',mock_accepted:'模拟发送成功',unknown:'结果待核实',failed:'提交失败',unavailable:'微信授权不可用',paused:'暂停发送'}
Page({data:{rows:[],message:''},async onShow(){
  try{const topics=await app.api('/topics'), rows=await app.api('/mine')
    this.setData({rows:rows.map(r=>({...r,label:labels[r.state]||r.state,title:topics.find(t=>t.id===r.topic).title})),message:rows.length?'':'暂无订阅'})
  }catch(e){this.setData({message:e.message})}
},async cancel(e){try{await app.api('/cancel',{id:e.currentTarget.dataset.id});await this.onShow()}catch(err){this.setData({message:err.message})}}})
