// The scene renderer above is shared with the dashboard. Render to a fixed 16:9 master.
const film=document.getElementById('film'),ctx=film.getContext('2d',{alpha:false})
const map=document.getElementById('map'),display=world(map,null)
const ink='#090c13',white='#f3f5fa',grey='#aab4ca',mint='#72f8c7',pink='#ff335e',ice='#6ecbff'
const clamp=x=>Math.min(1,Math.max(0,x)),ease=x=>clamp(x)**2*(3-2*clamp(x))
const stages=[0,5,13,18,23,27,32,52,72,100,108,116,120]
const ackTotal=reel.missions.reduce((n,m)=>n+m.report.confirmed,0)
async function decodeAll(images){
  await Promise.all(Object.keys(images).map(async k=>{
    const im=new Image()
    im.src=images[k]
    await im.decode()
    images[k]=im
  }))
}
await Promise.all([decodeAll(reel.screens),...reel.missions.map(m=>decodeAll(m.photos))])
function txt(value,x,y,size,color=white,weight=600,align='left',mono=false){
  ctx.fillStyle=color
  ctx.textAlign=align
  ctx.font=weight+' '+size+'px '+(mono?'Consolas,monospace':'"Segoe UI",Arial,sans-serif')
  ctx.fillText(value,x,y)
}
function bar(x,y,w,h,color,r=0){
  ctx.fillStyle=color;ctx.beginPath();ctx.roundRect(x,y,w,h,r);ctx.fill()
}
function grid(t){
  const g=ctx.createRadialGradient(1210,400,0,1100,380,1180)
  g.addColorStop(0,'#192238');g.addColorStop(1,ink)
  bar(0,0,1920,1080,g)
  ctx.strokeStyle='#768fc512';ctx.lineWidth=1;ctx.beginPath()
  for(let i=-1;i<33;i++){ctx.moveTo(i*64+t*6%64,0);ctx.lineTo(i*64+t*6%64,1080)}
  for(let i=0;i<17;i++){ctx.moveTo(0,i*64);ctx.lineTo(1920,i*64)}
  ctx.stroke()
}
function signal(x,y,s,c,t){
  ctx.lineWidth=s*.085;ctx.strokeStyle=c;ctx.lineCap='round'
  for(let i=1;i<=3;i++){
    ctx.save();ctx.globalAlpha*=.72+.28*cos(t*6-i)
    for(const dir of [0,PI]){
      ctx.beginPath();ctx.arc(x,y,s*.18*i,dir-.8,dir+.8);ctx.stroke()
    }
    ctx.restore()
  }
  ctx.beginPath();ctx.arc(x,y,s*.086,0,PI*2);ctx.fillStyle=c;ctx.fill()
}
function header(t,title,number){
  signal(94,71,55,pink,t)
  txt('Relay on Me',144,84,38,white,750)
  txt(title,960,81,25,grey,600,'center',true)
  txt(number,1845,81,25,mint,600,'right',true)
  bar(70,119,1780,2,'#303a4d')
}
function intro(t,end=false){
  grid(t)
  const k=ease(t/1.05)
  for(const [x,y,r,c] of [[490,635,.64,pink],[1430,635,2.52,ice]]){
    ctx.save();ctx.translate(x,y)
    ctx.scale(.78+.22*k,.78+.22*k)
    ctx.beginPath();ctx.ellipse(0,-10,321,135,0,0,PI*2);ctx.fillStyle='#070910';ctx.fill()
    ctx.strokeStyle=c;ctx.lineWidth=3;ctx.stroke()
    rover(ctx,0,0,r+.18*sin(t*1.35),.45,436,c)
    ctx.restore()
  }
  signal(960,497,155,mint,t)
  txt(end?'CYBERWAVE   /   SIMULATION TRACK':'TWO ROVERS     /     THREE INSPECTIONS     /     ONE BASE',960,133,30,mint,700,'center',true)
  txt('RELAY ON ME',960,925+(1-k)*70,160,white,850,'center')
  txt(end?'github.com/Arkadian378/Relay-on-Me':'Cooperative inspection with autonomous UGV Beast twins',960,1008,37,grey,500,'center')
}
function concept(t){
  grid(t);header(t,'THE MISSION','01   /   05')
  const k=ease((t-1.6)/2),rx=1340-350*k,ry=656-296*k
  txt(t<2.6?'Walls weaken the direct link.':'The second rover carries the signal.',960,248,67,white,720,'center')
  bar(832,523,237,301,'#394257',18)
  for(let i=0;i<5;i++)bar(860,566+i*46,180,8,'#202938',3)
  function packet(x,y,a,b,color,offset){
    ctx.setLineDash([14,13]);ctx.lineWidth=5;ctx.strokeStyle=color
    ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(a,b);ctx.stroke();ctx.setLineDash([])
    const u=((t+offset)%1.6)/1.6
    bar(x+(a-x)*u-11,y+(b-y)*u-11,22,22,color,5)
  }
  packet(353,675,803,675,'#f8a560',0)
  txt('×',830,694,64,'#f8a560',700,'center')
  if(k>.25){
    ctx.save();ctx.globalAlpha=k
    packet(334,635,rx-60,ry,pink,0);packet(rx+60,ry,1605,629,ice,.8);ctx.restore()
  }
  rover(ctx,296,687,.72,.44,246,pink)
  rover(ctx,rx,ry+65,2.58,.44,199,ice)
  signal(1625,654,164,mint,t)
  txt('SCOUT',296,800,33,pink,700,'center',true)
  txt('RELAY',rx,ry+139,33,ice,700,'center',true)
  txt('BASE',1625,800,33,mint,700,'center',true)
  txt('Scout sends each photo in fragments. The base sends an acknowledgement back.',960,954,37,white,520,'center')
  txt('SIMULATED RADIO    /    38 dB WALL LOSS',960,1023,25,grey,600,'center',true)
}
function editor(t){
  const i=t<5?0:t<10?1:t<14?2:3
  const secs=[0,5,10,14],u=t-secs[i]
  const keys=['editor','labyrinth-preview','labyrinth-saved','launch']
  const shot=reel.screens[i===1&&u>3.5?'labyrinth-upload':keys[i]]
  const focus=[[592,183],[1208,265],[1215,265],[936,266]][i]
  const zoom=1+(.5+.32*i)*ease((u-.35)/2.5)
  const a=focus[0],b=focus[1]
  ctx.drawImage(shot,a*(1-zoom),b*(1-zoom),1920*zoom,1080*zoom)
  const g=ctx.createLinearGradient(0,650,0,1000)
  g.addColorStop(0,'#080b1100');g.addColorStop(1,'#080b11ff');bar(0,650,1920,430,g)
  const words=['Choose a floor plan.','Publish the layout to Cyberwave.','Verify the scene and both twins.','Launch the AI mission.']
  const sub=['The editor generates obstacles, start poses and three inspection points.',
    'The dashboard builds the same map in the cloud.','The exported geometry is checked against the editor before launch.',
    'Two rovers. Three maps. The same trained State v3 policy.']
  txt('0'+(i+1)+'   /   ENVIRONMENT SETUP',84,838,27,mint,700,'left',true)
  txt(words[i],80,926,72,white,760)
  txt(sub[i],84,995,34,white,460)
  if(u>2&&u<3.6){
    ctx.strokeStyle=mint;ctx.lineWidth=4;ctx.beginPath()
    ctx.arc(a,b,24+(u-2)*23,0,PI*2);ctx.stroke()
  }
}
function mission(t,i,cut={}){
  const m=reel.missions[i],r=m.report
  const length=cut.duration??(i===2?28:20)
  const elapsed=cut.elapsed??Math.min(r.elapsed_s,r.elapsed_s*t/(length-1.6))
  const index=Math.min(m.rows.length-1,Math.floor(elapsed*10+.00001)),row=m.rows[index]
  const events=Object.entries(r.events).filter(([,e])=>e.capture<=elapsed)
  const acks=events.filter(([,e])=>e.confirmed<=elapsed).map(([p])=>p)
  const name=['Labyrinth','Industrial L','Warehouse U'][i]
  grid(t)
  header(t,'CYBERWAVE   /   MUJOCO TELEMETRY REPLAY','MISSION   0'+(i+1)+'   /   03')
  txt(name,79,212,63,white,760)
  txt('STATE V3     /     MAP SEED 7',80,257,25,grey,600,'left',true)
  const done=elapsed>=r.elapsed_s
  txt(elapsed.toFixed(1)+' s',1264,210,48,white,650,'right',true)
  txt(done?r.outcome.toUpperCase():cut.speed??(r.elapsed_s/(length-1.6)).toFixed(1)+'×   PLAYBACK',1264,255,24,mint,600,'right',true)
  display({rows:m.rows,index,geometry:m.geometry,acks,limit:-72,angle:.28*cos(t*.16+i),elevation:.84+.16*sin(.26*t+i)})
  ctx.save()
  const z=1+.09*ease(t/1.5)*(1-ease((t-4)/2))
  ctx.translate(680,589);ctx.scale(.89*z,.89*z);ctx.drawImage(map,-645,-377);ctx.restore()
  const x=1340
  bar(x-28,153,548,731,'#101722',23)
  txt('SCOUT   /   FRONT CAMERA',x,211,27,grey,600,'left',true)
  if(events.length){
    const [panel,e]=events.at(-1),delta=elapsed-e.capture
    ctx.save();ctx.beginPath();ctx.roundRect(x,239,492,369,12);ctx.clip()
    const size=1+.13*(1-ease(delta/3.5))
    ctx.translate(x+246,239+184.5);ctx.scale(size,size)
    ctx.drawImage(m.photos[panel],-246,-184.5,492,369)
    if(delta<.55)bar(-246,-184.5,492,369,'rgba(255,255,255,'+.65*(1-delta/.55)+')')
    ctx.restore()
    bar(x+16,554,241,40,'#080d17e6',5)
    txt('PANEL '+panel+'   '+e.capture.toFixed(1)+' s',x+30,583,24,white,600,'left',true)
  }else{
    bar(x,239,492,369,'#182235',12)
    rover(ctx,x+246,495,.77+sin(t)*.23,.51,247,pink)
    txt('Approaching panel A',x+246,565,29,white,560,'center')
  }
  for(const [j,p] of ['A','B','C'].entries()){
    const sent=events.some(([k])=>k===p),ok=acks.includes(p)
    const col=ok?mint:sent?'#ffbf6a':grey
    bar(x+168*j,632,154,54,ok?'#16352f':'#222b3c',10)
    txt(p+'  '+(ok?'ACK':sent?'WAIT':'—'),x+168*j+77,668,26,col,700,'center',true)
  }
  txt('SYNTHETIC RADIO    /    dBm',x,747,23,grey,600,'left',true)
  for(const [j,k] of ['sr','rb','sb'].entries()){
    const db=row.links[k].dbm
    txt(['Scout → Relay','Relay → Base','Direct'][j],x+j*174,795,22,white,500)
    txt(db.toFixed(1),x+j*174,845,33,db<-72?'#ffbd73':mint,650,'left',true)
  }
  const lines=[
    ['Scout navigates to three inspection panels.','The front camera captures a different image at each stop.','An ACK means the base has confirmed delivery.'],
    ['Each rover chooses a goal once per mission second.','The blue rover moves to support the radio link.','Both use their own pose and messages from their partner.'],
    ['The U-shaped warehouse separates the rovers.','Walls weaken the signal. Captured images can wait in a queue.','Watch the ACK count as the rovers move back into range.']
  ]
  let line=lines[i][Math.min(2,Math.floor(3*elapsed/r.elapsed_s))]
  const queued=r.events.B
  if(i===2&&queued&&elapsed>=queued.capture+15){
    const wait=Math.floor(Math.min(queued.confirmed??elapsed,elapsed)-queued.capture)
    line=acks.includes('B')?'Panel B confirmed after '+wait+' seconds.':
      'Panel B has waited '+wait+' s. The image stays in the queue.'
  }
  txt(done?acks.length+' of 3 images confirmed at the base.':cut.caption??line,79,974,39,white,570)
  txt(acks.length+' / 3 ACK',1844,975,42,mint,750,'right',true)
  bar(78,1021,1764,6,'#293345',3)
  bar(78,1021,1764*elapsed/r.elapsed_s,6,mint,3)
}
function gallery(t){
  grid(t);header(t,'CLOUD CAMERA   /   DELIVERY LOG','04   /   05')
  txt('What reached the base?',75,253,68,white,780)
  for(const [i,m] of reel.missions.entries()){
    const x=78+604*i
    ctx.save();ctx.globalAlpha=ease((t-.24*i)/.65)
    const y=320+(1-ctx.globalAlpha)*46
    txt(['Labyrinth','Industrial L','Warehouse U'][i],x,y+40,40,white,700)
    for(const [j,p] of ['A','B','C'].entries()){
      const ok=m.report.events[p]?.confirmed!=null
      bar(x+183*j,y+86,174,132,'#151c2d',9)
      if(m.photos[p])ctx.drawImage(m.photos[p],x+183*j,y+86,174,131)
      txt(p+'   '+(ok?'ACK':'—'),x+183*j,y+260,27,ok?mint:grey,620,'left',true)
    }
    txt(m.report.elapsed_s.toFixed(1)+' s',x,y+385,66,white,730,'left',true)
    txt('MISSION CLOCK',x,y+429,23,grey,600,'left',true)
    ctx.restore()
  }
  bar(78,834,1764,2,'#303a4d')
  txt(ackTotal+' / 9',78,982,108,mint,820)
  txt('confirmed images matched the originals byte for byte.',466,961,43,white,550)
}
function evaluation(t){
  grid(t);header(t,'LOCAL EVALUATION   /   HELD-OUT MAPS','05   /   05')
  txt('How well does it generalize?',80,265,77,white,760)
  txt('A separate local benchmark with simulated radio and 450 test missions per policy.',84,344,37,grey,500)
  for(const [i,score] of [407,411].entries()){
    const u=ease((t-i*.45-.1)/1.8),y=473+i*218,color=i?ice:pink
    txt(['State v3','Vision v4'][i],85,y+39,48,color,750)
    txt(Math.round(score*u)+' / 450',1830,y+39,46,white,700,'right',true)
    bar(85,y+86,1745,32,'#252e43',8)
    bar(85,y+86,1745*u*score/450,32,color,8)
  }
  txt('Success requires three confirmed images within 180 mission seconds.',84,968,39,white,550)
}
function render(t){
  ctx.save()
  if(t<5)intro(t)
  else if(t<13)concept(t-5)
  else if(t<32)editor(t-13)
  else if(t<52)mission(t-32,0)
  else if(t<72)mission(t-52,1)
  else if(t<100)mission(t-72,2)
  else if(t<108)gallery(t-100)
  else if(t<116)evaluation(t-108)
  else intro(t-116,true)
  const cut=stages.find(p=>p>0&&p<120&&Math.abs(t-p)<.24)
  if(cut){
    ctx.save()
    ctx.transform(1,0,-.35,1,0,0)
    const x=4700*ease((t-cut+.24)/.48)-2280
    bar(x,0,2200,1080,ink);bar(x+2200,0,72,1080,pink);bar(x+2302,0,14,1080,ice)
    ctx.restore()
  }
  if(t<.5||t>119)bar(0,0,1920,1080,'rgba(5,7,12,'+(1-ease(t/.5)*ease(120-t))+')')
  ctx.restore()
}
let offset=0,epoch=performance.now(),paused=location.hash==='#render'
function clock(){return paused?offset:Math.min(120,offset+(performance.now()-epoch)/1000)}
function animate(){
  const t=clock()
  render(t)
  if(t>=120){paused=true;offset=120}
  if(!paused)requestAnimationFrame(animate)
}
function toggle(){
  offset=clock()%120;paused=!paused;epoch=performance.now()
  if(!paused)animate()
}
film.onclick=toggle
window.onkeydown=e=>{
  if(e.code==='Space'){e.preventDefault();toggle()}
  if(e.key==='ArrowRight'||e.key==='ArrowLeft'){
    offset=Math.max(0,Math.min(120,clock()+(e.key==='ArrowRight'?5:-5)))
    epoch=performance.now();render(offset)
  }
}
window.frameAt=t=>{render(t);return film.toDataURL('image/jpeg',.95).split(',')[1]}
animate()
