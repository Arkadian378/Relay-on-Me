import {$,icon} from './ui.js'
import {surface,red,blue} from './scene.js'

const roles=['Scout','Relay']
let session=0, timer, replay, frames=[], cursor=0, limit, live, playing=false, publication
const fmt=(n,d=1)=>Number.isFinite(n)?n.toFixed(d):'—'
const cards=roles.map((name,i)=>`<div class="pose" style="--role:${i?blue:red}">
  <div class="heading"><h2>${icon('rover')}${name}</h2><strong id="health${name}"></strong></div>
  <div class="row">Last XYZ · m<span id="xyz${name}"></span></div>
  <div class="row">XY from first sample<span id="delta${name}"></span></div>
  <div class="row">Accepted positions<span id="samples${name}"></span></div>
  <div class="row">Arrival age<span id="age${name}"></span></div>
</div>`).join('')
$('poseCards').innerHTML=cards

function plot(){
  const {c,w,h}=surface($('ages'))
  if(!w||!frames.length)return
  const start=frames[0].t,end=frames.at(-1).t
  const x=t=>42+(w-64)*(t-start)/Math.max(.05,end-start)
  const max=Math.max(limit*2,...frames.flatMap(f=>roles.map(k=>f.poses[k].age_ms||0)))
  const y=ms=>h-24-(h-40)*ms/max
  c.font='12px Consolas, monospace';c.textAlign='right'
  for(const ms of [0,limit,max]){
    c.fillStyle=ms===limit?'#ffbd77':'#a0a4b2'
    c.fillText(fmt(ms,0),35,y(ms)+4)
    c.fillStyle=ms===limit?'#fda65e99':'#33343c'
    c.fillRect(42,y(ms),w-64,1)
  }
  c.textAlign='center';c.fillStyle='#a0a4b2'
  if(end>start)for(let i=0;i<=4;i++){
    const t=start+(end-start)*i/4
    c.fillText(fmt(t)+'s',x(t),h-4)
  }
  for(const [i,f] of frames.entries()){
    if(f.stop){
      c.fillStyle='#ec16452b'
      c.fillRect(x(f.t),10,x(frames[i+1]?.t??end)-x(f.t),h-34)
    }
  }
  for(const [i,k] of roles.entries()){
    c.strokeStyle=i?blue:red
    c.lineWidth=i?1.8:3
    c.setLineDash(i?[4,4]:[])
    c.beginPath()
    for(const f of frames){
      const age=f.poses[k].age_ms
      if(age!=null)c.lineTo(x(f.t),y(age))
    }
    c.stroke()
  }
  c.setLineDash([])
  c.fillStyle='#ffffffb0';c.fillRect(x(frames[cursor].t),10,1.5,h-34)
}

function paint(){
  const f=frames[cursor]
  if(!f)return
  for(const name of roles){
    const p=f.poses[name]
    $('health'+name).textContent=p.state
    $('health'+name).className=p.state==='fresh'?'pass':'blocked'
    $('xyz'+name).textContent=p.xyz?p.xyz.map(v=>fmt(v,4)).join('  ·  '):'—'
    $('delta'+name).textContent=p.xyz?fmt(p.offset_m*100,2)+' cm':'—'
    $('samples'+name).textContent=p.count
    $('age'+name).textContent=p.xyz?fmt(p.age_ms,0)+' ms':'—'
  }
  $('guard').className=f.stop?'blocked':'pass'
  $('guard').textContent=f.stop?'STOP · feedback unavailable':'Both positions fresh'
  if(!live){
    $('v0Time').textContent=fmt(f.t,2)+' / '+fmt(frames.at(-1).t,2)+' s'
    $('v0Seek').value=cursor
    $('v0Seek').style.setProperty('--pct',(100*cursor/Math.max(1,frames.length-1))+'%')
  }
  plot()
}

function pause(){
  playing=false
  $('v0Play').textContent='Play'
  clearTimeout(timer)
}
function play(){
  if(playing)return pause()
  if(cursor===frames.length-1)cursor=0
  playing=true
  $('v0Play').textContent='Pause'
  const start=performance.now()-1000*frames[cursor].t
  function tick(){
    const t=(performance.now()-start)/1000
    while(cursor+1<frames.length&&frames[cursor+1].t<=t)cursor++
    paint()
    if(cursor===frames.length-1)pause()
    else timer=setTimeout(tick,Math.max(1,1000*(frames[cursor+1].t-t)))
  }
  tick()
}
$('v0Play').onclick=play
$('v0Seek').oninput=e=>{pause();cursor=Number(e.target.value);paint()}
$('ages').onclick=e=>{
  if(live||!frames.length)return
  pause()
  const fraction=(e.offsetX-42)/Math.max(1,$('ages').clientWidth-64)
  cursor=Math.min(frames.length-1,Math.max(0,Math.round((frames.length-1)*fraction)))
  paint()
}
new ResizeObserver(plot).observe($('ages'))
document.addEventListener('visibilitychange',()=>{if(document.hidden&&!live)pause()})

function selectMode(isLive,request){
  const token=++session
  pause();live=isLive;frames=[];cursor=0
  const scene=live&&publication
  $('cloudScene').textContent=scene?scene.name:'Cyberwave simulation · Inspection 02'
  $('cloudSceneLink').hidden=!scene
  if(scene)$('cloudSceneLink').href=scene.url
  $('cloudInfo').textContent=live?'Read-only monitor. Start physics separately in Cyberwave to receive positions.':
    'Recorded positions from Inspection 02. This recording is independent of the selected editor layout.'
  $('cloudMode').textContent=live?'SDK v0 · Live position stream':'SDK v0 · Recorded positions'
  $('cloudBadge').textContent=live?'Live · Read only':replay?'Recording':'No recording'
  $('recordedV0').classList.toggle('active',!live)
  $('liveV0').classList.toggle('active',live)
  $('v0Player').hidden=live
  $('snapshots').hidden=live||!replay?.snapshots.length
  $('v0Content').hidden=true
  $('v0Source').textContent=live?'Waiting for positions…':replay?
    replay.name+'  ·  /position arrivals  ·  recorded, read only':'No compatible cloud recording found.'
  function reveal(){
    $('v0Content').hidden=false
    $('guardNote').textContent='Arrival age in ms · orange threshold '+limit+' ms. Red intervals indicate a missing or stale position. STOP is the local watchdog decision. This monitor sends no commands.'
    paint()
  }
  if(!live){
    if(!replay)return
    frames=replay.frames;limit=replay.limit_ms;cursor=frames.length-1
    $('v0Seek').max=cursor
    $('snapshotRows').innerHTML=replay.snapshots.map(s=>`<tr><td>${s.phase}</td><td>${fmt(s.t,3)} s</td>${
      roles.map(k=>`<td>${s[k].delta_m==null?'—':fmt(s[k].delta_m*100,2)+' cm'}</td><td>${s[k].updates}</td>`).join('')
    }</tr>`).join('')
    reveal()
    return
  }
  async function poll(){
    try{
      const started=performance.now()
      const f=await request('v0/live',{signal:AbortSignal.timeout(300)})
      if(session!==token)return
      if((f.geometry_id??null)!==(publication?.geometry_id??null)){
        return feedback(true,request)
      }
      if(performance.now()-started>=f.limit_ms)throw Error('Delayed response')
      limit=f.limit_ms
      $('cloudBadge').textContent=f.connected?'Live · Read only':'Disconnected'
      $('v0Source').textContent=f.connected?'MQTT · live positions · read only':'MQTT disconnected'
      frames.push(f)
      if(frames.length>300)frames.shift()
      cursor=frames.length-1
      reveal()
    }catch{
      if(session!==token)return
      $('v0Content').hidden=true
      $('cloudBadge').textContent='Unavailable'
      $('v0Source').textContent='STOP · monitor unavailable. Retrying…'
      frames=[]
    }
    timer=setTimeout(poll,100)
  }
  poll()
}

export async function feedback(visible,request){
  const token=++session
  pause()
  if(!visible)return
  $('cloudSceneLink').hidden=$('disconnectMap').hidden=true
  $('cloudMode').textContent='SDK v0 positions'
  $('cloudBadge').textContent='Loading…'
  $('v0Source').textContent='Loading position logs…'
  $('v0Content').hidden=$('snapshots').hidden=true
  $('recordedV0').disabled=$('liveV0').disabled=true
  try{
    const data=await request('v0')
    if(token!==session)return
    replay=data.recording
    publication=data.publication
    $('disconnectMap').hidden=!publication
    $('disconnectMap').onclick=async()=>{
      const disconnect=++session
      pause()
      try{
        await request('maps/monitor',{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({geometry_id:null})})
        if(session===disconnect)feedback(true,request)
      }catch(error){if(session===disconnect)$('v0Source').textContent=error.message}
    }
    $('recordedV0').disabled=!replay
    $('liveV0').disabled=!data.live
    $('liveV0').title=data.live?'Passive MQTT monitor':'Start the server with --sdk-v0 for passive monitoring'
    $('liveV0').onclick=()=>selectMode(true,request)
    $('recordedV0').onclick=()=>selectMode(false,request)
    selectMode(data.live,request)
  }catch{
    if(token===session){
      $('cloudBadge').textContent='Unavailable'
      $('v0Source').textContent='SDK v0 unavailable. Restart the dashboard server with the updated code.'
    }
  }
}
