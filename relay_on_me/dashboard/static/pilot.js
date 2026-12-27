import {world} from './scene.js'
const el=id=>document.getElementById(id)
const rows=[],cards={},panels=['A','B','C']
let id,draw,playing=false,finished=false,index=0,start,animation,limit=-72
const selected=new URLSearchParams(location.search).get('id')
for(const p of panels){
  const btn=document.createElement('button')
  btn.disabled=true
  btn.innerHTML='<div class="blank"></div><div><b>Panel '+p+'</b><span>Pending</span></div>'
  el('photos').append(btn)
  cards[p]=btn
}
function show(i){
  if(!rows.length)return
  index=i
  const row=rows[i],events=row.events
  const acks=panels.filter(p=>events[p]?.confirmed!=null)
  draw({rows,index,acks,limit})
  el('score').textContent=acks.length+' / 3 ACK'
  el('time').value=i
  el('clock').textContent=row.t.toFixed(1)+' s'
  for(const role of ['Scout','Relay']){
    const [cmd,v,w]=row.drives[role]
    el(role).textContent=cmd.replace('_',' ')+(v?' · '+v.toFixed(2)+' m/s':w?' · '+w.toFixed(2)+' rad/s':'')
  }
  for(const k of ['sr','rb','sb'])el(k).textContent=row.links[k].dbm.toFixed(1)
  for(const p of panels){
    const btn=cards[p],ev=events[p],label=btn.querySelector('span')
    if(ev&&!btn.querySelector('img')){
      const img=new Image()
      img.src='/api/pilot/image?id='+id+'&panel='+p
      img.alt='Scout view of '+p
      btn.prepend(img)
      btn.onclick=()=>seek(rows.findIndex(r=>r.t===ev.capture))
    }
    btn.disabled=!ev
    btn.querySelector('.blank').style.display=ev?'none':'block'
    if(btn.querySelector('img'))btn.querySelector('img').hidden=!ev
    label.className=ev?.confirmed?'ack':''
    label.textContent=ev?.confirmed?'ACK at '+ev.confirmed.toFixed(1)+' s':ev?.received?'Delivered':ev?'Sending…':'Pending'
  }
}
function seek(i){
  cancelAnimationFrame(animation)
  playing=false
  el('play').textContent=i===rows.length-1?'Replay':'Play'
  show(Math.max(0,i))
}
function advance(){
  if(!playing)return
  const next=Math.floor((performance.now()-start)*Number(el('speed').value)/100)
  if(next>=rows.length-1)return seek(rows.length-1)
  if(index!==next)show(next)
  animation=requestAnimationFrame(advance)
}
el('play').onclick=()=>{
  if(playing)return seek(index)
  if(index===rows.length-1)show(0)
  start=performance.now()-index*100/Number(el('speed').value)
  playing=true
  el('play').textContent='Pause'
  advance()
}
el('time').oninput=e=>seek(Number(e.target.value))
el('speed').onchange=()=>{
  start=performance.now()-index*100/Number(el('speed').value)
}
el('archive').onchange=e=>location.assign('pilot.html?id='+encodeURIComponent(e.target.value))
el('halt').onclick=async()=>{
  el('halt').disabled=true
  try{
    const response=await fetch('/api/maps/pilot-stop',{method:'POST',
      headers:{'Content-Type':'application/json'},body:JSON.stringify({id:id||selected})})
    if(!response.ok)throw Error()
    el('halt').textContent='Stopping…'
  }catch{el('halt').disabled=false}
}
async function update(){
  try{
    const job=await (await fetch('/api/pilot/status')).json()
    const active=['running','stopping'].includes(job.status)
    const target=id||selected||(active?job.id:null)
    el('halt').hidden=!active||job.id!==target
    if(target&&job.id===target&&job.status==='failed'){
      el('source').textContent=job.message
      return
    }
    const params=new URLSearchParams({offset:rows.length})
    if(target)params.set('id',target)
    const response=await fetch('/api/pilot?'+params)
    if(response.status===404&&target&&job.id===target){
      el('source').textContent=job.message||'Verifying Cyberwave scene and cameras…'
      if(!active)return
      return setTimeout(update,800)
    }
    if(!response.ok)throw Error()
    const data=await response.json()
    id=data.id
    if(!draw){
      const s=data.spec
      limit=s?.radio.midpoint_dbm??-72
      const name=s?s.family.replaceAll('_',' ').replace(/^./,x=>x.toUpperCase())+' · '+s.shape.toUpperCase()+' / '+s.seed:'Inspection 02'
      el('site').textContent=name
      document.title=name+' | Relay on Me'
      el('archive').replaceChildren(...data.recordings.map(key=>new Option(key,key,false,key===id)))
      draw=world(el('scene'),data)
    }
    for(const row of data.rows)rows.push({...row,scout:row.poses.Scout,relay:row.poses.Relay})
    const report=data.report
    if(report){
      finished=true
      const mount=report.camera_link_xyz_m?.Scout
      el('mount').textContent=mount?.[0]===.054&&mount?.[2]===.002
        ?'Scout camera mounted ahead of the turret.'
        :'Stock mount. The rover partially obstructs the lens.'
      if(rows.length&&report.elapsed_s>rows.at(-1).t){
        rows.push({...rows.at(-1),t:report.elapsed_s,scout:report.poses.Scout,relay:report.poses.Relay,
          drives:{Scout:['stop',0,0],Relay:['stop',0,0]},events:report.events})
      }
      el('status').textContent=(report.stopped?'Instance stopped':'Stop unconfirmed')+' · '+report.wall_s+' s wall time'
    }
    el('run').textContent=id+' · Mission clock at 10 Hz'
    el('source').textContent=report?'Cloud replay · '+report.outcome:
      (job.status==='stopping'?'Stopping…':rows.length?'Monitoring · '+rows.length+' samples':'Waiting for poses…')
    el('play').disabled=!finished||!rows.length
    el('time').disabled=!finished
    el('speed').disabled=!finished
    el('time').max=Math.max(0,rows.length-1)
    show(rows.length-1)
  }catch{
    el('source').textContent='No cloud mission available'
  }
  if(!finished)setTimeout(update,250)
}
update()
