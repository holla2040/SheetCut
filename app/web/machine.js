'use strict';
// The real cutter's panel, its photos, and the sheets. Only the button on the machine starts a cut; nothing here can.

// ------------------------------------------------ photos: straightened to bed mm with the cutter's own calibration
async function pixels(blob){const b=await createImageBitmap(blob), c=el('canvas',{width:b.width,height:b.height}), g=c.getContext('2d',{willReadFrequently:true}); g.drawImage(b,0,0); return {w:b.width,h:b.height,d:g.getImageData(0,0,b.width,b.height).data}}
function toPhoto(c,u,v){                             // straightened pixel -> raw photo pixel, as in tools/metalfab_overlay.py
  const d=c.h31*u+c.h32*v+c.h33, x=((c.h11*u+c.h12*v+c.h13)/d-c.cx)/c.fx, y=((c.h21*u+c.h22*v+c.h23)/d-c.cy)/c.fy, r=x*x+y*y, k=(1+r*(c.k1+r*(c.k2+r*c.k3)))/(1+r*(c.k4+r*(c.k5+r*c.k6)));
  return [(x*k+2*c.p1*x*y+c.p2*(r+2*x*x))*c.fx+c.cx,(y*k+c.p1*(r+2*y*y)+2*c.p2*x*y)*c.fy+c.cy];
}
function straighten(imgs,c,step=1){                  // several photos of the same thing under different lights become one: glare in one is filled from the others
  if(imgs.some(p=>p.w!==c.image_width||p.h!==c.image_height)) throw Error('the photo isn\'t the size the calibration was made for'); const w=Math.floor(c.work_w/step), h=Math.floor(c.work_h/step), out=new ImageData(w,h), o=out.data, W=imgs[0].w, H=imgs[0].h;
  for(let j=0;j<h;j++) for(let i=0;i<w;i++){const [x,y]=toPhoto(c,i*step,j*step), q=4*(j*w+i); o[q+3]=255; if(!(x>=0&&x<W-1&&y>=0&&y<H-1)) continue; const a=x|0, b=y|0, fx=x-a, fy=y-b, p=4*(b*W+a), A=(1-fx)*(1-fy), B=fx*(1-fy), C=(1-fx)*fy, D=fx*fy; let sum=0, s0=0, s1=0, s2=0;
    for(const {d} of imgs){const v=k=>A*d[p+k]+B*d[p+4+k]+C*d[p+4*W+k]+D*d[p+4*W+4+k], r=v(0), g=v(1), e=v(2), t=imgs.length>1?Math.max(.02,(255-Math.max(r,g,e))/255):1; sum+=t; s0+=t*r; s1+=t*g; s2+=t*e} o[q]=s0/sum; o[q+1]=s1/sum; o[q+2]=s2/sum}
  const v=el('canvas',{width:w,height:h}); v.getContext('2d').putImageData(out,0,0); return v;
}
async function photos(r){const out=[]; for(let i=0;i<r.count;i++){const a=await fetch(`/machine.jpg?key=${r.key}&n=${i}`,{headers:{'X-Token':TOKEN}}); if(!a.ok) throw Error('the photo didn\'t arrive'); out.push(await pixels(await a.blob()))} return out}
const base64=c=>new Promise(done=>c.toBlob(b=>{const f=new FileReader(); f.onload=()=>done(f.result.split(',')[1]); f.readAsDataURL(b)},'image/jpeg',.92));

// ------------------------------------------------ the cutter's panel
let M=null, liveCam='', overlay=null, stepMm=5, looking=false, panelKey='', seeing, taking=false;
const BUSYSTATES=['checking','loading','ready','cutting','cancelling','reconnecting'], CSTATE={...{idle:'Resting',checking:'Checking the cutter',loading:'Sending the job',ready:'Loaded. Press the button on the machine to cut',cutting:'Cutting. Stay with the machine',cancelling:'Cancelling',cancelled:'Cancelled',finished:'Finished',stopped:'Stopped at the machine',failed:'Not cut',reconnecting:'Connection lost; trying again'}};
const drive=(d,more={})=>call('/machine',{do:d,...more});
const firstLayer=()=>doc.layers.find(l=>l.role==='cut'&&l.on&&doc.shapes.some(s=>s.layer===l.id));
function canLoad(){return !!(!lesson&&made&&M?.connected&&M.resting&&!M.busy&&!BUSYSTATES.includes(M.state)&&M.now.lid!=='open'&&!M.now.alarm)}
async function loadCutter(){                         // the program checks the air, the lid, alarms and xTool Studio itself
  if(!canLoad()) return; const h=handOf(firstLayer())||{}, now=doc, more={}; if(!M.firmware_ok){const r=await ask('Load anyway?',`The cutter's software is ${M.now.firmware}. SheetCut was only tried on ${M.firmware}.`,[],[['Load','ok'],['Cancel','']]); if(!r||now!==doc||!canLoad()) return; more.other_firmware=true}
  try{const r=await drive('load',{...job(),name:jobName||'Untitled',psi:h.psi,set:{focus:h.focus,psi:h.psi,nozzle:h.nozzle},...more}); liveCam=''; overlay=null; say('',`Sending. Focus ${h.focus}, air ${h.psi} PSI, nozzle ${nozzleName(h.nozzle)}.`); sawMachine(r)}catch(e){oops(e)}
}
async function jog(more){try{say('',more.home?'Press the blue button on the machine to home.':'Moving the head…'); const r=await drive('move',more); M.now.head=r.head; say('ok',`The head is at X ${r.head.x}, Y ${r.head.y}.`); machinePanel()}catch(e){oops(e)}}
let homing=false;                                    // waiting for the button on the machine, or on the way home
async function homeHead(){                          // ■ calls it off, as long as the button hasn't been pressed
  if(homing) return; homing=true; setLive(''); await jog({home:true}); homing=false; machinePanel();
}
const setLive=cam=>{if(cam!=='deep') awaited=null; liveCam=cam; overlay=null; draw(); machinePanel(); lookOn()};
// Aiming the close-up: a rectangle the size of its picture follows the mouse, and a click sends the head there.
const NEAR={x:5,y:-95,w:160,h:132};                  // the picture, from the head
let aiming=null, awaited=null;                       // aiming: {head:[x,y]}, null when not aiming. awaited: the clicked rectangle, shown empty until its picture arrives
const aimRect=()=>aiming?.head&&[aiming.head[0]+NEAR.x,aiming.head[1]+NEAR.y,NEAR.w,NEAR.h];
function aim(on){aiming=on?{}:null; $('hint').classList.toggle('aim',on); hint(on?'Click where you want the close-up. The head goes there. Esc: don\'t.':undefined); canvas.style.cursor=on?'crosshair':tool===TOOLS.select||tool===TOOLS.node?'default':'crosshair'; camButtons(); draw()}
const aimAt=e=>{const p=mm(e), c=(v,d)=>Math.min(BED,Math.max(0,v-d)); aiming.head=[c(p[0],NEAR.x+NEAR.w/2),c(p[1],NEAR.y+NEAR.h/2)]};
addEventListener('pointermove',e=>{if(aiming&&e.target===canvas&&!panning){aimAt(e); draw()}},true);
addEventListener('pointerdown',async e=>{
  if(!aiming||e.target!==canvas||e.button||space) return; e.stopImmediatePropagation(); e.preventDefault(); aimAt(e); const to=aiming.head.map(v=>R(v,2)); awaited=aimRect(); aim(false); liveCam=''; overlay=null; taking=true; camButtons();
  try{say('','Moving the head for the close-up…'); const r=await drive('move',{to}); M.now.head=r.head; taking=false; say('ok',`Close-up at X ${R(r.head.x,1)}, Y ${R(r.head.y,1)}.`); setLive('deep')}catch(e){taking=false; awaited=null; oops(e); camButtons(); draw()}
},true);
addEventListener('keydown',e=>{if(aiming&&e.key==='Escape'){e.stopImmediatePropagation(); e.preventDefault(); aim(false)}},true);
function closeUp(){if(liveCam==='deep') return setLive(''); if(aiming){aim(false); return setLive('deep')} if(player) endPreview(); aim(true)}
const CAMS=[['park','Park at the back and take a bed snapshot','M4 4h16v16H4zM9.5 17V7.5h3.5a2.75 2.75 0 0 1 0 5.5H9.5'],['','New bed snapshot','M4 8h3l2-3h6l2 3h3v11H4zM12 10a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z'],['main','Live view of the whole bed','M3 7h12v10H3zM15 11l6-3v8l-6-3z'],['deep','Live close-up','M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.5 15.5L21 21M7.5 8.5h4v4h-4zM11.5 10l2-1v3l-2-1']];
function camButtons(){                               // on the toolbar, next to Snap
  const box=$('cams'); if(!box.children.length) box.append(...CAMS.map(([cam,name,d])=>{const b=el('button',{className:'icon',innerHTML:`<svg viewBox="0 0 24 24"><path d="${d}"/></svg>`,onclick:()=>{if(!M?.connected)return say('bad','Connect to the cutter first, at the bottom right.'); if(cam==='deep') return closeUp(); if(aiming) aim(false); if(cam==='park') return newSnapshot(true); cam?setLive(liveCam===cam?'':cam):newSnapshot()}}); b.setAttribute('aria-label',name); return b}));
  const busy=BUSYSTATES.includes(M?.state), why=S&&!S.here?'Only on the computer SheetCut runs on':busy?'Not while a job is on the cutter':''; CAMS.forEach(([cam,name],i)=>{const b=box.children[i], on=!!cam&&liveCam===cam||cam==='deep'&&!!aiming; b.disabled=!!why||(!cam||cam==='park')&&taking; b.title=name+(why?`. ${why}`:cam==='deep'&&aiming?'. Click again to look where the head is now':cam==='deep'&&!on?'. Click, then click the spot to look at':on?'. Click to stop':''); if(cam&&cam!=='park') b.setAttribute('aria-pressed',on)});
}
let address='', joining=false;                      // what's in the address box
async function joinCutter(){                        // the button on the title line. There's no way to disconnect: nothing needs it
  if(joining||!M||M.connected) return; joining=true; machinePanel();
  try{say('','Connecting…'); const r=await drive('connect',{ip:address||M.ip}); joining=false; sawMachine(r); say('ok',M.pretend?'Connected to the practice cutter.':'Connected to the cutter.')}catch(e){oops(e)} joining=false; machinePanel();
}
$('mConn').onclick=joinCutter;
let practising=false;                               // one panel, for either the real cutter or the practice one
for(const [id,on] of [['mReal',false],['mPractice',true]]) $(id).onclick=()=>{practising=on; machinePanel()};
function machinePanel(force=false){
  camButtons();
  const box=$('machine'); $('mConn').hidden=!S?.here; if(!S?.here){box.replaceChildren(el('p',{className:'note',textContent:'The real cutter can only be used from the computer SheetCut runs on, because there is no login. Open it there at http://localhost.'})); return} if(!M) return;
  const busy=BUSYSTATES.includes(M.state), key=JSON.stringify([M.connected,busy]), con=$('mConn'); if(busy) practising=false;
  $('pMachine').classList.toggle('practice',practising); $('mReal').setAttribute('aria-pressed',!practising); $('mPractice').setAttribute('aria-pressed',practising); $('mPractice').disabled=busy; con.textContent=practising?'Nothing real is cut':joining?'Connecting…':M.connected?'Connected':'Connect'; con.className=practising?'plain':M.connected?'plain on':'main'; con.disabled=practising||M.connected||joining; con.title=practising||M.connected?'':'Connect to the cutter';
  $('mDoing').textContent=!practising&&M.connected&&/^(moving|homing)/i.test(M.busy)?'Moving…':'';      // only while the head moves. Up here, so the panel doesn't change height
  if(force||key!==panelKey){panelKey=key; const b=(t,f,o={})=>el('button',{textContent:t,onclick:f,...o});
    if(!M.connected){address=M.ip; box.replaceChildren(el('div',{className:'fields'},field('Address',M.ip,v=>address=v.trim(),{text:true,live:true,id:'mIp',title:'As shown in xTool Studio. 127.0.0.1 is the practice cutter, to try this panel.'})),el('ul',{id:'mLog',className:'log'})); $('mIp').onkeydown=e=>{if(e.key==='Enter'){address=e.target.value.trim(); joinCutter()}}}
    else{const k=(t,name,f)=>b(t,f,{'aria-label':name,title:name}), go=(axis,s)=>()=>jog({axis,mm:s*stepMm});
      box.replaceChildren(el('p',{className:'state',id:'mState'}),el('dl',{id:'mNow'}),el('div',{id:'mPlay'},b('▶',loadCutter,{id:'mLoad',className:'main','aria-label':'Load',title:'Sends the job. The cut starts when you press the button on the machine.'}),
          b('⏸',()=>{},{id:'mPause',disabled:true,'aria-label':'Pause',title:'Pausing from the PC isn\'t built yet. Use the button on the machine.'}),b('■',async()=>{try{if(homing) return void await drive('move',{home:'cancel'}); sawMachine(await drive('cancel'))}catch(e){oops(e)}},{id:'mCancel',disabled:!busy,'aria-label':'Cancel',title:'Cancels the job over the network. This is not an emergency stop.'})),
        ...(busy?[el('progress',{id:'mBar',max:1,value:0}),el('p',{className:'note',textContent:'■ is not an emergency stop.'})]:[
        el('div',{id:'jog'},el('div',{id:'keys'},k('P','Park at the back and take a bed snapshot',()=>newSnapshot(true)),k('▲','Back',go('y',-1)),k('H','Home, once you press the blue button on the machine',homeHead),k('◀','Left',go('x',-1)),k('▼','Front',go('y',1)),k('▶','Right',go('x',1))),
          el('div',{className:'side'},el('select',{'aria-label':'Each step',onchange:e=>stepMm=+e.target.value},...[1,5,10,50].map(v=>el('option',{value:v,textContent:v+' mm',selected:v===stepMm})))))]),
      el('ul',{id:'mLog',className:'log'}))}}
  if($('mState')){$('mState').textContent=(M.pretend?'Practice: ':'')+(busy||M.state!=='idle'?CSTATE[M.state]:M.resting||M.busy?(M.pretend?'Resting':''):'Busy with another job');
    const n=M.now, want=handOf(firstLayer())?.psi, off=n.psi!=null&&want&&Math.abs(n.psi-want)>5; $('mNow').replaceChildren(...[['Air',n.psi==null?'reading…':`${Math.round(n.psi)} PSI`,off,off?`This job wants ${want} PSI`:''],['Lid',{open:'Open',closed:'Closed'}[n.lid]||'Unknown',n.lid==='open'],...(n.head?[['Head',`X ${R(n.head.x,1)}  Y ${R(n.head.y,1)}`]]:[]),...(n.alarm?[['Alarm',n.alarm,true,'',true]]:[]),...(M.job.at!=null?[['Time',`${clock(M.job.at)} of about ${clock(M.job.seconds)}`,false,'',true]]:[])].map(([a,t,bad,title='',wide])=>el('div',{title,className:wide?'wide':''},el('dt',{textContent:a}),el('dd',{textContent:t,className:bad?'bad':''}))))}
  if($('mBar')) $('mBar').value=M.job.at&&M.job.seconds?Math.min(1,M.job.at/M.job.seconds):0; if($('mLoad')) $('mLoad').disabled=!canLoad(); if($('mCancel')) $('mCancel').disabled=!busy&&!homing; if($('mLog')) $('mLog').replaceChildren(...M.log.slice(-1).filter(l=>!/^Connected/.test(l.text)).map(l=>el('li',{textContent:`${l.t}  ${l.text}`})));
}
async function backToCutter(r){                      // when the page opens: connect to the last cutter used
  await sawMachine(r); if(r.connected||!r.ip||!S?.here||joining) return; await joinCutter();
}
async function sawMachine(r){
  const was=M; M=r; machinePanel(); if(was&&BUSYSTATES.includes(was.state)&&!BUSYSTATES.includes(r.state)&&!r.pretend&&['finished','stopped','cancelled','failed'].includes(r.state)){const n=S.history.length; await freshBed(await call('/state')); if(S.history.length>n) say('ok','The cut is written down on this sheet.',['Say how it came out under Sheet > Cuts on this sheet.'])}
  if(was&&was.no===r.no&&was.state!==r.state&&r.state==='failed') say('bad',r.log[r.log.length-1]?.text||'The job wasn\'t cut.');
  clearTimeout(seeing); if(r.connected) seeing=setTimeout(async()=>{try{sawMachine(await call('/machine'))}catch(e){oops(e)}},BUSYSTATES.includes(r.state)?400:1500);
}
async function lookOn(){                             // the live view is one still after another
  if(looking) return; looking=true; let bad=0; while(liveCam&&M?.connected&&bad<4){const cam=liveCam; if(BUSYSTATES.includes(M.state)) break; if(taking||M.busy&&M.busy!=='Looking'){await new Promise(r=>setTimeout(r,300)); continue} try{const r=await drive('look',{cam}), v=straighten(await photos(r),r.calib,cam==='main'?2:2); if(liveCam!==cam) continue; overlay=cam==='main'?{c:v,x:0,y:0,w:BED,h:BED}:{c:v,x:r.head.x+NEAR.x,y:r.head.y+NEAR.y,w:NEAR.w,h:NEAR.h}; awaited=null; bad=0; draw()}catch(e){if(++bad>3) oops(e); await new Promise(r=>setTimeout(r,500))}}
  looking=false; if(bad>3) liveCam=''; if(!liveCam&&!taking) awaited=null; if(!liveCam||BUSYSTATES.includes(M?.state)) overlay=null; machinePanel(true); draw();
}
async function newSnapshot(park=false){              // Park takes one too, without asking
  if(!M?.connected) return say('bad','Connect to the cutter first, at the bottom right.'); if(taking) return; if(park&&liveCam) setLive(''); const r=park?{p:true}:await ask('New bed snapshot','Raises the head, moves it to the back so the arm is out of the way, and takes two photos. The lid has to be closed.',[{id:'p',label:'Move the head to the back first',type:'tick',value:true}],[['Take it','ok'],['Cancel','']]); if(!r) return;
  taking=true; camButtons(); try{say('',park?'Parking, then taking a bed snapshot…':'Taking a bed snapshot…'); const s=await drive('snapshot',{park:r.p}); say('','Straightening it…'); await new Promise(q=>setTimeout(q,30)); const c=straighten(await photos(s),s.calib); await freshBed(await call('/sheet',{do:'photo',jpeg:await base64(c)})); show.photo=true; menuState(); draw(); sawMachine(await call('/machine')); say('ok','That\'s the new bed snapshot.',['If the sheet has moved since the old cuts were made, use Sheet > Line up the sheet.','It\'s only good to a few mm, so don\'t place parts by eye right up to an edge.'])}catch(e){oops(e)} taking=false; camButtons();
}

// ------------------------------------------------ sheets
function loadPhoto(){if(!S.photo){photo.removeAttribute('src'); draw(); return} return fetch('/bed.jpg',{headers:{'X-Token':TOKEN}}).then(r=>r.ok?r.blob():null).then(b=>{if(b?.size) photo.src=URL.createObjectURL(b)}).catch(()=>{})}
async function freshBed(r){const old=JSON.stringify([S.taken,S.sheet.id]); for(const k of ['sheet','cuts','taken','stock','stock_note','photo','trouble','history']) S[k]=r[k]; if(old!==JSON.stringify([S.taken,S.sheet.id])) await loadPhoto(); panels(); check(); draw()}
const stockShape=()=>pathShape([G.line(S.stock,true)],{layer:'stock',name:S.sheet.name});
function ownStock(){                                 // is this drawing's sheet outline the same as the sheet's?
  const p=doc.shapes.filter(s=>layerOf(s).role==='stock').flatMap(s=>geoOf(s).paths.map(q=>G.mapPath(q,s.m))); return p.length!==1||p[0].n.length!==S.stock.length||p[0].n.some((q,i)=>Math.hypot(q[0]-S.stock[i][0],q[1]-S.stock[i][1])>.02)||p[0].n.some((q,i)=>!G.straight(q,p[0].n[(i+1)%p[0].n.length]));
}
function useSheet(){if(!ownStock()) return; const l=sheet(); if(!l) return; commit({layers:doc.layers.map(x=>x===l?{...x,lock:true}:x),shapes:[stockShape(),...doc.shapes.filter(s=>layerOf(s).role!=='stock')]})}
async function sheetDo(q){const r=await call('/sheet',q); await freshBed(r); useSheet(); return r}
async function outlineDone(){                         // after Adjust sheet outline
  if(!ownStock()) return; const s=doc.shapes.filter(s=>layerOf(s).role==='stock'); if(s.length!==1||geoOf(s[0]).paths.length!==1) return; const r=await ask('Keep this outline?',`The sheet "${S.sheet.name}" can have this outline from now on, or only this drawing.`,[],[['Keep it for the sheet','y'],['Only this drawing','n']]); if(r?.button!=='y') return;
  try{const pts=G.flat(G.mapPath(geoOf(s[0]).paths[0],s[0].m),.05).map(p=>[p[0],p[1]]); await sheetDo({do:'outline',stock:pts}); say('ok','The sheet has a new outline.')}catch(e){oops(e)}
}
async function newSheet(){
  const r=await ask('New sheet','Starts an empty map. The sheet on the bed now is kept, so you can switch back.',[{id:'n',label:'Name, such as 16 ga half sheet',type:'text',wide:true},{id:'x',label:'Its left edge, X',value:0},{id:'y',label:'Its back edge, Y',value:0},{id:'w',label:'Width, mm',value:610},{id:'h',label:'Depth, mm',value:610}],[['Start it','ok'],['Cancel','']]); if(!r) return; if(!r.n.trim()||!(r.w>0&&r.h>0)||!isFinite(r.x+r.y)) return say('bad','Give the sheet a name and a size.');
  try{await sheetDo({do:'new',name:r.n,stock:[[r.x,r.y],[r.x+r.w,r.y],[r.x+r.w,r.y+r.h],[r.x,r.y+r.h]]}); practiceCuts=[]; say('ok',`"${S.sheet.name}" is on the bed now.`,['Take a new bed snapshot to see it.'])}catch(e){oops(e)}
}
async function switchSheet(){
  try{const l=(await call('/sheet',{do:'list'})).sheets.filter(s=>!s.now&&!s.bad); if(!l.length) return say('','There is only this one sheet. Sheet > New sheet starts another.'); const r=await ask('Switch sheet',`"${S.sheet.name}" is on the bed now, and is kept.`,[{id:'s',label:'Put on the bed',type:'select',wide:true,value:l[0].id,options:l.map(s=>[`${s.name} (${s.cuts} cuts)`,s.id])}],[['Switch','ok'],['Cancel','']]); if(!r) return;
    await sheetDo({do:'switch',id:r.s}); practiceCuts=[]; say('ok',`"${S.sheet.name}" is on the bed map now.`,['It\'s drawn where it was when you last used it. If it isn\'t in exactly that place, use Sheet > Line up the sheet.'])}catch(e){oops(e)}
}
async function sheetCuts(){
  const l=S.history.filter(c=>!c.found).reverse(); if(!l.length) return say('','Nothing has been cut from this sheet yet.'); const a=await ask('Cuts on this sheet',`"${S.sheet.name}"`,[{id:'c',label:'Cut',type:'select',wide:true,value:l[0].id,options:l.map(c=>[`${c.when?c.when+'  ':''}${c.name}${c.verdict?': '+c.verdict:''}${c.off?' (not on the map)':''}`,c.id])}],[['Open','ok'],['Close','']]); if(!a) return; const c=l.find(x=>x.id===a.c), facts=[c.result&&{finished:'Finished',stopped:'Stopped partway, but all of it is on the map',cancelled:'Cancelled partway, but all of it is on the map',unknown:'The connection was lost, so how it ended isn\'t known'}[c.result],c.seconds&&clock(c.seconds),c.set?.focus!=null&&`focus ${c.set.focus}`,c.psi&&`air ${Math.round(c.psi[0])} to ${Math.round(c.psi[1])} PSI`,...(c.layers||[]).map(x=>`${x.material||x.name}: ${x.speed} mm/s, ${x.power}%, height ${x.height}, kerf ${x.kerf}`)].filter(Boolean);
  const r=await ask(c.name,facts.join('. ')||'Entered by hand, with no settings kept.',[{id:'v',label:'How it came out',type:'select',value:c.verdict||'',options:[['not said',''],['clean','clean'],['ridge','ridge'],['dross','dross'],['not cut through','not cut through']]},{id:'n',label:'Note',type:'text',value:c.note||'',wide:true},{id:'m',label:'Show it on the map, as metal that\'s gone',type:'tick',value:!c.off}],[['Keep','ok'],['Cancel','']]); if(!r) return;
  try{await sheetDo({do:'cut',id:c.id,verdict:r.v,note:r.n,off:!r.m}); say('ok','Kept.')}catch(e){oops(e)}
}
const LINEUP={id:'lineup',name:'Line up the sheet',hint:'',p:[],
  steps:['Click a corner or hole on the map that you can also find on the real sheet.','Now click where it really is.','Click a second spot on the map, far from the first.','Now click where that one really is.'],
  tell(){hint(this.steps[this.p.length])},
  start(){this.p=[]; setTimeout(()=>this.tell())},
  old(p){const extra=[]; for(const c of S.cuts) for(const q of (c.gone??=solids(c))) if(p[0]>q.b[0]-9&&p[0]<q.b[2]+9&&p[1]>q.b[1]-9&&p[1]<q.b[3]+9) extra.push(...q.p,[(q.b[0]+q.b[2])/2,(q.b[1]+q.b[3])/2]); return snapTo(p,undefined,extra)},
  down(p,e){const q=this.p.length%2||e.altKey?p:this.old(p); guides=[]; this.put(q)},
  put(q){this.p.push([q[0],q[1]]); draw(); shapePanel(); if(this.p.length<4) return this.tell(); this.done()},
  async done(){const [a,b,c,d]=this.p; useTool('select'); const r=await ask('Line up the sheet','Moves the sheet\'s outline and all its old cuts on the map to match. Your drawing stays where it is.',[],[['Move the map','y'],['Cancel','']]); if(r?.button!=='y') return; try{const r=await sheetDo({do:'align',pairs:[[...a,...b],[...c,...d]]}); say(r.off>1?'bad':'ok',`Moved the map, turned by ${r.turn}°. The two spots agree to within ${r.off} mm.`,r.off>1?['That\'s a lot. Metal doesn\'t stretch, so one of the spots may be a little off. You can line it up again.']:[])}catch(e){oops(e)}},
  move(p,e){this.at=this.p.length%2||e.altKey?p:this.old(p); draw()}, up(){guides=[]}, cancel(){if(this.p.length){this.p.pop(); this.tell(); draw(); shapePanel(); return true}}, stop(){guides=[]},
  panel(){return [el('p',{className:'note',textContent:this.steps[this.p.length]||''}),...(this.p.length%2&&M?.now?.head?[el('button',{textContent:'It\'s under the red dot now',title:'Uses the head\'s position. Jog the head until the red pointer sits on the spot.',onclick:async()=>{try{M=await call('/machine'); this.put([M.now.head.x,M.now.head.y])}catch(e){oops(e)}}})]:[])]},
  draw(px){const p=this.at&&this.p.length%2?[...this.p,this.at]:this.p; for(let i=0;i<p.length;i+=2){dot(...p[i],px,'#39d0ff',5,false); if(p[i+1]){ctx.strokeStyle='#ffd23d'; ctx.lineWidth=1.5*px; ctx.beginPath(); ctx.moveTo(...p[i]); ctx.lineTo(...p[i+1]); ctx.stroke(); dot(...p[i+1],px,'#ffd23d',5,false)}}}};
function lineUp(){TOOLS.lineup=LINEUP; useTool('lineup'); panels()}

// ------------------------------------------------ finding the sheet and its holes in the bed snapshot
function boxMean(a,w,h,r){                          // average over a square, by running sums
  const t=new Float32Array(w*h), o=new Float32Array(w*h), k=2*r+1; for(let y=0;y<h;y++){let s=0; const q=y*w; for(let x=-r;x<=r;x++) s+=a[q+Math.min(w-1,Math.max(0,x))]; for(let x=0;x<w;x++){t[q+x]=s/k; s+=a[q+Math.min(w-1,x+r+1)]-a[q+Math.max(0,x-r)]}}
  for(let x=0;x<w;x++){let s=0; for(let y=-r;y<=r;y++) s+=t[Math.min(h-1,Math.max(0,y))*w+x]; for(let y=0;y<h;y++){o[y*w+x]=s/k; s+=t[Math.min(h-1,y+r+1)*w+x]-t[Math.max(0,y-r)*w+x]}} return o;
}
const grown=(m,w,h,r)=>boxMean(m,w,h,r).map(v=>v>1e-4?1:0), shrunk=(m,w,h,r)=>boxMean(m,w,h,r).map(v=>v>1-1e-4?1:0);
function findSheet(img,o){                          // {w,h,d}: RGBA. -> {sheet, holes}, lines in pixels, or null
  const {w,h,d}=img, n=w*h; let g=new Float32Array(n); for(let i=0;i<n;i++) g[i]=.299*d[4*i]+.587*d[4*i+1]+.114*d[4*i+2]; g=boxMean(g,w,h,1);
  // how bright metal is around here: the bright end of each 10 mm block and its neighbors
  const b=25, W=Math.ceil(w/b), H=Math.ceil(h/b), top=new Float32Array(W*H); for(let j=0;j<H;j++) for(let i=0;i<W;i++){const v=[]; for(let y=j*b;y<Math.min(h,j*b+b);y+=2) for(let x=i*b;x<Math.min(w,i*b+b);x+=2) v.push(g[y*w+x]); v.sort((a,c)=>a-c); top[j*W+i]=v[Math.floor(v.length*.85)]||0}
  const near2=new Float32Array(W*H); for(let j=0;j<H;j++) for(let i=0;i<W;i++){let m=0; for(let y=Math.max(0,j-2);y<=Math.min(H-1,j+2);y++) for(let x=Math.max(0,i-2);x<=Math.min(W-1,i+2);x++) m=Math.max(m,top[y*W+x]); near2[j*W+i]=m}
  let m=new Float32Array(n); for(let y=0;y<h;y++){const v=Math.min(H-1.001,Math.max(0,y/b-.5)), j=v|0, fy=v-j; for(let x=0;x<w;x++){const u=Math.min(W-1.001,Math.max(0,x/b-.5)), i=u|0, fx=u-i, q=j*W+i, L=(near2[q]*(1-fx)+near2[q+1]*fx)*(1-fy)+(near2[q+W]*(1-fx)+near2[q+W+1]*fx)*fy, k=y*w+x; m[k]=g[k]>L*o.level&&g[k]>45?1:0}}
  m=shrunk(grown(m,w,h,2),w,h,2);                   // scratches closed up
  m=grown(shrunk(m,w,h,o.slat),w,h,o.slat);         // slats, and strips no wider than them, dropped
  const id=new Int32Array(n), stack=new Int32Array(n); let best=0, score=0, count=0; for(let s=0;s<n;s++) if(m[s]&&!id[s]){count++; let k=0, sum=0; stack[k++]=s; id[s]=count; while(k){const p=stack[--k], x=p%w; sum+=g[p]; for(const q of [x?p-1:-1,x<w-1?p+1:-1,p-w,p+w]) if(q>=0&&q<n&&m[q]&&!id[q]){id[q]=count; stack[k++]=q}} if(sum>score){score=sum; best=count}}
  if(o.at){const p=Math.round(o.at[1])*w+Math.round(o.at[0]); if(id[p]) best=id[p]} if(!best) return null;
  // two pixels of nothing all round, so an edge at the picture's edge still closes
  const w2=w+4, h2=h+4, v=new Uint8Array(w2*h2).fill(255); for(let y=0;y<h;y++) for(let x=0;x<w;x++) if(id[y*w+x]===best) v[(y+2)*w2+x+2]=0; const lines=G.trace(v,w2,h2,128,1,30).map(l=>l.map(p=>[p[0]-2,p[1]-2])).sort((a,c)=>Math.abs(G.area(c))-Math.abs(G.area(a))); if(!lines.length) return null;
  return {sheet:lines[0],holes:lines.slice(1).filter(l=>Math.sqrt(Math.abs(G.area(l)))>=o.least)};
}
function fewer(p,tol){                              // a closed line with only the corners it needs
  let far=0, a=0; for(let i=1;i<p.length;i++){const d=Math.hypot(p[i][0]-p[0][0],p[i][1]-p[0][1]); if(d>far){far=d; a=i}} const run=l=>{if(l.length<3) return l; const [s,e]=[l[0],l[l.length-1]], L=Math.hypot(e[0]-s[0],e[1]-s[1])||1; let m=0,k=0; for(let i=1;i<l.length-1;i++){const d=Math.abs((l[i][0]-s[0])*(e[1]-s[1])-(l[i][1]-s[1])*(e[0]-s[0]))/L; if(d>m){m=d; k=i}} return m>tol?[...run(l.slice(0,k+1)).slice(0,-1),...run(l.slice(k))]:[s,e]};
  return [...run(p.slice(0,a+1)).slice(0,-1),...run([...p.slice(a),p[0]]).slice(0,-1)];
}
const FOUND='found';
async function findOnBed(){
  if(!photo.naturalWidth) return say('bad','There is no bed snapshot to look at.'); const w=Math.min(1525,photo.naturalWidth), k=BED/w, src=el('canvas',{width:w,height:w}), g=src.getContext('2d',{willReadFrequently:true}); g.drawImage(photo,0,0,w,w); const img={w,h:w,d:g.getImageData(0,0,w,w).data}, o={level:.6,slat:7,least:15,at:null}; let got=null;
  const cv=el('canvas',{width:w,height:w,className:'wide',style:'cursor:crosshair',title:'Click the metal if the wrong thing is marked'}), redo=()=>{got=findSheet(img,o); const q=cv.getContext('2d'); q.drawImage(src,0,0); if(!got) return; q.lineWidth=5; for(const [l,c] of [[got.sheet,'#39d0ff'],...got.holes.map(h=>[h,'#ff4d1a'])]){q.beginPath(); for(const p of l) q.lineTo(...p); q.closePath(); q.strokeStyle=c; q.stroke()}}; redo(); let wait; const later=()=>{clearTimeout(wait); wait=setTimeout(redo,150)};
  cv.onclick=e=>{const r=cv.getBoundingClientRect(); o.at=[(e.clientX-r.left)/r.width*w,(e.clientY-r.top)/r.height*w]; redo()}; const slide=(l,key,min,max,f=v=>v)=>el('label',{},l,el('input',{type:'range',min,max,value:key==='level'?o[key]*100:o[key],oninput:e=>{o[key]=f(+e.target.value); later()}}));
  const r=await ask('Find the sheet and its holes','Blue is the sheet and orange its holes. Click the metal if the wrong thing is marked. You can correct both before they count.',[{id:'m',label:'Extra margin, mm',value:2}],[['Use these','ok'],['Cancel','']],el('div',{className:'wide',style:'display:grid;gap:8px'},cv,slide('How dark a hole can be','level',30,90,v=>v/100),slide('Ignore strips narrower than','slat',2,14),slide('Ignore holes smaller than','least',5,60))); clearTimeout(wait); if(!r) return; redo(); if(!got) return say('bad','No sheet was found. Is there one on the bed, and is the arm out of the way?'); if(!(r.m>=0&&r.m<=20)) return say('bad','The margin can be 0 to 20 mm.');
  const mmOf=l=>fewer(l,1/k).map(p=>[p[0]*k,p[1]*k]), old=S.cuts.filter(c=>!S.history.find(h=>h.id===c.id)?.found).flatMap(c=>c.gone??=solids(c)); let known=0;
  // where the job that cut a hole is on the map, its exact shape is better than the photo's
  const holes=got.holes.map(mmOf).filter(h=>h.length>2).filter(h=>{const b=G.box([G.line(h,true)]), c=[b.x+b.w/2,b.y+b.h/2], a=Math.abs(G.area(h)); const hit=old.some(q=>c[0]>q.b[0]&&c[0]<q.b[2]&&c[1]>q.b[1]&&c[1]<q.b[3]&&Math.abs(Math.abs(G.area(q.p))-a)<.35*a); known+=hit; return !hit});
  try{const grow=async(ps,d)=>d?(await call('/offset',{...outgoing(ps.map(p=>pathShape([G.line(p,true)]))),d,join:'miter'})).paths:ps, out=await grow([mmOf(got.sheet)],-r.m), inn=holes.length?await grow(holes,r.m):[]; if(!out.length) return say('bad','Nothing is left of the sheet with that margin.'); const big=out.reduce((a,b)=>Math.abs(G.area(b))>Math.abs(G.area(a))?b:a);
    const mk=(p,name)=>pathShape([G.line(p,true)],{layer:FOUND,name}), layers=[...doc.layers.filter(l=>l.id!==FOUND),{id:FOUND,name:'Found in the snapshot',color:'#ffd23d',...DEFAULTS,role:'guide'}]; commit({layers,shapes:[...doc.shapes.filter(s=>s.layer!==FOUND),mk(big,'sheet'),...inn.map(p=>mk(p,'hole'))]}); active=FOUND; pick([]);
    say('ok',`Found the sheet and ${inn.length} hole(s) that aren't on the map.`,['Correct them: drag points, delete what isn\'t a hole, or draw what was missed on this layer. Then Sheet > Use what was found.',...(known?[`${known} more match cuts already on the map, so their exact shapes are used.`]:[]),'Parts of the sheet hidden by the arm are left out.'])}catch(e){oops(e)}
}
async function useFound(){
  const all=doc.shapes.filter(s=>s.layer===FOUND).flatMap(s=>geoOf(s).paths.filter(p=>p.closed).map(p=>G.flat(G.mapPath(p,s.m),.1).map(q=>[q[0],q[1]]))).sort((a,b)=>Math.abs(G.area(b))-Math.abs(G.area(a))); if(!all.length) return say('bad','Use Sheet > Find the sheet and its holes first.');
  const r=await ask('Use what was found',`The largest outline becomes the sheet "${S.sheet.name}", and the other ${all.length-1} become holes in it. Cuts already on the map stay.`,[],[['Use it','y'],['Go back','']]); if(r?.button!=='y') return;
  try{const x=await call('/sheet',{do:'found',stock:all[0],holes:all.slice(1)}); commit({layers:doc.layers.filter(l=>l.id!==FOUND),shapes:doc.shapes.filter(s=>s.layer!==FOUND)}); await freshBed(x); useSheet(); say('ok','The sheet has a new outline and holes.')}catch(e){oops(e)}
}
