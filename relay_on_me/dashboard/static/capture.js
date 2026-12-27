// Both sources are selected by the user. Nothing is sent to the dashboard server.
import {$} from './ui.js'

export function fit(w,h,width,height){
  const scale=Math.min(width/w,height/h)
  return [(width-w*scale)/2,(height-h*scale)/2,w*scale,h*scale]
}

export function clock(ms){
  const seconds=Math.floor(ms/1000)
  return [Math.floor(seconds/60),seconds%60].map(n=>String(n).padStart(2,'0')).join(':')
}

function setup(){
  const canvas=$('output'),ctx=canvas.getContext('2d',{alpha:false})
  const buttons=[$('pickScene'),$('pickData')],labels=['Cyberwave','Relay on Me dashboard']
  const videos=buttons.map(()=>Object.assign(document.createElement('video'),{muted:true,playsInline:true}))
  let recorder,stream,started,link,picking=false,version=0,animation
  const supported=!!(navigator.mediaDevices?.getDisplayMedia&&window.MediaRecorder&&
    canvas.captureStream&&MediaRecorder.isTypeSupported('video/webm'))
  function message(text,state=''){
    $('message').textContent=text
    $('message').dataset.state=state
  }
  function controls(){
    const active=videos.map(v=>!!v.srcObject?.active)
    buttons.forEach(b=>b.disabled=!supported||picking||!!recorder)
    $('start').disabled=!supported||picking||!!recorder||!active.every(Boolean)
    $('stop').disabled=!active.some(Boolean)&&!picking
    $('stop').textContent=recorder?'Stop & finish':'Stop sharing'
  }
  function draw(){
    ctx.fillStyle='#0b0e15';ctx.fillRect(0,0,1920,1080)
    ctx.textAlign='left';ctx.font='bold 40px "Segoe UI",sans-serif'
    ctx.fillStyle='#f8f9ff';ctx.fillText('Relay on Me',32,65)
    ctx.textAlign='right';ctx.font='32px Consolas,monospace'
    ctx.fillStyle='#b8c2d5';ctx.fillText(recorder?clock(performance.now()-started):'PREVIEW',1886,63)
    for(const [i,video] of videos.entries()){
      const x=i?972:32,w=916,h=882
      ctx.fillStyle='#141924';ctx.fillRect(x,157,w,h)
      ctx.textAlign='left';ctx.fillStyle=i?'#6ac6ff':'#ff4468'
      ctx.font='600 28px "Segoe UI",sans-serif';ctx.fillText(labels[i],x,132)
      if(video.srcObject?.active&&video.readyState>=2&&video.videoWidth){
        const [dx,dy,width,height]=fit(video.videoWidth,video.videoHeight,w,h)
        ctx.drawImage(video,x+dx,157+dy,width,height)
      }else{
        ctx.fillStyle='#9daac0';ctx.textAlign='center'
        ctx.fillText('Select '+labels[i]+' tab',x+w/2,604)
      }
    }
    if(videos.some(v=>v.srcObject))animation=requestAnimationFrame(draw)
  }
  function clear(video){
    video.srcObject?.getTracks().forEach(t=>t.stop())
    video.srcObject=null
  }
  function stop(){
    ++version
    picking=false
    if(recorder&&recorder.state!=='inactive')recorder.stop()
    stream?.getTracks().forEach(t=>t.stop())
    videos.forEach(clear)
    cancelAnimationFrame(animation)
    controls();draw()
    message(recorder?'Finishing video…':'Sharing stopped.')
  }
  async function pick(i){
    const token=++version,video=videos[i]
    picking=true;controls()
    let source
    try{
      source=await navigator.mediaDevices.getDisplayMedia({
        video:{displaySurface:'browser',frameRate:{ideal:30}},audio:false,
        selfBrowserSurface:'exclude',monitorTypeSurfaces:'exclude',surfaceSwitching:'exclude'
      })
      if(token!==version){source.getTracks().forEach(t=>t.stop());return}
      const [track]=source.getVideoTracks()
      if(track.getSettings().displaySurface!=='browser'){
        source.getTracks().forEach(t=>t.stop())
        message('Select a browser tab only. Windows and full screens are excluded.','error')
        return
      }
      clear(video)
      video.srcObject=source
      track.onended=()=>{if(video.srcObject===source)stop()}
      await video.play()
      if(token!==version)return
      cancelAnimationFrame(animation);draw()
      message(videos.every(v=>v.srcObject)?'Check that both tabs show the same environment.':'Select the second tab.')
    }catch{
      if(token!==version)return
      if(source&&video.srcObject===source)clear(video)
      message('Tab selection cancelled or unavailable. You can try again.','error')
    }finally{
      if(token===version){picking=false;controls()}
    }
  }
  $('start').onclick=()=>{
    const parts=[]
    try{
      stream=canvas.captureStream(30)
      recorder=new MediaRecorder(stream,{mimeType:'video/webm',videoBitsPerSecond:6500000})
      recorder.ondataavailable=event=>{if(event.data.size)parts.push(event.data)}
      recorder.onerror=()=>stop()
      recorder.onstop=()=>{
        recorder=null
        if(videos.some(v=>v.srcObject))stop()
        controls();draw()
        if(!parts.length)return message('No frames were captured.','error')
        if(link)URL.revokeObjectURL(link)
        link=URL.createObjectURL(new Blob(parts,{type:'video/webm'}))
        Object.assign($('download'),{hidden:false,href:link,download:'relay-on-me-'+Date.now()+'.webm'})
        message('Recording ready. Download the file before closing this tab.','ready')
      }
      started=performance.now()
      recorder.start(1000)
      controls();message('Recording both tabs. Keep this window visible.','recording')
    }catch{
      recorder=null;stop();message('Recording failed. Check browser support and try again.','error')
    }
  }
  buttons.forEach((b,i)=>b.onclick=()=>pick(i))
  $('stop').onclick=stop
  window.addEventListener('pagehide',stop)
  if(!supported)message('Tab capture with WebM is unavailable here. Use Chrome on localhost.','error')
  controls();draw()
}

if(typeof document!=='undefined')setup()
