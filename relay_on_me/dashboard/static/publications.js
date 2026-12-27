// The server selects the workspace and project, and checks the exported geometry.
export function publications({request,post,byId,monitor}){
  const watch=byId('monitorMap')
  const automatic=byId('autoPublish'),setting='relay.publishFavorites.v1'
  try{automatic.checked=localStorage.getItem(setting)==='yes'}catch{}
  function remember(enabled){
    automatic.checked=enabled
    try{localStorage.setItem(setting,enabled?'yes':'no')}catch{}
  }
  automatic.onchange=()=>remember(automatic.checked)
  const button=byId('publishMap'),link=byId('openCloudMap'),status=byId('cloudMapStatus')
  let current=null,revision=0,timer,locked=false,loading=false
  function display(job){
    const active=job.status==='publishing',verified=job.status==='verified'
    loading=active
    status.dataset.state=job.status
    status.textContent=verified?
      (job.reused?'Reused':'Verified')+' · '+job.objects+' objects · Scout + Relay':
      job.message||'Create this layout with both rovers. Simulation stays off.'
    link.hidden=!verified
    watch.hidden=!verified
    watch.disabled=locked
    watch.textContent='Monitor positions'
    if(verified)link.href=job.url
    else link.removeAttribute('href')
    button.textContent=active?'Publishing…':verified?'Verify again':job.status==='failed'?'Retry':'Publish to Cyberwave'
    button.disabled=locked||active||!current
  }
  async function update(preview,send=false){
    const token=++revision
    clearTimeout(timer)
    current=preview
    const id=preview.geometry_id
    display({status:send?'publishing':'local',message:send?'Queuing this layout…':'Checking saved link…'})
    if(!id){
      current=null
      return display({status:'failed',message:'Restart the dashboard server to enable publishing.'})
    }
    try{
      let job=send?await post('publish',{spec:preview.spec,geometry_id:id}):
        await request('maps/publication?id='+encodeURIComponent(id))
      while(token===revision){
        if(job.geometry_id!==id)throw Error('Layout changed. Reload the editor.')
        display(job)
        if(job.status!=='publishing')break
        await new Promise(resolve=>{timer=setTimeout(resolve,750)})
        if(token!==revision)return
        job=await request('maps/publication?id='+encodeURIComponent(id))
      }
    }catch(error){
      if(token===revision)display({status:'failed',message:error.message})
    }
  }
  button.onclick=()=>update(current,true)
  watch.onclick=async()=>{
    const token=revision
    watch.disabled=true
    watch.textContent='Connecting…'
    try{
      await post('monitor',{geometry_id:current.geometry_id})
      if(token===revision)monitor()
    }catch(error){
      if(token===revision){
        status.dataset.state='failed'
        status.textContent=error.message
      }
    }finally{
      if(token===revision){
        watch.disabled=locked
        watch.textContent='Monitor positions'
      }
    }
  }
  return {
    load:preview=>update(preview),
    saved(preview,enabled){
      remember(enabled)
      if(enabled)return update(preview,true)
    },
    lock(value){locked=value;button.disabled=locked||loading||!current;watch.disabled=locked}
  }
}
