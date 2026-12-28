'use strict';
// "What comes loose": after a cut, each piece the laser has cut all the way round, lifted off the sheet.
// It shows what the plan knows, which is what's cut free. It can't know which pieces you want, or which way one falls.
let apart=null;                                      // {doc, roots, slugs, inner, t0, fall}
const Loose=(()=>{
const STILL=matchMedia('(prefers-reduced-motion: reduce)').matches, METAL='#cfd6dc', SCRAP='#5d666f', AMBER='#ffb300', HELD='#74d08f';
const ring=(p,a=new Path2D())=>{a.moveTo(p[0],p[1]); for(let i=2;i<p.length;i+=2) a.lineTo(p[i],p[i+1]); a.closePath(); return a};
const middle=p=>{let x0=1e9,x1=-1e9,y0=1e9,y1=-1e9; for(let i=0;i<p.length;i+=2){x0=Math.min(x0,p[i]); x1=Math.max(x1,p[i]); y0=Math.min(y0,p[i+1]); y1=Math.max(y1,p[i+1])} return [(x0+x1)/2,(y0+y1)/2]};

async function show(o={}){                           // fall: the lesson knows its own drawing, so it may show the pieces dropping
  if(!cutting().length) return say('bad','Draw or open something first.');
  const at=doc; let r; try{r=await call('/loose',job())}catch(e){return say('bad','That can\'t be shown until the job passes its check: '+e.message)} if(at!==doc) return;
  if(player) endPreview(); const P=r.pieces.map(q=>({...q,path:ring(q.p),area:ring(q.p),at:middle(q.p)})); for(const q of P) if(q.in>=0) ring(q.p,P[q.in].area);
  apart={doc:at,roots:P.filter(q=>q.in<0),slugs:P.filter(q=>q.in>=0&&q.hole),inner:P.filter(q=>q.in>=0&&!q.hole),t0:performance.now(),fall:!!o.fall};
  bar(P); draw(); tick2();
}
function hide(){if(!apart) return; apart=null; $('loosebar').hidden=true; draw()}
function bar(P){
  const b=$('loosebar'); b.hidden=!!lesson; if(lesson) return; const loose=P.filter(q=>!q.hole&&!q.held), n=(k,a,z)=>`${k} ${k===1?a:z}`, inside=loose.filter(q=>q.in>=0).length, small=loose.filter(q=>q.small).length, held=P.filter(q=>q.held).length;
  const key=(c,t)=>el('span',{className:'key'},el('i',{style:`background:${c}`}),t);
  b.replaceChildren(el('div',{className:'grow'},el('b',{textContent:`${n(loose.length,'loose piece','loose pieces')}. `}),
    [inside&&`${n(inside,'is','are')} inside a cutout, so nothing holds ${inside===1?'it':'them'} to the part around ${inside===1?'it':'them'}.`,small&&`${n(small,'is','are')} small enough to drop or tip up.`,held&&`${n(held,'is','are')} still held by tabs.`].filter(Boolean).join(' '),
    el('div',{className:'keys'},...(loose.length>inside?[key(METAL,'Loose piece')]:[]),...(inside?[key(AMBER,'Loose piece inside a cutout')]:[]),...(apart.slugs.length?[key(SCRAP,'Cut out of a hole')]:[]),...(held?[key(HELD,'Held by tabs')]:[]))),
    el('button',{textContent:'Close',onclick:hide}));
}
const LEN=2600, easy=t=>{t=Math.min(1,Math.max(0,t)); return t*t*(3-2*t)};
const since=()=>STILL?1e9:performance.now()-apart.t0, done=()=>!apart||since()>LEN;
function tick2(){if(!apart) return; draw(); if(!done()) requestAnimationFrame(tick2)}
function paintLoose(px){
  const t=since(), up=easy(t/700)*9*px, {roots,slugs,inner,fall}=apart; ctx.fillStyle='#0007'; if(!lesson) ctx.fillRect(0,0,BED,BED);
  const drop=(q,start)=>{const k=fall?easy((t-start)/700):0, [x,y]=q.at, s=1-.45*k; ctx.globalAlpha*=1-k; ctx.translate(x,y+k*14*px); ctx.scale(s,s); ctx.translate(-x,-y); return k};
  ctx.fillStyle='#07080a'; for(const q of [...roots.filter(q=>!q.held),...slugs]) ctx.fill(q.path);
  for(const q of slugs){ctx.save(); drop(q,500); ctx.fillStyle=SCRAP; ctx.fill(q.area,'evenodd'); ctx.restore()}
  if(!fall) for(const q of inner) one(q,AMBER,0,px);
  for(const q of roots) one(q,METAL,q.held?0:up,px);
  if(fall) inner.forEach((q,i)=>{ctx.save(); ctx.translate(0,-up); const k=drop(q,1100+i*160); ctx.fillStyle=METAL; ctx.fill(q.area,'evenodd'); ctx.restore(); if(k>.6){ctx.save(); ctx.translate(0,-up); ctx.setLineDash([4*px,3*px]); ctx.strokeStyle='#ff5a3c'; ctx.lineWidth=2*px; ctx.stroke(q.path); ctx.restore()}});
}
function one(q,c,up,px){
  ctx.save(); ctx.translate(0,-up); const d=devicePixelRatio||1; if(up){ctx.shadowColor='#000c'; ctx.shadowBlur=14*d; ctx.shadowOffsetY=9*d}
  ctx.fillStyle=c; if(!q.held) ctx.fill(q.area,'evenodd'); ctx.shadowColor='transparent'; ctx.strokeStyle=q.held?HELD:'#fff'; ctx.lineWidth=(q.held?2.5:1)*px; ctx.stroke(q.path); ctx.restore();
}
return {show,hide,paint:paintLoose,done};
})();
