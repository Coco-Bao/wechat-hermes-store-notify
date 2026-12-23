const app=getApp()
Page({data:{event:null,message:''},async onLoad(opts){try{this.setData({event:await app.api('/event',{id:opts.id})})}catch(e){this.setData({message:e.message})}}})
