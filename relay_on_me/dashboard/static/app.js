import {world,portrait,red,blue} from './scene.js'
import {$,icon,time,chart,edges} from './ui.js'
import {feedback} from './feedback.js'
import {initMaps,mapName} from './maps.js'

const methods={direct:'Direct',return:'Return to coverage',fixed:'Fixed relay',deploy:'Deploy relay',reactive:'Reactive relay'}
const states={cruise:'Cruising',south:'Turning',east:'Turning',approach:'Approaching',reverse:'Reversing',hold:'Holding',parked:'Parked'}
const roles=['Scout','Relay'],panels=['A','B','C']
const all=s=>Array.from(document.querySelectorAll(s))
const modal=document.querySelector('dialog')
const number=(n,d=1)=>Number.isFinite(n)?n.toFixed(d):'—'
const escapeHTML=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
const batch=r=>r.id.split('/')[0]
const isDirect=r=>['direct','return'].includes(r.method)
const setup=r=>r.camera?'Adjusted':'Original'
// Inspection 02 summaries before the adjustable wheel limit used 0.10 N·m.
const torque=r=>number(r.wheel_torque_nm ?? 0.10,2)+' N·m'
const query=r=>new URLSearchParams({id:r.id})
let catalog,render,run,rows=[],index=0,tab='mission',manual=false,role='Scout'
let playing=false,origin,offset,saved,revision=0
let drive=null,pending=false,timer,brake=false

all('[data-icon]').forEach(i=>i.outerHTML=icon(i.dataset.icon))
const maps=initMaps({request,show,methods,table,notice,drive:toggleMode,
  replay:async id=>{
    catalog=await request('runs')
    const r=catalog.runs.find(r=>r.id===id)
    if(!r)throw Error('Recording unavailable')
    await openRun(r)
  }})
function notice(message=''){
  $('notice').textContent=message
  $('notice').hidden=!message
}
async function request(path,options){
  const res=await fetch('/api/'+path,options)
  const data=await res.json()
  if(!res.ok)throw Error(data.error||res.statusText)
  return data
}
function show(title,html){
  pause();release()
  $('modalTitle').textContent=title
  $('modalBody').innerHTML=html
  modal.showModal()
}
$('help').onclick=()=>show('Using mission control',`
  <p>Drag the 3D scene to orbit. Shift-drag to pan and scroll to zoom. The layers menu toggles trajectories, labels, links and cutaway walls. Rover icons are enlarged for visibility.</p>
  <p>Replays use local 10 Hz MuJoCo recordings. Press Space to play, drag the timeline or click the radio chart. Markers show captures. Images appear only when the base receives them. Acknowledgements can arrive later.</p>
  <p>Coverage measures the share of elapsed time with all required links above or at the synthetic radio threshold (dashed line). Amber dotted links are below it. The model uses approximate wheel contacts and uncalibrated radio parameters.</p>
  <p>Drive rovers starts a separate local simulation. Select a rover and hold an arrow or WASD key. Each pulse advances 0.1 simulated seconds. Release to brake. Space stops both rovers. Reset after a collision. Camera frames come from the selected virtual lens.</p>`)
$('close').onclick=()=>modal.close()
$('expand').onclick=()=>$('viewer').classList.toggle('enlarged')
all('[data-tab]').forEach(b=>b.onclick=()=>navigate(b.dataset.tab))
function navigate(name){
  pause();release()
  tab=name
  for(const b of all('[data-tab]')){
    const selected=b.dataset.tab===tab
    $(b.dataset.tab).hidden=!selected
    b.classList.toggle('selected',selected)
    b.setAttribute('aria-current',selected?'page':'false')
  }
  $('title').textContent={mission:mapName(run?.environment?.spec),maps:'Environments',telemetry:'Telemetry',feedback:'Inspection 02 · SDK v0',runs:'Run archive'}[tab]
  $('meta').hidden=!['mission','telemetry'].includes(tab)
  $('strategy').hidden=manual||$('meta').hidden
  $('mode').hidden=tab==='feedback'||tab==='maps'
  document.querySelector('.actions').hidden=tab==='maps'
  maps.visible(tab==='maps')
  document.querySelector('.local').hidden=tab==='feedback'
  feedback(tab==='feedback',request)
  if(tab==='runs')archive()
  if(tab==='telemetry'&&rows.length)telemetry()
  if(tab==='mission')paint()
}
function preprocess(r,i){
  const prev=rows[i-1]
  if(!r.distance_m){
    r.distance_m={}
    for(const name of roles){
      const k=name.toLowerCase(),a=r[k],b=prev?.[k]||a
      r.distance_m[name]=(prev?.distance_m[name]||0)+Math.hypot(a[0]-b[0],a[1]-b[1])
    }
  }
  r.outage=prev?prev.outage+(required().some(k=>prev.links[k].dbm<run.radio.midpoint_dbm)?r.t-prev.t:0):0
}
function required(){return isDirect(run)?['sb']:['sr','rb']}
async function openRun(r,position=0){
  pause();release()
  const token=++revision
  try{
    const trace=await request('trace?'+query(r))
    if(token!==revision)return
    manual=false;run=r;rows=trace
    rows.forEach(preprocess)
    index=Math.round(position*(rows.length-1))
    configure()
    if(tab!=='feedback')navigate(['runs','maps'].includes(tab)?'mission':tab)
  }catch(err){notice(err.message)}
}
function configure(){
  notice()
  $('mission').classList.toggle('driving',manual)
  $('mode').disabled=!catalog.control||(!catalog.runs.length&&manual)
  $('mode').innerHTML=manual?icon('play')+'Back to replay':icon('game')+'Drive rovers'
  $('meta').innerHTML=`Seed <b>${+run.seed}</b><span></span>Walls <b>${+run.radio.wall_db} dB</b><span></span>Wheel limit <b>${torque(run)}</b>`
  $('hz').textContent=run.hz+' Hz'
  $('player').hidden=manual
  $('pilot').hidden=!manual
  $('camera').hidden=!manual
  $('shots').hidden=manual
  $('photoTitle').textContent=manual?role+' camera':'Base captures'
  if(manual)return
  $('method').replaceChildren()
  for(const [method,title] of Object.entries(methods)){
    const match=catalog.runs.find(r=>batch(r)===batch(run)&&r.method===method)
    if(match)$('method').add(new Option(title,match.id,false,run.method===method))
  }
  $('seek').max=rows.length-1
  $('marks').innerHTML=Object.values(run.events).map(e=>`<b style="left:${100*e.capture/run.elapsed_s}%"></b>`).join('')
  $('shots').replaceChildren()
}
$('method').onchange=()=>openRun(catalog.runs.find(r=>r.id===$('method').value))
function pause(){
  playing=false
  $('play').innerHTML=icon('play')
  $('play').ariaLabel='Play'
}
function play(){
  if(manual||!rows.length)return
  if(playing)return pause()
  if(index>=rows.length-1)index=0
  playing=true;origin=performance.now();offset=index
  $('play').innerHTML=icon('pause')
  $('play').ariaLabel='Pause'
  requestAnimationFrame(advance)
}
function advance(now){
  if(!playing)return
  const i=Math.min(rows.length-1,offset+Math.floor(Math.max(0,now-origin)*run.hz*parseFloat($('rate').value)/1000))
  if(i!==index){index=i;paint()}
  if(index===rows.length-1)pause()
  else requestAnimationFrame(advance)
}
function seek(i){
  if(manual||!rows.length)return
  origin=performance.now();index=offset=Math.min(rows.length-1,Math.max(0,Math.round(i)));paint()
}
$('play').onclick=play
$('restart').onclick=()=>seek(0)
$('seek').oninput=e=>seek(+e.target.value)
$('rate').onchange=()=>seek(index)
$('chart').onclick=e=>seek((e.offsetX-34)/($('chart').clientWidth-49)*(rows.length-1))
function metric(iconName,label,value,unit=''){
  return `<div class="metric"><label>${icon(iconName)}${label}</label><strong>${value}</strong><em>${unit}</em></div>`
}
function vehicleCards(){
  $('vehicles').innerHTML=roles.map((name,i)=>`<div class="vehicle">
    <canvas aria-hidden="true"></canvas><div>
    <div class="name" style="color:${i?blue:red}">${name}<small id="${name}State"></small></div>
    <div class="row">Speed<span id="${name}Speed"></span></div>
    <div class="row">Yaw rate<span id="${name}Yaw"></span></div>
    <div class="row">Distance<span id="${name}Distance"></span></div>
    </div></div>`).join('')
  all('.vehicle canvas').forEach((el,i)=>new ResizeObserver(()=>portrait(el,i?blue:red)).observe(el))
}
function paint(){
  if(!rows.length||tab!=='mission')return
  const row=rows[index],t=row.t,limit=run.radio.midpoint_dbm
  const acks=panels.filter(p=>run.events[p]?.confirmed<=t)
  const done=!manual&&index===rows.length-1
  const status=manual?(row.collision?'Collision':row.state==='stale'?'Stale pose':'Manual'):done?run.outcome:playing?'Playing':'Replay'
  $('status').textContent=status[0].toUpperCase()+status.slice(1)
  $('status').classList.toggle('good',status==='success'||status==='Manual')
  const duration=t-rows[0].t
  const cover=duration?100*(1-row.outage/duration):null
  $('metrics').innerHTML=metric('clock','Elapsed time',time(t))+
    (manual?metric('game','Driving',role):metric('check','Confirmed',acks.length,'/ 3 ACK'))+
    metric('radio','Coverage',number(cover),'%')+metric('wave','Outage',number(row.outage),'s')
  for(const name of roles){
    const k=name.toLowerCase(),prev=rows[index-1],v=manual?Math.abs(row[k+'_v']):prev?
      Math.abs(row.distance_m[name]-prev.distance_m[name])/(t-prev.t):0
    $(name+'Speed').textContent=number(v,2)+' m/s'
    const delta=prev?row[k][2]-prev[k][2]:0
    const yaw=prev?Math.atan2(Math.sin(delta),Math.cos(delta))*180/Math.PI/(t-prev.t):null
    $(name+'Yaw').textContent=(Math.abs(yaw??1)<.05?'0.0':number(yaw))+' °/s'
    $(name+'Distance').textContent=number(row.distance_m[name],2)+' m'
    $(name+'State').textContent=manual?(row.collision?'Stopped':name!==role?'Idle':row.state):
      done?'Stopped':name==='Scout'?states[row.state]||row.state:isDirect(run)?'Standby':row.relay_v?'Moving':'Stationary'
  }
  if(manual){
    $('driveState').textContent=row.collision?'Collision · reset required':row.state==='stale'?'Stale pose · stopped':'WASD / arrow keys'
    $('photoCount').textContent='640 × 480'
  }else{
    $('seek').value=index
    $('seek').style.setProperty('--pct',100*index/(rows.length-1)+'%')
    $('clock').innerHTML=time(t)+' <span>/ '+time(run.elapsed_s)+'</span>'
    shots(row)
  }
  render({rows,index,direct:isDirect(run),limit,acks,geometry:run.environment})
  $('readings').innerHTML=required().map(k=>`<span style="--color:${edges[k][1]}">${edges[k][0]}<b>${number(row.links[k].dbm)} dBm</b></span>`).join('')
  chart(rows,index,required(),limit,manual)
}
new ResizeObserver(paint).observe($('chart'))
function shots(row){
  let count=0
  panels.forEach((p,i)=>{
    const event=run.events[p],got=event?.received<=row.t,ack=event?.confirmed<=row.t
    if(got)count++
    const state=got?(ack?'Confirmed':'Received'):event?.capture<=row.t?'Sending':'Pending'
    const old=$('shots').children[i]
    if(old?.dataset.state===state)return
    const btn=document.createElement('button')
    btn.className='shot'+(got?'':' pending')
    btn.dataset.state=state;btn.title='Panel '+p+' · '+state
    if(got){
      const src='/api/image?'+query(run)+'&panel='+p+'&source=base'
      btn.innerHTML=`<img alt="Panel ${p}" src="${src}"><b>${p}</b>${ack?icon('check'):''}`
      btn.onclick=()=>show('Panel '+p+' · Base capture',`<img src="${src}" alt="Panel ${p}">
        <p>Captured ${number(event.capture)} s · Received ${number(event.received)} s · ACK ${ack?number(event.confirmed)+' s':'pending'}</p>`)
    }else{
      btn.disabled=true;btn.innerHTML=icon('image')+p+' · '+state
    }
    if(old)old.replaceWith(btn);else $('shots').append(btn)
  })
  $('photoCount').textContent=count+' / 3 received'
}
function table(headers,body){
  return '<div class="table"><table><thead><tr>'+headers.map(h=>'<th>'+h+'</th>').join('')+
    '</tr></thead><tbody>'+body.join('')+'</tbody></table></div>'
}
function archive(){
  const columns=['Recorded · UTC','Environment','Strategy','Radio seed','Wall loss','Departure','Camera','Wheel limit','ACK','Coverage','Elapsed','Outcome','']
  $('runs').innerHTML=`<article><div class="heading"><h2>${icon('archive')}Recorded missions</h2>
    <div class="filters"><input type="search" aria-label="Filter runs" id="filter" placeholder="Filter by strategy, seed, camera…">
    <small id="count"></small><button id="refresh">${icon('reset')}Refresh</button></div></div>
    <p>Compare runs with the same seed, wall loss, departure rule, camera and wheel torque limit. Earlier recordings used 0.10 N·m per wheel.</p>`+
    table(columns,catalog.runs.map((r,i)=>{
      const date=batch(r).split('-').at(-1).replace(/(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)(\d\d).*/,'$1-$2-$3 · $4:$5:$6')
      return `<tr class="${r===run?'current':''}"><td>${date}</td><td>${escapeHTML(mapName(r.environment?.spec))}</td><td>${methods[r.method]}</td><td>${+r.seed}</td>
        <td>${+r.radio.wall_db} dB</td><td>${r.depart_immediately?'Immediate':'Wait'}</td><td>${setup(r)}</td><td>${torque(r)}</td>
        <td>${Object.values(r.events).filter(e=>e.confirmed!=null).length}/3</td>
        <td>${number(100*r.coverage.above_threshold_fraction)}%</td><td>${number(r.elapsed_s)} s</td>
        <td>${escapeHTML(r.outcome)}</td><td><button data-run="${i}">${icon('play')}Replay</button></td></tr>`
    }))+'</article>'
  all('[data-run]').forEach(b=>b.onclick=()=>openRun(catalog.runs[b.dataset.run]))
  const entries=all('#runs tbody tr')
  $('filter').oninput=()=>{
    const terms=$('filter').value.toLowerCase().trim().split(/\s+/)
    let visible=0
    for(const entry of entries){
      const text=Array.from(entry.cells).slice(1,-1).map(cell=>cell.textContent.toLowerCase())
      entry.hidden=!terms.every(term=>text.some(v=>/^\d+$/.test(term)?v.split(' ')[0]===term:v.includes(term)))
      if(!entry.hidden)visible++
    }
    $('count').textContent=visible+' / '+entries.length
  }
  $('filter').oninput()
  $('refresh').onclick=async()=>{
    $('refresh').disabled=true
    try{
      catalog=await request('runs')
      archive()
    }catch(err){notice(err.message);$('refresh').disabled=false}
  }
}
function telemetry(){
  const r=rows[index]
  $('telemetry').innerHTML=`<article><div class="heading"><h2>${icon('wave')}Sample at ${number(r.t)} s · ${manual?'Manual':methods[run.method]}</h2>
    <button id="export">${icon('download')}Export CSV</button></div>
    ${table(['Rover','X','Y','Heading','Distance'],roles.map(name=>{
      const [x,y,a]=r[name.toLowerCase()]
      return `<tr><td>${name}</td><td>${number(x,3)} m</td><td>${number(y,3)} m</td><td>${number(a*180/Math.PI)}°</td><td>${number(r.distance_m[name],2)} m</td></tr>`
    }))}
    ${table(['Radio link','Signal','Hop delivery probability','Walls crossed','Route'],Object.entries(edges).map(([k,[text]])=>{
      const l=r.links[k]
      return `<tr><td>${text}</td><td>${number(l.dbm)} dBm</td><td>${number(100*l.p)}%</td><td>${+l.walls}</td><td>${required().includes(k)?(manual?'Monitored':'Active'):'Reference'}</td></tr>`
    }))}
    <p>Simulated radio · ${+run.radio.midpoint_dbm} dBm threshold · ${+run.radio.sigma} dB shadowing · ${number(100*run.radio.loss)}% independent loss per hop</p>
  </article>`
  if(!manual)$('telemetry').innerHTML+=`<article><h2>${icon('camera')}Full mission · ${escapeHTML(run.outcome)} in ${number(run.elapsed_s)} s</h2>
    <p>${setup(run)} camera · ${run.depart_immediately?'Immediate departure':'Wait for ACK'} · ${number(run.coverage.below_threshold_s)} s below threshold · longest interruption ${number(run.coverage.longest_below_threshold_s)} s</p>
    ${table(['Panel','Captured (s)','Received (s)','ACK (s)','Latency (s)','Bytes','Fragments','Attempts','Drops','ACK on site'],panels.map(p=>{
      const e=run.events[p]||{}
      return '<tr><td>'+p+'</td>'+[e.capture,e.received,e.confirmed,e.latency_s,e.bytes,e.chunks,e.attempts,e.drops].map((n,i)=>'<td>'+number(n,i<4?1:0)+'</td>').join('')+'<td>'+(e.ack_at_panel==null?'—':e.ack_at_panel?'Yes':'No')+'</td></tr>'
    }))}</article>`
  $('export').onclick=()=>{
    const csv=['time_s,scout_x,scout_y,scout_yaw_rad,relay_x,relay_y,relay_yaw_rad,sr_dbm,rb_dbm,sb_dbm,outage_s',
      ...rows.map(v=>[v.t,...v.scout,...v.relay,v.links.sr.dbm,v.links.rb.dbm,v.links.sb.dbm,v.outage].map(Number).join(','))]
    const a=document.createElement('a')
    a.download='inspection02-'+(manual?'manual':batch(run)+'-'+run.method)+'.csv'
    a.href=URL.createObjectURL(new Blob([csv.join('\n')],{type:'text/csv'}))
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
  }
}
function camera(){
  $('photoTitle').textContent=role+' camera'
  $('frame').src='/api/frame?role='+role+'&t='+performance.now()
}
$('frame').onerror=()=>{if(manual){release();notice('Camera unavailable. Check the local MuJoCo renderer.')}}
$('camera').onclick=()=>show(role+' · Front camera','<img src="'+$('frame').src+'" alt="Front camera">')
function command(action){
  return request('control',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({role,action})})
}
async function toggleMode(spec){
  if(manual&&spec===undefined){
    release()
    if(saved){
      manual=false;run=saved.run;rows=saved.rows;index=saved.index
      configure();navigate('mission')
    }
    return
  }
  pause()
  $('mode').disabled=true
  const token=++revision
  try{
    const target=spec??run?.environment?.spec
    let r=target?null:await command('state')
    if(target||r.environment)r=await request('maps/drive',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(target||{})})
    if(token!==revision)return
    if(run&&!manual)saved={run,rows,index}
    manual=true;rows=[r];index=0
    const radio=r.environment?.spec.radio||{seed:7,wall_db:38,midpoint_dbm:-72,sigma:2,loss:.02}
    run={method:'manual',seed:radio.seed,radio,environment:r.environment,events:{},hz:10,wheel_torque_nm:r.wheel_torque_nm}
    preprocess(r,0);configure();navigate('mission');camera()
  }catch(err){notice(err.message);$('mode').disabled=false}
}
$('mode').onclick=()=>toggleMode()
async function pulse(action){
  if(!manual||pending)return
  const token=revision,start=performance.now()
  pending=true
  try{
    const r=await command(action)
    if(!manual||revision!==token)return
    if(action==='reset'||Math.abs(r.t-rows[index].t-.1)>.001)rows=[]
    rows.push(r);index=rows.length-1
    preprocess(r,index);paint();camera()
    if(r.collision||r.state==='stale')release(false)
  }catch(err){
    release(false);notice(err.message)
  }finally{
    pending=false
    if(brake){
      brake=false
      if(manual)pulse('stop')
      else command('stop').catch(err=>notice(err.message))
    }else if(drive&&manual){
      timer=setTimeout(()=>pulse(drive),Math.max(0,100-(performance.now()-start)))
    }
  }
}
function press(action){
  if(!manual||drive||rows[index].collision||tab!=='mission'||modal.open)return
  drive=action
  all('[data-go]').forEach(b=>b.classList.toggle('pressed',b.dataset.go===action))
  pulse(action)
}
function release(stop=true){
  clearTimeout(timer)
  const moving=drive
  drive=null
  all('[data-go]').forEach(b=>b.classList.remove('pressed'))
  if(moving&&stop&&manual){
    if(pending)brake=true
    else pulse('stop')
  }
}
$('stop').onclick=()=>{release(false);if(pending)brake=true;else pulse('stop')}
$('reset').onclick=async()=>{
  release(false)
  while(pending)await new Promise(resolve=>setTimeout(resolve,20))
  pulse('reset')
}
all('[data-role]').forEach(b=>b.onclick=()=>{
  release();role=b.dataset.role
  all('[data-role]').forEach(el=>el.classList.toggle('active',el===b))
  paint();camera()
})
all('[data-go]').forEach(b=>{
  b.onpointerdown=e=>{e.preventDefault();b.setPointerCapture(e.pointerId);press(b.dataset.go)}
  b.onlostpointercapture=()=>release()
  b.oncontextmenu=e=>e.preventDefault()
  b.onclick=e=>{if(!e.detail&&!pending){press(b.dataset.go);release()}}
})
const bindings={ArrowUp:'forward',ArrowDown:'backward',ArrowLeft:'left',ArrowRight:'right',
  KeyW:'forward',KeyS:'backward',KeyA:'left',KeyD:'right',w:'forward',s:'backward',a:'left',d:'right'}
const direction=e=>bindings[e.code]||bindings[e.key]
window.onkeydown=e=>{
  if(e.code==='Escape')$('viewer').classList.remove('enlarged')
  if(modal.open||tab!=='mission'||e.altKey||e.ctrlKey||e.metaKey||e.target.tagName==='SELECT')return
  if(e.code==='Space'){
    e.preventDefault()
    if(!e.repeat)manual?$('stop').click():play()
  }else if(manual&&direction(e)){
    e.preventDefault();if(!e.repeat)press(direction(e))
  }
}
window.onkeyup=e=>{if(direction(e)===drive)release()}
window.onblur=()=>release()
document.onvisibilitychange=()=>{if(document.hidden){pause();release()}}
async function init(){
  vehicleCards()
  catalog=await request('runs')
  render=world($('scene'),catalog)
  const list=catalog.runs
  const first=list.find(r=>!r.environment&&r.method==='reactive'&&r.camera&&r.seed===7&&!r.depart_immediately&&r.radio.wall_db===38&&
    list.some(other=>batch(other)===batch(r)&&other.method==='direct'))||list.find(r=>r.method==='reactive')||list[0]
  if(first)await openRun(first,.78)
  else if(catalog.control)await toggleMode()
  else notice('No recordings or local scene found. Run the Inspection 02 mission and refresh this page.')
  if(location.hash==='#maps')navigate('maps')
}
init().catch(err=>notice(err.message))
