// Extended edit. Render from registered shots, scene previews and the recorded trajectories.
const sequence=[0,3.98,9.08,14.98,20.76,26.53,32.59,36.56,40.51,50.06,54.42,59.60,
  65.81,84.75,102.25,106.22,133.12,139.43,147.33,152.64]
const gold='#ffc272'
const center=(s,y,n,c=white,w=700)=>txt(s,960,y,n,c,w,'center')
function fadeArea(top,bottom){
  const g=ctx.createLinearGradient(0,top,0,bottom)
  g.addColorStop(0,'#05081300')
  g.addColorStop(1,'#050813fa')
  bar(0,top,1920,bottom-top,g)
}
function tag(s,x=80,y=78,c=mint){
  ctx.font='600 25px Consolas, monospace'
  bar(x-20,y-37,ctx.measureText(s).width+44,55,'#050814e8',10)
  txt(s,x,y,25,c,600,'left',true)
}
function lower(kicker,title,sub,u){
  fadeArea(550,1080)
  ctx.save();ctx.translate(0,36*(1-ease(u*3)))
  bar(81,800,7,179,mint,4)
  txt(kicker,120,826,26,mint,620,'left',true)
  txt(title,119,912,70,white,780)
  txt(sub,120,980,36,white,480)
  ctx.restore()
}
function fitted(im,x,y,w,h,z=1){
  const s=Math.min(w/im.width,h/im.height)*z
  const iw=im.width*s,ih=im.height*s
  ctx.save();ctx.beginPath();ctx.roundRect(x,y,w,h,14);ctx.clip()
  ctx.drawImage(im,x+(w-iw)/2,y+(h-ih)/2,iw,ih)
  ctx.restore()
}
function shotBG(im){
  ctx.drawImage(im,0,0,1920,1080)
  const g=ctx.createRadialGradient(960,490,320,960,500,1180)
  g.addColorStop(0,'#00000000');g.addColorStop(1,'#050913bc')
  bar(0,0,1920,1080,g)
}
function lost(u,recap=false){
  const im=reel.missions[2].photos.B
  grid(u)
  const v=ease(u/1.1)
  const w=1040+v*60
  ctx.save();ctx.translate(1200+80*v,540)
  ctx.rotate(-.08+.05*v);ctx.shadowBlur=80;ctx.shadowColor='#2878dc55'
  bar(-w/2,-w*.375,w,w*.75,'#112035',25)
  ctx.shadowBlur=0
  fitted(im,-w/2,-w*.375,w,w*.75)
  const y=-w*.375+w*.75*((u*.58)%1)
  bar(-w/2,y,w,3,'#9bffe8ae')
  ctx.strokeStyle=gold;ctx.lineWidth=4
  ctx.strokeRect(-.084*w,-.135*w,.085*w,.093*w)
  ctx.restore()
  tag('WAREHOUSE U   /   SCOUT CAMERA',96,111)
  txt('PANEL B     /     55.0 s',90,298,31,gold,600,'left',true)
  const lines=recap?['Two walls.','No direct link.']:['A red light.','No signal.']
  for(const [i,s] of lines.entries())txt(s,85,448+114*i,84,white,800)
  txt(recap?'The photo stays on Scout.':'How does the photo',90,691,46,grey,520)
  txt(recap?'Delivery is still pending.':'reach the control room?',90,751,46,grey,520)
  bar(91,861,554,7,'#313b50')
  bar(91,861,554*(1-ease(u/1.8)),7,pink)
  txt(recap?'DIRECT   −135.7 dBm':'AWAITING CONFIRMATION',91,934,31,pink,650,'left',true)
  txt('SIMULATED RADIO',91,981,23,grey,600,'left',true)
}
function architecture(t){
  grid(t)
  header(t,'HOW IT WORKS','SIMULATED RADIO')
  const received=t>3.1,ack=t>4.9
  center(ack?'The ACK makes the delivery count.':received?'The base rebuilds the image.':'The image travels in fragments.',254,68)
  const nodes=[320,960,1600]
  for(const [i,x] of nodes.entries()){
    if(i===2)signal(x,580,172,mint,t)
    else rover(ctx,x,651,i===0?.8:2.55,.47,241,i?ice:pink)
    txt(['SCOUT','RELAY','BASE'][i],x,776,34,[pink,ice,mint][i],700,'center',true)
  }
  for(const [a,b] of [[455,817],[1103,1465]]){
    ctx.save();ctx.setLineDash([12,10]);ctx.strokeStyle='#50627f';ctx.lineWidth=4
    ctx.beginPath();ctx.moveTo(a,565);ctx.lineTo(b,565);ctx.stroke();ctx.restore()
    for(let i=0;i<8;i++){
      const u=(t-i*.196-(a===455?0:.89))/.86
      if(u>=0&&u<=1)bar(a+(b-a)*u-12,551,26,26,a===455?pink:ice,3)
    }
  }
  const prog=ease((t-1.6)/1.45)
  ctx.save();ctx.beginPath();ctx.rect(1490,292,220,165*prog);ctx.clip()
  ctx.drawImage(reel.missions[0].photos.A,1490,292,220,165);ctx.restore()
  if(received){
    const x=1600-1280*ease((t-3.1)/1.8)
    bar(x-57,365,114,52,mint,12);txt('ACK',x,401,31,ink,800,'center')
  }
  center('Lost fragments are retried. The base sends a receipt back through Relay.',943,39,white,530)
  center('ACK   /   ACKNOWLEDGEMENT',1010,25,mint,600)
}
function sites(t,photos){
  grid(t);header(t,'CYBERWAVE   /   SCENE PREVIEWS','CUSTOM MAPS')
  center('One policy. Three very different routes.',290,69)
  const labels=['Labyrinth','Industrial L','Warehouse U']
  for(let i=0;i<3;i++){
    const x=68+i*604,y=374+50*(1-ease((t-i*.27)/.6))
    ctx.save();ctx.globalAlpha=ease((t-i*.26)/.53)
    bar(x,y,575,408,'#182239',18)
    fitted(photos[i],x+4,y+4,567,302,1.14+.025*sin(t*2+i))
    txt(labels[i],x+24,y+371,40,white,700)
    txt('0'+(i+1),x+538,y+370,31,mint,500,'right',true)
    ctx.restore()
  }
  center('The editor checks the walls, panels and both starting poses against each export.',946,36,white,500)
}
function roleShot(im,i,t){
  shotBG(im)
  tag('CYBERWAVE MODEL    /    3D REPLAY')
  if(i===0)lower('01    /    INDUSTRIAL INSPECTION','Operators need to see the warning lights.',
    'Two rovers have 180 seconds to send back photos of three hard-to-reach panels.',t)
  if(i===1)lower('02    /    SCOUT','Scout gets close enough to inspect.',
    'It takes a photo within 10 cm of each target. Walls can block the return signal.',t)
  if(i===2)lower('03    /    RELAY','Relay moves to bridge the gap.',
    'It looks for a position where it can hear both Scout and the base.',t)
}
function brains(t){
  grid(t);header(t,'COOPERATIVE LEARNING   /   MAPPO','STATE V3')
  center('How do the rovers decide where to go?',255,67)
  const parts=[['TRAIN TOGETHER','The team earns rewards','for confirmed deliveries.'],
    ['DECIDE LOCALLY','Each rover uses its pose,','signal and peer messages.'],
    ['DRIVE THE TWINS','The navigator turns goals','into motion commands.']]
  parts.forEach(([title,s,b],i)=>{
    const x=73+i*600
    ctx.save();ctx.globalAlpha=ease((t-.35*i)/.52)
    bar(x,361,573,425,'#151e31',26)
    txt('0'+(i+1),x+38,481,92,[pink,ice,mint][i],700,'left',true)
    txt(title,x+40,572,32,white,750,'left',true)
    txt(s,x+40,659,34,white,500)
    txt(b,x+40,714,34,white,500)
    ctx.restore()
  })
  center('Cyberwave simulates the robots. Our local model simulates radio loss and retries.',939,36,grey,550)
}
function runCut(t,i,span){
  const m=reel.missions[i],end=m.report.elapsed_s
  const tm=Math.min(end,t*end/(span-1.42))
  let caption
  if(i===0){
    caption=tm<25?'The red Scout follows the route. Blue Relay searches for a link.':
      tm<52?'The first image took 3.2 seconds to confirm.':
      tm<73?'Scout can keep moving while a photo is in transit.':'The final stop is panel C.'
    if(tm>=25&&tm<32)caption='At panel A, the camera captures the three indicator lights.'
  }else if(i===1){
    caption=tm<26?'Each rover chooses a goal once per mission second.':
      tm<53?'The walls change which positions can support both radio links.':
      'The positions come from Cyberwave. Radio levels are simulated.'
  }else{
    caption=tm<40?'Watch the distance between Scout and Relay.':
      tm<55?'The U-shaped walls weaken both paths out of the bay.':
      tm<92?'Panel B is waiting. The direct signal has crossed two walls.':
      tm<112?'Two photos are waiting. Scout heads back toward Relay.':
      tm<126?'Both hops recover as the rovers move into range.':'Panel B confirmed after 71 seconds. Panel C follows.'
  }
  mission(t,i,{elapsed:tm,duration:span,speed:'ACCELERATED REPLAY',caption})
  if(i===2&&tm>=55&&tm<end){
    bar(83,296,344,61,'#080e19ef',10)
    txt(tm>=126?'B   /   ACK +71 s':'B   /   WAIT '+(tm-55).toFixed(1)+' s',103,338,30,tm>=126?mint:gold,700,'left',true)
  }
}
function liveView(t,im,screen){
  if(screen){
    bar(0,0,1920,1080,ink)
    const s=Math.min(1920/im.width,1080/im.height)
    ctx.drawImage(im,(1920-im.width*s)/2,0,im.width*s,im.height*s)
    lower('CYBERWAVE    /    WORKSPACE RECORDING','Labyrinth is ready in Cyberwave.',
      'The dashboard placed 27 objects and two Beast robots at the chosen coordinates.',t)
  }else{
    shotBG(im)
    tag('CYBERWAVE    /    3D REPLAY OF EXPORTED MODEL')
    lower('LABYRINTH    /    27 FIXED OBJECTS','The same layout in Cyberwave.',
      'Both Beast twins start at the positions and headings chosen in the editor.',t)
  }
}
function accent(t,level){
  ctx.save()
  const cut=sequence.find(p=>p>0&&p<152&&Math.abs(t-p)<.18)
  if(cut){
    ctx.save()
    ctx.transform(1,0,-.3,1,0,0)
    const x=4750*ease((t-cut+.18)/.36)-2320
    bar(x,0,2260,1080,ink);bar(x+2260,0,45,1080,pink);bar(x+2324,0,11,1080,mint)
    ctx.restore()
  }
  if(t>3.97&&t<147.32){
    const mid=960
    for(let i=-21;i<=21;i++){
      const h=2+level*(.65+.35*sin(t*16+i*1.35))*18*(1-Math.abs(i)/26)
      bar(mid+7*i,1054-h,4,h,i<0?pink:ice,2)
    }
  }
  if(t<.35||t>151.5)bar(0,0,1920,1080,'rgba(5,7,12,'+(1-ease(t/.35)*ease((152.64-t)/1.14))+')')
  ctx.restore()
}
const previews={}
window.sources=async data=>{
  Object.assign(previews,data)
  await decodeAll(previews)
}
window.director=async (t,level,raw,screen=false)=>{
  const segment=sequence.findIndex((v,i)=>t>=v&&t<sequence[i+1])
  const u=t-sequence[segment],duration=sequence[segment+1]-sequence[segment]
  const f=u/duration
  let im
  if(raw){
    im=new Image()
    im.src='data:image/jpeg;base64,'+raw
    await im.decode()
  }
  ctx.save()
  switch(segment){
    case 0: lost(u);break
    case 1: intro(u);break
    case 2: case 3: case 4: roleShot(im,segment-2,u);break
    case 5: architecture(u);break
    case 6: editor(4.99*f);break
    case 7: editor(5+4.99*f);break
    case 8: if(u<2.8)editor(10+u*1.41);else liveView(u-2.8,im,screen);break
    case 9: sites(u,Object.values(previews));break
    case 10: editor(14+4.99*f);break
    case 11: brains(u);break
    case 12: case 13: runCut(u,segment-12,duration);break
    case 14: lost(u,true);break
    case 15: runCut(u,2,duration);break
    case 16: gallery(u);break
    case 17: evaluation(u);break
    case 18: intro(u,true);break
    default: throw Error('Outside timeline')
  }
  accent(t,level);ctx.restore()
  return film.toDataURL('image/jpeg',.965).split(',')[1]
}
