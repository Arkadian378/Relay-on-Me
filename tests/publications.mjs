import test from 'node:test'
import assert from 'node:assert/strict'
import {publications} from '../relay_on_me/dashboard/static/publications.js'

const preview={geometry_id:'abc',spec:{family:'office',seed:7}}
const verified={geometry_id:'abc',status:'verified',url:'https://cyberwave.com/test/envs/map',objects:31}

test('only an explicitly confirmed custom V2 preview can launch a billable mission',async()=>{
  const posts=[]
  const {cloud,runPilot}=controls(async()=>verified,async(path,data)=>{
    posts.push({path,data})
    return {id:'pilot-1'}
  })
  const spec={...preview.spec,version:2,split:'custom'}
  await cloud.load(preview)
  assert.equal(runPilot.hidden,true)
  await cloud.load({...preview,spec})
  assert.equal(runPilot.hidden,false)
  try{
    globalThis.confirm=()=>false
    await runPilot.onclick()
    assert.equal(posts.length,0)
    globalThis.confirm=()=>true
    let url
    globalThis.location={assign:value=>{url=value}}
    await runPilot.onclick()
    assert.deepEqual(posts,[{path:'pilot',data:{geometry_id:'abc',spec,billable:true}}])
    assert.equal(url,'pilot.html?id=pilot-1')
  }finally{delete globalThis.confirm;delete globalThis.location}
})
function controls(request,post,monitor){
  const elements={}
  const byId=id=>elements[id]??={dataset:{},removeAttribute(name){delete this[name]}}
  const cloud=publications({request,post,byId,monitor})
  return {cloud,...elements}
}

test('a verified layout can open its own passive monitor',async()=>{
  let opened=false
  const {cloud,monitorMap}=controls(async()=>verified,async(path,data)=>{
    assert.equal(path,'monitor')
    assert.deepEqual(data,{geometry_id:preview.geometry_id})
  },()=>{opened=true})
  await cloud.load(preview)
  assert.equal(monitorMap.hidden,false)
  await monitorMap.onclick()
  assert.equal(opened,true)
  assert.equal(monitorMap.disabled,false)
})

test('opening a layout reads the cached link without publishing', async()=>{
  const {cloud,openCloudMap,publishMap}=controls(async()=>verified,assert.fail)
  await cloud.load(preview)
  assert.equal(openCloudMap.href,verified.url)
  assert.equal(publishMap.textContent,'Verify again')
  cloud.lock(true)
  assert.equal(publishMap.disabled,true)
})

test('publishing sends the current preview only and supports retry',async()=>{
  let calls=0
  const {cloud,openCloudMap,publishMap,cloudMapStatus}=controls(
    async()=>({geometry_id:'abc',status:'local'}),
    async(path,data)=>{
      assert.equal(path,'publish')
      assert.deepEqual(data,preview)
      if(++calls===1)throw Error('offline')
      return verified
    })
  await cloud.load(preview)
  assert.equal(openCloudMap.hidden,true)
  await publishMap.onclick()
  assert.equal(cloudMapStatus.textContent,'offline')
  assert.equal(publishMap.textContent,'Retry')
  await publishMap.onclick()
  assert.equal(openCloudMap.href,verified.url)
})

test('an earlier response cannot attach its URL to another map',async()=>{
  let finish
  const {cloud,openCloudMap,publishMap}=controls(
    path=>path.endsWith('abc')?new Promise(r=>{finish=r}):{geometry_id:'other',status:'local'},assert.fail)
  const old=cloud.load(preview)
  await cloud.load({geometry_id:'other',spec:{seed:3}})
  finish(verified)
  await old
  assert.equal(openCloudMap.hidden,true)
  assert.equal(openCloudMap.href,undefined)
  assert.equal(publishMap.textContent,'Publish to Cyberwave')
})

test('auto publication is opt-in and only runs on save, even after reload',async()=>{
  const saved=new Map()
  globalThis.localStorage={getItem:k=>saved.get(k)??null,setItem:(k,v)=>saved.set(k,v)}
  try{
    const posts=[]
    const make=()=>controls(async()=>({geometry_id:'abc',status:'local'}),
      async(path,data)=>{posts.push(data);return verified})
    const first=make()
    assert.equal(first.autoPublish.checked,false)
    await first.cloud.saved(preview,false)
    await first.cloud.saved(preview,true)
    const second=make()
    assert.equal(second.autoPublish.checked,true)
    await second.cloud.load(preview)
    assert.deepEqual(posts,[preview])
    await second.cloud.saved(preview,false)
    assert.equal(make().autoPublish.checked,false)
    assert.equal(posts.length,1)
  }finally{delete globalThis.localStorage}
})
