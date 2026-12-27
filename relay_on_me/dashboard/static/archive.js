import {$,icon} from './ui.js'
import {families,layoutKey,layoutName,floorPlan} from './maps.js'

const sources={mission:'Single mission',benchmark:'Benchmark',other:'Other local runs'}
const fields=['filter','runFamily','runKind','runStrategy','runOutcome']
const stamp=r=>r.id.split('/')[0].split('-').at(-1)
const date=s=>/^\d{8}T\d{6}/.test(s)?s.slice(0,4)+'-'+s.slice(4,6)+'-'+s.slice(6,8)+' · '+s.slice(9,11)+':'+s.slice(11,13)+':'+s.slice(13,15):'—'
const percent=value=>Number.isFinite(value)?(value*100).toFixed(1)+'%':'—'
const count=(n,label)=>n+' '+label+(n===1?'':'s')
const perPage=12

export function groupRuns(entries,filters,active){
  const groups=new Map()
  const terms=filters.filter.trim().toLowerCase().split(/\s+/)
  for(const entry of entries){
    const {r,key,kind,job,spec}=entry
    if(filters.runFamily==='selected'?key!==active:filters.runFamily&&filters.runFamily!==(spec?.family||'legacy'))continue
    if(filters.runKind&&filters.runKind!==kind&&filters.runKind!=='job-'+job)continue
    if(filters.runStrategy&&filters.runStrategy!==r.method)continue
    if(filters.runOutcome&&filters.runOutcome!==r.outcome)continue
    if(!terms.every(term=>entry.search.some(word=>/^\d+$/.test(term)?word===term:word.includes(term))))continue
    if(!groups.has(key))groups.set(key,{key,spec,items:[]})
    groups.get(key).items.push(entry)
  }
  return [...groups.values()].sort((a,b)=>Number(b.key===active)-Number(a.key===active)||
    Number(!a.spec)-Number(!b.spec)||stamp(b.items[0].r).localeCompare(stamp(a.items[0].r)))
}

export function runArchive({methods,number,escapeHTML,setup,torque,openRun,refresh}){
  let entries=[],groups=[],catalog,active,playingId
  const expanded=new Set()
  const pages=new Map()
  function options(id,first,choices){
    const el=$(id),value=el.value
    el.replaceChildren(new Option(first,''))
    for(const [key,title] of Object.entries(choices))el.add(new Option(title,key,false,key===value))
  }
  options('runFamily','All environments',{selected:'Selected layout',...families,legacy:'Inspection 02 · Archive'})
  options('runStrategy','All strategies',methods)
  function reset(){
    for(const field of fields)$(field).value=''
    pages.clear()
  }
  function show(data,selected,run,jobId){
    catalog=data;active=layoutKey(selected);playingId=run?.id
    const jobs={},outcomes={},layouts=new Map()
    entries=data.runs.map((r,i)=>{
      const spec=r.environment?.spec,key=layoutKey(spec)
      const {kind='other',job=''}=data.origins?.[r.id]||{}
      if(kind==='benchmark')jobs['job-'+job]='Batch · '+date(job)+' UTC'
      outcomes[r.outcome]=r.outcome[0].toUpperCase()+r.outcome.slice(1)
      const title=spec?layoutName(spec):'Inspection 02'
      const name=title+' '+(spec?.seed??'')
      if(!layouts.has(name))layouts.set(name,new Set())
      layouts.get(name).add(key)
      const search=[title,spec?.seed,spec?.split,methods[r.method],r.method,r.seed,r.radio.wall_db,setup(r),
        torque(r),r.outcome,r.demo?'demo cyberwave '+r.demo.phase:r.depart_immediately?'immediate':'wait',date(stamp(r)),sources[kind],job,r.id]
        .join(' ').toLowerCase().split(/\s+/)
      return {i,r,key,name,title,spec,kind,job,search}
    })
    for(const e of entries){
      const variants=layouts.get(e.name)
      e.variant=variants.size>1?' · Layout '+([...variants].indexOf(e.key)+1):''
    }
    options('runOutcome','All outcomes',outcomes)
    options('runKind','All sources',{...sources,...jobs})
    if(jobId){
      reset()
      $('runKind').value='job-'+jobId
    }
    draw()
  }
  function mission({r,i,kind,job}){
    const acks=Object.values(r.events).filter(e=>e.confirmed!=null).length
    const status=r.outcome==='success'?'success':r.outcome==='timeout'?'timeout':'failed'
    const cfg=r.radio
    return `<div class="record${r.id===playingId?' now':''}">
      <div class="runMain"><b>${methods[r.method]}</b><small>${date(stamp(r))} UTC</small></div>
      <div><span class="sourceLabel">${r.demo?'Recorded start':sources[kind]}</span><small>${r.demo?escapeHTML(r.demo.phase):r.depart_immediately?'Immediate':'Wait for ACK'}</small></div>
      <div><b>Radio seed ${+r.seed}</b><small>${+cfg.wall_db} dB per wall</small></div>
      <div><b>${percent(r.coverage.above_threshold_fraction)}</b><small>Coverage</small></div>
      <div><b>${number(r.elapsed_s)} s</b><small>${acks}/3 ACK</small></div>
      <span class="outcome ${status}">${escapeHTML(r.outcome)}</span>
      <button data-run="${i}">${icon('play')}Replay</button>
      <details class="runConfig"><summary>Settings &amp; ID</summary><div>
        <span>${setup(r)} camera</span><span>${torque(r)} per wheel</span><span>Threshold ${+cfg.midpoint_dbm} dBm</span>
        <span>Shadowing ${number(cfg.sigma)} dB</span><span>Extra loss ${percent(cfg.loss)}</span>
        <span>Power ${number(cfg.reference_dbm)} dBm</span><span>Exponent ${number(cfg.exponent,2)}</span>
        <span>Longest outage ${number(r.coverage.longest_below_threshold_s)} s</span>
        <code>${escapeHTML(r.id)}</code>${job?'<code>Job '+escapeHTML(job)+'</code>':''}
      </div></details>
    </div>`
  }
  function pageContent(group,i){
    const {key,items}=group
    const total=Math.ceil(items.length/perPage),page=Math.min(pages.get(key)||0,total-1)
    const controls=total>1?`<div class="pageControls"><button data-page="${page-1}" data-index="${i}" ${page?'':'disabled'}>Previous</button>
      <small>Page ${page+1} of ${total}</small><button data-page="${page+1}" data-index="${i}" ${page+1<total?'':'disabled'}>Next</button></div>`:''
    return controls+items.slice(page*perPage,(page+1)*perPage).map(mission).join('')
  }
  function groupCard(group,i){
    const {key,spec,items}=group
    const {r,title,variant}=items[0],selected=key===active
    const wins=items.filter(e=>e.r.outcome==='success').length
    const n=items.length,rate=Math.round(wins*100/n)
    const coverage=items.map(e=>e.r.coverage.above_threshold_fraction).filter(Number.isFinite)
    const avg=coverage.reduce((a,b)=>a+b,0)/coverage.length
    const sub=spec?`${escapeHTML(spec.split)} · ${+spec.width} × ${+spec.depth} m · ${count(spec.obstacles.length,'obstacle')}${variant}`:'Original warehouse · Archived layout'
    return `<details class="runGroup${selected?' activeLayout':''}" data-group="${i}" ${expanded.has(key)?'open':''}>
      <summary>
        <span class="miniPlan" aria-hidden="true">${floorPlan(r.environment||catalog)}</span>
        <span class="layoutName"><b>${title}${spec?' · Seed '+Number(spec.seed):''}${selected?'<em>Selected</em>':''}</b><small>${sub}</small></span>
        <span class="runStat"><b>${n}</b><small>${n===1?'Mission':'Missions'}</small></span>
        <span class="runStat"><b>${percent(avg)}</b><small>Mean coverage</small></span>
        <span class="winRate"><b>${rate}% <small>· ${wins}/${n} successful</small></b><span><i style="width:${rate}%"></i></span></span>
        <span class="chevron"></span>
      </summary>
      <div class="groupItems">${expanded.has(key)?pageContent(group,i):''}</div>
    </details>`
  }
  function draw(){
    const filters=Object.fromEntries(fields.map(id=>[id,$(id).value]))
    groups=groupRuns(entries,filters,active)
    const total=groups.reduce((sum,g)=>sum+g.items.length,0)
    $('count').textContent=total+' / '+count(entries.length,'mission')+' · '+count(groups.length,'layout')
    $('runGroups').innerHTML=groups.map(groupCard).join('')||
      '<article class="noRuns">'+(entries.length?'No matching missions. Try clearing the filters.':'No recordings yet. Run a mission to see it here.')+'</article>'
    for(const el of document.querySelectorAll('#runGroups [data-group]')){
      const i=+el.dataset.group,group=groups[i]
      el.ontoggle=()=>{
        if(!el.isConnected)return
        if(!el.open){expanded.delete(group.key);return}
        expanded.add(group.key)
        const body=el.querySelector('.groupItems')
        if(!body.children.length)body.innerHTML=pageContent(group,i)
      }
    }
  }
  $('runGroups').onclick=e=>{
    const button=e.target.closest('button')
    if(!button)return
    if(button.dataset.run!=null)return openRun(entries[+button.dataset.run].r)
    if(button.dataset.page!=null){
      const i=+button.dataset.index
      pages.set(groups[i].key,+button.dataset.page)
      button.closest('.groupItems').innerHTML=pageContent(groups[i],i)
    }
  }
  for(const field of fields)$(field).oninput=()=>{pages.clear();draw()}
  $('clearFilters').onclick=()=>{reset();draw()}
  $('refresh').onclick=()=>refresh()
  return {show}
}
