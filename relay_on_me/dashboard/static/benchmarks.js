import {$,icon} from './ui.js'

function download(filename,data,type){
  const a=document.createElement('a')
  a.download=filename
  a.href=URL.createObjectURL(new Blob([data],{type}))
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
const row=cells=>'<tr>'+cells.map(c=>'<td>'+c+'</td>').join('')+'</tr>'
const mean=(rows,key,factor=1)=>{
  const values=rows.map(r=>r[key]).filter(Number.isFinite)
  return values.length?(factor*values.reduce((a,b)=>a+b,0)/values.length).toFixed(1):'—'
}
const active=job=>['running','stopping'].includes(job?.status)

export function benchmarks({request,post,methods,table,replay,viewBatch,notice,families,mapName,manifest,shapes,context}){
  let job,timer,starting=false
  $('strategies').innerHTML=Object.entries(methods).map(([m,title])=>
    '<label><input type="checkbox" checked value="'+m+'">'+title+'</label>').join('')
  function settings(){
    const {library,s}=context(),scope=$('scope').value
    if(!s)throw Error('Choose a map first.')
    const seeds=$('radioSeeds').value.split(',').map(x=>x.trim())
    if(seeds.some(x=>!/^\d+$/.test(x)||+x>2147483647)||new Set(seeds.map(Number)).size!==seeds.length)
      throw Error('Use distinct radio seeds from 0 to 2147483647.')
    const depart=$('departure').value==='depart'
    const selected=Array.from(document.querySelectorAll('#strategies input:checked'),b=>b.value)
    if(!selected.length)throw Error('Select at least one strategy.')
    const dataset=manifest(library,s.version)
    const params={version:s.version,shape:s.shape,density:s.density}
    let specs
    if(scope==='one')specs=[s]
    else if(scope==='shapes'){
      if(s.version!==2)throw Error('Choose a V2 environment in the editor.')
      specs=Object.keys(shapes).map(shape=>({...params,family:s.family,shape,seed:s.seed}))
    }
    else if(scope==='mix'){
      if(s.split!=='custom')specs=dataset.filter(m=>m.split===s.split&&m.seed%1000===s.seed%1000)
      else specs=Object.keys(families).map(family=>family===s.family?s:{...params,family,seed:s.seed})
    }else if(scope==='generated'){
      const n=$('amount').valueAsNumber
      if(!Number.isInteger(n)||n<1||n>160||s.seed+n>2147483647)throw Error('Select 1–160 valid consecutive seeds.')
      specs=Array.from({length:n},(_,i)=>({...params,family:s.family,seed:s.seed+i+1}))
    }else if(scope==='saved')specs=Object.values(library.favorites).map(f=>f.spec)
    else specs=dataset.filter(m=>m.split===scope)
    if(!specs.length)throw Error('Save a favorite first.')
    if(specs.length*seeds.length>160)throw Error('Limit each batch to 160 combinations of maps and radio seeds.')
    const maps=specs.flatMap(spec=>seeds.map(seed=>({...spec,radio:{...(scope==='saved'?spec.radio:s.radio),seed:+seed}})))
    return {maps,methods:selected,depart}
  }
  function plan(){
    $('amountLabel').hidden=$('scope').value!=='generated'
    $('runBatch').disabled=true
    try{
      const data=settings(),{s}=context(),scope=$('scope').value
      const count=new Set(data.methods.map(m=>data.depart&&m==='direct'?'return':m)).size
      const desc=scope==='shapes'?families[s.family]+' · seven generated layouts · custom seed '+s.seed:
        scope==='generated'?families[s.family]+' · custom seeds '+(s.seed+1)+'–'+(s.seed+data.maps.length/$('radioSeeds').value.split(',').length):
        scope==='one'?mapName(s):scope==='mix'?'Five families · '+s.split+' · '+s.seed:scope.toUpperCase()
      const version=scope==='one'||scope==='saved'?'':'V'+s.version+' · '
      $('planInfo').textContent=version+desc+' · '+data.maps.length+' configurations × '+count+' strategies · '+data.maps.length*count+
        ' missions · '+(scope==='saved'?'Saved radio profiles':s.radio.wall_db+' dB per wall')+
        (data.depart?' · Direct and Return coincide for immediate departure.':' · Return always leaves immediately.')
      $('runBatch').disabled=starting||active(job)
    }catch(e){$('planInfo').textContent=e.message}
  }
  for(const id of ['scope','amount','departure','radioSeeds','strategies'])$(id).oninput=plan
  $('manifest').onclick=()=>{
    const {library,s}=context()
    download('relay-splits-v'+s.version+'.json',JSON.stringify(manifest(library,s.version),null,2),'application/json')
  }
  $('exportBatch').onclick=()=>{
    const columns=Array.from(new Set(job.rows.flatMap(Object.keys)))
    const csv=[columns.join(','),...job.rows.map(r=>columns.map(k=>r[k]??'').join(','))]
    download(job.id+'.csv',csv.join('\r\n'),'text/csv')
  }
  function results(rows){
    const summary=[]
    for(const [method,title] of Object.entries(methods)){
      const all=rows.filter(r=>r.method===method)
      if(!all.length)continue
      const valid=all.filter(r=>r.outcome!=='error'),ok=valid.filter(r=>r.outcome==='success')
      summary.push(row([title,valid.length,all.length-valid.length,valid.length?ok.length+' / '+valid.length+' · '+Math.round(100*ok.length/valid.length)+'%':'—',
        mean(valid,'acks'),mean(valid,'on_site'),mean(valid,'latency_s'),mean(valid,'coverage',100),mean(valid,'outage_s'),mean(ok,'elapsed_s')]))
    }
    $('aggregate').innerHTML=summary.length?table(['Strategy','Runs','Errors','Success','ACK','On site','ACK latency · s','Coverage %','Longest gap · s','Success time · s'],summary)+
      '<p>Means per mission include timeouts. Latency uses confirmed photos only. Time averages successful missions only. Errors are excluded.</p>':''
    $('batchRows').innerHTML=rows.length?table(['Environment','Radio seed','Wall dB','Strategy','Outcome','ACK','Coverage','Elapsed',''],
      rows.map((r,i)=>row([mapName({...r,seed:r.map_seed}),+r.radio_seed,+r.wall_db,methods[r.method],
        '<span class="outcome '+(r.outcome==='success'?'success':r.outcome==='timeout'?'timeout':'failed')+'">'+r.outcome+'</span>',r.acks??'—',
        r.coverage==null?'—':(100*r.coverage).toFixed(1)+'%',r.elapsed_s==null?'—':r.elapsed_s+' s',
        r.replay?'<button data-replay="'+i+'">'+icon('play')+'Replay</button>':'—'])).reverse()):'<p>No recorded missions yet.</p>'
  }
  $('openBatch').onclick=()=>viewBatch(job.id)
  $('batchRows').onclick=e=>{
    const b=e.target.closest('[data-replay]')
    if(b)replay(job.rows[b.dataset.replay].replay).catch(err=>notice(err.message))
  }
  async function poll(){
    try{update(await request('maps/batch'))}
    catch(e){notice(e.message);timer=setTimeout(poll,3000)}
  }
  function update(data){
    clearTimeout(timer)
    if(job?.id!==data.id||job?.rows.length!==data.rows.length)results(data.rows)
    job=data
    const recorded=job.rows.filter(r=>r.replay).length
    $('openBatch').disabled=!recorded
    $('batchCaption').textContent=job.id?(active(job)?'Current':'Most recent')+' benchmark · '+recorded+
      ' recordings in Runs · 180 s simulated deadline. Errors without recordings appear here only.':'Only the current or most recent benchmark appears here.'
    $('cancelBatch').hidden=job.status!=='running'
    $('exportBatch').disabled=!job.rows.length
    $('jobStatus').textContent=job.status==='idle'?'Ready for a local MuJoCo batch.':
      job.status.toUpperCase()+' · '+job.rows.length+' / '+job.total+' missions'+(active(job)&&job.current?' · '+job.current:'')
    $('jobProgress').max=job.total||1
    $('jobProgress').value=job.rows.length
    plan()
    if(active(job))timer=setTimeout(poll,1300)
  }
  $('runBatch').onclick=async()=>{
    starting=true;plan()
    try{notice();update(await post('start',settings()))}
    catch(e){notice(e.message)}
    finally{starting=false;plan()}
  }
  $('cancelBatch').onclick=async()=>{
    try{update(await post('cancel',{}))}catch(e){notice(e.message)}
  }
  return {update,plan}
}
