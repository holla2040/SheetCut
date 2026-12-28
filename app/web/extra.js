'use strict';
// Text on a path, numbers and names in text, and test pieces. tools.js puts these in the menus.

// ------------------------------------------------ text that changes: {##} counts, {date} is today, {Name} comes from a list
const TOKEN_RE=/\{(#+|[^{}#]+)\}/g, OWN=['along','at','flip','lift','num','row','day'];
const today=()=>{const d=new Date(); return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`};
const tokens=t=>[...t.matchAll(TOKEN_RE)].map(m=>m[1]), counts=s=>s.t==='text'&&tokens(s.p.text).some(k=>k[0]==='#'), dated=s=>s.t==='text'&&tokens(s.p.text).some(k=>k.toLowerCase()==='date');
const filled=p=>p.text.replace(TOKEN_RE,(m,k)=>k[0]==='#'?String(p.num??1).padStart(k.length,'0'):k.toLowerCase()==='date'?p.day||today():p.row?.[k.trim().toLowerCase()]??m);
const plainText=p=>Object.fromEntries(Object.entries(p).filter(([k])=>!OWN.includes(k)));      // the style, without what belongs to one text
async function refilled(list,f){                    // the same shapes, with f(text) laid over their text settings
  const seen=new Map(), out=[]; for(const s of list){const more=s.t==='text'&&f(s); if(!more){out.push(s); continue} const p={...s.p,...more}, k=JSON.stringify(p); let g=seen.get(k); if(!g) seen.set(k,g=await textGeo(p)); out.push({...s,p,geo:g})} return out;
}
async function newDates(){const old=doc.shapes.filter(s=>dated(s)&&editable(s)); if(!old.length) return say('bad','No text here has {date} in it.'); try{const m=new Map((await refilled(old,()=>({day:today()}))).map(s=>[s.id,s])); commit({...doc,shapes:doc.shapes.map(s=>m.get(s.id)||s)})}catch(e){oops(e)}}
const staleDates=()=>cutting().filter(s=>dated(s)&&s.p.day&&s.p.day!==today()).length;
function readRows(text){                            // CSV, or cells pasted from a spreadsheet
  const first=text.split('\n')[0], sep=first.includes('\t')?'\t':first.includes(';')&&!first.includes(',')?';':',', rows=[]; let row=[], cell='', quoted=false; const t=text.replace(/\r\n?/g,'\n');
  for(let i=0;i<t.length;i++){const c=t[i]; if(quoted){if(c!=='"') cell+=c; else if(t[i+1]==='"'){cell+='"'; i++} else quoted=false} else if(c==='"'&&!cell.trim()) {quoted=true; cell=''} else if(c===sep){row.push(cell.trim()); cell=''} else if(c==='\n'){row.push(cell.trim()); rows.push(row); row=[]; cell=''} else cell+=c} row.push(cell.trim()); rows.push(row);
  return rows.filter(r=>r.some(Boolean));
}
async function fillFromList(){
  if(!need(1)) return; const p=picked(), texts=p.filter(s=>s.t==='text'), b=selBox(), want=[...new Set(texts.flatMap(s=>tokens(s.p.text)).filter(k=>k[0]!=='#'&&k.toLowerCase()!=='date').map(k=>k.trim()))]; if(!want.length) return say('bad','Put a column name in braces in one of the selected texts first, like {Name}.');
  const r=await ask('Fill text from a list',`Makes one copy of the selection for each row. The first row names the columns; the text wants ${want.join(', ')}.`,[{id:'t',label:'Paste from a spreadsheet, or CSV',type:'area',wide:true,value:want.join(',')+'\n'},{id:'c',label:'Copies across',value:Math.max(1,Math.floor((stockBox()?.w||BED)/(b.w+3)))},{id:'g',label:'Gap, mm',value:3}],[['Make them','ok'],['Cancel','']]); if(!r) return;
  const [head,...rows]=readRows(r.t), names=(head||[]).map(h=>h.toLowerCase()), gone=want.filter(k=>!names.includes(k.toLowerCase())); if(gone.length) return say('bad',`The first row has no column called ${gone.join(' or ')}.`); if(!rows.length) return say('bad','There are no rows under the column names.'); const C=Math.round(r.c); if(!(C>0)||!isFinite(r.g)||rows.length*p.length>5000) return say('bad','That\'s too many copies, or a number is missing.');
  try{say('',`Making ${rows.length} copies…`); const out=[]; for(const [i,row] of rows.entries()){const M=G.move(i%C*(b.w+r.g),Math.floor(i/C)*(b.h+r.g)), vals=Object.fromEntries(names.map((n,j)=>[n,row[j]??''])); out.push(...(await refilled(i?copies(p).map(s=>xf(s,M)):p,s=>({row:vals,...(counts(s)?{num:(s.p.num??1)+i}:{})}))))} swap(p,out)}catch(e){oops(e)}
}

// ------------------------------------------------ text on a path
async function textOnPath(){
  const p=picked(), t=p.filter(s=>s.t==='text'), o=p.filter(s=>s.t!=='text'); if(t.length!==1||o.length!==1) return say('bad','Select one text and one line or shape for it to follow.');
  const lines=geoOf(o[0]).paths.map(q=>G.mapPath(q,o[0].m)), along=lines.reduce((a,q)=>G.length(q)>G.length(a)?q:a); const q={...t[0].p,bend:0,align:'center',along,at:0,flip:false,lift:1};
  try{const g=await textGeo(q); commit({...doc,shapes:doc.shapes.map(s=>s.id===t[0].id?{...s,p:q,geo:g,m:[1,0,0,1,0,0],start:undefined}:s)}); pick([t[0].id]); if(!g.over) say('ok','The text follows the line now.',['It keeps its own copy of the line, so moving the line later doesn\'t move the text.',...(layerOf(o[0]).role==='cut'?['The line itself is still cut. Delete it, or move it to Guides, if it was only there for the text.']:[])])}catch(e){oops(e)}
}
async function offPath(id){const s=shape(id), b=boxOf(s), {along,at,flip,lift,...p}=s.p; try{const g=await textGeo(p); commit({...doc,shapes:doc.shapes.map(o=>o.id===id?{...o,p,geo:g,m:G.move(b.x,b.y+b.h)}:o)})}catch(e){oops(e)}}
function textExtras(s,t){                           // the extra boxes in the Shape panel
  const q=s.p, k=tokens(q.text), f=[]; if(k.some(x=>x[0]==='#')) f.push(field('Number',q.num??1,v=>t('num')(Math.round(v)),{min:0,max:1e9,title:'What {##} shows. Grid of copies counts up from here.'}));
  if(q.along) f.push(field('Where on the line',q.flip?'1':'',v=>t('flip')(!!v),{wide:true,options:q.along.closed?[['Outside, from the top',''],['Inside, from the bottom','1']]:[['Above it',''],['Below it','1']]}),field('Slide along, mm',q.at||0,t('at'),{min:-5000,max:5000}),field('Away from line, mm',q.lift||0,t('lift'),{min:-300,max:300}),el('button',{textContent:'Take off the path',className:'wide',onclick:()=>offPath(s.id)}));
  return f;
}

// ------------------------------------------------ test pieces
const VARY={speed:['Speed, mm/s',1,400,1],power:['Power, %',1,100,1],height:['Height, mm',.1,20,.1],focus:['Focus',-20,20,1],psi:['Air, PSI',1,150,1]};
const handOf=l=>{const m=S.materials[l?.material]; return m&&{...m.manual,...(l.hand||{})}};      // set by hand at the machine; test pieces have their own
async function trialMaterial(key){                  // a locked or built-in material is never varied itself: its test pieces use a copy
  const m=S.materials[key]; if(!m.tested&&!m.builtin) return key; const same=x=>LOCKED.every(k=>x[k]===m[k])&&recipe(x)===recipe(m)&&x.manual.focus===m.manual.focus&&x.manual.psi===m.manual.psi;
  for(let i=1;;i++){const title=`${m.title.slice(0,40)} test pieces${i>1?' '+i:''}`, k=Object.keys(S.materials).find(k=>S.materials[k].title===title), old=S.materials[k]; if(old&&!old.tested&&same(old)) return k; if(old) continue; S.materials=(await call('/material',{title,focus:m.manual.focus,psi:m.manual.psi,nozzle:m.manual.nozzle,settings:{...m,...cutOf(m)}})).materials; return Object.keys(S.materials).find(k=>S.materials[k].title===title)}
}
async function testPieces(){
  const l0=doc.layers.find(l=>l.id===active&&l.role==='cut')||doc.layers.find(l=>l.role==='cut'), r=await ask('Test pieces','A row of squares, each cut with a different value. Small holes along the edges say which is which: one hole for the first, two for the second.',[{id:'m',label:'Material',type:'select',wide:true,value:l0.material,options:Object.entries(S.materials).map(([k,m])=>[m.title,k])},{id:'v',label:'What to vary',type:'select',value:'speed',options:Object.entries(VARY).map(([k,v])=>[v[0].split(',')[0],k])},{id:'n',label:'How many (2 to 10)',value:5},{id:'a',label:'From',value:80},{id:'b',label:'To',value:160},{id:'s',label:'Size of each, mm',value:25}],[['Make them','ok'],['Cancel','']]); if(!r) return;
  const [name,min,max,step]=VARY[r.v], n=Math.round(r.n); if(!(n>=2&&n<=10)) return say('bad','Make 2 to 10 test pieces.'); if(!(r.s>=20&&r.s<=150)) return say('bad','Test pieces can be 20 to 150 mm.'); if(!(r.a>=min&&r.a<=max&&r.b>=min&&r.b<=max&&r.a!==r.b)) return say('bad',`${name} has to run between ${min} and ${max}, from one value to another.`);
  try{
    const vals=[...Array(n)].map((_,i)=>R(Math.round((r.a+(r.b-r.a)*i/(n-1))/step)*step,2)); if(new Set(vals).size<n) return say('bad','Those values are too close together for that many pieces.'); const key=await trialMaterial(r.m), m=S.materials[key], hand=r.v==='focus'||r.v==='psi', tag=Date.now().toString(36), layers=[], shapes=[]; let layerNo=0; while(doc.layers.some(l=>l.id==='T'+(layerNo+1)||l.id.startsWith('T'+(layerNo+1)+'-'))) layerNo++;
    vals.forEach((v,i)=>{const id='T'+(layerNo+1)+'-'+(i+1), g=['t'+tag+i], at=(x,y)=>G.move(BED/2+(i-(n-1)/2)*(r.s+4)+x,BED/2+y), dots=[...Array(i+1)].map((_,k)=>{const row=k>4?1:0, many=row?i-4:Math.min(5,i+1); return newShape('ellipse',{layer:id,group:g,p:{w:1.6,h:1.6},m:at((k%5-(many-1)/2)*3.4,(row?1:-1)*(r.s/2-2.6))})});
      layers.push({...newLayer(`${name.split(',')[0]} ${v}`),...cutOf(m),id,color:COLORS[i%COLORS.length],material:key,on:!hand||!i,...(hand?{hand:{[r.v]:v}}:{[r.v]:v}),test:tag}); shapes.push(newShape('rect',{layer:id,group:g,p:{w:r.s,h:r.s,r:0},m:at(0,0),name:`${name.split(',')[0]} ${v}`}),newShape('ellipse',{layer:id,group:g,p:{w:r.s*.3,h:r.s*.3},m:at(0,0)}),...dots)});
    const k=doc.layers.findIndex(l=>l.role!=='cut'); commit({layers:[...doc.layers.slice(0,k),...layers,...doc.layers.slice(k)],shapes:[...doc.shapes,...shapes]}); let placed; try{placed=await placeOnStock(shapes,{gap:3,margin:4,turns:'none',corner:'front-left',n:1})}catch(e){say('bad',`The test pieces are in the middle of the bed, because they couldn't be placed: ${e.message}`); return}
    if(!placed.missed) setTimeout(async()=>{while(checking) await new Promise(q=>setTimeout(q,100)); if(doc.layers.some(l=>l.test===tag)&&hand) say('ok',`${name.split(',')[0]} is set by hand, so only the first piece is on.`,['After cutting it, use Test > Next test piece, set the machine to what it says, and cut again. Don\'t move the sheet.'])},600);
  }catch(e){oops(e)}
}
function nextTest(){
  const set=doc.layers.filter(l=>l.test&&l.hand), now=set.find(l=>l.on), mine=set.filter(l=>l.test===(now||set[0])?.test), i=mine.indexOf(now); if(!mine.length) return say('bad','There are no test pieces that need a hand setting.'); const next=mine[i+1]; if(!next) return say('ok','That was the last test piece.');
  commit({...doc,layers:doc.layers.map(l=>mine.includes(l)?{...l,on:l===next}:l)}); active=next.id; panels(); const h=handOf(next); say('',`${next.name} is next. Set focus ${h.focus} and ${h.psi} PSI at the machine.`);
}
async function kerfFromPiece(){                      // a part comes out smaller by what the kerf setting missed, and its hole bigger
  const l=doc.layers.find(l=>l.id===active&&l.role==='cut')||doc.layers.find(l=>l.role==='cut'), m=S.materials[l.material], r=await ask('Work out the kerf','Measure a piece cut with this layer\'s settings. Give the outside, a hole, or both.',[{id:'k',label:'Kerf it was cut with, mm',value:l.kerf,wide:true},{id:'a',label:'Outside as drawn, mm',value:25},{id:'b',label:'Outside measured',value:''},{id:'c',label:'Hole as drawn, mm',value:7.5},{id:'d',label:'Hole measured',value:''}],[['Work it out','ok'],['Cancel','']]); if(!r) return;
  const got=[]; if(isFinite(r.b)&&r.b>0) got.push(r.k+r.a-r.b); if(isFinite(r.d)&&r.d>0) got.push(r.k+r.d-r.c); if(!got.length||!isFinite(r.k)) return say('bad','Fill in at least one measured size.'); const k=got.reduce((a,b)=>a+b)/got.length; if(!(k>0&&k<=2)) return say('bad',`That gives a kerf of ${R(k)} mm, which can't be right. Check the sizes.`);
  const apart=got.length>1&&Math.abs(got[0]-got[1])>.05?[`The outside says ${R(got[0])} and the hole says ${R(got[1])}, so measure again if you can.`]:[]; if(m?.tested) return say('ok',`The kerf comes to ${R(k)} mm. ${m.title} is locked, so it stays at ${m.kerf}.`,apart);
  if((await ask('Work out the kerf',`The kerf comes to ${R(k)} mm. Use it on ${l.name}? ${apart.join('')}`,[],[['Use it','ok'],['Cancel','']]))?.button==='ok') setLayer(l.id,{kerf:R(k)});
}
