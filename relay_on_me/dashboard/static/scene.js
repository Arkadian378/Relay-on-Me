// Orthographic projection, in metres. Only the rover glyphs are enlarged.
const {sin,cos,PI}=Math
export const red='#ff325c',blue='#6ac6ff'
export function surface(canvas){
  const w=canvas.clientWidth,h=canvas.clientHeight,d=window.devicePixelRatio||1
  const c=canvas.getContext('2d')
  if(canvas.width!==Math.round(w*d)||canvas.height!==Math.round(h*d)){
    canvas.width=Math.round(w*d);canvas.height=Math.round(h*d)
  }
  c.setTransform(d,0,0,d,0,0)
  c.clearRect(0,0,w,h)
  return {c,w,h}
}
function path(c,points,fill,stroke,width=1){
  c.beginPath()
  points.forEach(([x,y],i)=>i?c.lineTo(x,y):c.moveTo(x,y))
  if(fill){c.closePath();c.fillStyle=fill;c.fill()}
  if(stroke){c.lineWidth=width;c.strokeStyle=stroke;c.stroke()}
}
function rect(c,x,y,w,h,r,fill,border){
  c.beginPath();c.roundRect(x,y,w,h,r);c.fillStyle=fill;c.fill()
  if(border){c.lineWidth=1;c.strokeStyle=border;c.stroke()}
}
function camera(cx,cy,a,e,s){
  function project(x,y,z=0){
    return [cx+s*(x*cos(a)+y*sin(a)),cy+s*((x*sin(a)-y*cos(a))*sin(e)-z*cos(e))]
  }
  project.a=a;project.e=e;project.s=s
  return project
}
function box(c,p,[x,y,z],[w,d,h],material,edge='#ffffff26'){
  const corners=[[-1,-1],[1,-1],[1,1],[-1,1]]
  const face=sign=>corners.map(([i,j])=>p(x+i*w/2,y+j*d/2,z+sign*h/2))
  const b=face(-1),t=face(1)
  for(const i of [cos(p.a)>0?0:2,sin(p.a)>0?1:3]){
    const j=(i+1)%4
    path(c,[b[i],b[j],t[j],t[i]],material[1+i%2],edge,.75)
  }
  path(c,t,material[0],edge,.8)
}
const dark=['#32353f','#17191e','#0f1117'],steel=['#c9d0d9','#858f9e','#565f6e']
function rover(c,x,y,a,e,s,color){
  const p=camera(x,y,a,e,s)
  const paint=[color,color===red?'#ae1235':'#317bad',color===red?'#770f28':'#245078']
  function wheel(i,j){
    const r=.158*s
    const [u,v]=p(i*.314,j*.355,.17)
    const [dx,dy]=p(i*.314,j*.225,.17)
    const angle=Math.atan2(v-dy,u-dx),ratio=Math.abs(cos(a)*cos(e))
    const disk=(X,Y,R,fill,border)=>{
      c.beginPath();c.ellipse(X,Y,R*ratio,R,angle,0,2*PI)
      c.fillStyle=fill;c.fill()
      if(border){c.lineWidth=.85;c.strokeStyle=border;c.stroke()}
    }
    for(let n=0;n<=8;n++){
      disk(dx+(u-dx)*n/8,dy+(v-dy)*n/8,r,n%2?'#17191e':'#262932')
    }
    for(let k=0;k<18;k++){
      const rim=t=>p(i*.314+.158*cos(k*PI/9),j*t,.17+.158*sin(k*PI/9))
      if(sin(k*PI/9)*sin(e)+cos(k*PI/9)*sin(a)*cos(e)>0)
        path(c,[rim(.22),rim(.355)],null,'#07080c',Math.max(.7,s*.018))
    }
    disk(u,v,r,'#101116','#454651');disk(u,v,r*.67,'#343945','#06060a')
    disk(u,v,r*.47,paint[1],color);disk(u,v,r*.24,'#17171d','#9396a2')
  }
  const front=cos(a)>0?-1:1
  for(const i of [-1,1])wheel(i,-front)
  box(c,p,[0,0,.2],[.86,.46,.21],dark)
  box(c,p,[0,0,.31],[.92,.51,.067],paint)
  box(c,p,[0,0,.365],[.87,.48,.07],steel)
  box(c,p,[-.14,0,.41],[.44,.415,.04],dark)
  for(let i=0;i<5;i++)box(c,p,[-.31+i*.053,0,.439],[.023,.32,.012],['#636675','#121317','#363843'])
  for(const j of [-1,1]){
    box(c,p,[.44,j*.158,.3],[.045,.085,.067],['#fff','#e8faff','#fff'])
    box(c,p,[-.398,j*.19,.562],[.018,.018,.36],dark)
    box(c,p,[-.398,j*.19,.734],[.026,.026,.046],paint)
  }
  box(c,p,[.14,0,.46],[.18,.18,.13],dark)
  box(c,p,[.14,0,.58],[.25,.285,.16],paint)
  box(c,p,[.27,0,.58],[.052,.233,.132],dark)
  box(c,p,[.3,0,.58],[.024,.096,.089],['#a3cee7','#3d5067','#7ab7de'])
  for(const i of [-1,1])wheel(i,front)
}
export function portrait(canvas,color){
  const {c,w,h}=surface(canvas)
  if(!w||!h)return
  const s=Math.min(w*.8,h*1.1)
  c.shadowBlur=10;c.shadowColor='black'
  c.beginPath();c.ellipse(w*.5,h*.76,s*.5,s*.16,-.05,0,2*PI);c.fillStyle='#07070a';c.fill()
  c.shadowBlur=0
  rover(c,w*.5,h*.78,.74,.46,s,color)
}
export function world(canvas,defaultGeo,prefix=''){
  let angle=.26,elevation=.66,zoom=1,flat=false,dx=0,dy=0,drag,frame,pick,sketch
  const by=id=>document.getElementById(prefix+id)
  const flags=['links','paths','names','cut']
  function draw(){
    const {c,w,h}=surface(canvas)
    if(!frame||!w||!h)return
    const {rows,index,direct,limit}=frame, row=rows[index], geo=frame.geometry||defaultGeo
    const [links,paths,names,cut]=flags.map(key=>by(key)?.checked??true)
    const [left,bottom,right,top]=geo.bounds||[-1.5,-4.95,9,1.5]
    const width=right-left,height=top-bottom,mx=(left+right)/2,my=(bottom+top)/2
    const a=flat?0:(frame.angle??angle),e=flat?PI/2:(frame.elevation??elevation)
    const X=Math.abs(cos(a)),Y=Math.abs(sin(a))
    const fit=Math.min((w-65)/((width+.3)*X+(height+.2)*Y), (h-78)/(((height+.2)*X+(width+.3)*Y)*sin(e)+(cut?1.12:1.9)*cos(e)))
    const s=fit*zoom
    const base=camera(w*.485+dx,h*.51+dy+s*.45*cos(e),a,e,s)
    const p=(x,y,z)=>base(x-mx,y-my,z)
    pick=event=>[(event.offsetX-w*.485-dx)/s+mx,(h*.51+dy-event.offsetY)/s+my]
    Object.assign(p,base)
    const line=(u,v,col,l=1)=>path(c,[p(...u),p(...v)],null,col,l)
    const quad=(x,y,r,d,z=0)=>[[x,y,z],[x+r,y,z],[x+r,y+d,z],[x,y+d,z]].map(t=>p(...t))
    const range=Math.min(150,Math.ceil(Math.max(w,h)/s/sin(e))+16)
    for(let k=-range;k<=range;k++){
      const col=k%5?'#8a93af14':'#929fc22b'
      line([k,-range],[k,range],col,.8);line([-range,k],[range,k],col,.8)
      if(k%2===0)for(let j=-range;j<=range;j+=2){
        const [u,v]=p(k,j)
        if(u>0&&u<w&&v>0&&v<h){
          path(c,[[u-2,v],[u+2,v]],null,'#8e96b244')
          path(c,[[u,v-2],[u,v+2]],null,'#8e96b244')
        }
      }
    }
    c.shadowColor='#030306';c.shadowBlur=30;c.shadowOffsetY=12
    const footprint=z=>geo.perimeter.map(([x,y])=>p(x,y,z))
    path(c,geo.perimeter?footprint(-.15):quad(left-.14,bottom-.14,width+.28,height+.28,-.12),'#090a0d')
    c.shadowBlur=0;c.shadowOffsetY=0
    if(geo.perimeter){
      c.save()
      path(c,footprint(0),'#32353f','#646975')
      c.clip()
    }else box(c,p,[mx,my,-.105],[width+.4,height+.41,.21],['#32353f','#16181f','#21232e'],'#646975')
    if(frame.heat&&geo.heat){
      const {nx,ny,grid}=geo.heat, b=width/nx, d=height/ny
      grid.forEach((v,i)=>{
        if(!v)return
        const margin=v[frame.heat-1]-limit
        const color=margin>=12?'#19cda380':margin>=0?'#64bfb487':margin>=-10?'#f0aa447a':'#e622517d'
        path(c,quad(left+i%nx*b,bottom+Math.floor(i/nx)*d,b+.012,d+.012),color)
      })
    }
    for(let i=left;i<right;i+=.5)line([i,bottom],[i,top],'#ffffff11',.75)
    for(let i=top;i>bottom;i-=.5)line([left,i],[right,i],'#ffffff11',.75)
    if(geo.perimeter)c.restore()
    c.setLineDash([s*.22,s*.15])
    if(!geo.perimeter)line([-.8,0],[right-.35,0],'#afb4c25e',1.25)
    if(!geo.routes)for(const [x] of Object.values(geo.panels)){
      for(const d of [-1.03,1.03])line([x+d,-1.5],[x+d,-4.7],'#9da2b249')
    }
    if(geo.routes&&(prefix||frame.planned)&&paths){
      let prev=[0,-.75]
      for(const route of Object.values(geo.routes)){
        path(c,(geo.perimeter?route:[prev,...route]).map(q=>p(...q)),null,'#fef5ffb3',1.8)
        prev=route[0]
      }
      if(geo.deploy&&(prefix||frame.deploy))path(c,geo.deploy.map(q=>p(...q)),null,blue,1.8)
    }
    c.setLineDash([])
    const depth=([x,y])=>x*sin(a)-y*cos(a)
    const structures=geo.boxes.map(([name,pos,size,color])=>({name,pos:[...pos],size:[...size],color}))
    for(const o of structures){
      let [x,y,z]=o.pos,[b,d,t]=o.size
      o.wall=/^(West|North|East|South|Boundary|Divider|Obstacle)/.test(o.name)
      if(o.wall&&cut){
        const near=depth([x-mx,y-my])>0
        o.size[2]=o.name.startsWith('Obstacle')?Math.min(t,1.02):o.name.startsWith('Divider')?1.13:near?.18:.7
        o.pos[2]=o.size[2]/2
      }
      if(o.wall||o.name.startsWith('Panel')){
        c.shadowBlur=9;c.shadowColor='#000d';c.shadowOffsetY=4
        path(c,quad(x-b/2-.05,y-d/2-.05,b+.1,d+.1),'#13151e')
        c.shadowBlur=0;c.shadowOffsetY=0
      }
    }
    if(paths){
      for(const [role,color] of [['scout',red],['relay',blue]]){
        const trace=[]
        for(let i=0;i<=index;i+=2)trace.push(p(...rows[i][role].slice(0,2),.024))
        c.lineJoin='round';c.shadowColor=color;c.shadowBlur=5
        path(c,trace,null,color,2.1);c.shadowBlur=0
      }
    }
    const basePos=[...geo.base,1.29]
    function ring(x,y,r,color){
      const pts=Array.from({length:49},(_,i)=>p(x+r*cos(i*PI/24),y+r*sin(i*PI/24),.03))
      path(c,pts,color+'23',color,1.3)
    }
    for(const [name,[x,y]] of Object.entries(geo.panels)){
      const color=frame.acks.includes(name)?'#63e4bd':'#c3c6d1'
      ring(x,y,.23,color)
    }
    for(const o of structures.sort((u,v)=>depth(u.pos)-depth(v.pos))){
      const {name,pos,size,color}=o,[x,y,z]=pos
      if(o.wall){
        const machine=name.startsWith('Obstacle')&&Math.min(size[0],size[1])>.28
        const mat=machine?['#778497','#414e60','#273241']:['#a2a8b7','#606776','#494f5e']
        box(c,p,pos,size,mat,'#c7cfe177')
        if(machine){
          for(let j=1;j<=4;j++)line([x-size[0]*.32,y+size[1]*(j-2.5)*.16,z*2],
            [x+size[0]*.32,y+size[1]*(j-2.5)*.16,z*2],'#262d39',1.5)
        }
        const wide=size[0]>size[1],n=Math.floor(Math.max(...size.slice(0,2))/.78)
        for(let i=1;i<n;i++){
          const tx=x+(wide?(i/n-.5)*size[0]:Math.sign(sin(a))*.081)
          const ty=y+(wide?-Math.sign(cos(a))*.081:(i/n-.5)*size[1])
          line([tx,ty,0],[tx,ty,z*2],'#262c3b66',.8)
        }
        if(name.startsWith('Divider')){
          box(c,p,[x,y+size[1]/2,z],[.175,.07,2*z],dark)
          for(let i=0;i<3;i++)box(c,p,[x,y+size[1]/2,(.35+i*.22)*2*z],[.18,.075,z*.18],steel)
        }
      }else if(name.startsWith('Base')){
        box(c,p,pos,size,name.endsWith('beacon')?['#fff','#f3f5ff','#bde3ff']:steel)
        if(name.endsWith('station'))box(c,p,[x,y,.63],[.41,.45,.11],dark)
      }else{
        box(c,p,pos,size,[color,color,color])
        box(c,p,pos,size,['#ffffff18','#00000030','#00000053'],'#ffffff30')
      }
    }
    function label(text,x,y,col,offset=0){
      c.font='600 12px "Segoe UI",sans-serif';c.textAlign='center'
      const width=c.measureText(text).width+18
      if(offset)path(c,[[x,y],[x,y-offset]],null,col,1)
      y-=offset
      rect(c,x-width/2,y-12,width,23,6,'#101117f5',col+'98')
      c.fillStyle=col;c.fillText(text,x,y+4)
    }
    if(names)for(const [name,[x,y]] of Object.entries(geo.panels)){
      const [u,v]=p(x,y-.8,0)
      label(name,u,v+16,frame.acks.includes(name)?'#74e9c5':'#ebedf5')
    }
    const unit=Math.max(26,s*.78)
    const topOf=role=>p(...row[role].slice(0,2),unit*.6/s)
    if(links&&(!prefix||frame.showLinks)){
      const edges=direct?[[topOf('scout'),p(...basePos),'sb',red]]:
        [[topOf('scout'),topOf('relay'),'sr',red],[topOf('relay'),p(...basePos),'rb',blue]]
      for(const [u,v,k,color] of edges){
        const weak=row.links[k].dbm<limit
        c.setLineDash(weak?[2,7]:[6,4])
        path(c,[u,v],null,'#0c0d1199',4);path(c,[u,v],null,weak?'#ffbf6a':color,2)
      }
      c.setLineDash([])
    }
    const labels=[]
    for(const [role,color,title] of [['relay',blue,'Relay'],['scout',red,'Scout']]){
      const [x,y,yaw]=row[role], [u,v]=p(x,y)
      ring(x,y,.65*unit/s,color)
      rover(c,u,v,a-yaw,e,unit,color)
      labels.push([title,u,v-unit*(.64*cos(e)+.45*sin(e)),color,19])
    }
    if(names){
      const [u,v]=p(...basePos)
      labels.unshift(['Base',u,v,'#f1f3fc',22])
      for(let i=0;i<labels.length;i++){
        const l=labels[i]
        for(const m of labels.slice(0,i)){
          if(Math.abs(l[1]-m[1])<62&&Math.abs(l[2]-l[4]-m[2]+m[4])<26)l[4]=l[2]-m[2]+m[4]+28
        }
        if(l[2]-l[4]<13)l[4]=-35
        label(...l)
      }
    }
    if(sketch){
      const [[x,y],[u,v]]=sketch
      path(c,quad(x,y,u-x,v-y,.02),'#ef194957','#ff6684',2)
    }
    by('scale').style.width=s+'px'
  }
  function changeZoom(factor){zoom=Math.max(.56,Math.min(3.2,zoom*factor));draw()}
  function view(top){
    flat=top;angle=.26;elevation=.66;zoom=1;dx=dy=0
    by('top').classList.toggle('active',top);by('orbit').classList.toggle('active',!top);draw()
  }
  by('plus').onclick=()=>changeZoom(1.2);by('minus').onclick=()=>changeZoom(1/1.2)
  by('home').onclick=()=>view(flat);by('top').onclick=()=>view(true);by('orbit').onclick=()=>view(false)
  if(by('layers'))by('layers').onclick=()=>{const el=document.querySelector('.layerbox');el.hidden=!el.hidden}
  for(const f of flags)if(by(f))by(f).onchange=draw
  canvas.onwheel=event=>{event.preventDefault();changeZoom(Math.exp(-event.deltaY*.001))}
  canvas.onpointerdown=event=>{
    canvas.setPointerCapture(event.pointerId)
    if(flat&&frame?.edit&&!event.shiftKey){
      sketch=[pick(event),pick(event)]
      return
    }
    drag=[event.clientX,event.clientY,angle,elevation,dx,dy]
  }
  canvas.onpointermove=event=>{
    if(sketch){sketch[1]=pick(event);draw();return}
    if(!drag)return
    const x=event.clientX-drag[0],y=event.clientY-drag[1]
    if(event.shiftKey||flat){dx=drag[4]+x;dy=drag[5]+y}
    else{angle=drag[2]+x*.009;elevation=Math.max(.24,Math.min(1.5,drag[3]+y*.006))}
    draw()
  }
  canvas.onpointerup=event=>{
    if(sketch){
      const first=sketch[0]
      sketch=null;draw()
      frame.edit?.(first,pick(event))
    }
  }
  canvas.onlostpointercapture=()=>{drag=sketch=null;draw()}
  new ResizeObserver(draw).observe(canvas)
  return data=>{frame=data;draw()}
}
