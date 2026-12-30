'use strict';
// The phone at the machine. It loads, moves the head, pauses and cancels. Only the button on the machine starts a cut or carries on.
const $=id=>document.getElementById(id), BED=610, map=$('map'), ctx=map.getContext('2d');
const TOKEN=document.querySelector('meta[name=token]').content;
let retryAt=0, calFailed=false, calAim=false, N=null, M=null, mapKey='', photo=null, step=5, doing='', spot=null, note='', noteUntil=0, view={k:1,x:0,y:0}, turnedOff=false;
const BUSY=['checking','loading','ready','cutting','cancelling','reconnecting'];
const STATE={checking:'Checking the cutter',loading:'Sending the job',ready:'',cutting:'Cutting. Stay with the machine',cancelling:'Stopping',reconnecting:'Connection to the cutter lost. Trying again'};
const clock=s=>{s=Math.max(0,Math.round(s)); return `${Math.floor(s/60)}:${String(s%60).padStart(2,'0')}`}, nozzle=n=>n?.replace(/^ordinary (.+)/,'$1 cutting');
const busy=()=>BUSY.includes(N?.state);

// ------------------------------------------------ talking to the PC
async function ask(path,body){
  const stop=new AbortController(), t=setTimeout(()=>stop.abort(),body?700000:8000);
  const r=await fetch(path,{method:body?'POST':'GET',headers:{'X-Token':TOKEN},body:body&&JSON.stringify(body),signal:stop.signal}).catch(()=>null).finally(()=>clearTimeout(t));
  if(!r) throw Error('The PC isn\'t answering. Is SheetCut open, and is this phone on the shop Wi-Fi?');
  if(r.status===403){location.reload(); throw Error('SheetCut was restarted. One moment')}
  const d=await r.json(); if(!r.ok) throw Error(d.error||'Something went wrong'); return d;
}
const tell=(t,ms=6000)=>{note=t; noteUntil=Date.now()+ms; paint()};
async function go(what,body){                        // one thing at a time
  if(doing) return; doing=what; tell('',0); try{return await ask('/phone/do',{...body,emulated:!!N?.emulated})}catch(e){tell(e.message[0].toUpperCase()+e.message.slice(1),12000)}finally{doing=''; look()}
}
setInterval(()=>{if(N?.link==='waiting') paint()},250);
let timer, looks=0;
async function look(){
  clearTimeout(timer); const mine=++looks;
  try{const was=N, r=await ask('/phone/now'); if(mine!==looks) return; N=r; retryAt=Date.now()+(r.retry||0)*1000; changed(was,r); if(r.map!==mapKey){const m=await ask('/phone/map'); mapKey=r.map; M=m; bedPhoto()}}catch(e){if(mine!==looks) return; N=null; $('state').textContent=e.message}
  paint(); if(mine===looks) timer=setTimeout(look,document.hidden?3000:busy()||doing?400:1000);
}
async function bedPhoto(){try{const r=await fetch('/bed.jpg',{headers:{'X-Token':TOKEN}}), b=await r.blob(); if(r.ok&&b.size) photo=await createImageBitmap(b)}catch{} draw()}
function changed(was,r){
  if(!was||was.state===r.state) return;
  if(BUSY.includes(was.state)&&!BUSY.includes(r.state)){const last=r.log[r.log.length-1]?.text||'', good=r.state==='finished'; tell(good?'Done. The cut is finished':last||'Stopped',good?60000:30000);}
}

// ------------------------------------------------ full screen
async function fullscreen(){
  try{await document.documentElement.requestFullscreen({navigationUI:'hide'}); await screen.orientation.lock('portrait')}catch{}
  try{await navigator.wakeLock?.request('screen')}catch{}
}
let touched=0;
addEventListener('pointerup',e=>{                    // a browser allows full screen only after a touch
  if(document.fullscreenElement||e.pointerType!=='touch') return;
  const twice=!e.target.closest?.('button')&&e.timeStamp-touched<350; touched=e.timeStamp;       // the first touch, or a double tap away from the buttons
  if(!turnedOff||twice){turnedOff=true; fullscreen()}
},true);
document.addEventListener('visibilitychange',()=>{if(!document.hidden) look()});

// ------------------------------------------------ the numbers and buttons
const why=()=>!N?'Not connected':!N.connected?'Not connected to the cutter':busy()?'A job is on the cutter':doing||(N.busy&&N.busy!=='Looking')?'Busy':N.now.lid==='open'?'The lid is open':N.now.alarm?`Alarm: ${N.now.alarm}`:!N.resting?'The cutter is busy with something else':'';
const calibrated=()=>N?.now?.calibrated===true&&!N.job_sent?.again;
function paint(){
  const j=N?.job_sent, h=j?.set||N?.hand, n=N?.now||{}, b=busy(), no=why(), off=h?.psi!=null&&n.psi!=null&&Math.abs(n.psi-h.psi)>5; document.body.classList.toggle('busy',b); if(no&&calAim){calAim=false; spot=null}
  if(N){const alarm=n.alarm&&`Alarm: ${n.alarm}`, fresh=Date.now()<noteUntil&&note, s=$('state'); const unmoved=N.state==='ready'&&/^The button was/.test(N.log[N.log.length-1]?.text); s.className=alarm||unmoved||fresh&&!/^Done|^The head|^The height|^New photo/.test(note)?'bad':fresh||N.state==='ready'?'ok':'';
    s.textContent=(alarm||(b?(N.paused?'Paused. Press the button on the machine to carry on':N.state==='cutting'&&/^Not paused/.test(N.log[N.log.length-1]?.text)?N.log[N.log.length-1].text:unmoved?N.log[N.log.length-1].text:STATE[N.state]):doing||N.busy&&N.busy!=='Looking'?(N.busy||doing).replace(/^./,c=>c.toUpperCase())+'…':fresh||(!N.connected?(N.link==='trying'?'Attempting connection to the machine…':N.link==='waiting'?`No connection to the machine. Retrying in ${Math.max(0,Math.ceil((retryAt-Date.now())/1000))} s`:N.ip?'Not connected to the machine':'Type the machine\'s address on the desktop'):j?.stale||(j?`${j.name}, about ${clock(j.seconds)}`:'Ready. No job on the PC yet'))))}
  else $('state').className='bad';
  $('conn').textContent=!N?'Not connected':N.emulated?'Emulated':'MetalFab'; $('conn').className=N?.connected?'ok':'';
  const put=(id,t,cls='')=>{$(id).textContent=t; $(id).className=cls}; put('tFocus',h?.focus??'–'); put('tAir',h?.psi!=null?`${h.psi} PSI`:'–'); put('tNozzle',nozzle(h?.nozzle)||'–');
  put('nAir',n.psi==null?'–':`${n.psi<20?n.psi.toFixed(1):Math.round(n.psi)} PSI`,h?.psi==null||n.psi==null?'':off?'bad':'ok'); put('nLid',{open:'Open',closed:'Closed'}[n.lid]||'–',{open:'bad',closed:'ok'}[n.lid]); put('nHead',n.head&&N.state!=='cutting'?`X ${n.head.x.toFixed(1)}  Y ${n.head.y.toFixed(1)}`:'–');
  document.querySelectorAll('#jog button').forEach(x=>{x.disabled=!!no}); $('step').disabled=false; $('step').querySelector('span').textContent=step+' mm'; $('zoom').disabled=!M;
  $('cal').className=!N?.connected?'':calFailed?'failed':calibrated()?'ok':''; $('cal').setAttribute('aria-pressed',calAim);
  const load=$('load'); load.disabled=!!no||!j||!!j.stale||!calibrated()||off||n.drawer==='open';
  $('press').hidden=!N?.emulated; $('press').disabled=N?.state!=='ready'&&!N?.paused&&!/blue button/.test(N?.busy); $('home').disabled=$('park').disabled=!!no;
  $('pause').disabled=N?.state!=='cutting'||!!N.paused; $('stop').disabled=!(b||doing); 
  $('hint').textContent=!N||b?'':n.drawer==='open'?'The drawer under the bed is open. Push it all the way in':off?`Air is ${n.psi<h.psi?'low':'high'}. Set it to ${h.psi} PSI`:'';
  const all=N?.job.seconds, at=N?.state==='cutting'?Math.min(N.job.at||0,all||0):0, ran=Math.round(at); $('ran').textContent=all?clock(ran):'–'; $('left').textContent=all?clock(Math.round(all)-ran):'–'; $('total').textContent=all?clock(all):'–'; $('bar').value=all?at/all:0;
  draw();
}
const hold=(title,text,...buttons)=>{                // the sheet that comes up from the bottom
  $('sheetTitle').textContent=title; $('sheetText').textContent=text; const since=Date.now(), early=()=>Date.now()-since<350, shut=()=>{$('sheet').hidden=true; spot=null; draw()};
  $('sheetGo').replaceChildren(...[...buttons,['Close',()=>{}]].map(([t,f,cls])=>Object.assign(document.createElement('button'),{textContent:t,className:cls||'',onclick:()=>{if(early()) return; shut(); f()}}))); $('sheet').hidden=false; $('sheet').onclick=e=>{if(e.target===$('sheet')&&!early()) shut()};
};
document.querySelectorAll('[data-jog]').forEach(b=>{const [axis,s]=b.dataset.jog.split(','); b.onclick=()=>go('Moving the head',{do:'jog',axis,mm:s*step})});
{                                                    // hold Step, slide to a size, let go
  const b=$('step'), menu=$('steps'), all=[50,10,5,1]; let at=null;
  menu.append(...all.map(v=>Object.assign(document.createElement('div'),{textContent:v+' mm'})));
  const mark=e=>{at=null; [...menu.children].forEach((d,i)=>{const r=d.getBoundingClientRect(), on=e.clientY>=r.top&&e.clientY<r.bottom&&e.clientX>r.left-50&&e.clientX<r.right+50; if(on) at=all[i]}); [...menu.children].forEach((d,i)=>{d.className=(at??step)===all[i]?'on':''})};
  b.onpointerdown=e=>{e.preventDefault(); try{b.setPointerCapture(e.pointerId)}catch{} const r=b.getBoundingClientRect(); at=null; menu.hidden=false; menu.style.left=r.left+'px'; menu.style.width=r.width+'px'; menu.style.bottom=innerHeight-r.top+6+'px'; mark(e)};
  b.onpointermove=e=>{if(!menu.hidden) mark(e)};
  b.onpointerup=()=>{if(at!==null) step=at; menu.hidden=true; paint()}; b.onpointercancel=()=>{menu.hidden=true}; b.oncontextmenu=e=>e.preventDefault();
}
$('zoom').onclick=()=>{                              // fills the picture with the sheet, as Zoom to sheet does on the PC. A double tap goes back to the whole bed
  const r=map.getBoundingClientRect(), s=Math.min(r.width,r.height)/BED, x=M.stock.map(p=>p[0]), y=M.stock.map(p=>p[1]), x0=Math.min(...x), x1=Math.max(...x), y0=Math.min(...y), y1=Math.max(...y);
  view.k=Math.min(10,Math.max(1,.96*Math.min(r.width/((x1-x0)*s),r.height/((y1-y0)*s)))); view.x=(BED/2-(x0+x1)/2)*s*view.k; view.y=(BED/2-(y0+y1)/2)*s*view.k; keepIn(); draw();
};
// Calibrate works as on the PC: tap it and a plus comes up, then tap a spot on the metal. The plus is green on metal, red off it. Tap Calibrate again to stop
$('cal').onclick=()=>{calAim=!calAim; spot=calAim?[BED/2,BED/2]:null; note=''; paint()};
const probe=document.createElement('canvas').getContext('2d');
function onMetal([x,y],r=8){
  if(!M) return false; const path=p=>{const q=new Path2D(); p.forEach(([a,b],i)=>i?q.lineTo(a,b):q.moveTo(a,b)); q.closePath(); return q}, sheet=path(M.stock), gone=[...M.cuts,...M.keep].map(path);
  return [[0,0],...[0,1,2,3,4,5,6,7].map(i=>[r*Math.cos(i*Math.PI/4),r*Math.sin(i*Math.PI/4)])].every(([a,b])=>probe.isPointInPath(sheet,x+a,y+b)&&!gone.some(p=>probe.isPointInPath(p,x+a,y+b)));
}
async function calibrateAt(at){
  if(!onMetal(at)){paint(); return tell('That\'s too close to a hole or an edge. Tap solid metal')}
  calAim=false; calFailed=false; const r=await go('Calibrating',{do:'calibrate',at}); spot=null; if(r) tell('The height sensor is calibrated'); else{calFailed=true; paint()}
}
$('snap').onclick=async()=>{
  const r=await go('Taking a photo',{do:'snapshot'}); if(!r) return; doing='Straightening the photo'; paint();
  try{const shots=[]; for(let i=0;i<r.count;i++){const a=await fetch(`/machine.jpg?key=${r.key}&n=${i}`,{headers:{'X-Token':TOKEN}}); if(!a.ok) throw Error('The photo didn\'t arrive'); shots.push(await pixels(await a.blob()))} await new Promise(q=>setTimeout(q,30)); photo=straighten(shots,r.calib,1.5); tell('New photo of the bed',3000)}catch(e){tell(e.message)} doing=''; look();
};
$('load').onclick=()=>go('Loading',{do:'load',no:N.job_sent.no});
$('press').onclick=async()=>{try{await ask('/phone/do',{do:'press',emulated:true})}catch(e){tell(e.message)} look()};          // only there on Emulated. Homing waits for it too
$('home').onclick=async()=>{const r=await go('Homing',{do:'home'}); if(r) tell('The head is home')};
$('park').onclick=async()=>{const r=await go('Parking the head',{do:'park'}); if(r) tell('The head is parked at the back',3000)};
$('pause').onclick=()=>go('Pausing',{do:'pause'});
const halt=async()=>{                                // never waits for whatever else is going on
  const cancel=busy(); $('stop').classList.add('going'); try{await ask('/phone/do',{do:cancel?'cancel':'halt',emulated:!!N?.emulated}); if(!cancel) tell('It stops after the part of the move it\'s on',5000)}catch(e){tell('NOT stopped. Use the machine. '+e.message,20000)} $('stop').classList.remove('going'); look();
};
$('stop').onclick=$('stop2').onclick=halt;

// ------------------------------------------------ the bed
function size(){const r=map.getBoundingClientRect(), d=devicePixelRatio||1; if(map.width!==Math.round(r.width*d)||map.height!==Math.round(r.height*d)){map.width=Math.round(r.width*d); map.height=Math.round(r.height*d)} const s=Math.min(r.width,r.height)/BED; return {w:r.width,h:r.height,d,s:s*view.k,x:(r.width-BED*s*view.k)/2+view.x,y:(r.height-BED*s*view.k)/2+view.y}}
const mm=(e,v=size())=>{const r=map.getBoundingClientRect(); return [(e.clientX-r.left-v.x)/v.s,(e.clientY-r.top-v.y)/v.s]};
function draw(){
  const v=size(), px=1/v.s; if(!v.w) return; ctx.setTransform(1,0,0,1,0,0); ctx.fillStyle='#0b0c0d'; ctx.fillRect(0,0,map.width,map.height); ctx.setTransform(v.d*v.s,0,0,v.d*v.s,v.d*v.x,v.d*v.y);
  ctx.fillStyle='#1c1e20'; ctx.fillRect(0,0,BED,BED); if(photo){ctx.globalAlpha=.75; ctx.drawImage(photo,0,0,BED,BED); ctx.globalAlpha=1}
  const ring=(p,shut=true)=>{ctx.beginPath(); p.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y)); if(shut) ctx.closePath()};
  if(M){ctx.lineWidth=1.5*px; ctx.strokeStyle='#8fb4ff'; ring(M.stock); ctx.stroke(); ctx.fillStyle='#000a'; ctx.strokeStyle='#888'; for(const c of M.cuts){ring(c); ctx.fill(); ctx.stroke()} ctx.fillStyle=ctx.strokeStyle='#ff3b30'; ctx.globalAlpha=.3; for(const c of M.keep){ring(c); ctx.fill(); ctx.stroke()} ctx.globalAlpha=1;
    const at=N?.state==='cutting'?N.job.at||0:0; let t=0; for(const m of M.moves){const end=t+m[1], done=at>=end; t=end; const p=[]; for(let i=2;i<m.length;i+=2) p.push([m[i],m[i+1]]); if(m[0]==='rapid') continue; ctx.strokeStyle='#000'; ctx.lineWidth=4*px; ring(p,false); ctx.stroke(); ctx.strokeStyle=done?'#74d08f':'#ff9a4d'; ctx.lineWidth=2*px; ctx.stroke()}}
  const plus=([x,y],r,c)=>{for(const [w,k] of [[5,'#000'],[2.5,c]]){ctx.strokeStyle=k; ctx.lineWidth=w*px; ctx.beginPath(); ctx.moveTo(x-r*px,y); ctx.lineTo(x+r*px,y); ctx.moveTo(x,y-r*px); ctx.lineTo(x,y+r*px); ctx.stroke()}};
  const n=N?.now||{}; bedMarks(ctx,px,{cal:n.calibrated!==false&&N?.cal_at,head:N?.connected&&!HIDEHEAD.includes(N.state)&&n.head&&[n.head.x,n.head.y]});
  if(spot) plus(spot,20,calAim&&!onMetal(spot)?'#ff3b30':'#39ff14');
}
// Touch and hold picks a spot, and the finger can then slide to adjust it. Two fingers zoom, one moves the picture, a double tap puts it back.
const fingers=new Map(); let press=null, picking=false, pinch=null, tapped=0, moved=false;
const keepIn=()=>{const r=map.getBoundingClientRect(), side=Math.min(r.width,r.height)*view.k; for(const [a,b] of [['x',r.width],['y',r.height]]){const m=Math.max(0,(side-b)/2)+(view.k>1?40:0); view[a]=view.k===1?0:Math.min(m,Math.max(-m,view[a]))}};
const lift=e=>{const p=mm(e); return [p[0],p[1]-(e.pointerType==='touch'?45/size().s:0)].map(v=>Math.min(BED,Math.max(0,v)))};       // above the finger, so it can be seen
const under=e=>mm(e).map(v=>Math.min(BED,Math.max(0,v)));
map.oncontextmenu=e=>e.preventDefault(); map.addEventListener('touchend',e=>e.preventDefault(),{passive:false});      // or lifting the finger also clicks what has come up under it
map.onpointerdown=e=>{
  try{map.setPointerCapture(e.pointerId)}catch{} fingers.set(e.pointerId,[e.clientX,e.clientY]); clearTimeout(press); moved=false;
  if(fingers.size===2){picking=false; if(!calAim) spot=null; const [a,b]=[...fingers.values()]; pinch={d:Math.hypot(a[0]-b[0],a[1]-b[1]),k:view.k}; moved=true; draw()}
  else if(calAim&&fingers.size===1){picking=true; spot=under(e); draw()}
  else if(fingers.size===1&&!why()) press=setTimeout(()=>{picking=true; spot=lift(e); draw()},450);
};
map.onpointermove=e=>{
  const was=fingers.get(e.pointerId); if(!was) return; const dx=e.clientX-was[0], dy=e.clientY-was[1];
  if(picking){spot=calAim?under(e):lift(e); return draw()}
  if(fingers.size===1&&!moved){if(Math.hypot(dx,dy)<10) return; moved=true; clearTimeout(press)}
  const mid=()=>{const f=[...fingers.values()], r=map.getBoundingClientRect(); return [f.reduce((s,p)=>s+p[0],0)/f.length-r.left-r.width/2,f.reduce((s,p)=>s+p[1],0)/f.length-r.top-r.height/2]}, m0=mid(), k0=view.k; fingers.set(e.pointerId,[e.clientX,e.clientY]); const m1=mid();
  if(pinch&&fingers.size===2){const [a,b]=[...fingers.values()]; view.k=Math.min(10,Math.max(1,pinch.k*Math.hypot(a[0]-b[0],a[1]-b[1])/pinch.d))}
  view.x=m1[0]-(m0[0]-view.x)*view.k/k0; view.y=m1[1]-(m0[1]-view.y)*view.k/k0; keepIn(); draw();
};
const up=e=>{
  if(!fingers.delete(e.pointerId)) return; clearTimeout(press); if(fingers.size<2) pinch=null;
  if(picking){picking=false; if(e.type==='pointercancel'||!spot){spot=null; return draw()} const at=spot.map(v=>+v.toFixed(1)); spot=at; draw(); if(calAim) return calibrateAt(at); return hold(`X ${at[0]}   Y ${at[1]}`,'The head goes up before it moves. Keep clear.',['Move to here',async()=>{if(await go('Moving the head',{do:'to',at})) tell('The head is there',3000)},'go'])}

  if(!moved&&!fingers.size&&e.type==='pointerup'){if(Date.now()-tapped<350){view={k:1,x:0,y:0}; draw()} tapped=Date.now()}
};
map.onpointerup=map.onpointercancel=up; addEventListener('resize',()=>{keepIn(); draw()});
paint(); look();
