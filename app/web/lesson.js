'use strict';
// "Cut your first part": a short lesson in the real screen, on the practice cutter, on a pretend sheet.
// The person's own drawing, sheet and practice cuts are put away first and come back untouched. A lesson can't reach the real cutter.
const Lesson=(()=>{
const SHEET=[[205,235],[405,235],[405,345],[205,345]], TAG={x:246,y:265,w:118,h:50}, WORDS={x:314,y:290,w:84,h:32}, SIZE=20;
let was=null, words=0, watch, step='', wrong='', moving=false;
const wait=ms=>new Promise(r=>setTimeout(r,ms)), text=()=>shape(words), state=()=>practiceOn?.state, label=t=>[...$('shapeBody').querySelectorAll('label')].find(l=>l.textContent.startsWith(t)), ownWork=()=>was.doc.shapes.some(s=>!['stock','guide','done'].includes(layerOf2(was.doc,s).role)), layerOf2=(d,s)=>d.layers.find(l=>l.id===s.layer)||d.layers[0];
const settled=()=>made&&!textNow.size&&!checking, oneTag=()=>settled()&&made.parts===1&&!trouble;

// Each step: what the card says, what glows, how it knows it's done, and what "Show me" does.
const button=id=>({target:()=>$(id),show:()=>$(id).click()});
const STEPS={
load:{n:1,title:'This is a sheet of steel, from above',body:'The orange lines are where the laser will cut: a name tag that says BOB. Press ▶ to send it to the practice cutter.',...button('pLoad'),done:()=>state()==='ready'&&'press'},
press:{n:1,title:'Loaded, but nothing is cutting yet',body:'Press the round button. On the real machine, this button is on the machine. Only it starts a cut.',...button('pPress'),done:()=>state()==='cutting'?'cut':state()==='finished'&&'fell'},
cut:{n:1,title:'Cutting',body:'The laser goes right through the steel. It cuts the insides first and the outside of the tag last, so the tag stays put until the end.',done:()=>state()==='finished'&&'fell'},
fell:{n:2,enter:()=>Loose.show({fall:true}),ready:()=>apart&&Loose.done(),title:'The middles fell out',body:'The middles of the B, the O and the B were cut all the way round. Nothing was holding them.',next:['Fix it','bridge']},
bridge:{n:3,enter:()=>{Loose.hide(); pick([words])},title:'Hold the middles in place',body:'A stencil bridge is a thin strip of metal left between a middle and the tag. In the panel on the right, type 2 for Stencil bridge and press Enter.',target:()=>label('Stencil bridge'),
  show:()=>{const i=label('Stencil bridge').querySelector('input'); i.value='2'; i.dispatchEvent(new Event('change'))},done:()=>sensible()&&oneTag()&&'load2',
  check:()=>!text().p.bridge||!settled()?'':text().p.bridge>4?'That\'s so wide it covers the letters. Try 2.':sensible()&&oneTag()?'':'That\'s too thin to hold anything. Try 2.'},
load2:{n:4,enter:()=>pick([]),title:'See the strips?',body:'The line at the bottom now says 1 part. Before, it was 6: the tag and five loose middles. Press ▶ again.',...button('pLoad'),done:()=>state()==='ready'&&'press2'},
press2:{n:4,title:'Ready again',body:'Press the round button to cut it.',...button('pPress'),done:()=>state()==='cutting'?'cut2':state()==='finished'&&'good'},
cut2:{n:4,title:'Cutting',body:'Same tag, but this time each middle keeps its strip.',done:()=>state()==='finished'&&'good'},
good:{n:4,enter:()=>Loose.show({fall:true}),ready:()=>apart&&Loose.done(),title:'A whole tag',body:'The letters dropped out and the middles stayed. Now make it yours.',next:['Put your name on it','name']},
name:{n:5,enter:()=>{Loose.hide(); pick([words]); setTimeout(()=>{$('words')?.focus(); $('words')?.select()},50)},title:'Type your name',body:'It goes in the Text box on the right. It shrinks to fit the tag, and the strips stay.',target:()=>label('Text'),
  show:async()=>{for(const w of ['S','SA','SAM']){$('words').value=w; $('words').dispatchEvent(new Event('input')); await wait(260)}},tidy:fit,ready:()=>named(),next:['Done','end'],
  check:()=>{const w=$('words')?.value.trim(); return !w||w==='BOB'||named()||!(settled()||trouble)?'':text().p.text.trim()!==w?'Those letters aren\'t in this font. Try others.':trouble||made?.parts!==1?'That one doesn\'t hold together. Try a shorter name.':''},
  hint:()=>named()&&made.notes.some(n=>n.startsWith('metal thinner'))?'The metal is very thin in places. It may not survive a real cut.':''},
end:{n:5,enter:()=>pick([]),title:'That\'s the whole job',body:'Draw it, check what comes loose, load it, and press the button on the machine. The real screen has more on it, but it works the same way.',end:true},
};
const ALL=5;
function named(){const w=$('words')?.value.trim(), t=text().p.text.trim(); return !!w&&w!=='BOB'&&t===w&&oneTag()&&fits()}
const sensible=()=>text().p.bridge>=1&&text().p.bridge<=4;
const gap=size=>R(Math.max(1.2,size*.07),2);        // enough steel between the letters
const fits=()=>{const b=boxOf(text()); return !!b&&b.w<=WORDS.w+.5&&b.h<=WORDS.h+.5};
function fit(){                                      // the name keeps to the middle of the tag, as big as it can be
  if(textNow.size||!text().p.text.trim()) return; const s=text(), b=boxOf(s); if(!b) return;
  const size=Math.max(4,Math.min(SIZE,R(s.p.size*Math.min(WORDS.w/b.w,WORDS.h/b.h),2))); if(Math.abs(size-s.p.size)>.15||!fits()&&size<s.p.size) return retext(words,{size,spacing:gap(size),bridge:R(Math.min(2,Math.max(1.2,size/9)),1)});
  const dx=WORDS.x-b.x-b.w/2, dy=WORDS.y-b.y-b.h/2; if(Math.hypot(dx,dy)>.05) commit({...doc,shapes:doc.shapes.map(o=>o.id===words?xf(o,G.move(dx,dy)):o)});
}

// ------------------------------------------------ the card
function card(){
  const s=STEPS[step], b=(t,f,o={})=>el('button',{textContent:t,onclick:f,...o}), row=el('div',{className:'row'},el('span',{className:'step',textContent:`Step ${s.n} of ${ALL}`}));
  if(s.end) row.append(b(ownWork()?'Back to my drawing':'Start with an empty bed',()=>leaveLesson(false)),b('Keep this tag',()=>leaveLesson(true),{className:'main'}));
  else{row.append(b('Leave',()=>leaveLesson(false))); if(s.show) row.append(b('Show me',showMe,{id:'showMe'})); if(s.next) row.append(b(s.next[0],()=>go(s.next[1]),{className:'main',id:'nextStep',disabled:!!s.ready&&!s.ready()}))}
  $('coach').replaceChildren(el('h2',{textContent:s.title}),el('p',{textContent:s.body}),el('p',{className:'bad',id:'coachBad',hidden:true}),row); $('coach').hidden=false;
}
function go(to){step=to; wrong=''; const s=STEPS[to]; $('pShape').open=true; s.enter?.(); $('pPractice').classList.toggle('off',!['load','press','cut'].includes(to.replace('2',''))); card(); dress(); s.target?.()?.scrollIntoView({block:'nearest'})}
function dress(){                                    // only what this step needs can be used, and it glows
  if(!lesson) return; const t=STEPS[step].target?.(); for(const e of document.querySelectorAll('.target')) if(e!==t) e.classList.remove('target'); t?.classList.add('target');
  for(const l of $('shapeBody').querySelectorAll('label')) l.inert=l!==t; for(const id of ['pLoad','pPress']) $(id).inert=$(id)!==t;
}
function beat(){
  if(!lesson||!step) return; const s=STEPS[step]; dress(); s.tidy?.();
  if(['failed','stopped','cancelled'].includes(state())&&/^(load|press|cut)/.test(step)&&!wrong&&lesson.tried!==practiceOn.no){lesson.tried=practiceOn.no; go(step.endsWith('2')?'load2':'load'); wrong='The practice cutter stopped. Load it again.'}
  const to=s.done?.(); if(to) return go(to); const n=$('nextStep'); if(n) n.disabled=!!s.ready&&!s.ready(); const m=s.check?.()||s.hint?.()||wrong, p=$('coachBad'); if(p&&p.textContent!==m){p.textContent=m; p.hidden=!m}
}
async function showMe(){
  if(moving) return; moving=true; const s=STEPS[step], at=step, t=s.target?.(), g=$('ghost'); $('showMe').disabled=true;
  try{if(t){const a=$('showMe').getBoundingClientRect(), b=t.getBoundingClientRect(), put=r=>g.style.transform=`translate(${r.left+r.width/2}px,${r.top+r.height/2}px)`; put(a); g.hidden=false; g.getBoundingClientRect(); put(b); await wait(1000)} if(lesson&&step===at) await s.show()}
  finally{moving=false; setTimeout(()=>g.hidden=true,500); if($('showMe')) $('showMe').disabled=false}
}

// ------------------------------------------------ in and out
async function start(){
  if(lesson) return; if(M?.connected){try{if(aiming) aim(false); setLive(''); await sawMachine(await drive('disconnect'))}catch(e){return oops(e)}}      // a lesson only uses the practice cutter; leaving it connects again
  while(textNow.size) await wait(30); if(player) endPreview(); Loose.hide(); useTool('select');
  const key=[...crypto.getRandomValues(new Uint8Array(12))].map(v=>v.toString(16).padStart(2,'0')).join('');
  let geo; try{geo=await textGeo({font:fontList.includes('Arial')?'Arial':fontList[0],size:SIZE,spacing:gap(SIZE),line:1.2,align:'left',bend:0,bridge:0,text:'BOB'}); await call('/lesson',{key,do:'info'})}catch(e){return oops(e)}
  clearTimeout(safe); clearTimeout(checkTimer); clearTimeout(poll); try{localStorage.setItem('metalfab-now',JSON.stringify({name:jobName,savedAs,doc:pack()}))}catch{}
  was={doc,sel,active,past,future,jobName,savedAs,saved,practiceCuts,run,practiceOn,S,ids,view:{...view},whole,show:{...show}};
  $('coach').dataset.kind=''; lesson={key}; S={...S,cuts:[],photo:null,stock:SHEET,sheet:{id:'lesson',name:'Practice sheet'}}; show={photo:false,cuts:true,grid:false,fill:false,path:false}; practiceCuts=[]; run=null; practiceOn=null;
  blank(); jobName='Your first part'; const p={font:fontList.includes('Arial')?'Arial':fontList[0],size:SIZE,spacing:gap(SIZE),line:1.2,align:'left',bend:0,bridge:0,text:'BOB'}, t=newShape('text',{p,geo}), b=boxOf(t); words=t.id;
  doc={...doc,shapes:[...doc.shapes,newShape('rect',{p:{w:TAG.w,h:TAG.h,r:6},m:G.move(TAG.x+TAG.w/2,TAG.y+TAG.h/2)}),newShape('ellipse',{p:{w:6,h:6},m:G.move(TAG.x+10,TAG.y+TAG.h/2)}),xf(t,G.move(WORDS.x-b.x-b.w/2,WORDS.y-b.y-b.h/2))]};
  for(const e of [document.querySelector('header'),$('bar'),$('tools'),canvas]) e.inert=true; document.body.classList.add('lesson'); $('loosebar').hidden=true;
  changed(); seenPractice(await pretend()); frame(); go('load'); watch=setInterval(beat,120);
}
function frame(){whole=false; const r=canvas.getBoundingClientRect(); view.k=Math.min(r.width/216,Math.max(120,r.height-230)/118); view.x=305-r.width/view.k/2; view.y=290-(r.height-215)/view.k/2; draw()}
async function leaveLesson(keep){
  if(keep&&ownWork()&&was.doc!==was.saved&&(await ask('Swap your drawing for the tag?','Your own drawing has changes that aren\'t saved.',[],[['Swap it','y'],['Go back','']]))?.button!=='y') return; if(!lesson) return;
  const mine=doc.shapes.filter(s=>layerOf(s).role==='cut'), key=lesson.key; clearInterval(watch); clearTimeout(poll); clearTimeout(checkTimer); textNow.clear(); Loose.hide(); step=''; lesson=null; call('/lesson',{key,do:'end'}).catch(()=>{});
  for(const e of [document.querySelector('header'),$('bar'),$('tools'),canvas,$('pLoad'),$('pPress')]) e.inert=false; document.body.classList.remove('lesson'); $('pPractice').classList.remove('off'); for(const e of document.querySelectorAll('.target')) e.classList.remove('target'); $('coach').hidden=true;
  ({doc,sel,active,past,future,jobName,savedAs,saved,practiceCuts,run,practiceOn,S,ids}=was); show=was.show; Object.assign(view,was.view); whole=was.whole; was=null; localStorage.setItem('sheetcut-welcome','seen');
  if(keep){blank(); const g=['tag'+Date.now().toString(36)]; ids=Math.max(ids,...mine.map(s=>s.id+1)); add(mine.map(s=>({...s,layer:active,group:g}))); jobName='My tag'}
  changed(); practiceOn=null; try{await seenPractice(await pretend())}catch(e){oops(e)} call('/machine').then(backToCutter).catch(oops); if(whole) wholeBed();
  if(keep){let put=0; try{put=(await placeOnStock(picked(),{gap:3,margin:4,turns:'none',corner:'front-left',n:1})).put}catch(e){oops(e)} note('This is the normal screen',(put?'Your tag is on your own sheet, clear of the earlier cuts on the map.':'There\'s no free spot on your sheet for the tag, so it isn\'t placed. Make it smaller or start a new sheet, then press Fit on stock.')+' The practice cutter is at the bottom of the panel on the right.')}
}

// ------------------------------------------------ the sheet, and the card on an empty bed
function steel(){const g=ctx.createLinearGradient(205,235,405,345); g.addColorStop(0,'#d3d9de'); g.addColorStop(.5,'#bfc7ce'); g.addColorStop(1,'#d0d6db'); ctx.fillStyle=g; ctx.fillRect(205,235,200,110)}
function note(title,body){$('coach').replaceChildren(el('h2',{textContent:title}),el('p',{textContent:body}),el('div',{className:'row'},el('button',{textContent:'OK',className:'main',onclick:()=>{$('coach').hidden=true}}))); $('coach').hidden=false; $('coach').dataset.kind='note'}
function welcome(){
  if(lesson||!S) return; const c=$('coach'), empty=!doc.shapes.some(s=>!['stock','guide','done'].includes(layerOf(s).role)), on=empty&&(c.dataset.kind==='welcome'&&!c.hidden||!localStorage.getItem('sheetcut-welcome')); if(c.dataset.kind==='note'&&!c.hidden) return;
  if(!on){if(c.dataset.kind==='welcome'){c.hidden=true; c.dataset.kind=''} return} if(c.dataset.kind==='welcome'&&!c.hidden) return; c.dataset.kind='welcome';
  c.replaceChildren(el('h2',{textContent:'New here?'}),el('p',{textContent:'Cut your first part on the practice cutter. It takes a few minutes, and nothing real is cut.'}),el('div',{className:'row'},el('button',{textContent:'No thanks',onclick:()=>{localStorage.setItem('sheetcut-welcome','seen'); c.hidden=true}}),el('button',{textContent:'Cut your first part',className:'main',onclick:()=>{c.dataset.kind=''; start()}}))); c.hidden=false; localStorage.setItem('sheetcut-welcome','seen');      // offered once; after that it's in the Help menu
}
addEventListener('resize',()=>{if(lesson) frame()});
return {start,steel,welcome,at:()=>step};
})();
