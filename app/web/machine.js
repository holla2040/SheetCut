'use strict';
// The real cutter's panel, its photos, and the sheets. Only the button on the machine starts a cut; nothing here can.

// ------------------------------------------------ photos: straightened to bed mm with the cutter's own calibration
async function photos(r){const out=[]; for(let i=0;i<r.count;i++){const a=await fetch(`/machine.jpg?key=${r.key}&n=${i}`,{headers:{'X-Token':TOKEN}}); if(!a.ok) throw Error('the photo didn\'t arrive'); out.push(await pixels(await a.blob()))} return out}
const base64=c=>new Promise(done=>c.toBlob(b=>{const f=new FileReader(); f.onload=()=>done(f.result.split(',')[1]); f.readAsDataURL(b)},'image/jpeg',.92));

// ------------------------------------------------ the cutter's panel
let M=null, liveCam='', overlay=null, stepMm=5, looking=false, panelKey='', seeing, taking=false;
const BUSYSTATES=['checking','loading','ready','cutting','cancelling','reconnecting'], CSTATE={...{idle:'Resting',checking:'Checking the cutter',loading:'Sending the job',ready:'',cutting:'Cutting. Stay with the machine',cancelling:'Cancelling',cancelled:'Cancelled',finished:'Finished',stopped:'Stopped at the machine',failed:'Not cut',reconnecting:'Connection lost; trying again'}};
const drive=(d,more={})=>call('/machine',{do:d,...more});
const firstLayer=()=>doc.layers.find(l=>l.role==='cut'&&l.on&&doc.shapes.some(s=>s.layer===l.id));
const calibrated=()=>!calFailed&&!calOld()&&M?.now?.calibrated===true;      // the Calibrate button is green
// File > New means another sheet, so the calibration has to be done again, whatever the cutter says. Kept through a reload
const calOld=()=>{try{return !!localStorage.getItem('sheetcut-calibrate-again')}catch{return false}};
function calAgain(on){calFailed=false; try{on?localStorage.setItem('sheetcut-calibrate-again','1'):localStorage.removeItem('sheetcut-calibrate-again')}catch{} machinePanel()}
const airOff=()=>{const psi=M?.now?.psi, want=handOf(firstLayer())?.psi; return psi!=null&&want&&Math.abs(psi-want)>5?`Air pressure too ${psi<want?'low':'high'}: ${Math.round(psi)} PSI, this job wants ${want}`:''};
const tied=()=>!!M?.busy&&M.busy!=='Looking';          // a live view picture is short, and whatever's asked for waits for it
let sending=false;
async function lookOver(){liveCam=''; while(looking) await new Promise(r=>setTimeout(r,50))}
function canLoad(){return !!(!lesson&&made&&calibrated()&&!airOff()&&M?.connected&&M.resting&&!tied()&&!BUSYSTATES.includes(M.state)&&M.now.lid!=='open'&&M.now.drawer!=='open'&&!M.now.alarm)}
async function loadCutter(){                         // the program checks the air, the lid, alarms and xTool Studio itself
  if(sending||!canLoad()) return; const now=doc; if(looking){sending=true; say('','Waiting for the live view picture…'); await lookOver(); sending=false; setLive(''); if(now!==doc||!canLoad()) return say('bad','Not sent: something changed while the live view finished. Press ▶ again.')} const h=handOf(firstLayer())||{}, more={}; if(!M.firmware_ok){const r=await ask('Load anyway?',`The cutter's software is ${M.now.firmware}. SheetCut was only tried on ${M.firmware}.`,[],[['Load','ok'],['Cancel','']]); if(!r||now!==doc||!canLoad()) return; more.other_firmware=true}
  try{const r=await drive('load',{...job(),name:jobName||'Untitled',psi:h.psi,set:{focus:h.focus,psi:h.psi,nozzle:h.nozzle},...more}); liveCam=''; overlay=null; say('',`Sending. Focus ${h.focus}, air ${h.psi} PSI, nozzle ${nozzleName(h.nozzle)}.`); sawMachine(r)}catch(e){oops(e)}
}
async function jog(more){
  if(practising){try{say('','Moving the head…'); const r=await drive('move',{...more,emulated:true}); say('ok',`The head is at X ${r.head.x}, Y ${r.head.y}.`); seenPractice(await pretend())}catch(e){oops(e)} return}
  try{say('',more.home?'Press the blue button on the machine to home.':'Moving the head…'); const r=await drive('move',more); M.now.head=r.head; say('ok',`The head is at X ${r.head.x}, Y ${r.head.y}.`); machinePanel()}catch(e){oops(e)}}
let homing=false;                                    // waiting for the button on the machine, or on the way home
async function homeHead(){                          // ■ calls it off, as long as the button hasn't been pressed
  if(homing) return; homing=true; setLive(''); await jog({home:true}); homing=false; machinePanel();
}
const setLive=cam=>{if(cam&&practising) return say('bad',EMULATED); if(cam!=='deep') awaited=null; liveCam=cam; overlay=null; draw(); machinePanel(); lookOn()};
// Aiming the close-up: a rectangle the size of its picture follows the mouse, and a click sends the head there.
const NEAR={x:5,y:-95,w:160,h:132};                  // the picture, from the head
let aiming=null, awaited=null;                       // aiming: {head:[x,y]}, null when not aiming. awaited: the clicked rectangle, shown empty until its picture arrives
const aimRect=()=>aiming?.head&&!aiming.cal&&[aiming.head[0]+NEAR.x,aiming.head[1]+NEAR.y,NEAR.w,NEAR.h];
function aim(on,cal=false){aiming=on?{cal}:null; $('hint').classList.toggle('aim',on); hint(on&&cal?'Click a spot on solid metal, away from holes and edges. The head goes there and calibrates the height sensor. Esc: don\'t.':on?'Click where you want the close-up. The head goes there. Esc: don\'t.':undefined); canvas.style.cursor=on?'crosshair':tool===TOOLS.select||tool===TOOLS.node?'default':'crosshair'; camButtons(); draw()}
const aimAt=e=>{const p=mm(e), c=(v,d)=>Math.min(BED,Math.max(0,v-d)); aiming.head=aiming.cal?[c(p[0],0),c(p[1],0)]:[c(p[0],NEAR.x+NEAR.w/2),c(p[1],NEAR.y+NEAR.h/2)]};
addEventListener('pointermove',e=>{if(aiming&&e.target===canvas&&!panning){aimAt(e); draw()}},true);
addEventListener('pointerdown',async e=>{
  if(!aiming||e.target!==canvas||e.button||space) return; e.stopImmediatePropagation(); e.preventDefault(); aimAt(e); if(aiming.cal) return calibrateAt(aiming.head.map(v=>R(v,2))); const to=aiming.head.map(v=>R(v,2)); awaited=aimRect(); aim(false); liveCam=''; overlay=null; taking=true; camButtons();
  try{say('','Moving the head for the close-up…'); const r=await drive('move',{to}); M.now.head=r.head; taking=false; say('ok',`Close-up at X ${R(r.head.x,1)}, Y ${R(r.head.y,1)}.`); setLive('deep')}catch(e){taking=false; awaited=null; oops(e); camButtons(); draw()}
},true);
addEventListener('keydown',e=>{if(aiming&&e.key==='Escape'){e.stopImmediatePropagation(); e.preventDefault(); aim(false)}},true);
// The height sensor has to be calibrated over metal before it can follow the sheet. A plus follows the mouse: green on metal, red off it
function onMetal([x,y],r=8){
  const c=document.createElement('canvas').getContext('2d'), sheetPath=pathOf({geo:{paths:[G.line(S.stock,true)]},m:[1,0,0,1,0,0]}), gone=[...doc.shapes.filter(s=>layerOf(s).role==='keep').map(pathOf),...S.cuts.map(solidPath)];
  return [[0,0],...[0,1,2,3,4,5,6,7].map(i=>[r*Math.cos(i*Math.PI/4),r*Math.sin(i*Math.PI/4)])].every(([a,b])=>c.isPointInPath(sheetPath,x+a,y+b,'evenodd')&&!gone.some(p=>c.isPointInPath(p,x+a,y+b)));
}
function drawPlus(px){
  if(!player) bedMarks(ctx,px,placeMarks());
  if(!aiming?.cal||!aiming.head) return; const [x,y]=aiming.head, r=16*px, good=onMetal(aiming.head); for(const [w,c] of [[5,'#000'],[2.5,good?'#39ff14':'#ff3b30']]){ctx.strokeStyle=c; ctx.lineWidth=w*px; ctx.beginPath(); ctx.moveTo(x-r,y); ctx.lineTo(x+r,y); ctx.moveTo(x,y-r); ctx.lineTo(x,y+r); ctx.stroke()}
}
function calibrate(){
  if(aiming?.cal) return aim(false); if(lesson||taking) return; if(practising){if(BUSYSTATES.includes(practiceOn?.state)) return say('bad','Not while the cutter is busy.'); if(player) endPreview(); return aim(true,true)} if(!M?.connected) return say('bad','Connect to the cutter first, at the bottom right.'); if(BUSYSTATES.includes(M.state)||tied()) return say('bad','Not while the cutter is busy.');
  if(player) endPreview(); aim(true,true);
}
let calFailed=false;                                 // the last try failed: the button is red until one works
const CALMARK='Calibrated here';
function dropCalMark(){                            // older drawings have the spot as a plus on Guides. It's drawn from the cutter's own record now
  if(doc.shapes.some(s=>s.name===CALMARK)) commit({...doc,shapes:doc.shapes.filter(s=>s.name!==CALMARK)});
}
function placeMarks(){                               // where the laser is and where the sensor was calibrated, whichever screen did it
  if(lesson) return {}; const m=practising?practiceOn:M, h=practising?m?.machine?.head:M?.connected&&M.now.head&&[M.now.head.x,M.now.head.y], cal=practising?m?.calibrated:m?.now?.calibrated!==false&&!calOld();
  return {cal:cal&&m?.cal_at||null,head:!HIDEHEAD.includes(m?.state)&&h||null};
}
let marksKey='';
function marksMoved(){const k=JSON.stringify(placeMarks()); if(k!==marksKey){marksKey=k; draw()}}
let pCalFailed=false;
async function calibratePretend(p){                 // the emulated one, which leaves the real one's calibration alone
  pCalFailed=false; aim(false); taking=true; camButtons(); say('','Moving to the calibration spot…');
  try{await drive('move',{calibrate:p,emulated:true}); dropCalMark(); say('ok','The height sensor is calibrated.')}catch(e){pCalFailed=true; say('bad','Calibration failed. Retry: click Calibrate again.',[e.message])}
  taking=false; camButtons(); try{seenPractice(await pretend())}catch(e){oops(e)}
}
function pCalButton(){
  const b=$('pCal'); if(!b) return; b.disabled=BUSYSTATES.includes(practiceOn?.state)||taking||homing; b.setAttribute('aria-pressed',practising&&!!aiming?.cal); b.classList.toggle('good',!pCalFailed&&!!practiceOn?.calibrated); b.classList.toggle('failed',pCalFailed);
  b.title=pCalFailed?'The calibration failed. Click to try again':'Calibrate the height sensor. Click, then click a spot on the sheet';
}
async function calibrateAt(p){
  if(!onMetal(p)) return say('bad','That\'s too close to a hole or an edge. Click on solid metal.'); if(practising) return calibratePretend(p); calFailed=false; aim(false); setLive(''); taking=true; camButtons(); say('','Moving to the calibration spot…'); await lookOver(); const peek=setInterval(async()=>{try{const b=(await call('/machine')).busy; if(b&&taking) say('',b+'…')}catch{}},500);
  try{const r=await drive('move',{calibrate:p}); clearInterval(peek); taking=false; M.now.head=r.head; M.now.calibrated=true; M.cal_at=p; calAgain(false); dropCalMark(); say('ok','The height sensor is calibrated.')}catch(e){calFailed=true; say('bad','Calibration failed. Retry: click Calibrate again.',[e.message])} finally{clearInterval(peek); taking=false; camButtons(); machinePanel()}
}
function closeUp(){if(practising) return say('bad',EMULATED); if(liveCam==='deep') return setLive(''); if(aiming&&!aiming.cal){aim(false); return setLive('deep')} if(player) endPreview(); aim(true)}
const CAMS=[['home','Home the head, once you press the blue button on the machine','M3 11.5L12 4l9 7.5M5.5 9.5V20h13V9.5M10 20v-6h4v6'],['park','Park at the back and take a bed snapshot','M4 4h16v16H4zM9.5 17V7.5h3.5a2.75 2.75 0 0 1 0 5.5H9.5'],['','New bed snapshot','M4 8h3l2-3h6l2 3h3v11H4zM12 10a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z'],['main','Live view of the whole bed','M3 7h12v10H3zM15 11l6-3v8l-6-3z'],['deep','Live close-up','M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.5 15.5L21 21M7.5 8.5h4v4h-4zM11.5 10l2-1v3l-2-1']];
function camButtons(){                               // on the toolbar, next to Snap
  const box=$('cams'); if(!box.children.length) box.append(...CAMS.map(([cam,name,d])=>{const b=el('button',{className:'icon',innerHTML:`<svg viewBox="0 0 24 24"><path d="${d}"/></svg>`,onclick:()=>{if(!M?.connected)return say('bad','Connect to the cutter first, at the bottom right.'); if(cam==='deep') return closeUp(); if(aiming) aim(false); if(cam==='home') return homeHead(); if(cam==='park') return newSnapshot(); cam?setLive(liveCam===cam?'':cam):newSnapshot()}}); b.setAttribute('aria-label',name); return b}));
  const busy=BUSYSTATES.includes(M?.state), why=practising?EMULATED:busy?'Not while a job is on the cutter':''; CAMS.forEach(([cam,name],i)=>{const b=box.children[i], on=!!cam&&liveCam===cam||cam==='deep'&&!!aiming&&!aiming.cal; b.disabled=!!why||(!cam||cam==='park'||cam==='home')&&(taking||homing); b.title=name+(why?`. ${why}`:cam==='deep'&&aiming&&!aiming.cal?'. Click again to look where the head is now':cam==='deep'&&!on?'. Click, then click the spot to look at':on?'. Click to stop':''); if(cam&&cam!=='park'&&cam!=='home') b.setAttribute('aria-pressed',on)});
  calButton();
}
function calButton(){                               // left of Load: green when the height sensor is calibrated, red when the last try failed
  pCalButton(); const b=$('mCal'); if(!b) return; const busy=BUSYSTATES.includes(M?.state), failed=calFailed, good=calibrated(); b.disabled=!M?.connected||busy||taking||homing||tied(); b.setAttribute('aria-pressed',!!aiming?.cal);
  b.classList.toggle('good',good); b.classList.toggle('failed',failed); b.title=busy?'Not while a job is on the cutter':aiming?.cal?'Click a spot on the sheet, or click here to stop':failed?'The calibration failed. Click to try again':good?'The height sensor is calibrated. Click to do it again':'Calibrate the height sensor. Click, then click a spot on the sheet';
}
// The phone at the machine shows the job that's open here, as it is now
let onPhone='', telling=false;
const madeIds=new WeakMap(); let madeNext=1;
async function phoneSync(){                          // runs with every change and every reading, and only talks when there's something new
  if(telling||!S?.local||!M||lesson||BUSYSTATES.includes(practising?practiceOn?.state:M.state)) return; const h=handOf(firstLayer()), good=made&&h; if(good&&!madeIds.has(made)) madeIds.set(made,madeNext++);
  const cal=!calFailed&&!calOld(), hm=handOf(doc.layers.find(l=>l.id===active&&l.role==='cut')||doc.layers.find(l=>l.role==='cut'&&l.on)), hand=hm&&{focus:hm.focus,psi:hm.psi,nozzle:hm.nozzle}, why=!cutting().length?'Nothing is drawn on the PC yet':trouble?.why||'The job is being changed on the PC', key=good?JSON.stringify([madeIds.get(made),jobName,h.focus,h.psi,h.nozzle,cal,hand,keepNo()]):JSON.stringify([why,hand,keepNo()]), keep=keepRings(); if(key===onPhone) return;
  telling=true; onPhone=key; try{await drive('phone',good?{what:'send',hand,...job(),name:jobName||'Untitled',psi:h.psi,set:{focus:h.focus,psi:h.psi,nozzle:h.nozzle},calibrated:cal,keep}:{what:'stale',why,hand,keep})}catch(e){try{await drive('phone',{what:'stale',why:e.message,hand,keep})}catch{onPhone=''}} telling=false; if(onPhone) phoneSync();
}
async function phoneShot(r){                         // a bed photo taken from the phone goes behind the drawing here too
  taking=true; camButtons(); try{const c=straighten(await photos(r.shot),r.shot.calib); await freshBed(await call('/sheet',{do:'photo',jpeg:await base64(c)})); await loadPhoto(); show.photo=true; menuState(); draw(); say('ok','A new bed snapshot, taken from the phone.')}catch(e){oops(e)} taking=false; camButtons();
}
let keepSeen=null, keepList=[], keepAt=0;             // worked out again only when the drawing changes, and numbered when the areas do
const keepRings=()=>{if(keepSeen!==doc){const l=doc.shapes.filter(s=>layerOf(s).role==='keep').flatMap(s=>geoOf(s).paths.map(q=>G.flat(G.mapPath(q,s.m),.1).map(p=>[p[0],p[1]]))); if(JSON.stringify(l)!==JSON.stringify(keepList)) keepAt++; keepList=l; keepSeen=doc} return keepList}, keepNo=()=>(keepRings(),keepAt);
let address='', joining=false;                      // what's in the address box
async function joinCutter(){                        // the button on the title line. There's no way to disconnect: nothing needs it
  if(joining||!M||M.connected) return; joining=true; machinePanel();
  try{say('','Connecting…'); const r=await drive('connect',{ip:address||M.ip}); joining=false; sawMachine(r); say('ok',M.pretend?'Connected to the practice cutter.':'Connected to the cutter.')}catch(e){oops(e)} joining=false; machinePanel();
}
$('mConn').onclick=joinCutter;
let retryAt=0;
const NOLINK='No connection to the machine. Retrying in ', retryText=()=>{const s=Math.max(0,Math.ceil((retryAt-Date.now())/1000)); return `${NOLINK}${s} second${s===1?'':'s'}`};
setInterval(()=>{const b=$('say').querySelector('b'); if(linkSaid==='waiting'&&b?.textContent.startsWith(NOLINK)) b.textContent=b.title=retryText()},250);      // counts down, unless something else has been said since
let practising=false, picking=0, linkSaid='';                               // one panel, for either the real cutter or the practice one. While it's on Emulated, nothing here may reach the real one
const EMULATED='Not while Machine control is on Emulated. Pick MetalFab first.';
for(const [id,on] of [['mReal',false],['mPractice',true]]) $(id).onclick=async()=>{if(aiming) aim(false); if(on&&liveCam) setLive(''); overlay=null; draw(); const was=practising; practising=on; picking++; machinePanel(); linkSaid=''; if(on) say('ok','Connected to the emulated cutter.'); else if(!M?.connected&&M?.ip) say('','Attempting connection to the machine…'); try{await drive('mode',{emulated:on})}catch(e){practising=was; oops(e)} picking--; machinePanel()};      // the program keeps the choice, and the phone follows it
// The buttons, laid out as on the phone, once for MetalFab (m) and once for Emulated (p)
const PICTURE={snap:'M4 8h3l2-3h6l2 3h3v11H4zM12 10a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z',zoom:'M4 8V4h4M10 4h4M16 4h4v4M20 10v4M20 16v4h-4M14 20h-4M8 20H4v-4M4 14v-4',cal:'M12 3v18M3 12h18M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10z',back:'M12 5l9 14H3z',left:'M5 12l14-9v18z',front:'M12 19L3 5h18z',right:'M19 12L5 21V3z',pause:'M6 4h4v16H6zM14 4h4v16h-4z',stop:'M5 5h14v14H5z'};
const picture=(id,name,d,onclick,more={})=>el('button',{id,ariaLabel:name,title:name,innerHTML:`<svg viewBox="0 0 24 24" aria-hidden="true"${/snap|zoom|cal/.test(d)?'':' class="solid"'}><path d="${PICTURE[d]}"/></svg>`,onclick,...more});
function pad(p){
  const go=(id,name,axis,s)=>picture(p+id,name,name.toLowerCase(),()=>jog({axis,mm:s*stepMm}));
  return el('div',{id:p+'Pad',className:'pad'},picture(p+'Snap','New bed snapshot','snap',()=>practising?pretendSnapshot():newSnapshot()),go('Up','Back','y',-1),
    el('select',{ariaLabel:'Step',title:'Step',onchange:e=>{stepMm=+e.target.value; for(const s of document.querySelectorAll('.pad select')) s.value=stepMm}},...[1,5,10,50].map(v=>el('option',{value:v,textContent:v+' mm',selected:v===stepMm}))),
    picture(p+'Zoom','Zoom to sheet','zoom',()=>zoomSheet()),go('Left','Left','x',-1),go('Down','Front','y',1),go('Right','Right','x',1),picture(p+'Cal','Calibrate the height sensor','cal',()=>calibrate()));
}
const running=p=>el('div',{id:p+'Run',className:'run',hidden:true},el('dl',{},...[['Run time','Ran'],['Remaining','Remain'],['Total','Total']].map(([a,k])=>el('div',{},el('dt',{textContent:a}),el('dd',{id:p+k})))),el('progress',{id:p+'Bar',max:1,value:0}));
const minutes=s=>{s=Math.max(0,Math.round(s)); return `${Math.floor(s/60)}:${String(s%60).padStart(2,'0')}`};      // as on the phone, so it changes every second
function showRun(p,busy,cutting,at,all){             // while a job is on the cutter, the time is where the arrows were
  $(p+'Pad').hidden=busy; $(p+'Run').hidden=!busy; const t=cutting?Math.min(at||0,all||0):0, ran=Math.round(t); $(p+'Ran').textContent=all?minutes(ran):'–'; $(p+'Remain').textContent=all?minutes(Math.round(all)-ran):'–'; $(p+'Total').textContent=all?minutes(all):'–'; $(p+'Bar').value=all?t/all:0;
}
async function pretendSnapshot(){                   // shown, but not kept: the sheet's own snapshot stays as it is
  if(taking) return; taking=true; camButtons(); try{say('','Taking the bed snapshot…'); const s=await drive('snapshot',{park:true,emulated:true}); overlay={c:straighten(await photos(s),s.calib),x:0,y:0,w:BED,h:BED}; draw(); say('ok','The emulated cutter\'s bed snapshot. Pick MetalFab to see your own again.'); seenPractice(await pretend())}catch(e){oops(e)} taking=false; camButtons();
}
function liveRow(){marksMoved();                                  // the table's second row, as on the phone: what the cutter reads now, the real one or the emulated one
  const e=practising&&practiceOn?.machine, n=e?{psi:e.psi,lid:e.lid,head:{x:e.head[0],y:e.head[1]},alarm:e.alarm}:!practising&&M?.connected?M.now:{};
  const l=firstLayer()||doc.layers.find(l=>l.id===active&&l.role==='cut')||doc.layers.find(l=>l.role==='cut'&&l.on), want=(l&&handOf(l))?.psi, off=n.psi!=null&&want&&Math.abs(n.psi-want)>5; $('mNow').replaceChildren(...[['Air',n.psi==null?'–':`${n.psi<20?n.psi.toFixed(1):Math.round(n.psi)} PSI`,off,off?`Set it to ${want} PSI`:''],['Lid',{open:'Open',closed:'Closed'}[n.lid]||'–',n.lid==='open'],['Position',n.head?`X ${n.head.x.toFixed(1)}  Y ${n.head.y.toFixed(1)}`:'–'],...(n.alarm?[['Alarm',n.alarm,true,'',true]]:[])].map(([a,t,bad,title='',wide])=>el('div',{title,className:wide?'wide':''},el('dt',{textContent:a}),el('dd',{textContent:t,className:bad?'bad':''}))));
  const mark=(i,good,bad)=>{const d=$('mNow').querySelectorAll('dd')[i]; if(good) d.classList.add('inrange'); if(bad){d.classList.add('blink'); d.style.animationDelay=`-${Date.now()%1000}ms`}}; mark(0,n.psi!=null&&want&&!off,off); mark(1,n.lid==='closed',n.lid==='open');      // the row is made again at every reading, so the blink picks up where it was
}
function machinePanel(force=false){
  camButtons(); liveRow();
  const box=$('machine'); if(!M) return;
  const busy=BUSYSTATES.includes(M.state), key=JSON.stringify(M.connected), con=$('mConn');
  $('pMachine').classList.toggle('practice',practising); $('mReal').setAttribute('aria-pressed',!practising); $('mPractice').setAttribute('aria-pressed',practising); $('mPractice').disabled=busy; con.textContent=practising?'Connected':joining||M.link==='trying'?'Connecting…':M.connected?'Connected':'Connect'; con.className=practising?'plain on':M.connected?'plain on':'main'; con.disabled=practising||M.connected||joining; con.title=practising||M.connected?'':'Connect to the cutter';
  $('mDoing').textContent=!practising&&M.connected&&/^(moving|homing)/i.test(M.busy)?'Moving…':'';      // only while the head moves. Up here, so the panel doesn't change height
  if(force||key!==panelKey){panelKey=key; address=M.ip;
    box.replaceChildren(el('p',{className:'state',id:'mState'}),pad('m'),el('button',{id:'mGas',className:'plain',onclick:async()=>{try{sawMachine(await drive('gas',{on:M.gas==null}))}catch(e){oops(e)}}}),running('m'),el('div',{id:'mPlay',className:'play'},picture('mLoad','Load','right',loadCutter,{className:'main'}),picture('mPause','Pause','pause',async()=>{try{sawMachine(await drive('pause'))}catch(e){oops(e)}},{title:'Pauses the cut. Press the button on the machine to carry on.'}),
        picture('mCancel','Cancel','stop',async()=>{try{if(homing) return void await drive('move',{home:'cancel'}); sawMachine(await drive('cancel'))}catch(e){oops(e)}},{title:'Cancels the job over the network. This is not an emergency stop.'})),
      ...(M.connected?[]:[el('div',{className:'fields'},field('Address',M.ip,v=>address=v.trim(),{text:true,live:true,id:'mIp',title:'As shown in xTool Studio. 127.0.0.1 is the practice cutter, to try this panel.'}))]),el('ul',{id:'mLog',className:'log'}));
    if($('mIp')) $('mIp').onkeydown=e=>{if(e.key==='Enter'){address=e.target.value.trim(); joinCutter()}}}
  for(const b of $('mPad').querySelectorAll('button')) b.disabled=!M.connected||busy||taking||homing; $('mZoom').disabled=false; showRun('m',busy,M.state==='cutting',M.job.at,M.job.seconds);
  const gas=$('mGas'), flows=M.gas!=null; gas.hidden=busy; gas.disabled=!M.connected||(!flows&&(taking||homing||!M.resting)); gas.setAttribute('aria-pressed',flows); gas.textContent=flows?`Close gas valve (${M.gas} s)`:'Open gas valve'; gas.title='To set the regulator while the gas flows. It closes by itself after a minute';
  if($('mState')){$('mState').textContent=!M.connected?'':(M.pretend?'Practice: ':'')+(M.paused?'Paused. Press the button on the machine to carry on':M.state==='ready'&&/^The button was/.test(M.log[M.log.length-1]?.text)?M.log[M.log.length-1].text:!busy&&M.now.drawer==='open'?'The drawer under the bed is open. Push it all the way in':busy||M.state!=='idle'?CSTATE[M.state]:M.resting||M.busy?(M.pretend?'Resting':''):'Busy with another job');}
  if($('mPause')) $('mPause').disabled=M.state!=='cutting'||!!M.paused; phoneSync();
  calButton(); if($('mLoad')) {$('mLoad').disabled=!canLoad(); $('mLoad').title=!M.connected?'Not connected':busy?'A job is on the cutter':M.now.lid==='open'?'The lid is open':M.now.drawer==='open'?'The drawer under the bed is open. Push it all the way in':!calibrated()?'Calibration required':airOff()||'Sends the job. The cut starts when you press the button on the machine.'} if($('mCancel')) $('mCancel').disabled=!busy&&!homing; if($('mLog')) $('mLog').replaceChildren(...M.log.slice(-1).filter(l=>wentWrong(M.state,l.text)).map(l=>el('li',{textContent:`${l.t}  ${l.text}`})));
}
async function backToCutter(r){                      // when the page opens: connect to the last cutter used
  await sawMachine(r); if(!r.connected) try{await drive('mode',{emulated:!!r.emulated})}catch(e){oops(e)}
}
addEventListener('pagehide',()=>{if(M&&BUSYSTATES.includes(M.state)) fetch('/machine',{method:'POST',keepalive:true,headers:{'X-Token':TOKEN},body:'{"do":"left"}'}).catch(()=>{})});      // closed with a job waiting: it comes off the cutter. A refresh asks again in time
async function sawMachine(r){
  const was=M; M=r; if(!picking&&r.emulated!==undefined){if(practising!==r.emulated){if(aiming) aim(false); if(liveCam) setLive(''); overlay=null} practising=r.emulated} if(!practising&&!lesson&&!picking&&!joining){const now=r.connected?'on':r.link; if(now&&now!==linkSaid+''){if(now==='trying') say('','Attempting connection to the machine…'); else if(now==='waiting'){retryAt=Date.now()+r.retry*1000; say('bad',retryText())} else if(linkSaid) say('ok','Connected to the machine.')} linkSaid=now||linkSaid} if(was&&r.calibrations>was.calibrations&&!taking){calAgain(false); dropCalMark()} if(was&&r.shot&&r.shot.key!==was.shot?.key&&!taking&&S.local) phoneShot(r); machinePanel(); if(was&&BUSYSTATES.includes(was.state)&&!BUSYSTATES.includes(r.state)&&!r.pretend&&['finished','stopped','cancelled','failed'].includes(r.state)){const n=S.history.length; const now=await call('/state'); if(r.state!=='failed'||now.history.length!==n) await freshBed(now); /* it checks the job again, which would wipe the reason off the message bar */ if(S.history.length>n) say('ok','The cut is written down on this sheet.',['Say how it came out under Sheet > Cuts on this sheet.'])}
  if(was&&was.no===r.no&&was.state!==r.state&&r.state==='failed') say('bad',r.log[r.log.length-1]?.text||'The job wasn\'t cut.');
  clearTimeout(seeing); if(r.connected||S?.local) seeing=setTimeout(async()=>{try{if(practising&&!lesson&&!BUSYSTATES.includes(practiceOn?.state)) seenPractice(await pretend()); sawMachine(await call('/machine'))}catch(e){oops(e)}},BUSYSTATES.includes(r.state)?400:1500);
}
let shots=[];
function pace(cam){                                  // the live view's speed, over its last few pictures
  if(!cam) shots=[]; else{if(shots.cam!==cam){shots=[]; shots.cam=cam} shots.push(performance.now()); if(shots.length>6) shots.shift()}
  const s=shots.length>1?(shots[shots.length-1]-shots[0])/(shots.length-1)/1000:0; $('fps').textContent=s?`${(1/s).toFixed(1)} FPS`:'';
}
async function lookOn(){                             // the live view is one still after another
  if(looking) return; looking=true; let bad=0; while(liveCam&&M?.connected&&bad<4){const cam=liveCam; if(BUSYSTATES.includes(M.state)) break; if(taking||M.busy&&M.busy!=='Looking'){await new Promise(r=>setTimeout(r,300)); continue} try{const r=await drive('look',{cam}), v=straighten(await photos(r),r.calib,cam==='main'?2:2); if(liveCam!==cam) continue; overlay=cam==='main'?{c:v,x:0,y:0,w:BED,h:BED}:{c:v,x:r.head.x+NEAR.x,y:r.head.y+NEAR.y,w:NEAR.w,h:NEAR.h}; awaited=null; bad=0; pace(cam); draw()}catch(e){if(++bad>3) oops(e); await new Promise(r=>setTimeout(r,500))}}
  looking=false; pace(''); if(bad>3) liveCam=''; if(!liveCam&&!taking) awaited=null; if(!liveCam||BUSYSTATES.includes(M?.state)) overlay=null; machinePanel(true); draw();
}
// What the head and the finder are doing, on the bottom line. File > New shows the whole list in a box as well
const DOING=['Parking the head','Taking the bed snapshot','Straightening the photo','Finding the sheet\'s edges','Finding the holes'];
const doing=async i=>{say('',DOING[i]+'…'); if($('steps').open) $('stepList').replaceChildren(...DOING.map((t,k)=>el('li',{className:k<i?'done':k===i?'now':'',textContent:(k<i?'✓ ':k===i?'▸ ':'    ')+t+(k===i?'…':'')}))); await new Promise(q=>setTimeout(q,60))};
$('steps').addEventListener('cancel',e=>{if($('stepShut').hidden) e.preventDefault()}); $('stepShut').onclick=()=>$('steps').close();
async function newOnBed(){                           // File > New, once the drawing is empty
  if(practising) return say('ok','A new drawing. The sheet stays as it was.'); if(!M?.connected) return say('bad','A new drawing, but no bed snapshot: the cutter isn\'t connected.'); const d=$('steps'); $('stepList').replaceChildren(); $('stepWhy').textContent=''; $('stepShut').hidden=true; d.showModal();
  let ok=false; try{ok=await findOnBed()}catch(e){oops(e)} if(ok) saved=doc;
  if(d.open){const now=d.querySelector('.now'); if(now){now.className='bad'; now.textContent=now.textContent.replace('▸','✗').replace('…','')} $('stepWhy').textContent=$('say').querySelector('b')?.textContent||'It stopped.'; $('stepShut').hidden=false}
}
async function newSnapshot(fresh=false){              // always from the back, so the arm is out of the picture. fresh: another sheet is on the bed, so its map starts empty
  if(practising) return say('bad',EMULATED); if(!M?.connected) return say('bad','Connect to the cutter first, at the bottom right.'); if(taking) return; if(liveCam) setLive(''); let done=false;
  taking=true; camButtons(); try{await doing(0); let at=0; const peek=setInterval(async()=>{try{const b=(await call('/machine')).busy; if(at===0&&/photo/i.test(b)){at=1; doing(1)}}catch{}},300); let s; try{s=await drive('snapshot',{park:true})}finally{clearInterval(peek); at=2} await doing(2); const c=straighten(await photos(s),s.calib); if(fresh){const d=new Date(), two=v=>String(v).padStart(2,'0'); await sheetDo({do:'new',name:`Sheet from ${d.getFullYear()}-${two(d.getMonth()+1)}-${two(d.getDate())} ${two(d.getHours())}:${two(d.getMinutes())}`,stock:S.stock}); practiceCuts=[]} await freshBed(await call('/sheet',{do:'photo',jpeg:await base64(c)})); await loadPhoto(); show.photo=true; menuState(); draw(); sawMachine(await call('/machine')); say('ok','That\'s the new bed snapshot.',['If the sheet has moved since the old cuts were made, start a new sheet and find its holes.','It\'s only good to a few mm, so don\'t place parts by eye right up to an edge.']); done=true}catch(e){oops(e)} taking=false; camButtons(); return done;
}

// ------------------------------------------------ sheets
function loadPhoto(){if(!S.photo){photo.removeAttribute('src'); draw(); return} return fetch('/bed.jpg',{headers:{'X-Token':TOKEN}}).then(r=>r.ok?r.blob():null).then(b=>{if(b?.size) photo.src=URL.createObjectURL(b)}).catch(()=>{})}
async function freshBed(r){const old=JSON.stringify([S.taken,S.sheet.id]); for(const k of ['sheet','cuts','taken','stock','stock_note','photo','trouble','history']) S[k]=r[k]; if(old!==JSON.stringify([S.taken,S.sheet.id])) await loadPhoto(); if(doc&&!lesson) syncCuts(); sel=sel.filter(i=>shape(i)); panels(); check(); draw()}
const stockShape=()=>pathShape([G.line(S.stock,true)],{layer:'stock',name:S.sheet.name,sheet:S.sheet.id});
function ownStock(){                                 // is this drawing's sheet outline the same as the sheet's?
  const p=doc.shapes.filter(isSheet).flatMap(s=>geoOf(s).paths.map(q=>G.mapPath(q,s.m))); return p.length!==1||p[0].n.length!==S.stock.length||p[0].n.some((q,i)=>Math.hypot(q[0]-S.stock[i][0],q[1]-S.stock[i][1])>.02)||p[0].n.some((q,i)=>!G.straight(q,p[0].n[(i+1)%p[0].n.length]));
}
function useSheet(){if(ownStock()||sheetOf(doc)?.sheet!==S.sheet.id) commit({...doc,shapes:[stockShape(),...doc.shapes.filter(s=>!isSheet(s))]})}
async function sheetDo(q){const r=await call('/sheet',q); await freshBed(r); useSheet(); return r}
let outlineQueue=Promise.resolve();
function outlineDone(){                               // the outline was edited: the sheet's map gets it too, unless it's another sheet's or the lesson's
  outlineQueue=outlineQueue.then(async()=>{const s=sheetOf(doc); if(lesson||!s||s.sheet!==S.sheet.id||!ownStock()) return;
    try{const pts=G.flat(G.mapPath(geoOf(s).paths[0],s.m),.05).map(p=>[p[0],p[1]]), r=await call('/sheet',{do:'outline',stock:pts}); if(s.sheet===S.sheet.id) await freshBed(r)}catch(e){oops(e)}});
}
async function newSheet(){
  const r=await ask('New sheet','Starts an empty map. For when you put another sheet on the bed, or move this one.',[{id:'n',label:'Name, such as 16 ga half sheet',type:'text',wide:true},{id:'x',label:'Its left edge, X',value:0},{id:'y',label:'Its back edge, Y',value:0},{id:'w',label:'Width, mm',value:610},{id:'h',label:'Depth, mm',value:610}],[['Start it','ok'],['Cancel','']]); if(!r) return; if(!r.n.trim()||!(r.w>0&&r.h>0)||!isFinite(r.x+r.y)) return say('bad','Give the sheet a name and a size.');
  try{await sheetDo({do:'new',name:r.n,stock:[[r.x,r.y],[r.x+r.w,r.y],[r.x+r.w,r.y+r.h],[r.x,r.y+r.h]]}); practiceCuts=[]; say('ok',`"${S.sheet.name}" is on the bed now.`,['Take a new bed snapshot to see it.'])}catch(e){oops(e)}
}
async function sheetCuts(){
  const l=S.history.filter(c=>!c.found).reverse(); if(!l.length) return say('','Nothing has been cut from this sheet yet.'); const a=await ask('Cuts on this sheet',`"${S.sheet.name}"`,[{id:'c',label:'Cut',type:'select',wide:true,value:l[0].id,options:l.map(c=>[`${c.when?c.when+'  ':''}${c.name}${c.verdict?': '+c.verdict:''}${c.off?' (not on the map)':''}`,c.id])}],[['Open','ok'],['Remove from the map','off'],['Close','']]); if(!a) return; const c=l.find(x=>x.id===a.c); if(a.button==='off'){try{await sheetDo({do:'cut',id:c.id,verdict:c.verdict||'',note:c.note||'',off:true}); say('ok',`${c.name} is off the map.`)}catch(e){oops(e)} return}
  const facts=[c.result&&{finished:'Finished',stopped:'Stopped partway, but all of it is on the map',cancelled:'Cancelled partway, but all of it is on the map',unknown:'The connection was lost, so how it ended isn\'t known'}[c.result],c.seconds&&clock(c.seconds),c.set?.focus!=null&&`focus ${c.set.focus}`,c.psi&&`air ${Math.round(c.psi[0])} to ${Math.round(c.psi[1])} PSI`,...(c.layers||[]).map(x=>`${x.material||x.name}: ${x.speed} mm/s, ${x.power}%, height ${x.height}, kerf ${x.kerf}`)].filter(Boolean);
  const r=await ask(c.name,facts.join('. ')||'Entered by hand, with no settings kept.',[{id:'v',label:'How it came out',type:'select',value:c.verdict||'',options:[['not said',''],['clean','clean'],['ridge','ridge'],['dross','dross'],['not cut through','not cut through']]},{id:'n',label:'Note',type:'text',value:c.note||'',wide:true},{id:'m',label:'Show it on the map, as metal that\'s gone',type:'tick',value:!c.off}],[['Keep','ok'],['Cancel','']]); if(!r) return;
  try{await sheetDo({do:'cut',id:c.id,verdict:r.v,note:r.n,off:!r.m}); say('ok','Kept.')}catch(e){oops(e)}
}

// ------------------------------------------------ finding the sheet's holes in the bed snapshot
function boxMean(a,w,h,r){                          // average over a square, by running sums
  const t=new Float32Array(w*h), o=new Float32Array(w*h), k=2*r+1; for(let y=0;y<h;y++){let s=0; const q=y*w; for(let x=-r;x<=r;x++) s+=a[q+Math.min(w-1,Math.max(0,x))]; for(let x=0;x<w;x++){t[q+x]=s/k; s+=a[q+Math.min(w-1,x+r+1)]-a[q+Math.max(0,x-r)]}}
  for(let x=0;x<w;x++){let s=0; for(let y=-r;y<=r;y++) s+=t[Math.min(h-1,Math.max(0,y))*w+x]; for(let y=0;y<h;y++){o[y*w+x]=s/k; s+=t[Math.min(h-1,y+r+1)*w+x]-t[Math.max(0,y-r)*w+x]}} return o;
}
const grown=(m,w,h,r)=>boxMean(m,w,h,r).map(v=>v>1e-4?1:0), shrunk=(m,w,h,r)=>boxMean(m,w,h,r).map(v=>v>1-1e-4?1:0);
function pieces(m,w,h){                             // which piece of the mask each pixel belongs to, from 1. -> {id, count}
  const n=w*h, id=new Int32Array(n), stack=new Int32Array(n); let count=0; for(let s=0;s<n;s++) if(m[s]&&!id[s]){count++; let k=0; stack[k++]=s; id[s]=count; while(k){const p=stack[--k], x=p%w; for(const q of [x?p-1:-1,x<w-1?p+1:-1,p-w,p+w]) if(q>=0&&q<n&&m[q]&&!id[q]){id[q]=count; stack[k++]=q}}} return {id,count};
}
function solve(A,b){                                // A x = b, by elimination
  const n=b.length; for(let i=0;i<n;i++){let p=i; for(let r=i+1;r<n;r++) if(Math.abs(A[r][i])>Math.abs(A[p][i])) p=r; [A[i],A[p]]=[A[p],A[i]]; [b[i],b[p]]=[b[p],b[i]]; const d=A[i][i]||1e-9; for(let r=i+1;r<n;r++){const f=A[r][i]/d; if(f){for(let c=i;c<n;c++) A[r][c]-=f*A[i][c]; b[r]-=f*b[i]}}}
  const x=Array(n).fill(0); for(let i=n-1;i>=0;i--){let v=b[i]; for(let c=i+1;c<n;c++) v-=A[i][c]*x[c]; x[i]=v/(A[i][i]||1e-9)} return x;
}
// Holes inside the sheet's outline. Brightness alone doesn't tell: slats and the tray show through the holes, as bright as the sheet. So the sheet is the big calm area whose
// color changes only slowly, and a hole is what sharp edges or another color cut off from it. {w,h,d}: RGBA, rim: the outline in pixels. -> lines in pixels, or null
function findHoles(img,o,rim){
  const r0=G.box([G.line(rim,true)]), X=Math.max(0,Math.floor(r0.x)-3), Y=Math.max(0,Math.floor(r0.y)-3), w=Math.min(img.w,Math.ceil(r0.x+r0.w)+3)-X, h=Math.min(img.h,Math.ceil(r0.y+r0.h)+3)-Y, n=w*h; if(w<40||h<40) return null;
  const c=el('canvas',{width:w,height:h}), q=c.getContext('2d',{willReadFrequently:true}); q.beginPath(); for(const p of rim) q.lineTo(p[0]-X,p[1]-Y); q.closePath(); q.fill(); const a=q.getImageData(0,0,w,h).data; let ins=new Float32Array(n); for(let i=0;i<n;i++) ins[i]=a[4*i+3]>127?1:0; ins=shrunk(ins,w,h,6);     // 2.4 mm off, for the sheet's own edge
  const C=[0,1,2].map(k=>{const v=new Float32Array(n); for(let y=0;y<h;y++) for(let x=0;x<w;x++) v[y*w+x]=img.d[4*((y+Y)*img.w+x+X)+k]; return boxMean(v,w,h,1)}), E=new Float32Array(n);
  for(let y=2;y<h-2;y++) for(let x=2;x<w-2;x++){const i=y*w+x; let gx=0, gy=0; for(const v of C){gx=Math.max(gx,Math.abs(v[i+2]-v[i-2])); gy=Math.max(gy,Math.abs(v[i+2*w]-v[i-2*w]))} E[i]=Math.hypot(gx,gy)}
  const grain=boxMean(E.map(v=>Math.min(30,v)),w,h,20), calm=shrunk(grown(E.map((v,i)=>ins[i]&&v<Math.min(40,Math.max(14,4*grain[i]))?1:0),w,h,1),w,h,1);
  const biggest=m=>{const {id,count}=pieces(shrunk(m,w,h,o.slat),w,h), sum=new Float64Array(count+1); for(let i=0;i<n;i++) if(id[i]) sum[id[i]]+=C[0][i]+C[1][i]+C[2][i]; let b=0; for(let i=1;i<=count;i++) if(sum[i]>sum[b]) b=i; return b&&sum[b]>n*6?id.map(v=>v===b?1:0):null};
  const terms=(x,y)=>{const u=2*x/w-1, v=2*y/h-1, t=[]; for(let i=0;i<5;i++) for(let j=0;j<5-i;j++) t.push(u**i*v**j); return t}; let best=biggest(calm);
  for(let turn=0;best&&turn<2;turn++){
    // the sheet's color as a smooth surface, fitted to what counts as sheet so far; far-off pixels count less each time
    const at=[]; for(let y=3;y<h;y+=9) for(let x=3;x<w;x+=9) if(best[y*w+x]) at.push([y*w+x,terms(x,y)]); if(at.length<60) return null; const dif=new Float32Array(n);
    for(const v of C){let k=null; for(let pass=0;pass<6;pass++){const A=Array.from({length:15},()=>Array(15).fill(0)), b=Array(15).fill(0); for(const [i,t] of at){const val=Math.min(254,v[i]), e=k?1/Math.max(1,Math.abs(Math.min(254,t.reduce((s,z,j)=>s+z*k[j],0))-val)/6):1, g=e*e; for(let r=0;r<15;r++){b[r]+=g*t[r]*val; for(let z=0;z<15;z++) A[r][z]+=g*t[r]*t[z]}} k=solve(A,b)}
      for(let y=0;y<h;y++){const Q=2*y/h-1, f=[0,0,0,0,0]; let z=0; for(let i=0;i<5;i++) for(let j=0;j<5-i;j++) f[i]+=k[z++]*Q**j; for(let x=0;x<w;x++){const u=2*x/w-1, i=y*w+x, want=Math.min(254,Math.max(0,(((f[4]*u+f[3])*u+f[2])*u+f[1])*u+f[0])); dif[i]=Math.max(dif[i],Math.abs(want-Math.min(254,v[i])))}}}
    best=biggest(shrunk(grown(calm.map((v,i)=>v&&dif[i]<o.tol?1:0),w,h,1),w,h,1));
  }
  if(!best) return null; const metal=grown(best,w,h,o.slat), hole=grown(shrunk(metal.map((v,i)=>v||!ins[i]?0:1),w,h,1),w,h,1);
  const w2=w+4, h2=h+4, v=new Uint8Array(w2*h2).fill(255); for(let y=0;y<h;y++) for(let x=0;x<w;x++) if(hole[y*w+x]) v[(y+2)*w2+x+2]=0;
  // a piece of sheet inside a hole is loose or a slat, so only the outer lines count
  const all=G.trace(v,w2,h2,128,1,30).map(l=>l.map(p=>[p[0]-2+X,p[1]-2+Y])).filter(l=>Math.sqrt(Math.abs(G.area(l)))>=o.least); return all.filter(l=>!all.some(k=>k!==l&&Math.abs(G.area(k))>Math.abs(G.area(l))&&inPoly(k,...l[0])));
}
function fewer(p,tol){                              // a closed line with only the corners it needs
  let far=0, a=0; for(let i=1;i<p.length;i++){const d=Math.hypot(p[i][0]-p[0][0],p[i][1]-p[0][1]); if(d>far){far=d; a=i}} const run=l=>{if(l.length<3) return l; const [s,e]=[l[0],l[l.length-1]], L=Math.hypot(e[0]-s[0],e[1]-s[1])||1; let m=0,k=0; for(let i=1;i<l.length-1;i++){const d=Math.abs((l[i][0]-s[0])*(e[1]-s[1])-(l[i][1]-s[1])*(e[0]-s[0]))/L; if(d>m){m=d; k=i}} return m>tol?[...run(l.slice(0,k+1)).slice(0,-1),...run(l.slice(k))]:[s,e]};
  return [...run(p.slice(0,a+1)).slice(0,-1),...run([...p.slice(a),p[0]]).slice(0,-1)];
}
// Where the sheet is: the brightest big calm area, with the straight line most of it stops at on each side. A clamp or the bed's edge counts as an edge too. {w,h,d}: RGBA. -> corners in pixels, or null
function findSheet({w,h,d}){
  const n=w*h, C=[0,1,2].map(k=>{const v=new Float32Array(n); for(let i=0;i<n;i++) v[i]=d[4*i+k]; return boxMean(v,w,h,1)}), calm=new Float32Array(n);
  for(let y=1;y<h-1;y++) for(let x=1;x<w-1;x++){const i=y*w+x; let gx=0, gy=0; for(const v of C){gx=Math.max(gx,Math.abs(v[i+1]-v[i-1])); gy=Math.max(gy,Math.abs(v[i+w]-v[i-w]))} calm[i]=Math.hypot(gx,gy)<14?1:0}
  const {id,count}=pieces(grown(shrunk(calm,w,h,2),w,h,2),w,h), sum=new Float64Array(count+1); for(let i=0;i<n;i++) if(id[i]) sum[id[i]]+=C[0][i]+C[1][i]+C[2][i]; let b=0; for(let i=1;i<=count;i++) if(sum[i]>sum[b]) b=i; if(!b||sum[b]<n*20) return null;
  const line=(across,far)=>{                         // across: a left or right side. -> [at the middle, slope]
    const N=across?h:w, L=across?w:h, P=[]; for(let r=0;r<N;r++) for(let c=0;c<L;c++){const at=far?L-1-c:c; if(id[across?r*w+at:at*w+r]===b){P.push([r-N/2,at]); break}}
    if(P.length<N*.1) return null; if(P.filter(([,at])=>far?at>L-6:at<5).length>P.length*.15) return [far?L:0,0];      // it runs off the bed
    let best=null; for(let a=-16;a<=16;a++){const t=Math.tan(a/4*Math.PI/180), bin=new Map(); for(const [r,at] of P){const v=Math.floor((at-t*r)/2); bin.set(v,(bin.get(v)||0)+1)} for(const [v,c] of bin){const m=c+(bin.get(v+1)||0)-Math.abs(a)/100; if(!best||m>best.m) best={m,t,v:v*2}}}
    if(!best||best.m<P.length*.3) return null; const G2=P.filter(([r,at])=>{const v=at-best.t*r; return v>=best.v&&v<best.v+4}); let sr=0, sa=0; for(const [r,at] of G2){sr+=r; sa+=at} sr/=G2.length; sa/=G2.length; let p=0, q=0; for(const [r,at] of G2){p+=(r-sr)*(at-sa); q+=(r-sr)**2}
    const t=q?p/q:0; return [sa-t*sr,t]};
  const l=line(true,false), r=line(true,true), t=line(false,false), f=line(false,true); if(!l||!r||!t||!f) return null;
  const meet=(v,u)=>{let x=v[0], y=u[0]; for(let i=0;i<9;i++){x=v[0]+v[1]*(y-h/2); y=u[0]+u[1]*(x-w/2)} return [Math.min(w,Math.max(0,x)),Math.min(h,Math.max(0,y))]}, q=[meet(l,t),meet(r,t),meet(r,f),meet(l,f)];
  return q[1][0]-q[0][0]>w*.06&&q[3][1]-q[0][1]>h*.06?q:null;
}
async function fitSheet(){                            // -> was it found?
  const w=762, c=el('canvas',{width:w,height:w}), g=c.getContext('2d',{willReadFrequently:true}); g.drawImage(photo,0,0,w,w); const q=findSheet({w,h:w,d:g.getImageData(0,0,w,w).data}); if(!q) return false;
  await sheetDo({do:'outline',stock:q.map(p=>p.map(v=>R(v*BED/w,1)))}); return true;
}
async function findOnBed(){
  if(practising) return findOnScreen(); if(!await newSnapshot(true)) return; if(keepOut().length){commit({...doc,shapes:doc.shapes.filter(s=>layerOf(s).role!=='keep')}); pick([])} try{await photo.decode()}catch{return say('bad','The new bed snapshot couldn\'t be opened.')} await doing(3); let seen=false; try{seen=await fitSheet()}catch(e){return oops(e)} draw(); await doing(4); return findInPhoto(seen);       // for a sheet just put in: a new photo and map, its outline fitted, and nothing else left on the bed
}
async function findOnScreen(){                        // Emulated: the bed snapshot already there. The cutter isn't asked, and the sheet's map and outline stay
  if(!S.photo) return say('bad','This sheet has no bed snapshot to search.'); try{await photo.decode()}catch{return say('bad','The bed snapshot couldn\'t be opened.')} show.photo=true; menuState(); draw(); await doing(4); return findInPhoto();
}
async function findInPhoto(seen=true){                // seen: false when the sheet's edges weren't found, so the outline is the one from before
  const w=Math.min(1525,photo.naturalWidth), k=BED/w, src=el('canvas',{width:w,height:w}), g=src.getContext('2d',{willReadFrequently:true}); g.drawImage(photo,0,0,w,w); const img={w,h:w,d:g.getImageData(0,0,w,w).data}, o={tol:28,slat:3,least:15}, rim=S.stock.map(p=>[p[0]/k,p[1]/k]); let got=null;
  const b=G.box([G.line(rim,true)]), x0=Math.max(0,b.x-20), y0=Math.max(0,b.y-20), cw=Math.min(w,b.x+b.w+20)-x0, ch=Math.min(w,b.y+b.h+20)-y0, cv=el('canvas',{width:cw,height:ch,className:'wide'});
  const redo=()=>{got=findHoles(img,o,rim); const q=cv.getContext('2d'); q.setTransform(1,0,0,1,-x0,-y0); q.drawImage(src,0,0); q.lineWidth=4; for(const [l,c] of [[rim,'#39d0ff'],...(got||[]).map(h=>[h,'#ff4d1a'])]){q.beginPath(); for(const p of l) q.lineTo(...p); q.closePath(); q.strokeStyle=c; q.stroke()}}; redo(); let wait; const later=()=>{clearTimeout(wait); wait=setTimeout(redo,250)};
  const slide=(l,key,min,max)=>el('label',{},l,el('input',{type:'range',min,max,value:o[key],oninput:e=>{o[key]=+e.target.value; later()}}));
  $('steps').close(); const r=await ask('Find the holes in the sheet',(seen?'':'The sheet\'s edges weren\'t found, so this uses the outline you already had. If it\'s wrong, press Cancel, unlock the Sheet layer and drag the edges of the outline, then find the holes again. ')+'Blue is the sheet\'s outline and orange the holes. The holes go on the Keep out layer. You can correct both afterwards.',[{id:'m',label:'Extra margin, mm',value:.5}],[['Use these','ok'],['Cancel','']],el('div',{className:'wide',style:'display:grid;gap:8px'},cv,slide('How much the metal\'s color can vary','tol',8,70),slide('Ignore strips narrower than','slat',1,14),slide('Ignore holes smaller than','least',5,60))); clearTimeout(wait); if(!r) return; redo(); if(!got) return say('bad','No sheet was seen inside the outline. Is the outline in the right place, and is the arm out of the way?'); if(!(r.m>=0&&r.m<=20)) return say('bad','The margin can be 0 to 20 mm.');
  const holes=got.map(l=>fewer(l,1/k).map(p=>[p[0]*k,p[1]*k])).filter(h=>h.length>2);       // all of them, also where an old cut on the map already covers it: what was marked is what you get
  try{const inn=holes.length&&r.m?(await call('/offset',{...outgoing(holes.map(p=>pathShape([G.line(p,true)]))),d:r.m,join:'miter'})).paths:holes;
    const id=doc.layers.find(l=>l.role==='keep').id; commit({...doc,shapes:[...doc.shapes.filter(s=>s.layer!==id),...inn.map(p=>pathShape([G.line(p,true)],{layer:id,name:'hole'}))]}); pick([]);
    say('ok',inn.length?`Put ${inn.length} hole(s) on the Keep out layer.`:'No holes were found.',['Delete what isn\'t a hole, and draw what was missed on that layer.']); return true}catch(e){oops(e)}
}

// ------------------------------------------------ right-click on the bed: send the head there, to see where the red dot lands
const spot=el('div',{className:'menu',id:'spot',hidden:true}); document.body.append(spot); const unspot=()=>spot.hidden=true;
canvas.addEventListener('contextmenu',e=>{ if(turned){turned=false; return}
  if(aiming||lesson) return; const p=mm(e).map(v=>R(v,2)); if(p.some(v=>v<0||v>BED)) return unspot(); const why=practising?EMULATED:!M?.connected?'Connect to the cutter first':BUSYSTATES.includes(M.state)||M.busy?'Not while the cutter is busy':'';
  spot.replaceChildren(el('button',{disabled:!!why,title:why||'The head goes up, then moves so the red dot lands here',onclick:()=>{unspot(); canvas.focus({preventScroll:true}); jog({to:p})}},el('span',{textContent:'Move to here'}),el('kbd',{textContent:`X ${R(p[0],1)}  Y ${R(p[1],1)}`})),...(sel.length?[el('button',{title:'Fill the view with the selection',onclick:()=>{unspot(); canvas.focus({preventScroll:true}); zoomSel()}},el('span',{textContent:'Zoom to selection'}),el('kbd',{textContent:'Ctrl+Shift+E'}))]:[]));
  spot.hidden=false; spot.style.left=Math.min(e.clientX,innerWidth-spot.offsetWidth-6)+'px'; spot.style.top=Math.min(e.clientY,innerHeight-spot.offsetHeight-6)+'px';
});
addEventListener('pointerdown',e=>{if(!spot.contains(e.target)) unspot()},true); addEventListener('wheel',unspot,{capture:true,passive:true}); addEventListener('keydown',e=>{if(e.key==='Escape'&&!spot.hidden){e.stopImmediatePropagation(); unspot()}},true);
