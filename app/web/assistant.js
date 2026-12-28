'use strict';
// Carries out what an AI assistant asks for, on the drawing in this window. The requests come from app/assistant.py.
// Every change goes through commit(), so each one is a single Undo. Nothing here saves, changes a material, or loads the practice cutter.
const AI=(()=>{
const no=t=>{throw Error(t)}, r3=v=>R(v,3), byAI=new WeakSet();
let on=false, pressed=false, last='';
const me=(()=>{let i=sessionStorage.getItem('metalfab-window'); if(!i) sessionStorage.setItem('metalfab-window',i=Math.random().toString(36).slice(2)); return i})();
addEventListener('pointerdown',()=>pressed=true,true); for(const e of ['pointerup','pointercancel','blur']) addEventListener(e,()=>pressed=false,true);

const boxNow=b=>b&&{x:r3(b.x),y:r3(b.y),w:r3(b.w),h:r3(b.h)};
const tell=s=>{const b=boxOf(s); return {id:s.id,kind:{poly:'polygon'}[s.t]||s.t,layer:s.layer,...(s.name?{name:s.name}:{}),...(s.group.length?{group:s.group[0]}:{}),...(s.side&&s.side!=='auto'?{side:s.side}:{}),...(s.t==='text'?{text:s.p.text}:{}),box:boxNow(b),...(b?{cx:r3(b.x+b.w/2),cy:r3(b.y+b.h/2)}:{}),outlines:geoOf(s).paths.length,...(geoOf(s).paths.some(p=>!p.closed)?{open:true}:{}),...(editable(s)?{}:{locked:true})}};
const report=ids=>{const have=new Set(ids), l=doc.shapes.filter(s=>have.has(s.id)); return {count:l.length,box:boxNow(G.joinBox(l.map(boxOf))),shapes:l.slice(0,50).map(tell),...(l.length>50?{note:'only the first 50 are listed; get_shapes has the rest'}:{})}};
function find(ids,change=true){
  const m=new Map(doc.shapes.map(s=>[s.id,s])), l=[...new Set(ids)].map(i=>m.get(i)||no(`there is no shape ${i}; get_shapes lists them`));
  if(change){const s=l.find(s=>!editable(s)); if(s) no(`shape ${s.id} is locked or hidden, or its layer "${layerOf(s).name}" is. Only the user can unlock it`)} return l;
}
const layer=id=>doc.layers.find(l=>l.id===id)||no(`there is no layer ${id}; get_layers lists them`);
function drawOn(id){const l=id?layer(id):[doc.layers.find(l=>l.id===active),...doc.layers].find(l=>l?.role==='cut'&&!l.lock&&l.show)||no('every cut layer is locked or hidden'); if(l.role==='stock') no('that is the outline of the sheet, not a layer for shapes'); if(l.lock||!l.show) no(`layer "${l.name}" is locked or hidden. Only the user can change that`); return l.id}
const change=(ids,f)=>{const have=new Set(ids); commit({...doc,shapes:doc.shapes.map(s=>have.has(s.id)?f(s):s)}); return report(ids)};
const put=shapes=>{add(shapes); return report(shapes.map(s=>s.id))};
const tag=()=>'a'+Date.now().toString(36)+Math.random().toString(36).slice(2,5);
const SET=['speed','power','height','kerf','lead','lead_shape','start','side','tabs','tab_size','overcut','lead_out'];
const layerInfo=l=>({id:l.id,name:l.name,use:l.role,shapes:doc.shapes.filter(s=>s.layer===l.id).length,shown:l.show,locked:l.lock,...(l.role==='cut'?{cut:l.on,material:l.material,...Object.fromEntries(SET.map(k=>[k,l[k]]))}:{})});
const byHand=()=>[...new Map(cutting().map(layerOf).filter(l=>S.materials[l.material]).map(l=>{const m=S.materials[l.material], h=handOf(l), o={material:m.title,locked:!!m.tested,focus:h.focus,air_psi:h.psi,nozzle:h.nozzle}; return [JSON.stringify(o),o]})).values()];

const DO={
get_status(){return {drawing:jobName||'Untitled',saved:doc===saved,shapes:doc.shapes.length,cut_shapes:cutting().length,selected:sel.slice(0,200),bed:{w:BED,h:BED},stock:boxNow(stockBox()),stock_note:S.stock_note,bed_snapshot_taken:S.taken,drawing_on:active,
  already_cut:[...S.cuts,...practiceCuts].map(c=>{const b=G.joinBox((c.gone??=solids(c)).map(q=>({x:q.b[0],y:q.b[1],w:q.b[2]-q.b[0],h:q.b[3]-q.b[1]}))); return {name:c.name,box:boxNow(b)}}),set_by_hand:byHand()}},
get_layers(){return {layers:doc.layers.map(layerInfo),materials:Object.entries(S.materials).map(([id,m])=>({id,title:m.title,locked:!!m.tested,speed:m.speed,power:m.power,height:m.height,kerf:m.kerf,lead:m.lead,start:m.start,...m.manual}))}},
get_shapes(q){let l=q.ids?find(q.ids,false):doc.shapes; if(q.layer){layer(q.layer); l=l.filter(s=>s.layer===q.layer)} if(q.selected) l=l.filter(s=>sel.includes(s.id)); const a=q.offset||0; return {total:l.length,offset:a,shapes:l.slice(a,a+(q.limit||100)).map(tell)}},
async export_shapes(q){const o=outgoing(find(q.ids,false)); o.shapes.forEach(s=>s.layer=s.name); const t=(await call('/export',{...o,format:'svg'})).text; if(t.length>1e6) no('that SVG is over 1 MB; ask for fewer shapes'); return {svg:t}},
get_picture(q){
  const r=canvas.getBoundingClientRect(), was={...view}, b={x:q.x||0,y:q.y||0,w:q.w||BED-(q.x||0),h:q.h||BED-(q.y||0)}; if(!(r.width>20&&r.height>20)) no('the bed isn\'t on screen in that window'); if(!(b.w>0&&b.h>0)) no('that area is off the bed');
  try{view.k=Math.min(r.width/b.w,r.height/b.h)*.96; view.x=b.x+b.w/2-r.width/view.k/2; view.y=b.y+b.h/2-r.height/view.k/2; paint(); return {jpeg:canvas.toDataURL('image/jpeg',.85).split(',')[1],result:{shows:boxNow({x:view.x,y:view.y,w:r.width/view.k,h:r.height/view.k}),laser_path:!!(show.path&&made)}}}
  finally{Object.assign(view,was); draw()}},
async check_job(){
  for(let i=0;i<5;i++){const at=doc, j=job(); if(!j.shapes.length) return {ready:false,problem:'there is nothing on a layer that is cut'}; let r,e; try{r=await call('/make',j)}catch(x){e=x} if(at!==doc) continue;
    if(e) return {ready:false,problem:e.message,...(e.at?{at:e.at.map(r3)}:{}),shapes:(e.shapes||[]).slice(0,200).map(i=>j.ids[i])};
    const w=[...worries(),...r.warnings]; draw(); return {ready:!w.length,warnings:w,notes:r.notes,parts:r.parts,holes:r.holes,cut_mm:Math.round(r.cut_mm),estimated_seconds:Math.round(r.seconds),average_mm_s:r.average,set_by_hand:byHand()}}
  no('the drawing keeps changing; try again when the user has stopped editing')},
find_fonts(q){const l=fontList.filter(f=>f.toLowerCase().includes(q.name.toLowerCase())); return {total:l.length,fonts:l.slice(0,100)}},
add_shapes(q){
  const L=drawOn(q.layer), g=q.group&&q.shapes.length>1?[tag()]:[];
  const need=(o,i,...k)=>{const m=k.filter(k=>o[k]===undefined); if(m.length) no(`shapes[${i}], a ${o.kind}, needs ${m.join(', ')}`)};
  return put(q.shapes.map((o,i)=>{
    const more={layer:L,group:g,...(o.side?{side:o.side}:{})};
    if(o.kind==='path'){need(o,i,'points'); const closed=o.closed!==false; if(closed&&o.points.length<3) no(`shapes[${i}] needs at least 3 points to be closed`); let s=pathShape([G.line(o.points,closed)],more); const b=boxOf(s), x=b.x+b.w/2, y=b.y+b.h/2; if(o.rotate) s=xf(s,G.turn(o.rotate,x,y)); return o.cx===undefined&&o.cy===undefined?s:xf(s,G.move((o.cx??x)-x,(o.cy??y)-y))}
    need(o,i,'cx','cy',...(o.kind==='rect'||o.kind==='ellipse'?['w','h']:['diameter','count'])); more.m=G.mul(G.move(o.cx,o.cy),G.turn(o.rotate||0));
    return o.kind==='rect'?newShape('rect',{...more,p:{w:o.w,h:o.h,r:o.radius||0}}):o.kind==='ellipse'?newShape('ellipse',{...more,p:{w:o.w,h:o.h}}):o.kind==='polygon'?newShape('poly',{...more,p:{n:o.count,r:o.diameter/2}}):newShape('star',{...more,p:{n:o.count,r:o.diameter/2,q:o.inner??.5}})}))},
async add_text(q){
  drawOn(q.layer); if(!q.text.trim()) no('there are no words'); const font=q.font||(fontList.includes('Arial')?'Arial':fontList[0]); if(!fontList.includes(font)) no(`there is no font called "${font}"; find_fonts lists them`);
  const p={font,size:q.size,spacing:q.spacing||0,line:q.line||1.2,align:q.align||'left',bend:q.bend||0,bridge:q.bridge||0,text:q.text}, geo=await textGeo(p); if(!geo.paths.length) no('that font has none of those letters');
  ready(); const s=newShape('text',{p,geo,layer:drawOn(q.layer)}), b=boxOf(s); return put([xf(s,G.move(q.cx-b.x-b.w/2,q.cy-b.y-b.h/2))])},
async import_drawing(q){
  drawOn(q.layer); let r; try{r=await call('/import',{name:'assistant.'+q.format,text:q.text,units:q.units||null})}catch(e){no(e.units?'the file doesn\'t say what one unit is; give units':e.message)} if(!r.shapes.length) no('there is nothing to cut in that file');
  ready(); const L=drawOn(q.layer), g=q.group!==false&&r.shapes.length>1?[tag()]:[]; let l=r.shapes.map(p=>pathShape(p,{layer:L,group:g})); const b=G.joinBox(l.map(boxOf))||no('there is nothing to cut in that file'), x=b.x+b.w/2, y=b.y+b.h/2;
  if(q.width&&b.w<1e-6) no('it has no width to scale'); const k=q.width?q.width/b.w:1, M=G.mul(G.move((q.cx??x)-x,(q.cy??y)-y),G.about(x,y,k,k)); return {...put(l.map(s=>xf(s,M))),notes:r.notes}},
transform_shapes(q){
  const l=find(q.ids), b=G.joinBox(l.map(boxOf))||no('those shapes are empty'), x=b.x+b.w/2, y=b.y+b.h/2; if((q.width&&b.w<1e-6)||(q.height&&b.h<1e-6)) no('they have no size that way to scale');
  if((q.dx!==undefined&&q.cx!==undefined)||(q.dy!==undefined&&q.cy!==undefined)) no('give dx or cx, and dy or cy, not both');
  let sx=q.width?q.width/b.w:q.height?q.height/b.h:1, sy=q.height?q.height/b.h:sx; if(q.flip==='left-right') sx=-sx; if(q.flip==='back-front') sy=-sy;
  let M=G.about(x,y,sx,sy); if(q.rotate) M=G.mul(G.turn(q.rotate,x,y),M);
  // turning can shift the middle of the box, so aim with the box as it ends up
  const e=G.joinBox(l.map(s=>boxOf(xf(s,M)))); M=G.mul(G.move(q.cx!==undefined?q.cx-e.x-e.w/2:q.dx||0,q.cy!==undefined?q.cy-e.y-e.h/2:q.dy||0),M); return change(q.ids,s=>xf(s,M))},
copy_shapes(q){
  const l=find(q.ids), b=G.joinBox(l.map(boxOf))||no('those shapes are empty'), n=q.columns*q.rows; if(n<2) no('1 by 1 makes no copies'); if(n>3000||n*l.length>20000) no('that is too many copies');
  const out=[]; for(let j=0;j<q.rows;j++) for(let i=0;i<q.columns;i++) if(i||j){const M=G.move(i*(b.w+(q.gap_x??3)),j*(b.h+(q.gap_y??3))); out.push(...copies(l).map(s=>xf(s,M)))} return put(out)},
delete_shapes(q){const off=new Set(find(q.ids).map(s=>s.id)); commit({...doc,shapes:doc.shapes.filter(s=>!off.has(s.id))}); return {deleted:off.size}},
set_shapes(q){find(q.ids); if(!q.layer&&!q.side) no('give a layer or a side'); if(q.layer) drawOn(q.layer); return change(q.ids,s=>({...s,...(q.layer?{layer:q.layer}:{}),...(q.side?{side:q.side}:{})}))},
async combine_shapes(q){const l=find(q.ids), at=doc; if(l.length<2&&q.how!=='union') no('give two or more shapes'); const r=await call('/combine',{...outgoing(l),op:q.how}); if(!r.paths.length) no('nothing would be left'); ready(at); const s=pathShape(toFit(r.paths),{layer:l[0].layer}); swap(l,[s]); return report([s.id])},
async fit_on_stock(q){const l=find(q.ids), at=doc; if(l.some(s=>layerOf(s).role!=='cut')) no('only shapes on cut layers can be placed'); const r=await placeOnStock(l,{gap:q.gap??3,margin:q.margin??4,turns:q.turns||'quarter',corner:q.corner||'front-left',n:q.copies||1,fill:!!q.fill},()=>ready(at)); return {placed:r.put,did_not_fit:r.missed,...report(r.ids)}},
add_layer(q){const o=q.like&&layer(q.like); if(o&&o.role!=='cut') no('like must be a cut layer'); const n=newLayer(q.name), l=o?{...o,id:n.id,color:n.color,name:n.name,on:true,show:true,lock:false}:n, i=doc.layers.findIndex(l=>l.role!=='cut'), k=i<0?doc.layers.length:i; commit({...doc,layers:[...doc.layers.slice(0,k),l,...doc.layers.slice(k)]}); return layerInfo(l)},
update_layer(q){
  const l=layer(q.layer), {layer:_,material,...more}=q; if(l.role!=='cut') no('only cut layers have settings'); if(l.lock) no(`layer "${l.name}" is locked. Only the user can unlock it`);
  if(material!==undefined&&!Object.hasOwn(S.materials,material)) no(`there is no material ${material}; get_layers lists them`); const m=S.materials[material??l.material], bad=m?.tested?LOCKED.filter(k=>more[k]!==undefined&&Math.abs(more[k]-m[k])>1e-9):[];
  if(bad.length) no(`"${m.title}" is locked, so its ${bad.join(', ')} can't be changed. Pick another material, or ask the user to press Copy to change`);
  setLayer(l.id,{...(material!==undefined?{material,hand:undefined,...cutOf(m)}:{}),...more}); return {...layerInfo(layer(l.id)),review:'The user must review these settings before cutting.'}},
undo(){if(!byAI.has(doc)||!past.length) no('the last change wasn\'t yours, so it was left alone'); undo(past,future); return {undone:true}},
};
const READS=['get_status','get_layers','get_shapes','export_shapes','get_picture','check_job','find_fonts'];
function ready(at){                                  // an edit mustn't land in the middle of what the user is doing
  if(at&&at!==doc) no('the user changed the drawing meanwhile, so nothing was done. Look again and retry');
  if(lesson) no('the user is in a lesson; nothing was done. Try again when it\'s over');
  if($('dlg').open) no('the user has a dialog open in SheetCut; nothing was done. Try again when it\'s closed'); if(player) no('the user is watching the preview; nothing was done. Try again when it\'s closed');
  if(pressed||textNow.size||tool?.n?.length) no('the user is in the middle of an edit; nothing was done. Try again in a moment');
}
async function carryOut(c){
  const before=doc; last=c.tool.replaceAll('_',' '); badge(true);
  try{if(!Object.hasOwn(DO,c.tool)) no('this window is from an older version; ask the user to reload it'); if(!READS.includes(c.tool)) ready(); const r=await DO[c.tool](c.args); if(doc!==before&&!READS.includes(c.tool)&&c.tool!=='undo') byAI.add(doc); return {id:c.id,...(r.jpeg?r:{result:r})}}
  catch(e){return {id:c.id,error:e.message||String(e)}} finally{badge()}
}
function badge(busy){const b=$('ai'); b.hidden=!on; b.className=busy?'busy':''; b.textContent=busy?`AI: ${last}…`:'AI allowed'; b.title=(last?`Last request: ${last}. `:'')+'Click to stop assistants working on this drawing.'}
function off(why){on=false; sessionStorage.removeItem('metalfab-ai'); badge(); menuState(); if(why) say('',why)}
let round=0;
async function listen(){
  const mine=++round; let take=true, done; on=true; sessionStorage.setItem('metalfab-ai','1'); badge(); menuState();
  while(on&&mine===round){
    let r; try{r=await call('/assistant',{window:me,take,done})}catch(e){if(e.message==='not allowed') return off('SheetCut was restarted. Reload this page, then allow AI assistants again.'); await new Promise(r=>setTimeout(r,2000)); continue}
    take=false; done=undefined; if(mine!==round) return; if(r.gone) return on&&off('AI assistants now work on another SheetCut window, not this one.'); if(r.call) done=await carryOut(r.call);
  }
  if(done) call('/assistant',{window:me,done,leave:!on}).catch(()=>{});
}
function stop(){off('AI assistants can\'t reach this drawing now.'); call('/assistant',{window:me,leave:true}).catch(()=>{})}
async function toggle(){
  if(on) return stop();
  const url=`http://localhost:${location.port}/mcp`, r=await ask('Allow AI assistants (MCP)','An assistant on the computer that runs SheetCut can then see and change this drawing. Each change is one Undo. It can\'t save, change a material, or load a job. Review any cut settings it changes.',
    [{id:'u',label:'MCP address',type:'text',value:url,wide:true},{id:'c',label:'To add it to Claude Code, run this once',type:'text',value:`claude mcp add --transport http sheetcut ${url}`,wide:true}],[['Allow','ok'],['Cancel','']]);
  if(r) listen();
}
$('ai').onclick=stop;
return {toggle,isOn:()=>on,start(){if(sessionStorage.getItem('metalfab-ai')) listen()},carryOut};
})();
