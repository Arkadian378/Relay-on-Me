import {$,icon} from './ui.js'

const fmt=(n,d=2)=>Number.isFinite(n)?n.toFixed(d):'—'
const pct=n=>Number.isFinite(n)?fmt(n*100,1)+'%':'—'
const time=n=>n==null?'—':fmt(n,1)+' s'
const date=id=>id.slice(0,4)+'-'+id.slice(4,6)+'-'+id.slice(6,8)+' · '+id.slice(9,11)+':'+id.slice(11,13)+':'+id.slice(13,15)+' UTC'

export function evaluationLabel(name,report,methods){
  if(Object.hasOwn(methods,name))return methods[name]
  if(name==='recovery')return 'Scripted recovery'
  if(report.repeats){
    const source=report.sources?.[String(name).replace(/-(parked|restricted)$/,'')]
    const seed=source?.init_seed==null?'':' · seed '+Number(source.init_seed)
    if(source?.roles){
      const variant=new Map([['full','Full'],['no-support','No support'],['no-crossing','No crossing']])
      const stage=source.roles.length===2?'selected & final':source.roles[0]==='selected'?'selected':'final'
      return (variant.get(source.variant)??'State')+seed+' · '+stage+' · '+Number(source.update)
    }
    const arm=name.endsWith('-parked')?' · parked':name.endsWith('-restricted')?' · restricted':''
    if(source)return 'State v'+Number(source.state_version??1)+seed+' · update '+Number(source.update)+arm
  }
  const match=/^(initial|update-(\d+))(-parked)?$/.exec(name)
  return match?(match[2]?'Update '+Number(match[2]):'Initial')+(match[3]?' · parked':''):'—'
}

function handoffs(rows,label,table){
  const data=Object.entries(rows).filter(([,r])=>r.plans!=null)
  if(!data.length)return ''
  const retrained=data.some(([name])=>name.startsWith('no-crossing-'))
  const detail=retrained?'No crossing retains support on reserved sites. No support removes both options.':
    'Restricted runs disable optional support. Parked runs hold the Relay at spawn.'
  return '<h2>Relay coordination</h2><p>Choices count support commands with alternatives. Forced steps had only one legal action. '+detail+' Handoff counts refer to missions.</p>'+
    table(['Method','Choices','Forced steps','Plans','Ready','Granted','Accepted','Arrived'],
      data.map(([name,r])=>{
        const choices=r.optional_support==null?'—':fmt(r.optional_support,0)+' / '+fmt(r.support_opportunities,0)
        const counts=[r.forced_support,r.plans,r.ready,r.granted,r.accepted,r.arrived].map(n=>fmt(n,0))
        return '<tr>'+[label(name),choices,...counts].map(value=>'<td>'+value+'</td>').join('')+'</tr>'
      }))
}
const colors=['#fa365f','#6bc5ff','#57dab1']
const chartDefs=[
  ['Mean reward',['reward'],0],['Training success',['success_rate'],2],
  ['Actor losses',['scout_loss','relay_loss'],0],['Critic loss',['critic_loss'],1]
]

function options(id,values,value,label,empty){
  const element=$(id)
  const list=values.map(v=>new Option(label(v),v,false,v===value))
  element.replaceChildren(...(list.length?list:[new Option(empty,'')]))
  element.disabled=!list.length
}

function chart(data,[title,keys,color],index){
  const rates=keys[0]==='success_rate',values=data.flatMap(r=>keys.map(k=>r[k]))
  const min=rates?0:Math.min(...values),max=rates?1:Math.max(...values)
  const low=min===max?min-.5:min,high=min===max?max+.5:max
  const x=r=>54+432*(r.step-data[0].step)/Math.max(1,data.at(-1).step-data[0].step)
  const y=v=>15+118*(high-v)/(high-low)
  const format=n=>rates?pct(n):Number(n.toPrecision(4)).toString()
  const ticks=[high,(high+low)/2,low].map(n=>`<path d="M54 ${y(n)}H486" stroke="#30323b"/>
    <text x="49" y="${y(n)+4}" text-anchor="end">${format(n)}</text>`).join('')
  const curves=keys.map((k,j)=>{
    const stroke=colors[color+j]
    const path=data.map(r=>x(r).toFixed(2)+','+y(r[k]).toFixed(2)).join(' ')
    return `<polyline points="${path}" stroke="${stroke}" stroke-width="2.3" fill="none"/>
      <circle cx="${x(data.at(-1))}" cy="${y(data.at(-1)[k])}" r="3" fill="${stroke}"/>`
  }).join('')
  const labels=keys.map((k,j)=>`<b style="color:${colors[color+j]}">${keys.length>1?(j?'Relay ':'Scout '):''}${format(data[index][k])}</b>`).join(' ')
  return `<article class="trainChart"><div class="heading"><h2>${title}</h2><span>${labels}</span></div>
    <svg viewBox="0 0 500 165" role="img" aria-label="${title} by training step">
      ${ticks}${curves}<path stroke="#ffffff70" stroke-dasharray="3 4" d="M${x(data[index])} 10V137"/>
      <text x="54" y="155">${data[0].step}</text><text x="272" y="155" text-anchor="middle">Step</text>
      <text x="486" y="155" text-anchor="end">${data.at(-1).step}</text>
    </svg></article>`
}

function curves(data){
  const root=$('trainCharts')
  root.hidden=!data.length
  if(!data.length){root.replaceChildren();return}
  root.innerHTML=`<div id="trainPlots"></div><label id="trainCursor"><span></span>
    <input id="trainSeek" aria-label="Inspect training update" type="range" min="0" max="${data.length-1}" value="${data.length-1}"></label>`
  const slider=$('trainSeek')
  slider.oninput=()=>{
    const index=Number(slider.value)
    $('trainPlots').innerHTML=chartDefs.map(def=>chart(data,def,index)).join('')
    $('trainCursor').querySelector('span').textContent='Step '+data[index].step.toLocaleString('en-US')
    slider.style.setProperty('--pct',index/Math.max(1,data.length-1)*100+'%')
  }
  slider.oninput()
}

export function trainingMonitor({request,table,methods,viewBatch}){
  let active=false,revision=0,timer,data=null,selection={},last=''
  function evaluation(d){
    $('evalReport').hidden=!d.campaigns.length
    options('evalCampaign',d.campaigns,d.campaign,s=>s,'No campaigns')
    const report=d.evaluation
    $('evalExport').disabled=!report
    $('evalGroup').disabled=!report
    if(!report){
      $('evalNote').textContent='Evaluation summary unavailable.'
      $('evalResults').replaceChildren()
      $('evalPairs').replaceChildren()
      return
    }
    const groups=new Map([['All maps',report.overall]])
    const sweep=Boolean(report.repeats)
    for(const [k,v] of Object.entries(report.by_repeat??{}))groups.set('Radio repeat '+k,v)
    for(const [k,v] of Object.entries(report.by_family))groups.set(k.replaceAll('_',' '),v)
    for(const [k,v] of Object.entries(report.by_wall_db))groups.set(Number(k)+' dB walls',v)
    const select=$('evalGroup')
    options('evalGroup',[...groups.keys()],select.value,s=>s,'All maps')
    const label=name=>evaluationLabel(name,report,methods)
    const seeds=values=>{
      const counts=new Map()
      for(const n of values.map(Number))counts.set(n,(counts.get(n)??0)+1)
      return [...counts].map(([n,k])=>k>1?n+' × '+k:n).join(', ')||'—'
    }
    $('evalPairTitle').textContent=sweep?'Paired differences':'What changed when the Relay could move?'
    $('evalPairNote').textContent=(sweep?'First method minus second. Repeated seeds show how many trials changed. ':
      'Mobile minus parked, with the same Scout policy and two-hop radio. ')+
      'Gained and lost maps show their seeds. Time uses joint successes. Latency uses panels confirmed in both runs.'
    const render=()=>{
      const {methods:rows,pairs}=groups.get(select.value)
      $('evalNote').textContent=report.mode.toUpperCase()+' · Scenario seed '+report.seed+' · '+report.missions+
        ' missions in full campaign. ACK counts include failures. Time averages successful missions. Weak link shows the longest interval below threshold.'+
        (sweep?' Idle counts holds without pending photos. Switches count changes between advance and return within a leg. Both are means per mission.':'')
      $('evalResults').innerHTML=table(['Method','Success','Timeout','Collision','ACKs','On site','Latency','Time',
        ...(sweep?['Idle (s)','Switches']:[]),'Scout','Relay','Coverage','Weak link'],
        Object.entries(rows).map(([name,r])=>{
          const type=name.endsWith('-parked')?'parked':Object.hasOwn(methods,name)||name==='recovery'?'reference':'policy'
          return '<tr class="'+type+'">'+[label(name),fmt(r.successes,0)+' / '+fmt(r.count,0),fmt(r.timeouts,0),
            fmt(r.collisions,0),fmt(r.total_acks,0),fmt(r.total_on_site,0),time(r.latency_s),time(r.time_s),
            ...(sweep?[fmt(r.idle_steps),fmt(r.switches)]:[]),fmt(r.scout_m)+' m',fmt(r.relay_m)+' m',pct(r.coverage),time(r.worst_weak_s)]
            .map(value=>'<td>'+value+'</td>').join('')+'</tr>'
        }))+handoffs(rows,label,table)
      $('evalPairs').innerHTML=table([sweep?'Comparison':'Policy','Success Δ','Gained maps','Lost maps','Both succeeded','Time Δ','Shared ACKs','Latency Δ','Coverage Δ'],
        pairs.filter(p=>sweep||p.right===p.left+'-parked').map(p=>'<tr>'+[label(p.left)+(sweep?' vs '+label(p.right):''),fmt(p.success_pp,1)+' pp',
          seeds(p.gained),seeds(p.lost),fmt(p.both_success,0),time(p.time_s),fmt(p.shared_acks,0),
          time(p.latency_s),fmt(p.coverage*100,1)+' pp'].map(v=>'<td>'+v+'</td>').join('')+'</tr>'))
    }
    select.onchange=render
    render()
  }
  function paint(d){
    data=d
    evaluation(d)
    const latest=d.history.at(-1),report=d.comparison
    options('trainRun',d.runs,d.run,s=>s,'No training logs')
    options('trainBatch',d.batches,d.batch,date,'No benchmarks')
    options('trainCheckpoint',d.checkpoints.map(c=>c.name),d.checkpoint,s=>s,'No checkpoints')
    $('trainExport').disabled=!latest
    $('trainArchive').disabled=!report
    $('trainStatus').textContent=latest?d.run:'Waiting for the first MAPPO update'
    $('trainNote').textContent=(latest?'Local training log · '+d.updates+' updates · '+d.checkpoints.length+' checkpoints':
      'Training curves will appear when the trainer logs reward, success rate, actor losses and critic loss.')+
      (d.skipped?' · '+d.skipped+' invalid entries skipped':'')
    $('trainStats').hidden=!latest
    if(latest)$('trainStats').innerHTML=[['Environment steps',latest.step.toLocaleString('en-US')],['Episodes',latest.episodes.toLocaleString('en-US')],
      ['Mean reward',fmt(latest.reward)],['Training success',pct(latest.success_rate)]].map(([label,v])=>
        `<div><small>${label}</small><strong>${v}</strong></div>`).join('')
    curves(d.history)
    $('checkpointTable').innerHTML=d.checkpoints.length?table(['File','Step','Training success','Validation success','Mean ACKs','Local file',''],
      d.checkpoints.map((c,i)=>`<tr><td>${c.name}</td><td>${c.step}</td><td>${pct(c.success_rate)}</td>
        <td>${c.validation?pct(c.validation.success_rate)+' ('+c.validation.count+' runs)':'—'}</td>
        <td>${fmt(c.validation?.acks,1)}</td>
        <td>${c.available?'Available':'Missing'}</td><td><button data-ckpt="${i}" ${c.name===d.checkpoint?'disabled':''}>
        ${c.name===d.checkpoint?'Selected':'Compare'}</button></td></tr>`)):
        '<p>Saved policies will appear here with their training step and success rate.</p>'
    const list=report?.methods||[],n=list.reduce((sum,m)=>sum+m.baseline.count,0)
    $('comparisonNote').textContent=report?`Baseline benchmark · ${report.status} · ${n} missions · ${report.families.length} families · ${report.errors} errors excluded`:
      'Run a benchmark in Environments to establish a comparison.'
    $('trainBaselines').innerHTML=list.length?`<div class="benchLine benchLabels"><span>Strategy</span><span>Mission success</span>
      <span>On-site ACK</span><span>Coverage</span><span>Success time</span></div>`+
      list.map(({method,baseline:b})=>`<div class="benchLine">
        <b>${methods[method]}</b>
        <div class="trainRate"><span><i style="width:${b.won/b.count*100}%"></i></span>
          <strong>${pct(b.won/b.count)}</strong><small>${b.won}/${b.count}</small></div>
        <span data-name="On-site ACK">${fmt(b.on_site,1)} / 3</span>
        <span data-name="Coverage">${pct(b.coverage)}</span>
        <span data-name="Success time">${time(b.time_s)}</span>
      </div>`).join(''):''
    const pairs=list.filter(m=>m.policy)
    $('trainPairs').innerHTML=pairs.length?`<h2>${icon('branch')}Matched evaluations · ${d.checkpoint}</h2>`+
      table(['Strategy','Pairs','Baseline success','MAPPO success','Difference','Baseline on site','MAPPO on site','Baseline time','MAPPO time'],
        pairs.map(({method,paired:b,policy:p})=>`<tr><td>${methods[method]}</td><td>${p.count}</td>
          <td>${pct(b.won/b.count)}</td><td>${pct(p.won/p.count)}</td><td>${fmt(100*(p.won-b.won)/p.count,1)} pp</td>
          <td>${fmt(b.on_site,1)}</td><td>${fmt(p.on_site,1)}</td><td>${time(b.time_s)}</td><td>${time(p.time_s)}</td></tr>`)):
      '<p>'+(d.checkpoint?'No matching evaluation for this checkpoint and benchmark.':'MAPPO comparison requires a checkpoint evaluated on matching missions.')+'</p>'
  }
  async function load(force=false){
    clearTimeout(timer)
    const token=++revision
    $('trainRefresh').disabled=true
    try{
      const result=await request('training?'+new URLSearchParams(selection))
      if(!active||token!==revision)return
      const fingerprint=JSON.stringify(result)
      if(force||fingerprint!==last){paint(result);last=fingerprint}
    }catch(error){
      if(token!==revision)return
      $('trainNote').textContent='Training logs unavailable · '+error.message
      last='';selection={}
    }finally{
      if(active&&token===revision){
        $('trainRefresh').disabled=false
        timer=setTimeout(()=>load(),5000)
      }
    }
  }
  $('trainRun').onchange=e=>{selection.run=e.target.value;delete selection.checkpoint;load(true)}
  $('evalCampaign').onchange=e=>{selection.campaign=e.target.value;load(true)}
  $('evalExport').onclick=()=>{
    const a=document.createElement('a')
    a.download=data.campaign+'-missions.csv'
    a.href='/api/training/missions.csv?'+new URLSearchParams({campaign:data.campaign})
    a.click()
  }
  $('trainBatch').onchange=e=>{selection.batch=e.target.value;load(true)}
  $('trainCheckpoint').onchange=e=>{selection.checkpoint=e.target.value;load(true)}
  $('checkpointTable').onclick=e=>{
    const button=e.target.closest('[data-ckpt]')
    if(button){selection.checkpoint=data.checkpoints[+button.dataset.ckpt].name;load(true)}
  }
  $('trainRefresh').onclick=()=>load(true)
  $('trainArchive').onclick=()=>viewBatch(data.batch)
  $('trainExport').onclick=()=>{
    const columns=['step','episodes','reward','success_rate','scout_loss','relay_loss','critic_loss','checkpoint']
    const csv=[columns.join(','),...data.history.map(r=>columns.map(k=>r[k]??'').join(','))]
    const a=document.createElement('a')
    a.download=data.run+'-metrics.csv'
    a.href=URL.createObjectURL(new Blob([csv.join('\r\n')],{type:'text/csv'}))
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
  }
  return visible=>{
    if(visible===active)return
    active=visible;revision++;clearTimeout(timer)
    if(active)load(true)
  }
}
