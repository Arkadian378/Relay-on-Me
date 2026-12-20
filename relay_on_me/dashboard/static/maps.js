import {$,icon} from './ui.js'
import {world} from './scene.js'
import {benchmarks} from './benchmarks.js'

const families={warehouse:'Warehouse',labyrinth:'Labyrinth',industrial:'Industrial',office:'Office',open_field:'Open field'}
const symbols=[
  'M6 9v17M15 9v17M24 9v17M33 9v17',
  'M1 10h14v9H8m13-17v9h10m8 7H23v10',
  'M6 7h8v8H6zM23 14h10v9H23zM8 22h5M26 6h5',
  'M1 12h8m6 0h10m6 0h8M12 12v16m16-16v16M20 2v5',
  'M9 10h2m17 9h2M16 21h1'
]
export const mapName=s=>s?families[s.family]+' · '+Number(s.seed)+(s.split==='custom'?'':' · '+s.split):'Inspection 02'
const radioKeys=['wall_db','reference_dbm','exponent','midpoint_dbm','sigma','loss','seed']
const snap=x=>Math.round(x*20)/20
const all=s=>Array.from(document.querySelectorAll(s))

export function initMaps({request,show,methods,table,notice,drive,replay}){
  let geo,library,tool='',undo=[],revision=0,visible=false,bench=false,busy=false
  const post=(path,data)=>request('maps/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
  const render=world($('preview'),null,'map')
  const batch=benchmarks({request,post,methods,table,replay,notice,families,mapName,context:()=>({library,s:geo?.spec})})
  function error(message=''){
    $('mapError').textContent=message
    $('mapError').hidden=!message
  }
  function tabs(){
    $('mapTabs').hidden=!visible
    $('mapActions').hidden=!visible||bench
    $('designer').hidden=bench
    $('benchmarks').hidden=!bench
    $('designerTab').classList.toggle('active',!bench)
    $('benchmarkTab').classList.toggle('active',bench)
    $('benchmarkTab').disabled=!geo||busy
    for(const id of ['driveMap','saveMap','generate','randomMap','applyRadio','clearMap','resetRadio'])
      $(id).disabled=busy||!geo
    $('undoMap').disabled=busy||!undo.length
    if(visible&&bench)batch.plan()
  }
  $('designerTab').onclick=()=>{bench=false;tabs();draw()}
  $('benchmarkTab').onclick=()=>{bench=true;tabs()}
  function draw(){
    if(!geo)return
    const heat=+$('heat').value,limit=geo.spec.radio.midpoint_dbm
    $('mapLegend').hidden=!heat
    $('mapLegend').innerHTML='<i></i>Below '+(limit-10)+'<i></i>Below '+limit+'<i></i>≥ '+limit+'<i></i>≥ '+(limit+12)+' dBm'
    $('preview').classList.toggle('editing',!!tool)
    render({geometry:geo,rows:[{scout:[0,-.75,0],relay:[heat===2?geo.fixed_x:0,.75,0]}],
      index:0,limit,acks:[],heat,edit:tool?edit:null})
  }
  $('heat').onchange=draw
  function fill(){
    const s=geo.spec, reserved=s.split!=='custom'
    for(const b of all('[data-family]'))b.classList.toggle('active',b.dataset.family===s.family)
    $('mapLabel').textContent=mapName(s)
    $('dataset').value=s.split
    $('reservedSeed').hidden=!reserved
    $('layoutSeed').hidden=reserved
    $('reservedSeed').replaceChildren()
    if(reserved){
      for(const row of library.manifest.filter(m=>m.family===s.family&&m.split===s.split))
        $('reservedSeed').add(new Option(row.seed,row.seed,false,row.seed===s.seed))
    }else $('layoutSeed').value=s.seed
    for(const k of ['width','depth','density']){
      $(k).value=s[k];$(k).disabled=reserved
    }
    $('density').oninput()
    for(const k of radioKeys)$(k).value=k==='loss'?Math.round(s.radio[k]*10000)/100:s.radio[k]
    $('radioNote').textContent='Nominal coverage excludes shadowing and packet loss. Fixed relay shows the weaker hop at x = '+geo.fixed_x.toFixed(2)+' m.'
    $('mapHint').textContent=(reserved?'Editing creates a custom copy. ':'')+
      (tool==='erase'?'Click an obstacle to remove it.':tool==='base'?'Place the base in the west service strip near the start.':
       tool==='wall'||tool==='block'?'Drag below the start lane to draw. Shift-drag to pan.':
       tool?'Click a new inspection position. Leave space to the south for the panel.':
       'Drag to orbit · Shift-drag to pan · Scroll to zoom · Choose a tool to edit in 2D.')
  }
  $('density').oninput=()=>{
    $('densityValue').value=$('density').value
    $('density').style.setProperty('--pct',($('density').value-1)*25+'%')
  }
  async function load(spec,mode='new',favorite=''){
    const token=++revision
    busy=true;tabs();error()
    try{
      const data=await post('preview',spec)
      if(token!==revision)return
      if(mode==='edit')undo=[...undo.slice(-29),geo.spec]
      else if(mode==='undo')undo.pop()
      else undo=[]
      if(!geo||geo.spec.radio.seed!==data.spec.radio.seed)$('radioSeeds').value=data.spec.radio.seed
      geo=data
      $('favorites').value=favorite
      fill();draw()
    }catch(e){
      if(token===revision){
        if(geo)fill()
        error(e.message)
      }
    }finally{
      if(token===revision){busy=false;tabs()}
    }
  }
  function generate(family,split,random=false,resize=false){
    if(!geo)return
    const s=geo.spec
    const spec={family,split,radio:s.radio}
    if(split==='custom'){
      spec.seed=random?Math.floor(Math.random()*2147483648):$('layoutSeed').valueAsNumber
      spec.density=+$('density').value
      if(resize){
        for(const k of ['width','depth'])if($(k).valueAsNumber!==s[k]||spec.seed===s.seed)spec[k]=$(k).valueAsNumber
      }
    }else{
      const list=library.manifest.filter(m=>m.family===family&&m.split===split)
      spec.seed=random?list[Math.floor(Math.random()*list.length)].seed:
        list.find(m=>m.seed===+$('reservedSeed').value)?.seed??list[0].seed
    }
    return load(spec)
  }
  $('families').innerHTML=Object.entries(families).map(([id,label],i)=>
    '<button data-family="'+id+'"><svg viewBox="0 0 40 30" fill="none" stroke="currentColor" stroke-width="2">'+
    '<rect x="1" y="2" width="38" height="26" rx="3" opacity=".45"/><path d="'+symbols[i]+'"/></svg>'+label+'</button>').join('')
  for(const b of all('[data-family]'))b.onclick=()=>generate(b.dataset.family,$('dataset').value)
  $('dataset').onchange=$('reservedSeed').onchange=()=>generate(geo.spec.family,$('dataset').value)
  $('generate').onclick=()=>generate(geo.spec.family,$('dataset').value,false,true)
  $('randomMap').onclick=()=>generate(geo.spec.family,$('dataset').value,true)
  $('applyRadio').onclick=()=>{
    const radio=Object.fromEntries(radioKeys.map(k=>[k,$(k).valueAsNumber]))
    radio.loss/=100
    load({...geo.spec,radio},'edit')
  }
  $('resetRadio').onclick=()=>load({...geo.spec,radio:{}},'edit')
  function choose(value){
    if(!geo)return
    tool=value
    if(tool&&!$('maptop').classList.contains('active'))$('maptop').click()
    for(const b of all('[data-tool]'))b.classList.toggle('active',b.dataset.tool===tool)
    fill();draw()
  }
  for(const b of all('[data-tool]'))b.onclick=()=>choose(b.dataset.tool)
  $('maporbit').addEventListener('click',()=>choose(''))
  $('undoMap').onclick=()=>load(undo.at(-1),'undo')
  $('clearMap').onclick=()=>load({...geo.spec,split:'custom',obstacles:[]},'edit')
  function edit(start,end){
    if(busy)return
    const spec=structuredClone(geo.spec)
    spec.split='custom'
    const [x,y]=start.map(snap),[u,v]=end.map(snap)
    if(tool==='erase'){
      const i=spec.obstacles.findIndex(([a,b,w,d])=>Math.abs(a-x)<=w/2+.065&&Math.abs(b-y)<=d/2+.065)
      if(i<0)return error('Select an obstacle inside the site.')
      spec.obstacles.splice(i,1)
    }else if(tool==='base')spec.base=[u,v]
    else if(['A','B','C'].includes(tool))spec.panels[tool]=[u,v]
    else{
      const w=Math.abs(u-x),d=Math.abs(v-y)
      if(Math.max(w,d)<.1)return error('Drag to draw an obstacle.')
      spec.obstacles.push(tool==='block'?[(x+u)/2,(y+v)/2,Math.max(w,.15),Math.max(d,.15),1.2]:
        w>d?[(x+u)/2,y,w,.16,1.8]:[x,(y+v)/2,.16,d,1.8])
    }
    load(spec,'edit')
  }
  function favorites(id=''){
    $('favorites').replaceChildren(new Option('★ Favorites',''))
    for(const [key,f] of Object.entries(library.favorites))$('favorites').add(new Option(f.name,key))
    $('favorites').add(new Option('Drive Inspection 02','original'))
    $('favorites').value=id
  }
  $('favorites').onchange=()=>{
    const key=$('favorites').value
    if(key==='original'){$('favorites').value='';return drive({})}
    if(key)load(library.favorites[key].spec,'new',key)
  }
  $('saveMap').onclick=()=>{
    const id=$('favorites').value
    show('Favorite environment','<form id="favoriteForm"><input required maxlength="60" aria-label="Name" id="favoriteName">'+
      '<button class="primary">Save</button>'+(id?'<button type="button" id="removeMap">Remove</button>':'')+'</form>')
    const input=$('favoriteName')
    input.value=library.favorites[id]?.name||mapName(geo.spec)
    input.select()
    async function save(remove){
      try{
        const name=input.value.trim()
        library.favorites=await post(remove?'remove':'save',remove?{id}:{name,spec:geo.spec})
        favorites(remove?'':Object.keys(library.favorites).find(k=>library.favorites[k].name===name))
        document.querySelector('dialog').close()
      }catch(e){input.setCustomValidity(e.message);input.reportValidity()}
    }
    input.oninput=()=>input.setCustomValidity('')
    $('favoriteForm').onsubmit=e=>{e.preventDefault();save(false)}
    if(id)$('removeMap').onclick=()=>save(true)
  }
  $('driveMap').onclick=()=>drive(geo.spec)
  async function open(spec){
    try{
      library=await request('maps')
      favorites()
      batch.update(library.job)
      if(spec||!geo)await load(spec||{family:'warehouse',seed:7})
      else{draw();tabs()}
    }catch(e){notice(e.message)}
  }
  return {visible(value){
    visible=value;tabs()
    if(value)open()
  },loadSpec(spec){bench=false;tabs();load(spec)}}
}
