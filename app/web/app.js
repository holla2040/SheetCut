'use strict';
const $=id=>document.getElementById(id), BED=610, TOKEN=document.querySelector('meta[name=token]').content, R=(v,n=3)=>+(+v).toFixed(n);
const canvas=$('c'), ctx=canvas.getContext('2d');
let S, view={x:0,y:0,k:1}, whole=true, doc={shapes:[],layers:[]}, sel=[], active='L1', past=[], future=[], ids=1;
let show={photo:true,cuts:true,grid:true,fill:false,path:true}, jobName='', savedAs=null, saved=null, made=null, trouble=null, practiceCuts=[], player=null, run=null, tool=null, guides=[];

// ------------------------------------------------ talking to the program on this PC
// Only one window works at a time: the one opened last. The others step aside, so the phone and the cutter can't get another window's drawing
let mine='', asleep=false;
async function claim(){
  const id=Math.random().toString(36).slice(2); let was=null; try{was=sessionStorage.getItem('sheetcut-window')}catch{}
  const r=await call('/window',{window:id,was,reload:performance.getEntriesByType('navigation')[0]?.type==='reload'}); if(!r.yours) return sleep();
  mine=id; try{sessionStorage.setItem('sheetcut-window',id)}catch{} return true;
}
function sleep(){asleep=true; clearTimeout(safe); clearInterval(beat); location.replace('/other.html'); return false}
async function call(path,body){
  const r=await fetch(path,{method:body?'POST':'GET',headers:{'X-Token':TOKEN,...(mine?{'X-Window':mine}:{})},body:body&&JSON.stringify(body)}).catch(()=>null);
  if(!r) throw Error('The program has stopped. Start it again from its icon. This page then comes back by itself, with your drawing.');
  const d=await r.json(); if(d.asleep){sleep(); return new Promise(()=>{})} if(!r.ok) throw Object.assign(Error(d.error||'Something went wrong'),d); return d;
}
// Every start of the program has a new token, so a different one means it was restarted and this page is out of date.
const keepNow=()=>{if(S&&!lesson&&!asleep) try{localStorage.setItem('metalfab-now',JSON.stringify({name:jobName,savedAs,doc:pack()}))}catch{}};
async function restarted(){try{const t=(await (await fetch('/',{cache:'no-store'})).text()).match(/name="?token"? content="([^"]+)"/); if(t&&t[1]!==TOKEN){clearInterval(beat); location.reload()}}catch{}}
const beat=setInterval(restarted,3000);
// The pretend cutter. A lesson has one to itself; an answer that comes back after a lesson starts or ends is dropped.
let lesson=null;
async function pretend(body){const l=lesson, r=await (l?call('/lesson',{key:l.key,...(body||{do:'info'})}):call('/practice',body)); return l===lesson?r:new Promise(()=>{})}
function say(kind,head,items=[]){
  const b=document.createElement('b'); b.className=kind; b.textContent=b.title=head; $('say').replaceChildren(b);
  if(items.length){const u=document.createElement('ul'); for(const t of items){const l=document.createElement('li'); l.textContent=t; u.append(l)} $('say').append(u); b.textContent+=`  (${items.length} note${items.length>1?'s':''}: point here)`; u.className='fresh'; setTimeout(()=>u.className='',7000)}
}
const oops=e=>say('bad',e.message);
const el=(tag,at={},...kids)=>{const e=document.createElement(tag); for(const k in at) k.startsWith('on')?e[k]=at[k]:k in e&&k!=='list'?e[k]=at[k]:e.setAttribute(k,at[k]); e.append(...kids); return e};
const svgIcon=d=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;

// A small form in a dialog. fields: [{id,label,value,type:'number'|'text'|'select'|'tick',options}]. Resolves to values, or null.
function ask(title,text,fields=[],buttons=[['OK','ok'],['Cancel','']],extra){
  return new Promise(done=>{
    $('dt').textContent=title; $('dp').textContent=text; const inputs={};
    $('df').replaceChildren(...(extra?[extra]:[]),...fields.map(f=>{
      let i; if(f.type==='select') i=el('select',{},...f.options.map(([l,v])=>el('option',{value:v,textContent:l,selected:v===f.value})));
      else if(f.type==='area') i=el('textarea',{value:f.value??'',rows:8}); else i=el('input',f.type==='tick'?{type:'checkbox',checked:!!f.value}:{value:f.value??'',inputMode:f.type==='text'?'text':'decimal'});
      inputs[f.id]=[f,i]; if(f.oninput) i.oninput=()=>f.oninput(i.value);
      return el('label',{className:(f.type==='tick'?'tick wide':'')+(f.wide?' wide':'')},...(f.type==='tick'?[i,f.label]:[f.label,i]))}));
    $('db').replaceChildren(...buttons.map(([l,v],i)=>el('button',{textContent:l,value:v,className:i?'':'main'})));
    const d=$('dlg'); d.returnValue=''; d.onclose=()=>{
      canvas.focus({preventScroll:true}); if(!d.returnValue) return done(null); const out={button:d.returnValue};
      for(const k in inputs){const [f,i]=inputs[k]; out[k]=f.type==='tick'?i.checked:f.type==='select'||f.type==='text'||f.type==='area'?i.value:G.parse(i.value)}
      done(out)};
    d.showModal(); const first=$('df').querySelector('input,select'); first?.focus(); first?.select?.();
  });
}

// ------------------------------------------------ the drawing
// A shape never changes in place: edits make new shapes, so undo is just the old list.
const made4=new Map();
function geoOf(s){
  if(s.geo) return s.geo; const p=s.p, k=s.t+JSON.stringify(p); let g=made4.get(k);
  if(!g){g={paths:s.t==='rect'?G.rect(p.w,p.h,p.r):s.t==='ellipse'?G.ellipse(p.w,p.h):s.t==='poly'?G.polygon(p.n,p.r):G.star(p.n,p.r,p.q)}; if(made4.size>3000) made4.clear(); made4.set(k,g)} return g;
}
const boxes=new WeakMap(), drawn=new WeakMap(), snaps=new WeakMap(), geoIds=new WeakMap(); let geoNext=1;
const boxOf=s=>{let b=boxes.get(s); if(b===undefined) boxes.set(s,b=G.box(geoOf(s).paths,s.m)); return b};
function pathOf(s){
  let p=drawn.get(s); if(p) return p; p=new Path2D();
  for(const q0 of geoOf(s).paths){const q=G.mapPath(q0,s.m), n=q.n; if(!n.length) continue; p.moveTo(n[0][0],n[0][1]);
    for(const [a,b] of G.segs(q)) G.straight(a,b)?p.lineTo(b[0],b[1]):p.bezierCurveTo(a[4],a[5],b[2],b[3],b[0],b[1]); if(q.closed) p.closePath()}
  drawn.set(s,p); return p;
}
const snapPts=s=>{let p=snaps.get(s); if(!p){p=[]; const b=boxOf(s); if(b) p.push([b.x+b.w/2,b.y+b.h/2,'center']); for(const q of geoOf(s).paths) if(q.n.length<300) for(const [a,c] of G.segs(q)){p.push([...G.at(s.m,a[0],a[1]),'corner']); if(G.straight(a,c)) p.push([...G.at(s.m,(a[0]+c[0])/2,(a[1]+c[1])/2),'middle'])} else for(const e of q.n.slice(-1)) p.push([...G.at(s.m,e[0],e[1]),'end']); snaps.set(s,p)} return p};
const geoId=g=>{let i=geoIds.get(g); if(!i) geoIds.set(g,i='g'+geoNext++); return i};
const layerOf=s=>doc.layers.find(l=>l.id===s.layer)||doc.layers[0];
const shape=id=>doc.shapes.find(s=>s.id===id);
const picked=()=>{const m=new Map(doc.shapes.map(s=>[s.id,s])); return sel.map(i=>m.get(i)).filter(Boolean)};
const visible=s=>layerOf(s).show, unlocked=s=>visible(s)&&!layerOf(s).lock&&!s.lock, editable=s=>unlocked(s)&&(s.layer===active||across||sel.includes(s.id));      // only what's on the layer you're on can be picked, unless it's an Alt drag. What's picked already can be grabbed
const isSheet=s=>!!s.sheet, sheetOf=d=>d.shapes.find(isSheet);      // the sheet's outline, the only shape on the Sheet layer. It knows which sheet it belongs to
let across=false;                                   // during an Alt drag: pick from every layer that's showing and not locked
const newShape=(t,more)=>({id:ids++,t,m:[1,0,0,1,0,0],layer:active,group:[],...more});
const pathShape=(paths,more={})=>newShape('path',{geo:{paths},...more});
const selBox=()=>G.joinBox(picked().map(boxOf));
const family=s=>s.group.length?doc.shapes.filter(o=>o.group[0]===s.group[0]&&unlocked(o)).map(o=>o.id):[s.id];

const NOPIERCE={pierces:[],soft_len:0,soft_speed:5,soft_height:0,corner_power:0};
const guideLayer=()=>({id:'guide',name:'Guides (not cut)',color:GUIDE,...DEFAULTS,role:'guide'});
const sheetLayer=()=>({id:'stock',name:'Sheet',color:SHEETBLUE,...DEFAULTS,role:'stock',lock:true});      // the sheet's outline. Never cut, and locked until you want to change it
const keepLayer=()=>({id:'keep',name:'Keep out',color:'#ff3b30',...DEFAULTS,role:'keep'});      // every drawing has one
const doneLayer=()=>({id:'done',name:'Already cut',color:'#aab0b6',...DEFAULTS,role:'done'});      // so does this: the cuts recorded on the sheet
const DEFAULTS={role:'cut',on:true,show:true,lock:false,side:'auto',tabs:0,tab_size:0.5,overcut:0,lead_shape:'straight',lead_out:0,...NOPIERCE};
const SHEETBLUE='#0b2a9c', GUIDE='#ffffff', OLDGUIDE='#8b95a1';        // the old grey was too hard to see on the photo
const COLORS=['#2f7bff','#00c8c8','#9aa7ff','#ffb300','#e0dca0','#ffe600','#ff5fa2','#b08968'];
function newLayer(name,more={}){let n=1; while(doc.layers.some(l=>l.id==='L'+n)) n++; const k=Object.keys(S.materials)[0]; return {id:'L'+n,name:name||'Cut '+n,color:COLORS[(n-1)%COLORS.length],...DEFAULTS,material:k,...cutOf(S.materials[k]),...more}}
const cutOf=m=>({speed:m.speed,power:m.power,height:m.height,kerf:m.kerf,lead:m.lead,start:m.start,...Object.fromEntries(Object.entries(NOPIERCE).map(([k,v])=>[k,m[k]??v]))});
function blank(){
  doc={shapes:[],layers:[]}; doc.layers=[newLayer('Cut')]; active='L1';
  doc.layers.push(guideLayer(),keepLayer(),sheetLayer());
  doc.shapes=[stockShape()]; sel=[]; past=[]; future=[]; jobName=''; savedAs=null; saved=doc;
}
// The Already cut layer shows the cuts recorded on the sheet (S.cuts). They belong to the sheet, not the drawing: they aren't saved with it and can't be moved, but deleting one takes it off the sheet.
const cutNos=new Map(), cutCopies=new Map(); let cutQueue=Promise.resolve();
const cutShape=c=>c.shape??=(cutCopies.set(c.id,c),cutNos.has(c.id)||cutNos.set(c.id,-1-cutNos.size),{id:cutNos.get(c.id),t:'path',m:[1,0,0,1,0,0],layer:'done',group:[],name:c.name,cut:c.id,geo:{paths:c.lines.map(l=>{const p=[]; for(let i=0;i<l.length;i+=2) p.push([l[i],l[i+1]]); return G.line(p,false)})}});
function syncCuts(){
  const want=S.cuts.filter(c=>c.lines.length).map(cutShape), had=doc.shapes.filter(s=>s.cut), strays=doc.shapes.some(s=>!s.cut&&s.layer==='done'), layer=doc.layers.some(l=>l.role==='done');
  if(layer&&!strays&&had.length===want.length&&had.every((s,i)=>s===want[i])) return; const was=doc, ks=doc.layers.find(l=>l.role==='keep')?.id;
  const layers=layer?doc.layers:doc.layers.flatMap(l=>l.role==='stock'?[doneLayer(),l]:[l]); if(!layers.some(l=>l.role==='done')) layers.push(doneLayer());
  doc={layers,shapes:[...doc.shapes.filter(s=>!s.cut).map(s=>s.layer==='done'&&ks?{...s,layer:ks}:s),...want]}; if(saved===was) saved=doc;
}
function cutsOff(ids,off){                          // off the sheet, or back on it
  const on=new Set(ids); S.cuts=off?S.cuts.filter(c=>!on.has(c.id)):[...S.cuts,...ids.filter(i=>!S.cuts.some(c=>c.id===i)&&cutCopies.has(i)).map(i=>cutCopies.get(i))]; const at=S.sheet.id;
  for(const h of S.history) if(on.has(h.id)) h.off=off;
  for(const id of ids) cutQueue=cutQueue.then(async()=>{if(S.sheet.id!==at) return; const h=S.history.find(h=>h.id===id)||{}; try{await call('/sheet',{do:'cut',id,verdict:h.verdict||'',note:h.note||'',off})}catch(e){oops(e); await freshBed(await call('/state'))}});
}
function keepSheet(next){                           // a drawing always has one sheet outline, alone on the Sheet layer, however it was edited -> next, and what to tell the user
  const had=sheetOf(doc), stray=s=>s.layer==='stock'&&!isSheet(s), strays=next.shapes.some(stray); if(!had||!strays&&sheetOf(next)===had&&next.shapes.filter(isSheet).length===1) return [next];
  const now=next.shapes.find(s=>s.id===had.id&&isSheet(s))||sheetOf(next), p=now&&geoOf(now).paths, sound=now&&p.length===1&&p[0].closed&&p[0].n.length>2, kept=sound?(now.layer===had.layer?now:{...now,layer:had.layer}):had;
  return [{...next,shapes:[kept,...next.shapes.filter(s=>s!==now).map(s=>{const {sheet,...o}=s; return o.layer==='stock'?{...o,layer:'guide'}:isSheet(s)?o:s})]},!sound?'The sheet\'s outline stays. You can drag its corners and edges.':strays&&'The Sheet layer only holds the sheet\'s outline, so that went on Guides.'];
}
function commit(next,why){                          // every edit goes through here
  let no; if(next.shapes!==doc.shapes) [next,no]=keepSheet(next); const was=sheetOf(doc);
  if(next.shapes===doc.shapes&&next.layers===doc.layers) return; const now=new Set(next.shapes.map(s=>s.id)), gone=doc.shapes.filter(s=>s.cut&&!now.has(s.id)&&S.cuts.some(c=>c.id===s.cut)).map(s=>s.cut), fixed=next.shapes.some(s=>s.cut&&!doc.shapes.includes(s));
  past.push([doc,sel,gone.length?{ids:gone,off:true,sheet:S.sheet.id}:null]); if(past.length>300) past.shift(); future=[]; doc=next; if(gone.length) cutsOff(gone,true); changed(); if(sheetOf(doc)!==was) outlineDone(); if(no) say('bad',no); if(fixed) say('bad','Cuts stay where they were cut. You can only delete them.');
}
const edit=(f,more=[],keep=()=>true)=>{const on=new Set(sel); commit({...doc,shapes:[...doc.shapes.filter(s=>!on.has(s.id)||keep(s)).map(s=>on.has(s.id)?f(s):s),...more]})};
function add(shapes,select=true){commit({...doc,shapes:[...doc.shapes,...shapes]}); if(select) pick(shapes.map(s=>s.id))}
function swap(list,shapes){const off=new Set(list.map(s=>s.id)); let i=doc.shapes.findIndex(s=>off.has(s.id)); const rest=doc.shapes.filter(s=>!off.has(s.id)); if(i<0) i=rest.length; commit({...doc,shapes:[...rest.slice(0,i),...shapes,...rest.slice(i)]}); pick(shapes.map(s=>s.id))}
function undo(from,to){if(!from.length) return; const [d,s,o]=from.pop(), op=o?.sheet===S.sheet.id?o:null; to.push([doc,sel,op]); const was=sheetOf(doc); doc=d; sel=s; if(sheetOf(doc)?.sheet!==S.sheet.id) doc={...doc,shapes:[stockShape(),...doc.shapes.filter(s=>!isSheet(s))]}; if(op) cutsOff(op.ids,from===past?!op.off:op.off); changed(); if(sheetOf(doc)!==was) outlineDone()}
function pick(list){const have=new Set(doc.shapes.map(s=>s.id)); sel=[...new Set(list)].filter(i=>have.has(i)); const s=shape(sel[sel.length-1]); if(s) active=s.layer; panels(); draw()}
function changed(){Loose.hide(); syncCuts(); const have=new Set(doc.shapes.map(s=>s.id)); sel=sel.filter(i=>have.has(i)); if(!doc.layers.some(l=>l.id===active)) active=doc.layers.find(l=>l.role==='cut').id; tool?.changed?.(); panels(); draw(); check(); keepSafe()}
const xf=(s,M)=>{                                    // move, scale or turn a shape; plain rectangles keep their corner radius
  const m=G.mul(M,s.m); if(s.t==='rect'&&!m[1]&&!m[2]&&(Math.abs(m[0])!==1||Math.abs(m[3])!==1)) return {...s,m:[Math.sign(m[0]),0,0,Math.sign(m[3]),m[4],m[5]],p:{...s.p,w:s.p.w*Math.abs(m[0]),h:s.p.h*Math.abs(m[3])},...(s.start?{start:[s.start[0]*Math.abs(m[0]),s.start[1]*Math.abs(m[3])]}:{})}; return {...s,m}};
const transform=M=>edit(s=>xf(s,M));

// ------------------------------------------------ keeping, saving, opening
function pack(d=doc){const geos={}; return {metalfab:2,layers:d.layers,active,shapes:d.shapes.filter(s=>!s.cut).map(({geo,...s})=>geo?(geos[geoId(geo)]=geo.paths,{...s,geo:geoId(geo)}):s),geos}}
function unpack(d){
  if(d.metalfab!==2||!Array.isArray(d.shapes)||!Array.isArray(d.layers)) throw Error("that isn't a job saved by this program");
  const g={}; for(const k in d.geos) g[k]={paths:d.geos[k]}; const base=newLayer('x');
  past=[]; future=[]; sel=[]; doc={layers:d.layers.map(l=>({...base,...l,...(l.role==='guide'&&l.color===OLDGUIDE?{color:GUIDE}:{}),...(l.role==='cut'&&['#ff4d1a','#00e5e5','#a566ff','#ff2bd6'].includes(l.color)?{color:COLORS[0]}:{}),...(l.role==='keep'&&['#ffe600','#c4c8cc','#3d5cff'].includes(l.color)?{color:'#ff3b30'}:{})})),shapes:d.shapes.map(s=>({...s,m:s.m||[1,0,0,1,0,0],group:s.group||[],...(s.geo?{geo:g[s.geo]}:{})})).filter(s=>s.geo||s.p)}; ids=Math.max(0,...doc.shapes.map(s=>s.id))+1; active=d.active||doc.layers[0].id;
  if(!doc.layers.some(l=>l.role==='keep')) doc={...doc,layers:[...doc.layers,keepLayer()]};
  if(doc.layers.some(l=>l.id==='found')){const id=doc.layers.find(l=>l.role==='keep').id; doc={layers:doc.layers.filter(l=>l.id!=='found'),shapes:doc.shapes.map(s=>s.layer==='found'?{...s,layer:id}:s)}; if(active==='found') active=id}      // drawings from before the Keep out layer
  if(!doc.layers.some(l=>l.role==='guide')) doc={...doc,layers:[...doc.layers,guideLayer()]};
  const rim=doc.layers.find(l=>l.role==='stock'); doc={layers:[...doc.layers.filter(l=>l.role!=='stock'),{...sheetLayer(),...(rim&&rim.color!=='#39d0ff'?{color:rim.color}:{})}],shapes:doc.shapes.filter(s=>!isSheet(s)&&layerOf(s).role!=='stock')}; doc.shapes=[stockShape(),...doc.shapes];      // always the sheet that's on the bed now.
  saved=doc;
}
let safe; function keepSafe(){if(lesson||asleep) return; clearTimeout(safe); safe=setTimeout(()=>{try{localStorage.setItem('metalfab-now',JSON.stringify({name:jobName,savedAs,doc:pack()}))}catch{}},800)}
function outgoing(shapes,more={}){const geos={}; return {geos,shapes:shapes.map(s=>{const g=geoOf(s),k=geoId(g); geos[k]=g.paths; const l=layerOf(s); return {geo:k,m:s.m,layer:s.layer,...(s.side&&s.side!=='auto'?{side:s.side}:{}),...(s.start?{start:s.start}:{}),color:l.color,name:l.name}}),...more}}
// Keep out areas, drawn by hand: parts stay clear of them as they do of old holes. A line that wasn't closed counts as closed
const keepOut=()=>doc.shapes.filter(s=>layerOf(s).role==='keep').map(s=>({...toPath(s),geo:{paths:toPath(s).geo.paths.map(q=>({...q,closed:true}))}}));
const cutting=()=>doc.shapes.filter(s=>{const l=layerOf(s); return l.role==='cut'&&l.on});
function job(){const c=cutting(), layers={}; for(const l of doc.layers) if(l.role==='cut'&&l.on) layers[l.id]=l; return {...outgoing(c),layers,ids:c.map(s=>s.id)}}
const exportShapes=()=>{const p=picked(); const q=(p.length?p:cutting()).map(s=>s); const o=outgoing(q); o.shapes.forEach(s=>s.layer=s.name); return o};
async function save(as,overwrite=false){                // savedAs = the job this drawing came from; any other name asks before replacing
  let name=jobName; if(as||!name){const r=await ask('Save job','The drawing and its G-code go in the jobs folder.',[{id:'n',label:'Name',type:'text',value:name||'',wide:true}],[['Save','ok'],['Cancel','']]); if(!r||!r.n.trim()) return; overwrite=overwrite||r.n.trim()===savedAs; name=r.n.trim()}
  try{
    while(textNow.size) await new Promise(r=>setTimeout(r,30));
    const now=doc, r=await call('/save',{...job(),name,doc:pack(),overwrite:overwrite||(!as&&name===savedAs)});
    if(r.exists){if((await ask('Replace it?',`A job called "${r.name}" already exists.`,[],[['Replace','y'],['Cancel','']]))?.button==='y'){jobName=r.name; return save(false,true)} return}
    jobName=savedAs=r.name; saved=now; panels(); keepSafe();
    r.gcode?say('ok','Saved '+r.gcode,['The drawing is beside it, so you can open it again and change it.']):say('bad',`Saved the drawing, but there's no G-code: ${r.why}`);
  }catch(e){oops(e)}
}
const leave=async()=>doc===saved||!doc.shapes.some(s=>!isSheet(s)&&layerOf(s).role!=='done')||(await ask('Leave this drawing?','It has changes that aren\'t saved.',[],[['Leave it','y'],['Go back','']]))?.button==='y';
async function openJob(name){try{const r=await call('/job',{name}), areas=doc.shapes.filter(s=>layerOf(s).role==='keep'); unpack(r.doc);
    if(areas.length){const id=doc.layers.find(l=>l.role==='keep').id; doc={...doc,shapes:[...doc.shapes.filter(s=>layerOf(s).role!=='keep'),...areas.map(s=>({...s,id:ids++,layer:id}))]}; saved=doc}      // they're about the sheet on the bed, so they stay, and replace the job's own
    jobName=savedAs=name; toCut(); changed(); wholeBed()}catch(e){oops(e)}}
async function browse(){
  try{const r=await call('/jobs'); if(!r.jobs.length) return say('','No saved jobs yet. Open drawing brings in DXF, SVG, LightBurn, Illustrator and PDF files.');
    const list=el('div',{id:'jobList',className:'wide'},...r.jobs.map(j=>el('button',{value:j.name,title:j.gcode?'':'No G-code yet'},el('span',{textContent:j.name}),el('small',{textContent:new Date(j.time*1000).toLocaleString([],{dateStyle:'medium',timeStyle:'short'})}))));
    const p=ask('Open a saved job','',[],[['Cancel','']],list); $('db').firstChild.className=''; list.firstChild.focus(); const v=await p;      // a click on a row opens it
    if(v&&await leave()) openJob(v.button)}catch(e){oops(e)}
}
const bytesOf=b=>{const u=new Uint8Array(b), out=[]; for(let i=0;i<u.length;i+=32768) out.push(String.fromCharCode(...u.subarray(i,i+32768))); return out.join('')};       // one character per byte
function toCut(){                                   // what you open is to be cut, so leave Guides, Keep out and the like first. A cut layer you're already on stays
  const c=doc.layers.filter(l=>l.role==='cut'); if(!c.some(l=>l.id===active)) active=(c.find(l=>l.show&&!l.lock)||c[0]).id;
}
async function openFile(f){if(lesson) return say('','Leave the lesson first, then open your file.');
  if(/\.(png|jpe?g|webp|bmp)$/i.test(f.name)) return traceFile(f);
  const text=/\.(pdf|ai)$/i.test(f.name)?bytesOf(await f.arrayBuffer()):await f.text();
  if(/\.json$/i.test(f.name)){try{const d=JSON.parse(text); if(!await leave()) return; unpack(d); jobName=f.name.replace(/(\.mfab)?\.json$/i,''); savedAs=null; toCut(); changed(); wholeBed()}catch(e){say('bad',`${f.name} wasn't opened: ${e.message}`)} return}
  let units=null;
  for(;;) try{
    say('',`Opening ${f.name}…`); const r=await call('/import',{name:f.name,text,units}); toCut(); const g='i'+Date.now().toString(36);
    let shapes=r.shapes.map(p=>pathShape(p,{group:r.shapes.length>1?[g]:[],layer:active}));
    const b=G.joinBox(shapes.map(boxOf)), w=canvas.clientWidth/view.k, h=canvas.clientHeight/view.k, mid=(v,s)=>Math.min(Math.max(v,s/2),Math.max(s/2,BED-s/2));
    const M=G.move(mid(view.x+w/2,b.w)-b.x-b.w/2,mid(view.y+h/2,b.h)-b.y-b.h/2); shapes=shapes.map(s=>xf(s,M));
    if(!jobName&&!doc.shapes.some(s=>layerOf(s).role==='cut')) jobName=f.name.replace(/\.(svg|dxf|lbrn2?|ai|pdf)$/i,'');
    add(shapes); if(r.notes.length) setTimeout(()=>say('ok',`Opened ${f.name}`,r.notes),50); return;
  }catch(e){
    if(!(e.units&&!units)) return say('bad',`${f.name} wasn't opened: ${e.message}`);
    units=(await ask('What size is it?',`${f.name} doesn't say what one unit is.`,[],[['Millimeters','mm'],['Inches','in'],['Centimeters','cm'],...(/svg$/i.test(f.name)?[['Pixels (96 per inch)','px']]:[]),['Cancel','']]))?.button; if(!units) return check();
  }
}
async function exportAs(format){
  try{const r=await call('/export',{...exportShapes(),format}); const a=el('a',{href:URL.createObjectURL(new Blob([r.text],{type:format==='svg'?'image/svg+xml':'application/dxf'})),download:(jobName||'drawing')+'.'+format}); document.body.append(a); a.click(); a.remove(); setTimeout(()=>URL.revokeObjectURL(a.href),9000);
    say('ok',`Exported ${sel.length?'the selected shapes':'everything on the cut layers'} as ${format.toUpperCase()}, in millimeters.`)}catch(e){oops(e)}
}

// ------------------------------------------------ checking: builds the real cutting file in memory after every change
let checkTimer, checking=false, again=false;
function check(){made=null; trouble=null; clearTimeout(checkTimer); const n=cutting().length; if(!n){practiceButtons(); machinePanel(); return say('',"Draw something, or open a drawing.")} checkTimer=setTimeout(runCheck,n>400?900:300)}
async function runCheck(){
  if(checking){again=true; return} checking=true; const at=doc; let r,e; say('','Checking…'); const j=job(); try{r=await call('/make',j)}catch(x){e=x}
  checking=false; if(again||at!==doc){again=false; if(cutting().length) runCheck(); return}
  if(e){trouble={ids:new Set((e.shapes||[]).map(i=>j.ids[i])),at:e.at,why:e.message}; say('bad','This can\'t be cut yet: '+e.message)}
  else{made=r; const warn=[...worries(),...r.warnings]; say(warn.length?'bad':'ok',`${warn.length?'Check first':'Ready'}: ${r.parts} part(s), ${r.holes} cutout(s), ${(r.cut_mm/1000).toFixed(2)} m of cutting, roughly ${clock(r.seconds)}, averaging ${r.average} mm/s.`,[...warn,...r.notes])}
  practiceButtons(); machinePanel(); draw();
}
const clock=s=>s<90?`${Math.round(s)} s`:s<5400?`${(s/60).toFixed(1)} min`:`${(s/3600).toFixed(1)} h`;
function worries(){                                 // things a file check can't refuse, but you'd want to know
  const out=[], c=cutting(), stock=doc.shapes.filter(isSheet);
  const off=[], hit=new Set(), sheet=stock.map(pathOf), sp=stock.flatMap(s=>geoOf(s).paths.map(p=>G.flat(G.mapPath(p,s.m),.1)));
  const old=[...S.cuts,...practiceCuts].flatMap(q=>(q.gone??=solids(q)));
  const keep=keepOut().flatMap(s=>geoOf(s).paths.map(q=>{const p=G.flat(q,.1).map(v=>[v[0],v[1]]), b=G.box([G.line(p,true)]); return {p,keep:true,b:[b.x,b.y,b.x+b.w,b.y+b.h]}})), kept=new Set();
  for(const s of c){const b=boxOf(s); if(!b) continue; const pts=geoOf(s).paths.flatMap(p=>G.flat(G.mapPath(p,s.m),.1)), st=Math.max(1,Math.floor(pts.length/150));
    if(keep.some(q=>pts.some(([x,y])=>inPoly(q.p,x,y))||crossing(s,q)||inPoly(pts,...q.p[0]))) kept.add(s.id);
    let o=false,h=false; for(let i=0;i<pts.length;i+=st){const [x,y]=pts[i]; if(sp.length&&!sp.some(q=>inPoly(q,x,y))) o=true; if(!h) for(const q of old) if(x>=q.b[0]&&x<=q.b[2]&&y>=q.b[1]&&y<=q.b[3]&&inPoly(q.p,x,y)){h=true; break}}
    if(!h) for(const q of old) if(q.p.length&&b.x<=q.b[0]&&b.x+b.w>=q.b[2]&&b.y<=q.b[1]&&b.y+b.h>=q.b[3]&&inPoly(pts,q.p[0][0],q.p[0][1])){h=true;break}
    if(!h) h=old.some(q=>crossing(s,q));               // a long straight side can cross a hole with no corner in it
    if(o) off.push(s.id); if(h) hit.add(s.id)}
  if(hit.size) out.push(`${hit.size} shape(s) overlap metal that's already cut out`); if(off.length) out.push(`${off.length} shape(s) go past the stock outline`);
  if(kept.size) out.push(`${kept.size} shape(s) are in a keep out area`);
  trouble=hit.size||off.length||kept.size?{ids:new Set([...hit,...off,...kept]),warn:true}:null;
  const off2=doc.layers.filter(l=>l.role==='cut'&&l.on&&c.some(s=>s.layer===l.id)&&drifted(l)); if(off2.length) out.push(`${off2.map(l=>l.name).join(', ')}: the numbers don't match that material's locked ones. Reset puts them back`);
  const hand=[...new Set(c.map(s=>{const m=handOf(layerOf(s)); return m?`focus ${m.focus}, ${m.psi} PSI`:''}).filter(Boolean))]; if(hand.length>1) out.push(`the layers need different hand settings (${hand.join(' / ')}); cut them as separate jobs`);
  const long=c.filter(s=>s.geo?.over).length; if(long) out.push(`${long} text(s) are longer than their line, so some letters run off the end`);
  const late=staleDates(); if(late) out.push(`${late} text(s) show an earlier date. Shape > Put today's date in updates them`);
  return out;
}
const solids=c=>c.solid.map(a=>{const p=[]; for(let i=0;i<a.length;i+=2) p.push([a[i],a[i+1]]); const b=G.box([G.line(p,true)]); return {p,b:[b.x,b.y,b.x+b.w,b.y+b.h]}});     // outlines of the metal that's gone; app/stock.py works them out
function crossing(s,q){                              // does any side of this shape run into that old hole?
  const [x0,y0,x1,y1]=q.b, sd=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
  return geoOf(s).paths.some(p=>{const l=G.flat(G.mapPath(p,s.m),.1), n=l.length; for(let i=p.closed?0:1;i<n;i++){const a=l[(i+n-1)%n], b=l[i]; if(Math.max(a[0],b[0])<x0||Math.min(a[0],b[0])>x1||Math.max(a[1],b[1])<y0||Math.min(a[1],b[1])>y1) continue;
    for(let j=0,k=q.p.length-1;j<q.p.length;k=j++){const c=q.p[k], d=q.p[j]; if(sd(a,b,c)*sd(a,b,d)<0&&sd(c,d,a)*sd(c,d,b)<0) return true}} return false});
}
function inPoly(p,x,y){let r=false; for(let i=0,j=p.length-1;i<p.length;j=i++) if((p[i][1]>y)!==(p[j][1]>y)&&x<(p[j][0]-p[i][0])*(y-p[i][1])/(p[j][1]-p[i][1])+p[i][0]) r=!r; return r}

// ------------------------------------------------ drawing the bed
const photo=new Image(); let due=false;
const draw=()=>{if(!due){due=true; requestAnimationFrame(paint)}};
const toScreen=(x,y)=>[(x-view.x)*view.k,(y-view.y)*view.k], mm=e=>{const r=canvas.getBoundingClientRect(); return [view.x+(e.clientX-r.left)/view.k,view.y+(e.clientY-r.top)/view.k]};
const cutPaths=c=>c.p2d??=(()=>{const a=new Path2D(); for(const l of c.lines){a.moveTo(l[0],l[1]); for(let i=2;i<l.length;i+=2) a.lineTo(l[i],l[i+1])} return a})();
const solidPath=c=>c.fill??=(()=>{const a=new Path2D(); for(let {p} of c.gone??=solids(c)) if(p.length){if(G.area(p)<0) p=[...p].reverse(); a.moveTo(...p[0]); for(const q of p) a.lineTo(...q); a.closePath()} return a})();
const KEEPSHADE=.3;
function paint(){
  due=false; if(!S) return; const r=canvas.getBoundingClientRect(), dpr=devicePixelRatio||1, W=Math.round(r.width*dpr), H=Math.round(r.height*dpr); if(canvas.width!==W||canvas.height!==H){canvas.width=W; canvas.height=H}
  const px=1/view.k; ctx.setTransform(1,0,0,1,0,0); ctx.fillStyle='#0e0f10'; ctx.fillRect(0,0,W,H); ctx.setTransform(dpr*view.k,0,0,dpr*view.k,-view.x*view.k*dpr,-view.y*view.k*dpr);
  ctx.fillStyle='#17191b'; ctx.fillRect(0,0,BED,BED); if(lesson) Lesson.steel(); if(show.photo&&photo.complete&&photo.naturalWidth) ctx.drawImage(photo,0,0,BED,BED); if(overlay){ctx.drawImage(overlay.c,overlay.x,overlay.y,overlay.w,overlay.h); ctx.strokeStyle='#ff2d2d'; ctx.lineWidth=2*px; ctx.strokeRect(overlay.x,overlay.y,overlay.w,overlay.h)} const spot=aimRect()||!overlay&&awaited; if(spot){if(aiming){ctx.fillStyle='rgba(255,45,45,.12)'; ctx.fillRect(...spot)} ctx.strokeStyle='#ff2d2d'; ctx.lineWidth=2*px; ctx.strokeRect(...spot)}
  const seen=b=>b&&b.x<=view.x+r.width*px&&b.x+b.w>=view.x&&b.y<=view.y+r.height*px&&b.y+b.h>=view.y;
  if(show.cuts&&(apart||doc.layers.find(l=>l.role==='done')?.show!==false)) for(const c of apart?S.cuts:[...S.cuts,...practiceCuts]){ctx.fillStyle=practiceCuts.includes(c)?'#4a2200cc':'#000b'; ctx.fill(solidPath(c)); ctx.strokeStyle=practiceCuts.includes(c)?'#ff9a4d':'#aab0b6'; ctx.lineWidth=px; ctx.stroke(cutPaths(c))}
  if(show.grid) grid(r,px);
  if(apart) return Loose.paint(px);
  const on=new Set(sel), live=player||run?.live, list=doc.shapes.filter(s=>visible(s)&&(!s.cut||show.cuts)&&seen(boxOf(s)));
  if(show.fill){const f=new Path2D(); for(const s of list) if(layerOf(s).role==='cut') f.addPath(pathOf(s)); ctx.fillStyle='#c9d2da66'; ctx.fill(f,'evenodd')}
  for(const s of list) if(layerOf(s).role==='keep'){ctx.globalAlpha=KEEPSHADE; ctx.fillStyle=layerOf(s).color; ctx.fill(pathOf(s))}
  ctx.globalAlpha=live?.3:1; const real=!live&&show.path&&made, close=real&&nearLine();
  for(const s of list){const l=layerOf(s), rim=isSheet(s), bad=trouble?.ids.has(s.id); ctx.globalAlpha=l.role==='keep'&&!on.has(s.id)?KEEPSHADE:live?.3:1; ctx.strokeStyle=bad?(Math.floor(Date.now()/400)%2&&!trouble.warn?'#fff':'#ff2d2d'):l.color; ctx.lineWidth=(close&&l.role==='cut'&&l.on?4.5:on.has(s.id)?1.7:bad?2.5:1.4)*px; if(l.role==='guide'||rim){ctx.save(); ctx.setLineDash([]); ctx.strokeStyle=rim?'#fffb':'#000c'; ctx.lineWidth=4.5*px; ctx.stroke(pathOf(s)); ctx.restore(); ctx.lineWidth=2.2*px} ctx.setLineDash(rim?[]:l.role==='guide'?[8*px,4*px]:l.on?[]:[1.5*px,4*px]); if(on.has(s.id)){ctx.save(); ctx.strokeStyle='#fff'; ctx.lineWidth=(close?7:3.4)*px; ctx.globalAlpha*=.3; ctx.stroke(pathOf(s)); ctx.restore()} ctx.stroke(pathOf(s))}
  ctx.setLineDash([]); ctx.globalAlpha=1;
  if(trouble?.at){const [x,y]=trouble.at; ctx.strokeStyle='#ff2d2d'; ctx.lineWidth=2.5*px; ctx.beginPath(); ctx.arc(x,y,14*px,0,7); ctx.stroke()}
  if(player) timeDraw(player.moves,player.t,px); else if(run?.live) timeDraw(run.moves,run.at,px); else if(real) realCut(made,px,close);
  if(!player){tool?.draw?.(px)} drawPlus(px);
  for(const g of guides){ctx.strokeStyle='#ff4fd8'; ctx.lineWidth=px; ctx.beginPath(); ctx.moveTo(g[0],g[1]); ctx.lineTo(g[2],g[3]); ctx.stroke()}
  if(trouble&&!trouble.warn&&trouble.ids.size) setTimeout(draw,420);
}
function grid(r,px){
  const k=view.k, step=k>40?1:k>6?10:50, big=step*5; ctx.lineWidth=px*.6;
  for(const [s,c] of [[step,'#35a8e022'],[step===50?50:big,'#35a8e066']]){ctx.strokeStyle=c; ctx.beginPath(); const x0=Math.max(0,Math.floor(view.x/s)*s), x1=Math.min(BED,view.x+r.width*px), y0=Math.max(0,Math.floor(view.y/s)*s), y1=Math.min(BED,view.y+r.height*px);
    for(let x=x0;x<=x1;x+=s){ctx.moveTo(x,Math.max(0,view.y)); ctx.lineTo(x,y1)} for(let y=y0;y<=y1;y+=s){ctx.moveTo(Math.max(0,view.x),y); ctx.lineTo(x1,y)} ctx.stroke()}
  ctx.strokeStyle='#35a8e0'; ctx.lineWidth=px; ctx.strokeRect(0,0,BED,BED);
  ctx.save(); const d=devicePixelRatio||1; ctx.setTransform(d,0,0,d,0,0); ctx.font='11px Segoe UI, sans-serif'; ctx.fillStyle='#9bd8f7'; const e=step===50?50:big;
  for(let v=0;v<=BED;v+=e){const [x]=toScreen(v,0), [,y]=toScreen(0,v), ox=Math.max(2,toScreen(0,0)[0]+3), oy=Math.max(11,toScreen(0,0)[1]+11); if(x>18&&x<r.width) ctx.fillText(v,x+3,oy); if(y>18&&y<r.height&&v) ctx.fillText(v,ox,y-3)} ctx.restore();
}
const JOG='#ff2bd6';
function jogs(j,px){                                // the moves between cuts, laser off, with an arrow for the direction
  const a=new Path2D(), h=new Path2D(); for(const m of j.moves) if(m[0]==='rapid') for(let i=2;i+3<m.length;i+=2){const [x,y,u,v]=m.slice(i,i+4), d=Math.hypot(u-x,v-y); if(!d) continue; a.moveTo(x,y); a.lineTo(u,v);
    if(d*view.k>26){const ex=(u-x)/d, ey=(v-y)/d, c=(x+u)/2+ex*5*px, e=(y+v)/2+ey*5*px, L=11*px, s=4.5*px; h.moveTo(c,e); h.lineTo(c-ex*L-ey*s,e-ey*L+ex*s); h.lineTo(c-ex*L+ey*s,e-ey*L-ex*s); h.closePath()}}
  ctx.setLineDash([]); ctx.strokeStyle='#0009'; ctx.lineWidth=3.4*px; ctx.stroke(a); ctx.setLineDash([6*px,4*px]); ctx.strokeStyle=JOG; ctx.lineWidth=1.6*px; ctx.stroke(a); ctx.setLineDash([]); ctx.strokeStyle='#000'; ctx.lineWidth=px; ctx.fillStyle=JOG; ctx.fill(h); ctx.stroke(h);
  const f=j.moves.find(m=>m[0]!=='rapid'); if(f){ctx.beginPath(); ctx.arc(f[2],f[3],6*px,0,7); ctx.fillStyle='#fff'; ctx.fill(); ctx.stroke(); ctx.beginPath(); ctx.arc(f[2],f[3],3*px,0,7); ctx.fillStyle=JOG; ctx.fill()}
}
const CUTLINE='#39ff14', nearLine=()=>Math.max(0,...doc.layers.filter(l=>l.role==='cut'&&l.on).map(l=>l.side==='line'?0:l.kerf))/2*view.k<4;
function realCut(j,px,close){                       // where the laser really goes, lead-ins included, over the drawn line
  const a=j.p2d??=(()=>{const a=new Path2D(); for(const m of j.moves) if(m[0]!=='rapid'){a.moveTo(m[2],m[3]); for(let i=4;i<m.length;i+=2) a.lineTo(m[i],m[i+1])} return a})();
  jogs(j,px); for(const [x,y,u,v] of j.over){ctx.strokeStyle='#ff2d2d'; ctx.lineWidth=3*px; ctx.beginPath(); ctx.moveTo(x,y); ctx.lineTo(u,v); ctx.stroke()}
  ctx.strokeStyle='#ffb300'; ctx.lineWidth=1.5*px; for(const [x,y] of j.marks){ctx.beginPath(); ctx.arc(x,y,7*px,0,7); ctx.stroke()}
  if(!close){ctx.strokeStyle='#000a'; ctx.lineWidth=3.6*px; ctx.stroke(a)} ctx.strokeStyle=CUTLINE; ctx.lineWidth=(close?1.5:1.8)*px; ctx.stroke(a);
  ctx.fillStyle=CUTLINE; ctx.strokeStyle='#000'; ctx.lineWidth=px;
  for(const [x,y,u,v,w] of j.leads||[]){const d=Math.hypot(x-u,y-v); if(!d) continue; const ex=(x-u)/d, ey=(y-v)/d; ctx.beginPath();
    if(d*view.k>=9) ctx.arc(x,y,3*px,0,7); else if(w*view.k>30){const h=10*px, s=4*px; ctx.moveTo(u,v); ctx.lineTo(u+ex*h-ey*s,v+ey*h+ex*s); ctx.lineTo(u+ex*h+ey*s,v+ey*h-ex*s); ctx.closePath()} else continue; ctx.fill(); ctx.stroke()}
}
function timeDraw(moves,t,px){                  // the job as cut up to time t
  let now=0, head=null; const cut=new Path2D(), go=new Path2D(), todo=new Path2D(), starts=[];
  for(const m of moves){const d=m[1], a=m[0]==='rapid'?go:cut, begin=now; now+=d; if(m[0]==='rapid'&&begin>t) continue;
    const pts=m, n=m.length; let end=n; if(now>t&&begin<=t){let L=0; for(let i=4;i<n;i+=2) L+=Math.hypot(m[i]-m[i-2],m[i+1]-m[i-1]); let go=L*(d?(t-begin)/d:1); a.moveTo(m[2],m[3]); for(let i=4;i<n;i+=2){const s=Math.hypot(m[i]-m[i-2],m[i+1]-m[i-1]); if(s>=go){const f=s?go/s:0; head=[m[i-2]+(m[i]-m[i-2])*f,m[i-1]+(m[i+1]-m[i-1])*f]; a.lineTo(...head); break} go-=s; a.lineTo(m[i],m[i+1])} if(m[0]!=='rapid'){todo.moveTo(m[2],m[3]); for(let i=4;i<n;i+=2) todo.lineTo(m[i],m[i+1])} continue}
    const p=begin>t?todo:a; p.moveTo(m[2],m[3]); for(let i=4;i<n;i+=2) p.lineTo(m[i],m[i+1]); if(m[0]!=='rapid'&&p===cut) starts.push([m[2],m[3]])}
  ctx.lineWidth=px*(lesson?1.6:1.2); ctx.strokeStyle=lesson?'#e8590c':'#5c6873'; ctx.stroke(todo); ctx.setLineDash([3*px,4*px]); ctx.lineWidth=px*.8; ctx.strokeStyle=lesson?'#0006':'#ffffff88'; ctx.stroke(go); ctx.setLineDash([]); ctx.lineWidth=px*(lesson?3:1.8); ctx.strokeStyle=lesson?'#07080a':'#ffd23d'; ctx.stroke(cut);
  if(view.k>3){ctx.fillStyle='#3ddc64'; for(const [x,y] of starts){ctx.beginPath(); ctx.arc(x,y,2.4*px,0,7); ctx.fill()}}
  if(head){ctx.fillStyle='#fff'; ctx.shadowColor='#ff7b00'; ctx.shadowBlur=18; ctx.beginPath(); ctx.arc(...head,4.5*px,0,7); ctx.fill(); ctx.shadowBlur=0}
}
function fitTo(b){const r=canvas.getBoundingClientRect(), k=1.08; if(!b||!r.width) return; view.k=Math.min(r.width/(Math.max(b.w,1)*k),r.height/(Math.max(b.h,1)*k),300); view.x=b.x+b.w/2-r.width/view.k/2; view.y=b.y+b.h/2-r.height/view.k/2; draw()}
const wholeBed=()=>{whole=true; fitTo({x:0,y:0,w:BED,h:BED})}, zoomSel=()=>{whole=false; fitTo(selBox()||G.joinBox(cutting().map(boxOf))||{x:0,y:0,w:BED,h:BED})};
function zoom(f,x,y){whole=false; const k=Math.min(400,Math.max(.4,view.k*f)); view.x=x-(x-view.x)*view.k/k; view.y=y-(y-view.y)*view.k/k; view.k=k; draw()}

// ------------------------------------------------ preview
function preview(){
  if(player) return endPreview(); Loose.hide(); if(!made) return say('bad','The job has to pass its check before it can be previewed.');
  player={moves:made.moves,total:made.moves.reduce((a,m)=>a+m[1],0),t:0,on:true,last:performance.now()}; $('timeline').hidden=false; $('tplay').textContent='Pause'; tick();
}
function tick(){if(!player) return; const n=performance.now(); if(player.on){player.t=Math.min(player.total,player.t+(n-player.last)/1000*$('trate').value); $('tpos').value=1000*player.t/player.total; if(player.t>=player.total){player.on=false; $('tplay').textContent='Again'}} player.last=n; $('tnow').textContent=`${clock(player.t)} of ${clock(player.total)}`; draw(); requestAnimationFrame(tick)}
function endPreview(){player=null; $('timeline').hidden=true; draw()}
$('tplay').onclick=()=>{if(player.t>=player.total) player.t=0; player.on=!player.on; $('tplay').textContent=player.on?'Pause':'Play'}; $('tpos').oninput=()=>{player.t=$('tpos').value/1000*player.total; player.on=false; $('tplay').textContent='Play'}; $('tend').onclick=endPreview;

// ------------------------------------------------ side panels
const field=(label,value,set,o={})=>{const i=o.options?el('select',{},...o.options.map(([l,v])=>el('option',{value:v,textContent:l,selected:String(v)===String(value)}))):el(o.area?'textarea':'input',{value:o.text||o.area?value:R(value)}); if(!o.text&&!o.area&&!o.options) i.inputMode='decimal';
  const go=()=>{const v=o.options||o.text||o.area?i.value:G.parse(i.value); if(o.options||o.text||o.area||(isFinite(v)&&v>=(o.min??-1/0)&&v<=(o.max??1/0))) set(v); else i.value=R(value)}; i[o.area||o.live?'oninput':'onchange']=go; if(!o.area) i.onkeydown=e=>{if(e.key==='Enter') i.blur()}; if(o.id) i.id=o.id; return el('label',{className:o.wide?'wide':'',title:o.title||''},label,i)};
const setLayer=(id,more)=>commit({...doc,layers:doc.layers.map(l=>l.id===id?{...l,...more}:l)});
const EYE='M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 9a3 3 0 100 6 3 3 0 000-6', LOCK='M6 11h12v9H6zM8 11V8a4 4 0 018 0v3', FIRE='M12 3v8M12 21a5 5 0 100-10 5 5 0 000 10M4 4l3 4M20 4l-3 4';
let busyText=0;
function panels(){
  $('docname').textContent=(jobName||'Untitled')+(doc===saved||lesson?'':' (not saved)'); document.title=(jobName||'Untitled')+' - SheetCut';
  $('layers').replaceChildren(...doc.layers.map(l=>{const n=doc.shapes.reduce((a,s)=>a+(s.layer===l.id),0), b=(d,on,title,f)=>el('button',{className:'icon'+(on?'':' off'),title,'aria-label':title,innerHTML:svgIcon(d),onclick:f});
    return el('div',{className:'layer'+(l.id===active?' on':''),oncontextmenu:e=>{e.preventDefault(); if(l.role==='cut'&&!lesson) layerMenu(l,e)}},el('input',{type:'color',value:l.color,title:'Color','aria-label':'Color of '+l.name,onchange:e=>setLayer(l.id,{color:e.target.value})}),
      el('button',{className:'name',textContent:l.role==='stock'?l.name:`${l.name} (${n})`,title:l.role==='stock'?'The outline of the sheet on the bed. Unlock it to change it.':sel.length?'Click to move the selected shapes to this layer':'Click to draw on this layer and see its settings. Double-click to rename.'+(l.role==='cut'?' Right-click to clone.':''),onclick:()=>toLayer(l),ondblclick:async()=>{const r=await ask('Rename layer','',[{id:'n',label:'Name',type:'text',value:l.name,wide:true}]); if(r?.n.trim()) setLayer(l.id,{name:r.n.trim().slice(0,40)})}}),
      ...(l.role==='cut'?[b(FIRE,l.on,l.on?'This layer is cut. Click to leave it out.':'Not cut. Click to include it.',()=>setLayer(l.id,{on:!l.on}))]:[]),b(EYE,l.show,l.show?'Hide':'Show',()=>setLayer(l.id,{show:!l.show})),b(LOCK,l.lock,l.lock?'Locked. Click to unlock.':'Lock',()=>l.role==='stock'?editOutline():setLayer(l.id,{lock:!l.lock})))}));
  settings(); shapePanel(); bar(); for(const [id,b] of Object.entries(toolButtons)) b.setAttribute('aria-pressed',tool?.id===id); menuState?.(); Lesson.welcome();
}
function toLayer(l){                                // clicking a layer moves the selection to it, as in LightBurn
  active=l.id; const can=s=>unlocked(s)&&!s.cut&&!isSheet(s); if(!picked().some(s=>s.layer!==l.id&&can(s))){draw(); return panels()}
  if(l.role==='stock'){pick([]); active=l.id; return panels()}
  if(l.lock||!l.show){panels(); return say('bad',`${l.name} is ${l.lock?'locked':'hidden'}, so the selected shapes weren't moved. ${l.lock?'Unlock':'Show'} it first.`)}
  edit(s=>can(s)?{...s,layer:l.id}:s);
}
function editOutline(){                             // the lock on the Sheet layer: unlocking it is all it takes to change the outline
  const l=doc.layers.find(l=>l.role==='stock'); if(!l.lock){setLayer(l.id,{lock:true}); pick([]); return useTool('select')}
  setLayer(l.id,{lock:false,show:true}); pick([sheetOf(doc).id]); useTool('node'); hint('Drag the corners or edges of the sheet\'s outline. Every change is kept as you go.');
}
const LOCKED=['speed','power','height','kerf'], drifted=l=>{const m=S.materials[l.material]; return !!m?.tested&&(LOCKED.some(k=>Math.abs(l[k]-m[k])>1e-9)||recipe(l)!==recipe(m)||['focus','psi'].some(k=>l.hand&&k in l.hand&&l.hand[k]!==m.manual[k]))};
const recipe=o=>JSON.stringify([o.pierces||[],o.soft_len||0,...(o.soft_len?[o.soft_speed,o.soft_height||0]:[]),o.corner_power||0]);          // slow start and pierce, as part of a material
let moreOpen=false;
const nozzleName=n=>n?.replace(/^ordinary (.+)/,'$1 cutting');      // Studio shows its "ordinary" nozzle as "Cutting nozzle"
function manual(){const l=doc.layers.find(l=>l.id===active&&l.role==='cut')||doc.layers.find(l=>l.role==='cut'&&l.on), h=l&&handOf(l); const over=h?.psi>S.max_psi; $('manual').replaceChildren(...[['Focus',h?.focus],['Air',h&&`${h.psi} PSI`,over],['Nozzle',nozzleName(h?.nozzle)]].map(([a,v,bad])=>el('div',{title:bad?'More than your compressor gives':'Set this at the machine'},el('dt',{textContent:a}),el('dd',{textContent:v??'–',className:bad?'bad':''}))))}
const settingsTitle=()=>{const l=doc.layers.find(l=>l.id===active)||doc.layers[0], m=l.role==='cut'&&S.materials[l.material]; $('layerName').textContent=l.role!=='cut'?': '+l.name:!$('pSettings').open&&m?': '+m.title.replace(/ *\([^)]*\)/g,''):''};      // closed, it names the material, without the thickness
$('pSettings').addEventListener('toggle',()=>doc&&settingsTitle());
function settings(){
  const l=doc.layers.find(l=>l.id===active)||doc.layers[0]; manual(); settingsTitle(); const box=$('settings');
  if(l.role!=='cut'){box.replaceChildren(el('p',{className:'note',textContent:l.role==='keep'?'Never cut. Draw round an area, and parts stay out of it.':l.role==='done'?'What has been cut from this sheet. Parts stay out of it. Delete one here if it didn\'t really cut.':l.role==='stock'?'Never cut. The outline of the sheet on the bed. '+(l.lock?'Click its lock to change it.':'Drag its corners or edges. Every change is kept as you go. Click the lock when you\'re done.'):'Never cut.'})); return}
  const set=k=>v=>setLayer(l.id,{[k]:v}), i=doc.layers.indexOf(l), m=S.materials[l.material], fixed=(label,k,o)=>{const f=field(label,l[k],set(k),o); if(m?.tested){f.querySelector('input').disabled=true; f.title='Locked. Press Copy to change to try other numbers.'} return f}, h=handOf(l)||{},
    hand=(label,k,o)=>{const f=field(label,h[k]??0,v=>setLayer(l.id,{hand:{...l.hand,[k]:v}}),{title:'Set this at the machine too',...o}); if(m?.tested||!m){f.querySelector('input').disabled=true; if(m) f.title='Locked. Press Copy to change to try other numbers.'} return f};
  box.replaceChildren(el('div',{className:'fields'},field('Material',l.material,k=>setLayer(l.id,{material:k,hand:undefined,...cutOf(S.materials[k])}),{wide:true,options:Object.entries(S.materials).map(([k,m])=>[(m.tested?'🔒 ':'')+m.title,k])}),
    fixed('Speed, mm/s','speed',{min:1,max:400}),fixed('Power, %','power',{min:1,max:100}),fixed('Height, mm','height',{min:.1,max:20}),fixed('Kerf, mm','kerf',{min:0,max:2,title:'Width of the slot the laser leaves. Half goes on the scrap side.'}),hand('Focus, mm','focus',{min:-20,max:20}),hand('Air, PSI','psi',{min:0,max:150}),
      ...(m?[field('Notes',m.notes||'',v=>noteOn(l.material,v),{area:true,wide:true,title:'About this material. Kept with it, for every drawing, and saved as you type.'})]:[])),
    ...(m?.tested&&drifted(l)?[el('p',{className:'note',textContent:'Doesn\'t match the locked numbers. Press Reset.'})]:[]),
    el('details',{className:'more',open:moreOpen,ontoggle:e=>moreOpen=e.target.open},el('summary',{textContent:'More settings'}),el('div',{className:'fields'},field('Lead-in, mm',l.lead,set('lead'),{min:0,max:20}),field('Lead-in shape',l.lead_shape||'straight',set('lead_shape'),{title:'Curved runs smoothly onto the line, so the head needn\'t slow for a turn. A start at a corner already runs straight in, so it stays as it is.',options:[['straight','straight'],['curved','curved']]}),field('Outlines start',l.start,set('start'),{options:[['at a corner','corner'],['mid-side','side']]}),
    field('Cut on which side',l.side,set('side'),{wide:true,options:[['Automatic: holes inside, parts outside','auto'],['Always inside the line','inside'],['Always outside the line','outside'],['On the line, no kerf','line']]}),
    field('Tabs per part',l.tabs,v=>set('tabs')(Math.round(v)),{min:0,max:50}),field('Tab size, mm',l.tab_size,set('tab_size'),{min:.05,max:20}),field('Overcut, mm',l.overcut,set('overcut'),{min:0,max:20}),field('Lead-out, mm',l.lead_out||0,set('lead_out'),{min:0,max:20,title:'After the cut closes, runs on and curves away into the scrap, so the head doesn\'t stop on the finished edge. 0 turns it off.'}),(f=>{if(m?.tested){f.querySelector('input').disabled=true; f.title='Locked. Press Copy to change to try other numbers.'} return f})(field('Corner power, %',l.corner_power||0,v=>set('corner_power')(v&&Math.max(10,v)),{min:0,max:100,title:'Turns the laser down near sharp corners, where the head slows and the metal gets hot. 10 to 100. 0 turns it off.'}))),pierceBox(l,m),
      el('div',{className:'row'},el('button',{textContent:'Cut sooner',disabled:i<1,onclick:()=>{const a=[...doc.layers]; [a[i-1],a[i]]=[a[i],a[i-1]]; commit({...doc,layers:a})}}),
      ...(picked().some(s=>s.layer!==l.id&&!isSheet(s))?[el('button',{textContent:'Move selected here',title:'Move the selected shapes to this layer',onclick:()=>toLayer(l)})]:[]),
      el('button',{textContent:'Delete layer',disabled:doc.layers.filter(x=>x.role==='cut').length<2,onclick:()=>{const rest=doc.layers.filter(x=>x!==l); commit({shapes:doc.shapes.filter(s=>s.layer!==l.id),layers:rest})}}))),
    el('div',{className:'row'},el('button',{textContent:'Reset',title:"Back to the material's numbers",onclick:()=>m&&setLayer(l.id,{...cutOf(m),hand:undefined})}),el('button',{textContent:m?.tested?'Copy to change':'Save as material',title:m?.tested?'Makes a copy you can change. The locked one stays as it is.':'',onclick:()=>keepMaterial(l)}),...(m&&!m.tested&&!m.builtin?[el('button',{textContent:'Lock settings',title:'Locks this material with the numbers on this layer',onclick:()=>lockMaterial(l)})]:[])));
}
const PIERCE=[['Power, %',100,1,100],['Time, ms',100,1,5000],['Height, mm',3,.1,20],['Duty, %',100,1,100],['Frequency, Hz',3000,1,50000],['Then wait, ms',0,0,5000]];
let pierceOpen=false;
function pierceBox(l,m){                            // for thicker metal: the hole is made first, then the cut starts slowly
  const off=!!m?.tested, P=l.pierces||[], set=more=>setLayer(l.id,more), lock=f=>{if(off){f.querySelector('input,select').disabled=true; f.title='Locked. Press Copy to change to try other numbers.'} return f}, put=(i,j,v)=>set({pierces:P.map((p,a)=>a===i?p.map((q,b)=>b===j?v:q):p)});
  return el('details',{open:pierceOpen||P.length>0||l.soft_len>0,ontoggle:e=>pierceOpen=e.target.open,className:'more'},el('summary',{textContent:'Pierce and slow start, for thicker metal'}),el('div',{className:'fields'},
    lock(field('Pierce first',P.length,v=>set({pierces:Array.from({length:+v},(_,i)=>P[i]||PIERCE.map(p=>p[1]))}),{wide:true,options:[['no',0],['one step',1],['two steps',2]]})),
    ...P.flatMap((p,i)=>PIERCE.map(([t,,min,max],j)=>lock(field((P.length>1?i+1+': ':'')+t,p[j],v=>put(i,j,v),{min,max})))),
    lock(field('Slow start, mm',l.soft_len||0,v=>set({soft_len:v}),{min:0,max:50,title:'How far to go slowly at the start of each cut, lead-in included. 0 turns it off.'})),
    ...(l.soft_len?[lock(field('Its speed, mm/s',l.soft_speed,v=>set({soft_speed:v}),{min:1,max:400})),lock(field('Its height, mm',l.soft_height||0,v=>set({soft_height:v}),{min:0,max:20,title:'0 is the same as the cut'}))]:[])));
}
function layerMenu(l,e){                            // right-click on a cut layer in the list. It borrows the bed's menu, which closes by itself
  spot.replaceChildren(el('button',{title:'A second layer with the same settings, and copies of its shapes',onclick:()=>{unspot(); cloneLayer(l)}},el('span',{textContent:'Clone layer'})));
  spot.hidden=false; spot.style.left=Math.min(e.clientX,innerWidth-spot.offsetWidth-6)+'px'; spot.style.top=Math.min(e.clientY,innerHeight-spot.offsetHeight-6)+'px';
}
function cloneLayer(l){                             // a second layer with the same settings, and its shapes again next to the first ones
  const {id,color}=newLayer(), c={...l,id,color,on:true,show:true,lock:false,name:(l.name+' copy').slice(0,40)}, a=[...doc.layers]; a.splice(a.indexOf(l)+1,0,c);
  const old=doc.shapes.filter(s=>s.layer===l.id); let more=[]; if(old.length){const b=G.joinBox(old.map(boxOf)), dx=b.w+3, dy=b.h+3, by=b.x+b.w+dx<=BED?[dx,0]:b.x-dx>=0?[-dx,0]:b.y+b.h+dy<=BED?[0,dy]:b.y-dy>=0?[0,-dy]:[dx,0]; more=copies(old).map(s=>({...xf(s,G.move(...by)),layer:id}))}
  active=id; commit({shapes:[...doc.shapes,...more],layers:a}); pick(more.map(s=>s.id)); panels(); say('ok',`"${c.name}" has the same settings`+(more.length?', and copies of the shapes. Drag them where you want them.':'.'));
}
const noteWait=new Map();
function noteOn(key,text){                          // it's in S at once, so a panel that's made again shows it, and on disk when the typing stops
  if(S.materials[key]) S.materials[key].notes=text; clearTimeout(noteWait.get(key)); noteWait.set(key,setTimeout(()=>{noteWait.delete(key); call('/material',{key,notes:text}).catch(oops)},500));
}
async function lockMaterial(l){const m={...S.materials[l.material],manual:handOf(l)}; const r=await ask('Lock settings',`Locks "${m.title}" for good: speed ${l.speed}, power ${l.power}, height ${l.height}, kerf ${l.kerf}, focus ${m.manual.focus}, ${m.manual.psi} PSI. The app can't change or delete it afterwards.`,[],[['Lock settings','ok'],['Cancel','']]); if(r?.button!=='ok') return;
  try{S.materials=(await call('/material',{title:m.title,focus:m.manual.focus,psi:m.manual.psi,nozzle:m.manual.nozzle,settings:l,lock:true})).materials; panels(); check()}catch(e){oops(e)}}
async function keepMaterial(l){const was=S.materials[l.material], m=handOf(l)||{psi:100,focus:-3,nozzle:'ordinary 2 mm'}; const r=await ask(was?.tested?'Copy to change':'Save as material',was?.tested?'Makes a copy you can change. The locked one stays as it is.':"Keeps this layer's settings under a name.",[{id:'t',label:'Name',type:'text',value:was?.tested?was.title+' test':was&&!was.builtin?was.title:'',wide:true},{id:'f',label:'Focus',value:m.focus},{id:'p',label:'Air, PSI',value:m.psi}],[['Save','ok'],['Cancel','']]); if(!r||!r.t.trim()) return;
  try{const d=await call('/material',{title:r.t,focus:r.f,psi:r.p,nozzle:m.nozzle,settings:l}); S.materials=d.materials; const k=Object.keys(S.materials).find(k=>S.materials[k].title===r.t.trim()); if(k) setLayer(l.id,{material:k,hand:undefined}); else panels()}catch(e){oops(e)}}
function shapePanel(){
  const p=picked(), one=p.length===1?p[0]:null, body=$('shapeBody'); $('pShape').hidden=!p.length&&!tool?.panel; if(body.contains(document.activeElement)&&document.activeElement.tagName==='TEXTAREA'&&one?.t==='text'&&+body.dataset.id===one.id){const n=body.querySelector('.note'); if(n) n.textContent=countText(p); return} body.dataset.id=one?.id??''; if(!p.length){$('shapeTitle').textContent=tool?.name||''; body.replaceChildren(...(tool?.panel?.()||[])); return}
  $('shapeTitle').textContent=one?{path:'Path',rect:'Rectangle',ellipse:'Ellipse',poly:'Polygon',star:'Star',text:'Text'}[one.t]:`${p.length} shapes`; const f=[], set=k=>v=>edit(s=>({...s,p:{...s.p,[k]:v}}));
  if(one?.t==='rect') f.push(field('Corner radius, mm',one.p.r,set('r'),{min:0,wide:true}));
  if(one?.t==='poly') f.push(field('Sides',one.p.n,v=>set('n')(Math.round(v)),{min:3,max:200,wide:true}));
  if(one?.t==='star') f.push(field('Points',one.p.n,v=>set('n')(Math.round(v)),{min:3,max:200}),field('Inner size, %',one.p.q*100,v=>set('q')(v/100),{min:2,max:100}));
  if(one?.t==='text'){const q=one.p, t=k=>v=>retext(one.id,{[k]:v}); f.push(field('Text',q.text,t('text'),{area:true,wide:true,id:'words'}),field('Font',q.font,t('font'),{wide:true,options:fontList.map(x=>[x,x])}),field('Capital height, mm',q.size,t('size'),{min:.5,max:600}),field('Letter spacing, mm',q.spacing,t('spacing'),{min:-50,max:200}),field('Line spacing',q.line,t('line'),{min:.3,max:10}),field('Align',q.align,t('align'),{options:[['Left','left'],['Center','center'],['Right','right']]}),...(q.along?[]:[field('Bend, degrees',q.bend,t('bend'),{min:-350,max:350,title:'Wraps the text round a circle. 180 is a half circle; negative bends the other way.'})]),field('Stencil bridge, mm',q.bridge||0,t('bridge'),{min:0,max:20,title:'Holds the middles of O, A, B and so on when the letters are cut out as holes. 0 turns it off.'}),...textExtras(one,t))}
  const same=(g)=>p.every(s=>g(s)===g(p[0]))?g(p[0]):'';
  if(!p.some(isSheet)) f.push(field('Layer',same(s=>s.layer),v=>v&&edit(s=>({...s,layer:v})),{options:[...(same(s=>s.layer)?[]:[['mixed','']]),...doc.layers.filter(l=>l.role!=='stock').map(l=>[l.name,l.id])]}),field('Cut side',same(s=>s.side||'auto'),v=>v&&edit(s=>({...s,side:v})),{options:[...(same(s=>s.side||'auto')?[]:[['mixed','']]),['as the layer','auto'],['inside','inside'],['outside','outside'],['on the line','line']]}));
  body.replaceChildren(el('div',{className:'fields'},...f),...(tool?.panel?.(one)||[]),el('p',{className:'note',textContent:countText(p)}));
}
function countText(p){let len=0,cl=0,op=0,nodes=0; for(const s of p) for(const q of geoOf(s).paths){q.closed?cl++:op++; nodes+=q.n.length; if(nodes<20000) len+=G.length(G.mapPath(q,s.m))} return `${cl} closed outline(s)${op?`, ${op} open line(s)`:''}, ${nodes} points${nodes<20000?`, ${R(len,1)} mm long`:''}`}
let anchor=[0,0], keepRatio=true;
function bar(){const b=selBox(), v=b&&{fx:b.x+b.w*anchor[0],fy:b.y+b.h*anchor[1],fw:b.w,fh:b.h,fs:100,fr:0}; for(const k of ['fx','fy','fw','fh','fs','fr']){$(k).disabled=!b; if(document.activeElement!==$(k)) $(k).value=v?R(v[k]):''} $('lock').setAttribute('aria-pressed',keepRatio); [...$('anchor').children].forEach((a,i)=>a.setAttribute('aria-checked',anchor[0]*2===i%3&&anchor[1]*2===Math.floor(i/3)))}
for(let i=0;i<9;i++) $('anchor').append(el('button',{role:'radio',title:['Back left','Back middle','Back right','Middle left','Center','Middle right','Front left','Front middle','Front right'][i],onclick:()=>{anchor=[i%3/2,Math.floor(i/3)/2]; bar()}}));
$('lock').innerHTML=svgIcon(LOCK); $('lock').onclick=()=>{keepRatio=!keepRatio; bar()};
const barSet={fx:(v,b)=>G.move(v-b.x-b.w*anchor[0],0),fy:(v,b)=>G.move(0,v-b.y-b.h*anchor[1]),fw:(v,b)=>v>0&&b.w>1e-6&&G.about(b.x+b.w*anchor[0],b.y+b.h*anchor[1],v/b.w,keepRatio?v/b.w:1),fh:(v,b)=>v>0&&b.h>1e-6&&G.about(b.x+b.w*anchor[0],b.y+b.h*anchor[1],keepRatio?v/b.h:1,v/b.h),
  fs:(v,b)=>v>0&&G.about(b.x+b.w*anchor[0],b.y+b.h*anchor[1],v/100,v/100),fr:(v,b)=>G.turn(v,b.x+b.w/2,b.y+b.h/2)};
for(const k in barSet){$(k).onchange=()=>{const v=G.parse($(k).value), b=selBox(); if(b&&isFinite(v)){const M=barSet[k](v,b); if(M) transform(M)} bar()}; $(k).onkeydown=e=>{if(e.key==='Enter') $(k).blur()}; $(k).onfocus=()=>$(k).select()}

// ------------------------------------------------ the practice cutter
let practiceOn=null;
const wentWrong=(state,t)=>/^(Not paused|The cut couldn|The bed photo|Lost|Disconnected)/.test(t)||state==='failed'&&!/^(Connected|Height sensor)/.test(t);      // the line under the buttons is only for something that went wrong
const STATE={idle:'Nothing loaded',checking:'Checking the machine',loading:'Sending the job',ready:'',cutting:'Cutting',cancelling:'Cancelling',cancelled:'Cancelled',finished:'Finished',stopped:'Stopped at the machine',failed:'Not cut',reconnecting:'Connection lost; trying again'};
function practicePanel(){
  const P=(d,f)=>async()=>{try{seenPractice(await pretend({do:d,...(f?f():{})}))}catch(e){oops(e)}};
  $('practice').replaceChildren(el('p',{className:'state',id:'pState'}),pad('p'),running('p'),
    el('div',{id:'pPlay',className:'row play'},picture('pLoad','Load','right',async()=>{const j=job(), l=doc.layers.find(l=>l.role==='cut'&&l.on&&doc.shapes.some(s=>s.layer===l.id)), m=handOf(l); run={moves:made.moves,at:0,no:-1,doc}; await P('load',()=>({...j,psi:m?.psi??100}))()},{className:'main',title:'Send the job to the practice cutter'}),
      el('button',{id:'pPress','aria-label':'Press the button',title:'The button on the machine. Only this starts a cut.',onclick:P('press')}),picture('pPause','Pause','pause',async()=>{try{await drive('pause',{emulated:true}); seenPractice(await pretend())}catch(e){oops(e)}},{title:'Pauses the cut. Press the blue button to carry on.'}),
      picture('pCancel','Cancel','stop',async()=>{if(!homing) return P('cancel')(); try{await drive('move',{home:'cancel',emulated:true})}catch(e){oops(e)}},{title:'Cancel from the computer'})),
    el('ul',{id:'log'}));
}
function practiceButtons(){const s=practiceOn?.state||'idle', busy=['checking','loading','ready','cutting','cancelling','reconnecting'].includes(s); if(!$('pLoad')) return; const uncal=!lesson&&(practiceOn?.calibrated===false||pCalFailed); $('pLoad').disabled=busy||!made||uncal; $('pLoad').title=uncal?'Calibration required':'Send the job to the practice cutter'; $('pPress').disabled=s!=='ready'&&!practiceOn?.paused&&!/blue button/.test(practiceOn?.busy); $('pPause').disabled=s!=='cutting'||!!practiceOn?.paused; for(const b of $('pPad').querySelectorAll('button')) b.disabled=busy||taking||homing; $('pZoom').disabled=false; pCalButton(); $('pCancel').disabled=!homing&&(!busy||s==='cancelling')}
let lastNo=-1, poll;
async function seenPractice(r){
  if(!r?.machine) return; const was=practiceOn; practiceOn=r; liveRow(); $('pState').textContent=r.paused?'Paused. Press the blue button to carry on':r.state==='idle'?'':STATE[r.state]; showRun('p',BUSYSTATES.includes(r.state),r.state==='cutting',r.machine.at,r.machine.total);
  $('log').replaceChildren(...r.log.slice(-1).filter(l=>wentWrong(r.state,l.text)).map(l=>el('li',{textContent:`${l.t}  ${l.text}`}))); practiceButtons();
  if(run){run.live=['ready','cutting','reconnecting','cancelling'].includes(r.state); run.at=r.machine.at; run.rate=r.paused?0:r.machine.rate; run.seen=performance.now(); run.base=r.machine.at; if(run.live&&r.state==='cutting') glide(); draw()}
  if(was&&was.machine.jobs!==r.machine.jobs){practiceCuts=(await pretend({do:'cuts'})).cuts; draw(); if(r.state==='finished'&&run?.doc===doc&&!lesson) Loose.show(); if(r.state!=='cutting'&&!lesson) say('ok','The practice cut is on the bed map now, as metal that\'s gone. File > New puts it back.')}
  clearTimeout(poll); const busy=!['idle','cancelled','finished','stopped','failed'].includes(r.state); if(busy) poll=setTimeout(async()=>{try{seenPractice(await pretend())}catch(e){oops(e)}},300);
}
async function freshSheet(){                        // the sheet as it really is: only practice cuts go, never the real ones
  const busy=r=>!['idle','cancelled','finished','stopped','failed'].includes(r.state); let r=await pretend();
  if(busy(r)){await pretend({do:'cancel'}); for(let i=0;i<50&&busy(r=await pretend());i++) await new Promise(r=>setTimeout(r,200)); if(busy(r)) throw Error('The practice cutter is still busy. Cancel its job, then try again.')}
  clearTimeout(poll); run=null; practiceCuts=(await pretend({do:'clear'})).cuts; practiceOn=null; await seenPractice(await pretend()); draw();
}
let gliding=false; function glide(){if(gliding) return; gliding=true; const f=()=>{if(!run?.live||practiceOn?.state!=='cutting'){gliding=false; return} run.at=run.base+(performance.now()-run.seen)/1000*run.rate; draw(); requestAnimationFrame(f)}; f()}
