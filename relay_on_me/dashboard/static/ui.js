import {surface,red,blue} from './scene.js'
const paths={
  grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  wave:'M2 12h5l3-9 4 18 3-9h5', archive:'M3 4h18v5H3z M5 9v11h14V9 M10 13h4',
  help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M9 9a3 3 0 1 1 4.5 2.6Q12 12 12 14 M12 17h.01',
  branch:'M6 3v12m0 0a3 3 0 1 0 0 6 3 3 0 0 0 0-6Zm1 0q11 0 11-6m0 0a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z',
  game:'M8 6h8q4 0 5 6l1 5q0 5-6-1H8q-6 6-6 1l1-5q1-6 5-6Z M6 11h4m-2-2v4m7-1h.1M18 10h.1',
  cube:'M12 2 3 7v10l9 5 9-5V7L12 2 M3 7l9 5 9-5M12 12v10',
  expand:'M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5',
  plus:'M5 12h14M12 5v14', minus:'M5 12h14',
  focus:'M3 8V5q0-2 2-2h3m8 0h3q2 0 2 2v3m0 8v3q0 2-2 2h-3M8 21H5q-2 0-2-2v-3 M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
  layers:'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5',
  play:'M7 4 20 12 7 20Z',pause:'M6 5h4v14H6z M14 5h4v14h-4z',
  reset:'M3 4v6h6 M3 10a9 9 0 1 1 1 7',stop:'M5 5h14v14H5Z',
  radio:'M9.5 12a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0 M7 7a7 7 0 0 0 0 10m10 0a7 7 0 0 0 0-10 M4 4a11 11 0 0 0 0 16m16 0a11 11 0 0 0 0-16',
  target:'M21 12a9 9 0 1 1-9-9 M17 12a5 5 0 1 1-5-5 M12 12l8-8 M16 8V5l4-3v3h3l-4 3Z',
  rover:'M3 16v-6h18v6M7 10V6h10v4M12 6V3 M9 17h6 M9 17a3 3 0 1 1-6 0 3 3 0 0 1 6 0 M21 17a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
  camera:'M2 7h5l2-3h6l2 3h5v13H2Z M16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
  close:'M5 5l14 14M19 5 5 19',check:'M4 12l5 5L20 6',
  clock:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M12 6v6l4 2',
  route:'M8 6a3 3 0 1 1-6 0 3 3 0 0 1 6 0 M22 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0 M8 6h9a3 3 0 0 1 0 6H7a3 3 0 0 0 0 6h9',
  image:'M3 3h18v18H3z M3 17l6-6 4 4 3-3 5 5 M16 7h.1',
  download:'M4 16v5h16v-5M12 3v12m-5-5 5 5 5-5'
}
export function icon(name){
  const fill=['play','stop','pause'].includes(name)?'currentColor':'none'
  return `<svg viewBox="0 0 24 24" fill="${fill}" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`
}
export const $=id=>document.getElementById(id)
export function time(t){
  return [Math.floor(t/60),Math.floor(t%60)].map(n=>String(n).padStart(2,'0')).join(':')
}
export const edges={sr:['Scout → Relay',red],rb:['Relay → Base',blue],sb:['Scout → Base',red]}
export function chart(rows,index,keys,limit,manual){
  const {c,w,h}=surface($('chart'))
  if(!w||!h)return
  const start=manual?Math.max(index-300,0):0
  const end=manual?start+300:rows.length-1
  const left=34,right=w-15,top=10,bottom=h-23
  const x=i=>left+(i-start)/(end-start||1)*(right-left)
  const min=Math.min(-100,Math.floor(Math.min(...rows.slice(start).flatMap(r=>keys.map(k=>r.links[k].dbm)))/10)*10)
  const y=v=>top+(-30-v)/(min*-1-30)*(bottom-top)
  c.font='11px Consolas, monospace';c.textAlign='right'
  for(let n=0;n<=3;n++){
    const v=Math.round(-30+(min+30)*n/3)
    c.fillStyle='#9598a7';c.fillText(v,left-8,y(v)+3)
    c.fillStyle='#292a32';c.fillRect(left,y(v),right-left,1)
  }
  c.textAlign='center'
  const ticks=w<450?4:7
  for(let i=0;i<=ticks;i++){
    const k=Math.round(start+(end-start)*i/ticks)
    c.fillStyle='#9598a7';c.fillText(time(rows[start].t+(k-start)/10),x(k),h-4)
  }
  c.beginPath();c.setLineDash([4,5]);c.strokeStyle='#ad8997';c.lineWidth=.9
  c.moveTo(left,y(limit));c.lineTo(right,y(limit));c.stroke();c.setLineDash([])
  for(const key of keys){
    const col=edges[key][1]
    c.strokeStyle=col;c.lineWidth=1.5
    const draw=(from,to)=>{
      c.beginPath()
      for(let i=from;i<=to;i++)c.lineTo(x(i),y(rows[i].links[key].dbm))
      c.stroke()
    }
    c.globalAlpha=.3;draw(index,rows.length-1);c.globalAlpha=1
    draw(start,index)
    c.lineTo(x(index),bottom);c.lineTo(left,bottom)
    const grad=c.createLinearGradient(0,top,0,bottom)
    grad.addColorStop(0,col+'28');grad.addColorStop(1,col+'00');c.fillStyle=grad;c.fill()
  }
  c.fillStyle='#dddde4aa';c.fillRect(x(index),top,1,bottom-top)
  for(const key of keys){
    c.fillStyle=edges[key][1];c.beginPath();c.arc(x(index),y(rows[index].links[key].dbm),3.7,0,Math.PI*2);c.fill()
    c.strokeStyle='#15161b';c.stroke()
  }
}