// Exercise the actual page and app modules with a mock WeChat runtime.
const assert = require('node:assert/strict')

let app, page
const data = new Map()
const config = require('../miniprogram/config')
config.demo = false
global.App = x => { app=x }
global.getApp = () => app
global.Page = x => { page=x; x.setData = patch => Object.assign(x.data,patch) }
const topic={id:'coffee',template:'T',title:'咖啡'}
const requests=[]
let accept=false, lost=false, subscribed=false, confirmCount=0
global.wx={
  getStorageSync:k=>data.get(k),setStorageSync:(k,v)=>data.set(k,v),removeStorageSync:k=>data.delete(k),
  login:({success})=>success({code:'wx-code'}),
  requestSubscribeMessage:({success})=>success({T:accept?'accept':'reject'}),
  request:({url,data,success,fail})=>{
    const path=new URL(url).pathname
    requests.push(path)
    let result
    if(path==='/login') result={token:'token'}
    if(path==='/topics') result=[topic]
    if(path==='/mine') result=subscribed?[{topic:'coffee',state:'waiting',id:'P'}]:[]
    if(path==='/prepare') result={permit:'P'}
    if(path==='/confirm') {
      assert.deepEqual(data,{permit:'P',accepted:'T'})
      confirmCount++;subscribed=true
      if(lost){lost=false;return fail()}
      result={id:'P'}
    }
    if(path==='/cancel'){subscribed=false;result={cancelled:true}}
    if(path==='/event') result={id:data.id,title:'咖啡'}
    success({statusCode:200,data:result})
  }
}
require('../miniprogram/app')
async function test(){
  require('../miniprogram/pages/topics/index')
  await page.onShow()
  assert.equal(page.data.rows[0].permit,'P')
  const click={currentTarget:{dataset:{index:0}}}
  await page.subscribe(click)
  assert.equal(confirmCount,0)
  accept=true;lost=true
  await page.subscribe(click)
  assert.equal(data.get('pending-confirm').permit,'P')
  await page.onShow()
  assert.equal(confirmCount,2)
  assert.equal(page.data.rows[0].active,true)
  require('../miniprogram/pages/mine/index')
  await page.onShow()
  assert.equal(page.data.rows[0].label,'等待到貨')
  await page.cancel({currentTarget:{dataset:{id:'P'}}})
  assert.equal(page.data.rows.length,0)
  require('../miniprogram/pages/detail/index')
  await page.onLoad({id:'E7'})
  assert.equal(page.data.event.id,'E7')
  console.log('PASS page flows: login, reject, accept, retry, list, cancel, detail')
}
test().catch(e=>{console.error(e);process.exitCode=1})
