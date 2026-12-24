// Run with node --experimental-default-type=module --test tests/cooperation_dashboard.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import {evaluationLabel,trainingMonitor} from '../relay_on_me/dashboard/static/training.js'

const sources={
  'v3-42':{state_version:3,init_seed:42,update:350},
  'v3-123':{state_version:3,init_seed:123,update:350}
}

test('equal updates retain distinct seeds and readable intervention labels',()=>{
  const label=name=>evaluationLabel(name,{repeats:3,sources},{})
  assert.match(label('v3-42-restricted'),/seed 42 .*350 .*restricted/)
  assert.match(label('v3-123-parked'),/seed 123 .*350 .*parked/)
  assert.equal(label('recovery'),'Scripted recovery')
  assert.equal(label('update-000040'),'Update 40')
  assert.equal(label('initial'),'Initial')
})

test('retrained runs distinguish shared and independent checkpoints',()=>{
  const sample=(variant,roles)=>evaluationLabel('run',{repeats:3,sources:{run:{
    variant,roles,init_seed:7,update:596}}},{})
  assert.equal(sample('no-crossing',['selected','final']),'No crossing · seed 7 · selected & final · 596')
  assert.match(sample('no-support',['final']),/No support .* final/)
  assert.match(sample('full',['selected']),/Full .* selected/)
})

test('coordination totals follow the radio subset',async()=>{
  const elements={}
  globalThis.document={getElementById:id=>elements[id]??={
    replaceChildren(...opts){this.value=(opts.find(o=>o.selected)??opts[0])?.value}
  }}
  globalThis.Option=class{
    constructor(text,value,defaultSelected,selected){Object.assign(this,{value,selected})}
  }
  const group=n=>({methods:{'v3-42':{plans:3,optional_support:n,support_opportunities:99}},pairs:[]})
  const evaluation={mode:'state',repeats:3,sources,overall:group(50),by_repeat:{1:group(12)},
                    by_family:{},by_wall_db:{}}
  const request=async()=>({campaigns:['run'],campaign:'run',evaluation,history:[],
                            runs:[],batches:[],checkpoints:[]})
  const show=trainingMonitor({request,table:(headers,rows)=>rows.join(''),methods:{}})
  try{
    show(true)
    await new Promise(resolve=>setImmediate(resolve))
    assert.match(elements.evalResults.innerHTML,/50 \/ 99/)
    elements.evalGroup.value='Radio repeat 1'
    elements.evalGroup.onchange()
    assert.match(elements.evalResults.innerHTML,/12 \/ 99/)
  }finally{
    show(false)
    delete globalThis.document
    delete globalThis.Option
  }
})
