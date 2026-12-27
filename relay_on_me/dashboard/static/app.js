import {world,portrait,red,blue} from './scene.js'
import {$,icon,time,chart,edges} from './ui.js'
import {feedback} from './feedback.js'
import {initMaps,mapName,sameMap,defaultMap,floorPlan} from './maps.js'
import {runArchive} from './archive.js'
import {trainingMonitor} from './training.js'

const controllers={direct:'Direct',return:'Return to coverage',fixed:'Fixed relay',deploy:'Deploy relay',reactive:'Reactive relay'}
const methods={...controllers,state3:'MAPPO State v3',vision4:'MAPPO Vision v4'}
const states={cruise:'Cruising',south:'Turning',east:'Turning',approach:'Approaching',reverse:'Reversing',returning:'Returning',hold:'Holding',parked:'Parked'}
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
let playing=false,origin,offset,revision=0
let selected,ready=false,live=false
const selectionKey='relay.environment.v1'
let drive=null,pending=false,timer,brake=false

all('[data-icon]').forEach(i=>i.outerHTML=icon(i.dataset.icon))
const training=trainingMonitor({request,table,methods,viewBatch:id=>navigate('runs',id)})
const maps=initMaps({request,show,methods:controllers,table,notice,select:selectEnvironment,
  current:()=>selected.spec,geometry:()=>selected,go:(page='mission')=>navigate(page),viewBatch:id=>navigate('runs',id),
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
const post=(path,data)=>request('maps/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
function remember(geometry){
  selected=geometry
  try{localStorage.setItem(selectionKey,JSON.stringify(selected.spec))}catch{}
}
function selectEnvironment(geometry){
  if(sameMap(geometry.spec,run?.environment?.spec))return
  remember(geometry)
  setupMission()
}
function setupMission(){
  ++revision
  pause();release(false)
  manual=live=false;ready=true
  const method=$('launchMethod').value
  const initial=selected.initial
  const {radio,wheel_torque_nm}=initial
  run={method,seed:radio.seed,radio,environment:selected,events:{},hz:10,wheel_torque_nm}
  rows=[structuredClone(method==='fixed'?initial.fixed:initial.start)]
  index=0
  preprocess(rows[0],0)
  configure()
  if(tab==='mission')navigate('mission')
}
function replayOptions(){
  const picker=$('method')
  picker.replaceChildren(new Option('Replays for this map',''))
  for(const r of catalog.runs){
    if(!sameMap(r.environment?.spec,run.environment?.spec))continue
    const stamp=batch(r).split('-').at(-1)
    const date=stamp.slice(4,6)+'/'+stamp.slice(6,8)+' '+stamp.slice(9,11)+':'+stamp.slice(11,13)
    const label=methods[r.method]+(r.demo?' · '+r.demo.phase:'')+' · '+r.outcome+' · '+date+' UTC'+
      (run.environment?'':' · '+r.radio.wall_db+' dB · seed '+r.seed)
    picker.add(new Option(label,r.id,false,r.id===run.id))
  }
  picker.hidden=live||manual||picker.length<=1
}
function missionControls(){
  $('strategy').hidden=!ready
  const archived=!run.environment
  $('mode').hidden=live||archived
  $('mode').disabled=!manual&&!catalog.control
  $('mode').innerHTML=manual?icon('grid')+'Back to setup':icon('game')+'Drive rovers'
  $('launch').hidden=manual
  $('launch').disabled=live||(ready&&!catalog.control)
  $('launch').innerHTML=archived?icon('grid')+'Back to '+mapName(selected.spec):
    icon('play')+(live?'Running…':ready?'Run mission':'New mission')
  $('briefing').hidden=manual
  $('leaveOption').hidden=!ready||['direct','return'].includes(run.method)
  $('missionInfo').textContent=ready?'3 panels · 180 s'+(run.method==='return'?' · Immediate departure':run.method==='direct'?' · Wait for ACK':''):
    live?'Simulating…':run.demo?'Cyberwave start · '+run.demo.phase+' · Synthetic radio':
    methods[run.method]+' · '+(run.depart_immediately?'Immediate':'Wait for ACK')
  $('viewLabel').textContent=manual?'Manual drive':ready?'Start positions':(live?'Live · ':'Replay · ')+methods[run.method]
  $('player').hidden=manual||ready||live
  replayOptions()
}
for(const [key,name] of Object.entries(controllers))$('launchMethod').add(new Option(name,key,false,key==='reactive'))
$('launchMethod').onchange=setupMission
$('changeMap').onclick=()=>navigate('maps')
$('launch').onclick=async()=>{
  if(!ready)return setupMission()
  const token=++revision
  const method=run.method
  const depart=method==='return'||(method!=='direct'&&$('leaveEarly').checked)
  live=true;ready=false
  run.depart_immediately=depart
  $('shots').replaceChildren()
  missionControls();paint()
  try{
    const job=await post('mission',{spec:selected.spec,method,depart})
    let count=0
    while(token===revision){
      const state=await request('maps/mission?id='+encodeURIComponent(job.id)+'&offset='+count)
      if(token!==revision)return
      if(state.samples.length){
        if(!count)rows=[]
        for(const sample of state.samples){
          rows.push(sample)
          preprocess(sample,count++)
        }
        run.events=state.events;index=count-1
        if(tab==='telemetry')telemetry()
        else paint()
      }
      if(state.status!=='running'){
        const id=state.rows[0]?.replay
        if(!id)throw Error('Local mission failed. Check the scene archive and MuJoCo renderer.')
        catalog=await request('runs')
        if(token!==revision)return
        const result=catalog.runs.find(r=>r.id===id)
        if(!result)throw Error('Recording unavailable')
        live=false;run=result;configure()
        if(tab==='mission')navigate('mission')
        if(tab==='telemetry')telemetry()
        if(tab==='runs')archive()
        return
      }
      await new Promise(resolve=>setTimeout(resolve,200))
    }
  }catch(e){if(token===revision){setupMission();notice(e.message)}}
}
function show(title,html){
  pause();release()
  $('modalTitle').textContent=title
  $('modalBody').innerHTML=html
  modal.showModal()
}
$('help').onclick=()=>show('Using mission control',`
  <p>Environments → Editor can publish the current geometry and both Beast starts to Cyberwave. Publishing does not start physics. Automatic publishing applies only when you save a favorite. Radio settings stay local.</p>
  <p>The map seed controls geometry within each family, split and generator configuration. The radio seed drives simulated shadowing and delivery attempts. Save edited layouts as favorites.</p>
  <p>Runs groups local recordings by layout. Benchmarks shows just the current or latest comparison. Telemetry follows Mission control. Cloud · SDK v0 uses a separate Cyberwave position stream or its recording.</p>
  <p>Select a site in Environments or edit a layout. Mission control uses the last valid selection. Choose a strategy and run a local mission, drive manually, or open a matching replay. Each mission starts from reset.</p>
  <p>Drag the 3D scene to orbit. Shift-drag to pan and scroll to zoom. The layers menu toggles trajectories, labels, links and cutaway walls. Rover icons are enlarged for visibility.</p>
  <p>Replays use local 10 Hz MuJoCo recordings. Press Space to play, drag the timeline or click the radio chart. Markers show captures. Images appear only when the base receives them. Acknowledgements can arrive later.</p>
  <p>Coverage measures the share of elapsed time with all required links above or at the synthetic radio threshold (dashed line). Amber dotted links are below it. The model uses approximate wheel contacts and uncalibrated radio parameters.</p>
  <p>Drive rovers starts a separate local simulation. Select a rover and hold an arrow or WASD key. Each pulse advances 0.1 simulated seconds. Release to brake. Space stops both rovers. Reset after a collision. Camera frames come from the selected virtual lens.</p>`)
$('close').onclick=()=>modal.close()
$('expand').onclick=()=>$('viewer').classList.toggle('enlarged')
all('[data-tab]').forEach(b=>b.onclick=()=>navigate(b.dataset.tab))
window.addEventListener('hashchange',()=>{
  const name=location.hash.slice(1)||'mission'
  if(name==='editor')return navigate(name)
  if(name==='demo'||name==='vision4')return openDemo(name)
  if(name!==tab&&all('[data-tab]').some(b=>b.dataset.tab===name))navigate(name)
})
async function openDemo(name){
  if(!catalog||live||manual)return
  const method=name==='demo'?'state3':'vision4'
  const demo=catalog.runs.find(r=>r.method===method&&r.demo?.phase==='after Relay')
  if(!demo)return notice('No recorded '+methods[method]+' demo found. Run the Inspection 02 demo first.')
  if(tab!=='mission')navigate('mission')
  await openRun(demo)
}
function navigate(name,jobId){
  if(!selected)return
  pause();release()
  tab=name==='editor'?'maps':name
  if(tab==='maps'&&run?.id&&!run.environment)setupMission()
  if(tab!=='mission')$('viewer').classList.remove('enlarged')
  const demoHash=run?.demo?.phase==='after Relay'?(run.method==='state3'?'#demo':'#vision4'):''
  history.replaceState(null,'',tab==='mission'?location.pathname+demoHash:'#'+name)
  for(const b of all('[data-tab]')){
    const selected=b.dataset.tab===tab
    $(b.dataset.tab).hidden=!selected
    b.classList.toggle('selected',selected)
    b.setAttribute('aria-current',selected?'page':'false')
  }
  $('title').textContent={mission:mapName(run?.environment?.spec),maps:'Environments',telemetry:'Telemetry',feedback:'Cloud diagnostics',runs:'Run archive',training:'Training'}[tab]
  $('meta').hidden=tab!=='mission'
  $('changeMap').hidden=tab!=='mission'
  document.querySelector('.actions').hidden=tab!=='mission'
  maps.visible(tab==='maps',name==='editor')
  document.querySelector('.local').hidden=tab==='feedback'
  feedback(tab==='feedback',request)
  training(tab==='training')
  if(tab==='runs'){archive(jobId);refreshArchive(jobId)}
  if(tab==='telemetry'&&rows.length)telemetry()
  if(tab==='mission'&&run){missionControls();paint()}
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
    const spec=r.environment?.spec
    const [trace,geometry]=await Promise.all([request('trace?'+query(r)),
      sameMap(spec,selected.spec)?selected:spec?post('preview',spec):null])
    if(token!==revision)return
    if(geometry)remember(geometry)
    ready=live=manual=false;run=r;rows=trace
    if(geometry){
      $('launchMethod').value=r.method
      $('leaveEarly').checked=r.depart_immediately
    }
    rows.forEach(preprocess)
    index=Math.round(position*(rows.length-1))
    configure()
    if(tab!=='feedback')navigate(['runs','maps'].includes(tab)?'mission':tab)
  }catch(err){notice(err.message)}
}
function configure(){
  notice()
  $('mission').classList.toggle('driving',manual)
  missionControls()
  $('meta').innerHTML=`Radio seed <b>${+run.seed}</b><span></span>Walls <b>${+run.radio.wall_db} dB</b><span></span><b>${torque(run)}</b>`
  $('hz').textContent=run.hz+' Hz'
  $('pilot').hidden=!manual
  $('camera').hidden=!manual
  $('shots').hidden=manual
  $('photoTitle').textContent=manual?role+' camera':'Base captures'
  $('shots').replaceChildren()
  if(manual||ready||live)return
  $('seek').max=rows.length-1
  $('marks').innerHTML=Object.values(run.events).map(e=>`<b style="left:${100*e.capture/run.elapsed_s}%"></b>`).join('')
}
$('method').onchange=()=>{if($('method').value)openRun(catalog.runs.find(r=>r.id===$('method').value))}
function pause(){
  playing=false
  $('play').innerHTML=icon('play')
  $('play').ariaLabel='Play'
}
function play(){
  if(manual||ready||live||!rows.length)return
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
  if(manual||ready||live||!rows.length)return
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
  const done=!manual&&!ready&&!live&&index===rows.length-1
  const status=ready?'Ready':live?'Running':manual?(row.collision?'Collision':row.state==='stale'?'Stale pose':'Manual'):done?run.outcome:playing?'Playing':'Replay'
  $('status').textContent=status[0].toUpperCase()+status.slice(1)
  $('status').classList.toggle('good',['success','Manual','Ready'].includes(status))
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
    const scoutState=(run.environment||run.demo)&&row.differential&&!row.scout_v?'Turning':
      row.state==='east'&&row.scout_v?'Cruising':states[row.state]||row.state
    $(name+'State').textContent=ready?'Ready':manual?(row.collision?'Stopped':name!==role?'Idle':row.state):
      row.policy?.[name]?row.policy[name][0]:
      done?'Stopped':name==='Scout'?scoutState:isDirect(run)?'Standby':row.relay_v?'Moving':row.relay_differential?'Turning':'Stationary'
  }
  if(manual){
    $('driveState').textContent=row.collision?'Collision · reset required':row.state==='stale'?'Stale pose · stopped':'WASD / arrow keys'
    $('photoCount').textContent='640 × 480'
  }else if(ready||live){
    if(live)$('missionInfo').textContent='Simulating · '+time(t)+' / 03:00 · '+acks.length+' ACK'
    $('photoCount').textContent=live?'Images available after run':'Awaiting mission'
    $('shots').innerHTML=panels.map(p=>'<div class="shot pending">'+icon(acks.includes(p)?'check':'camera')+p+' · '+
      (acks.includes(p)?'Confirmed':run.events[p]?'Sending':'Pending')+'</div>').join('')
  }else{
    $('seek').value=index
    $('seek').style.setProperty('--pct',100*index/(rows.length-1)+'%')
    $('clock').innerHTML=time(t)+' <span>/ '+time(run.elapsed_s)+'</span>'
    shots(row)
  }
  render({rows,index,direct:isDirect(run),limit,acks,geometry:run.environment,planned:ready,deploy:run.method==='deploy'})
  $('peerStrip').hidden=!row.peers
  if(row.peers)$('peerStrip').innerHTML=roles.map((name,i)=>{
    const p=row.peers[name]
    return '<span>'+roles[1-i]+' → '+name+' <b class="'+(p.valid?'pass':'blocked')+'">'+
      escapeHTML(p.status)+(p.age_s==null?'':' · '+number(p.age_s)+' s')+'</b></span>'
  }).join('')
  $('readings').innerHTML=required().map(k=>`<span style="--color:${edges[k][1]}">${edges[k][0]}<b>${number(row.links[k].dbm)} dBm</b></span>`).join('')
  chart(rows,index,required(),limit,manual||ready||live)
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
const records=runArchive({methods,number,escapeHTML,setup,torque,openRun,refresh:refreshArchive})
function archive(jobId){
  records.show(catalog,selected.spec,run,jobId)
}
let refreshVersion=0
async function refreshArchive(jobId){
  const token=++refreshVersion
  $('refresh').disabled=true
  try{
    const data=await request('runs')
    if(token!==refreshVersion||tab!=='runs')return
    catalog=data
    archive(jobId)
  }catch(err){notice(err.message)}
  finally{if(token===refreshVersion)$('refresh').disabled=false}
}
function messages(r){
  if(!r.peers)return '<p>'+(isDirect(run)?'Direct mode · Peer messages disabled.':
    ready?'Peer messages start with a relay mission or manual drive.':'This recording predates peer telemetry.')+'</p>'
  return table(['Sender → receiver','State','Sequence','Age','Last pose · m','Intent','Task','Last ACK','RX signal'],roles.map((role,i)=>{
    const p=r.peers[role],m=p.message
    const pose=m?m.pose_xy_yaw.slice(0,2).map(v=>number(v,2)).join(' · '):'—'
    return '<tr><td>'+roles[1-i]+' → '+role+'</td><td class="'+(p.valid?'pass':'blocked')+'">'+escapeHTML(p.status)+
      '</td><td>'+(p.seq??'—')+'</td><td>'+(p.age_s==null?'—':number(p.age_s)+' s')+'</td><td>'+pose+'</td><td>'+
      escapeHTML(m?.intent||'—')+'</td><td>'+escapeHTML(m?.mission_progress||'—')+'</td><td>'+(m?.last_base_ack_seq??'—')+
      '</td><td>'+(p.valid?number(p.rx_dbm)+' dBm':'—')+'</td></tr>'
  }))+'<p>Age starts on receipt. Missing, invalid and stale payloads are masked. The reactive controller still uses its original beacons.</p>'+
  (run.peer_protocol?table(['Receiver · full mission','Sent to peer','Accepted','Dropped','Out of order','In flight','Fresh samples'],roles.map(role=>{
    const stats=run.peer_protocol.receivers[role]
    return '<tr><td>'+role+'</td>'+['sent','accepted','dropped','obsolete','pending'].map(k=>'<td>'+stats[k]+'</td>').join('')+
      '<td>'+number(100*stats.fresh_fraction)+'%</td></tr>'
  })):'')
}
function telemetry(){
  const r=rows[index]
  const source=ready?'Start positions':manual?'Manual drive':live?'Simulation running':'Recorded replay'
  const desc=ready?'Initial values before motion. Run a mission or drive to collect samples.':
    manual?'Last simulation step. Return to Mission control to drive.':live?'Samples are updating as the mission runs.':
    'Paused at the Mission control playhead. Seek in the replay to inspect a different sample.'
  $('telemetry').innerHTML=`<article class="dataSource">
    <span class="miniPlan" aria-hidden="true">${floorPlan(run.environment||catalog)}</span>
    <div><small>Local MuJoCo · ${manual?role:methods[run.method]}</small>
      <h2>${escapeHTML(mapName(run.environment?.spec))}</h2><p>${desc}</p>
    </div><span class="sourceTag">${source}</span></article>
    <article><div class="heading"><h2>${icon('rover')}Rover positions · ${number(r.t)} s</h2>
    <button id="export">${icon('download')}Export CSV</button></div>
    ${table(['Rover','X','Y','Heading','Distance'],roles.map(name=>{
      const [x,y,a]=r[name.toLowerCase()]
      return `<tr><td>${name}</td><td>${number(x,3)} m</td><td>${number(y,3)} m</td><td>${number(a*180/Math.PI)}°</td><td>${number(r.distance_m[name],2)} m</td></tr>`
    }))}
    </article>
    ${run.demo?`<article><div class="heading"><h2>${icon('branch')}Policy decisions</h2><small>1 Hz · Local simulation</small></div>
      <p>Recorded Cyberwave SDK v0 start · ${escapeHTML(run.demo.phase)} · Initial heading assumed 0°</p>
      ${table(['Rover','Recorded start (m)','Action','Waypoint (m)'],roles.map(name=>{
        const [action,goal]=r.policy?.[name]||['stop',null]
        const xy=point=>point?point.map(v=>number(v,4)).join(' · '):'—'
        return '<tr><td>'+name+'</td><td>'+xy(run.demo.start_xy[name])+'</td><td>'+escapeHTML(action)+'</td><td>'+xy(goal)+'</td></tr>'
      }))}
      <p>Only the starting coordinates came from the recording. MuJoCo produced the motion and camera frames. Radio and ACK traffic are synthetic.</p>
    </article>`:''}
    <article><div class="heading"><h2>${icon('radio')}Simulated radio</h2><small>Radio seed ${+run.seed} · ${+run.radio.wall_db} dB per wall</small></div>
    ${table(['Radio link','Signal','Hop delivery probability','Walls crossed','Route'],Object.entries(edges).map(([k,[text]])=>{
      const l=r.links[k]
      return `<tr><td>${text}</td><td>${number(l.dbm)} dBm</td><td>${number(100*l.p)}%</td><td>${+l.walls}</td><td>${required().includes(k)?(manual?'Monitored':'Active'):'Reference'}</td></tr>`
    }))}
    <p>${+run.radio.midpoint_dbm} dBm threshold · ${+run.radio.sigma} dB shadowing · ${number(100*run.radio.loss)}% independent loss per hop</p>
  </article>
  <article><div class="heading"><h2>${icon('branch')}Peer messages</h2><small>${r.peers?
    (run.peer_protocol?.hz??2)+' Hz · Stale after '+(run.peer_protocol?.stale_s??1.5)+' s':''}</small></div>
    ${messages(r)}</article>`
  if(!manual&&!ready&&!live)$('telemetry').innerHTML+=`<article><h2>${icon('camera')}Full mission · ${escapeHTML(run.outcome)} in ${number(run.elapsed_s)} s</h2>
    <p>${setup(run)} camera · ${run.demo?'Policy-controlled departure':run.depart_immediately?'Immediate departure':'Wait for ACK'} · ${number(run.coverage.below_threshold_s)} s below threshold · longest interruption ${number(run.coverage.longest_below_threshold_s)} s</p>
    ${table(['Panel','Captured (s)','Received (s)','ACK (s)','Latency (s)','Bytes','Fragments','Attempts','Drops','ACK on site'],panels.map(p=>{
      const e=run.events[p]||{}
      return '<tr><td>'+p+'</td>'+[e.capture,e.received,e.confirmed,e.latency_s,e.bytes,e.chunks,e.attempts,e.drops].map((n,i)=>'<td>'+number(n,i<4?1:0)+'</td>').join('')+'<td>'+(e.ack_at_panel==null?'—':e.ack_at_panel?'Yes':'No')+'</td></tr>'
    }))}</article>`
  $('export').onclick=()=>{
    const peerFields=['seq','age_s','valid','rx_dbm']
    const csv=[['time_s','scout_x','scout_y','scout_yaw_rad','relay_x','relay_y','relay_yaw_rad','sr_dbm','rb_dbm','sb_dbm','outage_s',
      ...roles.flatMap(name=>peerFields.map(k=>name.toLowerCase()+'_inbox_'+k))].join(','),
      ...rows.map(v=>[v.t,...v.scout,...v.relay,v.links.sr.dbm,v.links.rb.dbm,v.links.sb.dbm,v.outage,
        ...roles.flatMap(name=>peerFields.map(k=>v.peers?.[name]?.[k]??''))].join(','))]
    const a=document.createElement('a')
    const s=run.environment?.spec
    a.download=(s?s.family+'-map-'+s.seed+'-'+s.split:'inspection02')+'-radio-'+run.seed+'-'+(run.id?batch(run)+'-':'')+run.method+'.csv'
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
async function toggleMode(){
  if(manual)return setupMission()
  pause()
  $('mode').disabled=true
  const token=++revision
  try{
    const r=await post('drive',selected.spec)
    if(token!==revision)return
    ready=live=false;manual=true;rows=[r];index=0
    const radio=r.environment?.spec.radio||{seed:7,wall_db:38,midpoint_dbm:-72,sigma:2,loss:.02}
    run={method:'manual',seed:radio.seed,radio,environment:r.environment,events:{},hz:10,wheel_torque_nm:r.wheel_torque_nm}
    preprocess(r,0);configure();if(tab==='mission')navigate('mission');camera()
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
  if(modal.open||tab!=='mission'||e.altKey||e.ctrlKey||e.metaKey||['SELECT','INPUT'].includes(e.target.tagName))return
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
  const first=location.hash.slice(1)
  let warning,spec
  try{spec=JSON.parse(localStorage.getItem(selectionKey))}catch{}
  const preview=post('preview',spec?.family?spec:defaultMap).catch(error=>{
    if(!spec?.family)throw error
    warning='Saved layout unavailable. Warehouse 7 loaded.'
    return post('preview',defaultMap)
  })
  const initial=await Promise.all([request('runs'),preview])
  catalog=initial[0];remember(initial[1])
  render=world($('scene'),catalog)
  setupMission()
  if(first==='demo'||first==='vision4')await openDemo(first)
  if(['maps','editor','runs','telemetry','feedback','training'].includes(first))navigate(first)
  if(warning||!catalog.control)notice(warning||'Local scene export required to drive or run a mission.')
}
init().catch(err=>notice(err.message))
