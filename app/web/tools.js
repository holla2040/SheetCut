'use strict';
const ICON={select:'M5 3l14 8-6 2-3 6z',node:'M4 18C6 8 14 6 20 6M2 16h4v4H2zM18 4h4v4h-4z',pen:'M5 18L11 7l8 6M3 16h4v4H3zM9 5h4v4H9zM17 11h4v4h-4z',spline:'M3 17c4-12 6-12 9-5s5 7 9-5M3 17h.01M12 12h.01M21 7h.01',free:'M4 20l4-1L20 7l-3-3L5 16zM14 7l3 3',rect:'M4 6h16v12H4z',circle:'M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16z',ellipse:'M12 7c5.500 0 9.500 2.200 9.500 5s-4 5-9.500 5-9.500-2.200-9.500-5 4-5 9.500-5z',poly:'M12 3l8 6-3 10H7L4 9z',star:'M12 3l2.6 6 6.4.5-4.9 4.2 1.5 6.3L12 16.600l-5.600 3.400 1.500-6.300L3 9.500 9.400 9z',text:'M5 6V4h14v2M12 4v16M9 20h6',trim:'M6 6l12 12M18 6l-7 7M6 18l3-3M4 4h3v3H4zM4 17h3v3H4z',start:'M5 21V4h11l-2 4 2 4H5',measure:'M3 17L17 3l4 4L7 21zM8 12l2 2M11 9l2 2M14 6l2 2'};
const toolButtons={}; let fontList=['Arial'], clip=null, space=false;
const near=(a,b,px=8)=>Math.hypot(a[0]-b[0],a[1]-b[1])<px/view.k, zero=()=>({n:[],paths:[]});
const round=(v,s)=>Math.round(v/s)*s;
const snapStep=()=>+$('snap').value;

function snapTo(p,skip=new Set(),extra=[]){            // the nearest useful point, else the grid
  guides=[]; const s=snapStep(); if(s<0) return p; let best=null; const r=9/view.k, tryPt=q=>{const d=Math.hypot(q[0]-p[0],q[1]-p[1]); if(d<r&&(!best||d<best.d)) best={d,q}};
  for(const q of extra) tryPt(q); for(const o of doc.shapes){if(skip.has(o.id)||!visible(o)) continue; const b=boxOf(o); if(!b||p[0]<b.x-r||p[0]>b.x+b.w+r||p[1]<b.y-r||p[1]>b.y+b.h+r) continue; for(const q of snapPts(o)) tryPt(q)}
  if(best){const [x,y]=best.q, c=5/view.k; guides=[[x-c,y-c,x+c,y+c],[x-c,y+c,x+c,y-c]]; return [x,y]} return s?[round(p[0],s),round(p[1],s)]:p;
}
function snapBox(b,skip){                              // line a moving box up with its neighbours
  guides=[]; const s=snapStep(); if(s<0) return [0,0]; const r=7/view.k, out=[0,0], hit=[null,null]; let best=[r,r];
  const mine=[[b.x,b.x+b.w/2,b.x+b.w],[b.y,b.y+b.h/2,b.y+b.h]]; let n=0;
  for(const o of doc.shapes){if(skip.has(o.id)||!visible(o)||n++>1500) continue; const q=boxOf(o); if(!q) continue; const its=[[q.x,q.x+q.w/2,q.x+q.w],[q.y,q.y+q.h/2,q.y+q.h]];
    for(const k of [0,1]) for(const u of mine[k]) for(const v of its[k]) if(Math.abs(u-v)<best[k]){best[k]=Math.abs(u-v); out[k]=v-u; hit[k]=[v,q]}}
  if(s) for(const k of [0,1]) if(!hit[k]) out[k]=round(mine[k][0],s)-mine[k][0];
  if(hit[0]){const [v,q]=hit[0]; guides.push([v,Math.min(b.y,q.y)-5/view.k,v,Math.max(b.y+b.h,q.y+q.h)+5/view.k])} if(hit[1]){const [v,q]=hit[1]; guides.push([Math.min(b.x,q.x)-5/view.k,v,Math.max(b.x+b.w,q.x+q.w)+5/view.k,v])} return out;
}
function hitShape(x,y){
  const r=6/view.k, list=[]; for(const s of doc.shapes){if(!editable(s)) continue; const b=boxOf(s); if(b&&x>=b.x-r&&x<=b.x+b.w+r&&y>=b.y-r&&y<=b.y+b.h+r) list.push(s)}
  const c=document.createElement('canvas').getContext('2d'); c.lineWidth=2*r; for(let i=list.length-1;i>=0;i--) if(c.isPointInStroke(pathOf(list[i]),x,y)) return list[i];
  return list.filter(s=>geoOf(s).paths.some(p=>p.closed)&&c.isPointInPath(pathOf(s),x,y,'evenodd')).sort((a,b)=>boxOf(a).w*boxOf(a).h-boxOf(b).w*boxOf(b).h)[0]||null;
}
const strokeBox=(b,px,dash=true)=>{ctx.strokeStyle='#ffb300'; ctx.lineWidth=px; ctx.setLineDash(dash?[4*px,3*px]:[]); ctx.strokeRect(b.x,b.y,b.w,b.h); ctx.setLineDash([])};
const dot=(x,y,px,fill='#ffb300',r=4.5,sq=true)=>{ctx.fillStyle=fill; ctx.strokeStyle='#000'; ctx.lineWidth=px; ctx.beginPath(); sq?ctx.rect(x-r*px,y-r*px,2*r*px,2*r*px):ctx.arc(x,y,r*px,0,7); ctx.fill(); ctx.stroke()};
const drawPaths=(paths,px,color='#ffd23d')=>{ctx.strokeStyle=color; ctx.lineWidth=1.5*px; ctx.stroke(pathOf({geo:{paths},m:[1,0,0,1,0,0]}))};

// The sizes beside a shape while it's drawn. Tab goes into them, and a typed one stays put while the mouse sets the rest
const Sizer=(()=>{
  const box=el('div',{id:'sizer',hidden:true}), made={}; document.body.append(box); let typed={}, order=[];
  const field=(k,label)=>made[k]??=(()=>{const i=el('input',{inputMode:'decimal','aria-label':label+', mm',autocomplete:'off'}); i.oninput=()=>{const v=G.parse(i.value); if(v>0&&v<=5000) typed[k]=v; else delete typed[k]; tool.resize?.()};
    i.onkeydown=e=>{e.stopPropagation(); if(!['Tab','Enter','Escape'].includes(e.key)) return; e.preventDefault(); if(e.key==='Tab') api.enter(e.shiftKey?-1:1); else if(e.key==='Enter') tool.enter?.(); else {tool.cancel?.(); canvas.focus({preventScroll:true})}};
    box.append(i); return {i}})();
  const api={get open(){return !box.hidden}, get typing(){return box.contains(document.activeElement)}, get used(){return api.typing||!!Object.keys(typed).length}, get:k=>typed[k],
    enter(by=1){const at=order.findIndex(k=>made[k].i===document.activeElement), k=order[at<0?0:(at+by+order.length)%order.length]; if(k) api.go(k)}, go(k){made[k].i.focus({preventScroll:true}); made[k].i.select()},
    show(list){const c=canvas.getBoundingClientRect(); box.hidden=false; order=list.map(q=>q.k); for(const k in made) made[k].i.hidden=!order.includes(k);
      for(const q of list){const {i}=field(q.k,q.label), [x,y]=toScreen(...q.at); i.hidden=false; if(!(q.k in typed)&&!(i===document.activeElement&&i.value==='')){const v=String(R(q.v,2)); if(i.value!==v){i.value=v; if(i===document.activeElement) i.select()}}
        const W=i.offsetWidth, H=i.offsetHeight; i.style.left=c.left+Math.min(c.width-W,Math.max(0,q.side?x-W-1:x-W/2))+'px'; i.style.top=c.top+Math.min(c.height-H,Math.max(0,q.side||q.mid?y-H/2:y-H-1))+'px'}},
    hide(){if(api.typing) canvas.focus({preventScroll:true}); box.hidden=true; typed={}; order=[]; for(const k in made) made[k].i.value=''}};
  return api;
})();
// Hold and drag, or click, move and click again
const drawing={
  down(p,e){if(this.on){this.move(p,e); if(this.big()) this.enter(); return} this.a=this.c=e.altKey?p:snapTo(p); this.on=this.held=true; this.even=this.mid=false; this.t=0; this.resize()},
  up(){if(!this.on||!this.held) return; this.held=false; if(!Sizer.used&&this.big()) this.enter()},
  enter(){if(!this.on) return; if(this.none()) return Sizer.go(this.none()); const s=this.make(); this.end(); add([s])},
  paint(){draw(); Sizer.show(this.sizes())},
  end(){this.on=this.held=false; guides=[]; Sizer.hide(); hint()},
  cancel(){if(this.on){this.end(); draw(); return true}}, back(){return this.cancel()}, stop(){this.cancel()},
  draw(px){if(!this.on) return; if(!this.none()){const s=this.make(); drawPaths(geoOf(s).paths.map(q=>G.mapPath(q,s.m)),px); this.across?.(px)} Sizer.show(this.sizes())}};
// ------------------------------------------------ tools
const TOOLS={
select:{name:'Select',key:'v',hint:'Drag to move. Corners scale. Sides stretch. The round handle turns. Shift adds to the selection. Alt-drag a box picks from every visible layer. Right-click while dragging turns 90°.',
  items(){                                          // each selected shape or group by itself, when there's more than one. Tiny ones on the screen have no handles, or you couldn't grab the shape
    const seen=new Set(), o=[]; if(sel.length<2) return o; const on=new Set(sel); for(const s of picked()) if(!seen.has(s.id)){const ids=family(s).filter(i=>on.has(i)); ids.forEach(i=>seen.add(i)); o.push({ids,box:G.joinBox(ids.map(i=>boxOf(shape(i))))})} return o.length>1?o.filter(q=>q.box&&Math.max(q.box.w,q.box.h)*view.k>=30):[]},
  handles(){const b=selBox(); return b?[...this.around(b),...this.items().flatMap(q=>this.around(q.box).map(h=>({...h,...q})))]:[]},      // the outer ones first, so they win where two sit on the same spot
  around(b){const o=[]; for(const i of [0,.5,1]) for(const j of [0,.5,1]) if(i!==.5||j!==.5) o.push({i,j,x:b.x+b.w*i,y:b.y+b.h*j}); o.push({turn:1,x:b.x+b.w/2,y:b.y-26/view.k}); return o},
  down(p,e){
    const h=!e.shiftKey&&this.handles().find(h=>near([h.x,h.y],p,8)); this.from=p; this.was=new Map(picked().map(s=>[s.id,s])); this.before=doc; this.box=selBox();
    if(h?.ids){this.was=new Map([...this.was].filter(([i])=>h.ids.includes(i))); this.box=h.box} if(h) return this.drag=h.turn?{do:'turn'}:{do:'scale',h};
    const s=hitShape(...p); if(!s){this.drag={do:'band',all:e.altKey,keep:e.shiftKey?[...sel]:[]}; if(!e.shiftKey) pick([]); return}
    const f=e.altKey?[s.id]:family(s); if(e.shiftKey){pick(sel.includes(s.id)?sel.filter(i=>!f.includes(i)):[...sel,...f])} else if(!sel.includes(s.id)) pick(f); else {sel=[...sel.filter(i=>!f.includes(i)),...f]; panels()}
    this.was=new Map(picked().map(s=>[s.id,s])); this.box=selBox(); this.drag={do:'move',copy:e.ctrlKey||e.metaKey}},
  move(p,e){
    const d=this.drag; if(!d){const h=this.handles().find(h=>near([h.x,h.y],p,8)); canvas.style.cursor=h?(h.turn?'grab':h.i===.5?'ns-resize':h.j===.5?'ew-resize':(h.i===h.j?'nwse-resize':'nesw-resize')):hitShape(...p)?'move':'default'; return}
    if(!d.moved&&near(p,this.from,3)) return; d.moved=true; const b=this.box; let M;
    if(d.do==='band'){this.to=p; draw(); return}
    if(d.do==='move'){let dx=p[0]-this.from[0], dy=p[1]-this.from[1]; if(e.shiftKey) Math.abs(dx)>Math.abs(dy)?dy=0:dx=0; if(!e.altKey&&b){const [a,c]=snapBox({...b,x:b.x+dx,y:b.y+dy},this.was); if(!(e.shiftKey&&!dx)) dx+=a; if(!(e.shiftKey&&!dy)) dy+=c} else guides=[]; M=G.move(dx,dy); hint(`${R(dx,2)}, ${R(dy,2)} mm`)}
    if(d.do==='turn'){const a=q=>Math.atan2(q[0]-b.x-b.w/2,b.y+b.h/2-q[1])*180/Math.PI; let t=a(p); if(!e.altKey) t=round(t,e.shiftKey?15:1); M=G.turn(t,b.x+b.w/2,b.y+b.h/2); hint(`${R(t,1)}°`)}
    if(d.do==='scale'){const {i,j}=d.h, q=snapTo(p,this.was), fx=e.ctrlKey?b.x+b.w/2:b.x+b.w*(1-i), fy=e.ctrlKey?b.y+b.h/2:b.y+b.h*(1-j); let sx=i===.5||b.w<1e-6?1:(q[0]-fx)/(b.x+b.w*i-fx), sy=j===.5||b.h<1e-6?1:(q[1]-fy)/(b.y+b.h*j-fy); if(i!==.5&&j!==.5&&!e.shiftKey) sx=sy=Math.max(Math.abs(sx),Math.abs(sy)); if(Math.abs(sx)<1e-3||Math.abs(sy)<1e-3) return; M=G.about(fx,fy,sx,sy); hint(`${R(Math.abs(b.w*sx),2)} × ${R(Math.abs(b.h*sy),2)} mm`)}
    doc={...this.before,shapes:this.before.shapes.map(s=>this.was.has(s.id)?xf(this.was.get(s.id),M):s)}; d.M=M; bar(); draw()},
  quarter(p,e){const d=this.drag; if(d?.do!=='move') return false; const M=G.turn(90,...this.from); this.was=new Map([...this.was].map(([i,s])=>[i,xf(s,M)])); this.box=G.joinBox([...this.was.values()].map(boxOf)); d.moved=true; this.move(p,e); return true},      // the right button during a drag: a quarter turn about the spot you're holding
  up(p){
    const d=this.drag; this.drag=null; guides=[]; hint(); if(!d) return;
    if(d.do==='band'){if(d.moved){const [a,b]=[this.from,this.to], x0=Math.min(a[0],b[0]), x1=Math.max(a[0],b[0]), y0=Math.min(a[1],b[1]), y1=Math.max(a[1],b[1]), cross=b[0]<a[0];
      across=d.all; const inn=doc.shapes.filter(s=>{if(!editable(s)) return false; const q=boxOf(s); if(!q) return false; if(q.x>=x0&&q.x+q.w<=x1&&q.y>=y0&&q.y+q.h<=y1) return true; return cross&&q.x<=x1&&q.x+q.w>=x0&&q.y<=y1&&q.y+q.h>=y0&&geoOf(s).paths.some(w=>{const f=G.flat(G.mapPath(w,s.m),.5); if(w.closed) f.push(f[0]); return f.some((c,k)=>k&&crosses(f[k-1],c,x0,y0,x1,y1))})}); across=false; pick([...d.keep,...inn.flatMap(family)])} this.to=null; draw(); return}
    if(!d.moved){draw(); return} const next=doc; doc=this.before; if(d.copy&&d.do==='move'){const more=copies([...this.was.values()]).map(s=>xf(s,d.M)); add(more)} else commit(next)},
  cancel(){if(this.drag&&this.drag.moved&&this.drag.do!=='band'){doc=this.before; this.drag=null; guides=[]; hint(); panels(); draw(); return true} if(sel.length){pick([]); return true}},
  dbl(p){const s=hitShape(...p); if(s){pick([s.id]); if(s.t==='text'){$('words')?.focus(); $('words')?.select()} else useTool('node')}},
  draw(px){const b=selBox(); if(b){for(const q of this.items()) strokeBox(q.box,px); strokeBox(b,px); if(!this.drag||this.drag.do==='scale') for(const h of this.handles()) dot(h.x,h.y,px,h.turn?'#fff':'#ffb300',4.5,!h.turn)} if(this.drag?.do==='band'&&this.to){const [a,c]=[this.from,this.to], x=c[0]<a[0]; ctx.fillStyle=x?'#25c26e22':'#2f9bff22'; ctx.strokeStyle=x?'#25c26e':'#2f9bff'; ctx.lineWidth=px; ctx.fillRect(a[0],a[1],c[0]-a[0],c[1]-a[1]); ctx.strokeRect(a[0],a[1],c[0]-a[0],c[1]-a[1])}}},

node:{name:'Edit points',key:'n',hint:'Drag points and handles. Double-click a line to add a point, Delete removes. Shift picks more than one. Drag an edge of the sheet\'s outline to move that edge.',sel:new Set(),
  start(){this.sel=new Set(); const s=picked()[0]; if(!s){const c=doc.shapes.filter(editable); if(c.length===1) pick([c[0].id])} this.fix()},
  changed(){const s=this.s(); if(!s) this.sel.clear(); else for(const k of [...this.sel]){const [i,j]=k.split(',').map(Number); if(!(geoOf(s).paths[i]?.n.length>j)) this.sel.delete(k)}},
  s(){const p=picked(); return p.length===1&&editable(p[0])?p[0]:null},
  fix(){if(picked().length>1) pick([sel[sel.length-1]])},
  own(){const s=this.s(); return s.t==='path'&&s.m.every((v,i)=>v===[1,0,0,1,0,0][i])?s:toPath(s)},
  put(paths,s=this.s()){commit({...doc,shapes:doc.shapes.map(o=>o.id===s.id?{...toPath(s),geo:{paths:paths.filter(p=>p.n.length>1)}}:o)})},
  pts(){const s=this.s(); return s?geoOf(s).paths.map(p=>G.mapPath(p,s.m)):[]},
  find(p){const P=this.pts(); for(const k of this.sel){const [i,j]=k.split(',').map(Number), q=P[i]?.n[j]; if(!q) continue; for(const h of [2,4]) if((q[h]!==q[0]||q[h+1]!==q[1])&&near([q[h],q[h+1]],p,7)) return {i,j,h}} let b=null; P.forEach((c,i)=>c.n.forEach((q,j)=>{const d=Math.hypot(q[0]-p[0],q[1]-p[1]); if(d<8/view.k&&(!b||d<b.d)) b={i,j,h:0,d}})); return b},
  // an edge of the sheet's outline moves in or out by itself, and its corners slide along the edges next to it
  edge(p){const s=this.s(); if(!s||layerOf(s).role!=='stock') return null; const h=G.nearest(geoOf(s).paths,s.m,...p); if(!(h?.d<8/view.k)) return null; const c=this.pts()[h.path], n=c.n.length, a=c.n[h.seg], b=c.n[(h.seg+1)%n], u=G.unit(b[0]-a[0],b[1]-a[1]); return {i:h.path,a:h.seg,b:(h.seg+1)%n,u,side:Math.abs(u[1])>Math.abs(u[0]),h:0}},
  slide(p){const {i,a,b,u}=this.hit, P=this.base.map(c=>({closed:c.closed,n:c.n.map(q=>[...q])})), n=P[i].n, N=n.length, o=this.base[i].n, v=[-u[1],u[0]], d=(p[0]-this.from[0])*v[0]+(p[1]-this.from[1])*v[1];
    for(const [j,k] of [[a,(a+N-1)%N],[b,(b+1)%N]]){const w=G.unit(o[j][0]-o[k][0],o[j][1]-o[k][1]), c=w[0]*v[0]+w[1]*v[1], m=Math.abs(c)>.3?[w[0]*d/c,w[1]*d/c]:[v[0]*d,v[1]*d]; n[j]=o[j].map((x,z)=>x+m[z%2])}
    const s=this.s(); hint(this.hit.side?`X ${R((n[a][0]+n[b][0])/2,2)}`:`Y ${R((n[a][1]+n[b][1])/2,2)}`); doc={...this.before,shapes:this.before.shapes.map(x=>x.id===s.id?{...toPath(s),geo:{paths:P}}:x)}; draw()},
  down(p,e){this.from=p; this.hit=null; const s=this.s(), f=s&&this.find(p), g=!f&&!e.shiftKey&&this.edge(p); if(g){this.sel.clear(); this.hit=g; this.before=doc; this.base=this.pts(); shapePanel(); draw(); return} if(f){const k=f.i+','+f.j; if(!f.h){if(e.shiftKey) this.sel.has(k)?this.sel.delete(k):this.sel.add(k); else if(!this.sel.has(k)) this.sel=new Set([k])} this.hit=f; this.before=doc; this.base=this.pts(); shapePanel(); draw(); return}
    const o=hitShape(...p); if(o&&o!==s){this.sel.clear(); pick([o.id])} else if(!e.shiftKey){this.sel.clear()} this.band=p; shapePanel(); draw()},
  move(p,e){if(!this.hit){if(this.band){this.to=p; draw()} else {const s=this.s(); const g=s&&!this.find(p)&&this.edge(p); canvas.style.cursor=g?(g.side?'ew-resize':'ns-resize'):s&&this.find(p)?'move':'default'} return} if(!this.moved&&near(p,this.from,3)) return; this.moved=true; if(this.hit.u) return this.slide(p);
    const {i,j,h}=this.hit, P=this.base.map(c=>({closed:c.closed,n:c.n.map(q=>[...q])})), q=P[i].n[j], o=this.base[i].n[j];
    if(h){const t=e.altKey?p:snapStep()>0?p:p; q[h]=t[0]; q[h+1]=t[1]; const w=6-h, l=Math.hypot(o[w]-o[0],o[w+1]-o[1]), a=G.unit(o[2]-o[0],o[3]-o[1]), b=G.unit(o[4]-o[0],o[5]-o[1]); if(!e.altKey&&l>1e-9&&Math.abs(a[0]*b[1]-a[1]*b[0])<.02&&a[0]*b[0]+a[1]*b[1]<0){const u=G.unit(q[0]-t[0],q[1]-t[1]); q[w]=q[0]+u[0]*l; q[w+1]=q[1]+u[1]*l}}
    else {const t=e.altKey?p:snapTo(p,new Set([this.s().id]),this.base.flatMap((c,a)=>c.n.filter((_,b)=>!this.sel.has(a+','+b)).map(n=>[n[0],n[1]]))); let dx=t[0]-o[0], dy=t[1]-o[1]; if(e.shiftKey) Math.abs(dx)>Math.abs(dy)?dy=0:dx=0; for(const k of this.sel){const [a,b]=k.split(',').map(Number); P[a].n[b]=P[a].n[b].map((v,z)=>v+(z%2?dy:dx))} hint(`X ${R(o[0]+dx,2)}  Y ${R(o[1]+dy,2)}`)}
    const s=this.s(); doc={...this.before,shapes:this.before.shapes.map(x=>x.id===s.id?{...toPath(s),geo:{paths:P}}:x)}; draw()},
  up(){guides=[]; hint(); if(this.hit&&this.moved){const n=doc; doc=this.before; commit(n)} if(this.band&&this.to){const [a,b]=[this.band,this.to]; this.pts().forEach((c,i)=>c.n.forEach((q,j)=>{if(q[0]>=Math.min(a[0],b[0])&&q[0]<=Math.max(a[0],b[0])&&q[1]>=Math.min(a[1],b[1])&&q[1]<=Math.max(a[1],b[1])) this.sel.add(i+','+j)})); shapePanel()} this.hit=this.band=this.to=null; this.moved=false; draw()},
  dbl(p){const s=this.s(); if(!s||this.find(p)) return; const h=G.nearest(geoOf(s).paths,s.m,...p); if(h.d>10/view.k) return; const P=this.pts(); P[h.path]=G.insert(P[h.path],h.seg,h.t); this.sel=new Set([h.path+','+(h.seg+1)]); this.put(P)},
  del(){if(!this.sel.size) return false; const P=this.pts().map((c,i)=>({closed:c.closed,n:c.n.filter((_,j)=>!this.sel.has(i+','+j))})), s=this.s(); this.sel.clear(); if(P.some(p=>p.n.length>1)) this.put(P); else {pick([s.id]); edit(s=>s,[],()=>false)} return true},
  cancel(){if(this.moved){doc=this.before; this.hit=null; this.moved=false; draw(); return true} if(this.sel.size){this.sel.clear(); shapePanel(); draw(); return true}},
  each(f){const P=this.pts().map((c,i)=>({closed:c.closed,n:c.n.map((q,j)=>this.sel.has(i+','+j)?f(q,c,j)||q:q)})); this.put(P)},
  panel(s){if(!s) return this.s()?[]:[el('p',{className:'note',textContent:'Click a shape to edit its points.'})]; const b=(t,title,f)=>el('button',{textContent:t,title,onclick:f,disabled:!this.sel.size});
    return [el('div',{className:'row',style:'margin-bottom:8px'},b('Corner','Make the points sharp',()=>this.each(q=>[q[0],q[1],q[0],q[1],q[0],q[1]])),b('Smooth','Make the points flow',()=>this.each((q,c,j)=>G.spline(c.n.map(v=>[v[0],v[1]]),c.closed).n[j])),
      b('Round corner','Round the picked corners with a radius',async()=>{const r=await ask('Round corner','',[{id:'r',label:'Radius, mm',value:3}]); if(!r||!(r.r>0)) return; let n=0; const P=this.pts().map((c,i)=>{let o=c; for(let j=c.n.length-1;j>=0;j--) if(this.sel.has(i+','+j)){const f=G.fillet(o,j,r.r); if(f){o=f; n++}} return o}); this.sel.clear(); n?this.put(P):say('bad','That radius is too big for those corners, or a side there is curved.')}),
      b('Cut open here','Split the line at the picked point',()=>{const k=[...this.sel][0].split(',').map(Number), P=this.pts(), c=P[k[0]], j=k[1]; if(c.closed){const n=[...c.n.slice(j),...c.n.slice(0,j)]; P[k[0]]={closed:false,n:[...n,[...n[0]]]}} else if(j>0&&j<c.n.length-1) P.splice(k[0],1,{closed:false,n:c.n.slice(0,j+1)},{closed:false,n:c.n.slice(j)}); this.sel.clear(); this.put(P)}),
      b('Delete','Remove the points',()=>this.del()))]},
  draw(px){const P=this.pts(); let n=0; for(const c of P) n+=c.n.length; const far=n>1500&&view.k<6; P.forEach((c,i)=>c.n.forEach((q,j)=>{const on=this.sel.has(i+','+j); if(on) for(const h of [2,4]) if(q[h]!==q[0]||q[h+1]!==q[1]){ctx.strokeStyle='#7fd4ff'; ctx.lineWidth=px; ctx.beginPath(); ctx.moveTo(q[0],q[1]); ctx.lineTo(q[h],q[h+1]); ctx.stroke(); dot(q[h],q[h+1],px,'#7fd4ff',3.5,false)} if(on||!far) dot(q[0],q[1],px,on?'#ff4d1a':'#fff',far?2:3.6)})); if(this.band&&this.to){const [a,b]=[this.band,this.to]; ctx.strokeStyle='#2f9bff'; ctx.lineWidth=px; ctx.strokeRect(a[0],a[1],b[0]-a[0],b[1]-a[1])}}},

pen:{name:'Lines and curves',key:'l',hint:'Click for corners, drag for curves. Click the first point to close, or press Enter to finish. Shift keeps to 45°.',n:[],
  pt(p,e){const l=this.n[this.n.length-1]; if(this.n.length>2&&near(p,this.n[0],9)) return [this.n[0][0],this.n[0][1]]; let q=e.altKey?p:snapTo(p,undefined,this.n.map(v=>[v[0],v[1]])); if(e.shiftKey&&l){const a=round(Math.atan2(p[1]-l[1],p[0]-l[0]),Math.PI/4), d=(p[0]-l[0])*Math.cos(a)+(p[1]-l[1])*Math.sin(a); q=[l[0]+Math.cos(a)*d,l[1]+Math.sin(a)*d]} return q},
  down(p,e){const q=this.pt(p,e), f=this.n[0]; if(this.n.length>2&&q[0]===f[0]&&q[1]===f[1]){this.closing=true; this.live=f; return} const l=this.n[this.n.length-1]; if(l&&Math.hypot(l[0]-q[0],l[1]-q[1])<1e-6) return; this.n.push(this.live=G.node(...q)); draw()},
  move(p,e){this.at=this.pt(p,e); if(this.live&&!near(p,this.live,4)){const v=this.live; if(this.closing){v[2]=2*v[0]-p[0]; v[3]=2*v[1]-p[1]} else {v[4]=p[0]; v[5]=p[1]; v[2]=2*v[0]-p[0]; v[3]=2*v[1]-p[1]}} const l=this.n[this.n.length-1]; if(l&&!this.live){const a=Math.atan2(l[1]-this.at[1],this.at[0]-l[0])*180/Math.PI; hint(`${R(Math.hypot(this.at[0]-l[0],this.at[1]-l[1]),2)} mm, ${R(a,1)}°`)} draw()},
  up(){this.live=null; if(this.closing){this.closing=false; this.finish(true)}},
  dbl(){this.finish()}, enter(){this.finish()},
  finish(closed=false){const n=this.n; this.n=[]; guides=[]; hint(); if(n.length>1) add([pathShape([{closed,n}])]); draw()},
  back(){if(this.n.length){this.n.pop(); draw(); return true}}, cancel(){if(this.n.length){this.n=[]; guides=[]; hint(); draw(); return true}},
  stop(){this.finish()},
  draw(px){const n=this.n; if(!n.length) return; const l=[...n]; if(this.at&&!this.live) l.push(G.node(...this.at)); drawPaths([{closed:!!this.closing,n:l}],px); for(const q of n) dot(q[0],q[1],px,'#fff',3.5); if(this.live&&(this.live[4]!==this.live[0])){const v=this.live; ctx.strokeStyle='#7fd4ff'; ctx.lineWidth=px; ctx.beginPath(); ctx.moveTo(v[2],v[3]); ctx.lineTo(v[4],v[5]); ctx.stroke()}}},

spline:{name:'Smooth curve',key:'b',hint:'Click points and a smooth curve runs through them. Click the first point to close, or press Enter to finish.',p:[],
  down(p,e){const q=e.altKey?p:snapTo(p); if(this.p.length>2&&near(p,this.p[0],9)) return this.finish(true); const l=this.p[this.p.length-1]; if(!l||Math.hypot(l[0]-q[0],l[1]-q[1])>1e-6) this.p.push(q); draw()},
  move(p,e){this.at=e.altKey?p:snapTo(p); draw()}, up(){}, dbl(){this.finish()}, enter(){this.finish()},
  finish(closed=false){const p=this.p; this.p=[]; guides=[]; if(p.length>1) add([pathShape([G.spline(p,closed)])]); draw()},
  back(){if(this.p.length){this.p.pop(); draw(); return true}}, cancel(){if(this.p.length){this.p=[]; guides=[]; draw(); return true}}, stop(){this.finish()},
  draw(px){if(!this.p.length) return; const close=this.at&&this.p.length>2&&near(this.at,this.p[0],9); drawPaths([G.spline(close||!this.at?this.p:[...this.p,this.at],close)],px); for(const q of this.p) dot(q[0],q[1],px,'#fff',3.5,false)}},

free:{name:'Freehand',key:'f',hint:'Hold the button and draw. End near the start to close the shape.',p:null,
  down(p){this.p=[p]}, move(p){if(this.p&&!near(p,this.p[this.p.length-1],2)){this.p.push(p); draw()}},
  up(){const p=this.p; this.p=null; if(!p||p.length<4) return draw(); const closed=doc.layers.find(l=>l.id===active)?.role==='keep'||near(p[0],p[p.length-1],14)&&p.length>12; let q=closed?p.slice(0,-1):p; for(let i=0;i<2;i++) q=q.map((c,j)=>(!closed&&(j===0||j===q.length-1))?c:[0,1].map(k=>(q[(j+q.length-1)%q.length][k]+2*c[k]+q[(j+1)%q.length][k])/4)); add([pathShape([G.fitLoose(q,closed,1.6/view.k)])])},
  cancel(){if(this.p){this.p=null; draw(); return true}}, draw(px){if(this.p?.length>1) drawPaths([G.line(this.p)],px)}},

rect:boxTool('Rectangle','r',(w,h)=>['rect',{w,h,r:0}]), circle:roundTool('Circle','c',r=>['ellipse',{w:2*r,h:2*r}],true), ellipse:boxTool('Ellipse','e',(w,h)=>['ellipse',{w,h}]),
poly:roundTool('Polygon','g',r=>['poly',{n:6,r}]), star:roundTool('Star','j',r=>['star',{n:5,r,q:.45}]),

text:{name:'Text',key:'t',hint:'Click where the text should start.',down(p){this.at=snapTo(p)},move(){},up(){const p=this.at; guides=[]; newText(p)}},

trim:{name:'Trim',key:'x',hint:'Click a piece of a line to remove it, up to where other lines cross it.',
  find(p){const s=hitLine(p); if(!s) return null; const b=boxOf(s), mine=geoOf(s).paths.map(q=>G.mapPath(q,s.m)), o=doc.shapes.filter(x=>{if(x.id===s.id||!visible(x)||['stock','done'].includes(layerOf(x).role)) return false; const c=boxOf(x); return c&&c.x<=b.x+b.w&&c.x+c.w>=b.x&&c.y<=b.y+b.h&&c.y+c.h>=b.y}).flatMap(x=>geoOf(x).paths.map(q=>G.mapPath(q,x.m))); return {s,left:G.trim(mine,o,...p)}},
  down(p){const f=this.find(p); if(!f) return; if(!f.left) return say('bad','Nothing crosses that line twice, so there\'s no piece to trim.'); commit({...doc,shapes:doc.shapes.flatMap(o=>o.id!==f.s.id?[o]:f.left.length?[{...toPath(o),geo:{paths:f.left}}]:[])})}, move(p){canvas.style.cursor=hitLine(p)?'crosshair':'default'}, up(){}},

start:{name:'Start point',key:'k',hint:'Click a corner or edge to choose where its cut begins. Click the same place again to go back to automatic.',
  down(p){const s=hitLine(p); if(!s) return; const h=G.nearest(geoOf(s).paths,s.m,...p); let q=h.p; for(const c of snapPts(s)) if(c[2]!=='center'&&near(c,h.p,9)) q=c; const l=G.at(G.inv(s.m),q[0],q[1]), again=s.start&&Math.hypot(...G.at(s.m,...s.start).map((v,i)=>v-q[i]))<1e-3; commit({...doc,shapes:doc.shapes.map(o=>o.id===s.id?{...o,start:again?undefined:l}:o)})}, move(p){canvas.style.cursor=hitLine(p)?'crosshair':'default'}, up(){},
  draw(px){for(const s of doc.shapes) if(s.start&&visible(s)) dot(...G.at(s.m,...s.start),px,'#3ddc64',5,false); if(made) for(const m of made.moves) if(m[0]==='cut'){ctx.fillStyle='#3ddc6499'; ctx.beginPath(); ctx.arc(m[2],m[3],2.5*px,0,7); ctx.fill()}}},

measure:{name:'Measure',key:'m',hint:'Drag between two points.',a:null,down(p){this.a=this.b=snapTo(p); this.on=true},
  move(p,e){if(this.on){let q=snapTo(p); if(e.shiftKey) q=Math.abs(p[0]-this.a[0])>Math.abs(p[1]-this.a[1])?[q[0],this.a[1]]:[this.a[0],q[1]]; this.b=q; const [x,y]=[q[0]-this.a[0],q[1]-this.a[1]], d=Math.hypot(x,y); hint(`${R(d,2)} mm (${R(d/25.4,3)} in)   across ${R(Math.abs(x),2)}, down ${R(Math.abs(y),2)}, ${R(Math.atan2(-y,x)*180/Math.PI,1)}°`); draw()} else snapTo(p),draw()}, up(){this.on=false; guides=[]}, stop(){this.a=null},
  draw(px){if(!this.a) return; ctx.strokeStyle='#ff4fd8'; ctx.lineWidth=1.5*px; ctx.beginPath(); ctx.moveTo(...this.a); ctx.lineTo(...this.b); ctx.stroke(); dot(...this.a,px,'#ff4fd8',3,false); dot(...this.b,px,'#ff4fd8',3,false)}},
};
for(const k in TOOLS) TOOLS[k].id=k;
const crosses=(a,b,x0,y0,x1,y1)=>{let t0=0,t1=1; const dx=b[0]-a[0], dy=b[1]-a[1]; for(const [p,q] of [[-dx,a[0]-x0],[dx,x1-a[0]],[-dy,a[1]-y0],[dy,y1-a[1]]]){if(!p){if(q<0) return false; continue} const r=q/p; if(p<0){if(r>t1) return false; t0=Math.max(t0,r)} else {if(r<t0) return false; t1=Math.min(t1,r)}} return true};
function hitLine(p){let b=null; const r=9/view.k; for(const s of doc.shapes){if(!editable(s)) continue; const q=boxOf(s); if(!q||p[0]<q.x-r||p[0]>q.x+q.w+r||p[1]<q.y-r||p[1]>q.y+q.h+r) continue; const h=G.nearest(geoOf(s).paths,s.m,...p); if(h.d<r&&(!b||h.d<b.d)) b={d:h.d,s}} return b?.s||null}
function boxTool(name,key,f){return {...drawing,name,key,hint:'Drag, or click and move. Tab to type the size, Enter to finish. Shift keeps it even, Ctrl draws from the center.',
  move(p,e){if(!this.on){snapTo(p); draw(); return} this.c=e.altKey?p:snapTo(p); if(!Sizer.used){this.even=e.shiftKey; this.mid=e.ctrlKey} this.resize()},
  resize(){const k=this.mid?2:1, [x,y]=[this.c[0]-this.a[0],this.c[1]-this.a[1]]; let w=Math.abs(x)*k, h=Math.abs(y)*k; if(this.even) w=h=Sizer.get('d')??Math.max(w,h); else {w=Sizer.get('w')??w; h=Sizer.get('h')??h}
    this.b=this.mid?[this.a[0]-w/2,this.a[1]-h/2,w,h]:[x<0?this.a[0]-w:this.a[0],y<0?this.a[1]-h:this.a[1],w,h]; hint(`${R(w,2)} × ${R(h,2)} mm`); this.paint()},
  big(){return this.b[2]>1e-3&&this.b[3]>1e-3&&Math.hypot(this.b[2],this.b[3])>4/view.k}, none(){return this.even?(this.b[2]>1e-3?'':'d'):this.b[2]<=1e-3?'w':this.b[3]<=1e-3?'h':''},
  sizes(){const [x,y,w,h]=this.b, top={at:[x+w/2,y]}; return this.even?[{k:'d',label:key==='e'?'Diameter':'Side',v:w,...top}]:[{k:'w',label:'Width',v:w,...top},{k:'h',label:'Height',v:h,at:[x,y+h/2],side:true}]},
  make(){const [x,y,w,h]=this.b, [t,p]=f(w,h); return newShape(t,{p,m:G.move(x+w/2,y+h/2)})}}}
function roundTool(name,key,f,circle=false){return {...drawing,name,key,hint:'Drag from the center, or click and move. Tab to type the '+(circle?'diameter, Enter to finish.':'size, Enter to finish. Shift turns in 15° steps.'),
  move(p,e){if(!this.on){snapTo(p); draw(); return} this.c=snapTo(p); const [x,y]=[this.c[0]-this.a[0],this.a[1]-this.c[1]]; if(!circle&&!Sizer.typing&&(x||y)){this.t=Math.atan2(x,y)*180/Math.PI; if(e.shiftKey) this.t=round(this.t,15)} this.resize()},
  resize(){const d=Sizer.get('d'); this.r=(circle?d&&d/2:Sizer.get('r'))??Math.hypot(this.c[0]-this.a[0],this.c[1]-this.a[1]); hint(circle?`diameter ${R(2*this.r,2)} mm`:`radius ${R(this.r,2)} mm`); this.paint()},
  big(){return this.r>3/view.k}, none(){return this.r>1e-3?'':circle?'d':'r'}, sizes(){return [{...(circle?{k:'d',label:'Diameter',v:2*this.r}:{k:'r',label:'Radius',v:this.r}),...(circle?{at:this.a,mid:true}:{at:[this.a[0],this.a[1]-this.r]})}]},
  across(px){if(!circle) return; const [x,y]=this.a, r=this.r, h=Math.min(8*px,r/2); ctx.save(); ctx.translate(x,y); ctx.rotate(-Math.PI/4); ctx.strokeStyle='#ffd23d'; ctx.lineWidth=1.5*px; ctx.beginPath(); ctx.moveTo(-r,0); ctx.lineTo(r,0); for(const k of [-1,1]){ctx.moveTo(k*(r-h),-h/2); ctx.lineTo(k*r,0); ctx.lineTo(k*(r-h),h/2)} ctx.stroke(); ctx.restore()},      // edge to edge at 45°, so it's plainly the diameter
  make(){const [t,p]=f(this.r); return newShape(t,{p,m:G.mul(G.move(...this.a),G.turn(this.t))})}}}
const hint=t=>{$('hint').textContent=t??''; $('tips').querySelector('ul').replaceChildren(...(tool?.hint||'').split(/(?<=\.)\s+/).map(q=>el('li',{textContent:q})))};      // the box is for sizes and what to click next. A tool's own tips are behind the question mark
function useTool(id){if(player) endPreview(); tool?.stop?.(); tool=TOOLS[id]; guides=[]; canvas.style.cursor=id==='select'||id==='node'?'default':'crosshair'; tool.start?.(); hint(); panels(); draw()}
for(const k in TOOLS){const t=TOOLS[k]; $('tools').append(toolButtons[k]=el('button',{title:`${t.name} (${t.key.toUpperCase()})`,'aria-label':t.name,innerHTML:svgIcon(ICON[k]),onclick:()=>{useTool(k); canvas.focus({preventScroll:true})}}))}

// ------------------------------------------------ text
const toFit=ps=>ps.map(p=>G.fit(p,true));
async function textGeo(p){
  const r=await call('/text',{...p,text:filled(p)}); let paths=r.letters.map(l=>l.paths||toFit(l.points));
  if(p.bridge>0){const o=await call('/bridge',{...outgoing(paths.map(q=>pathShape(q))),width:p.bridge}); paths=o.shapes.map((q,i)=>q.length===paths[i].length&&q.every((w,k)=>w.length>40)&&!holed(paths[i])?paths[i]:toFit(q))}
  if(r.missing.length) say('bad',`${p.font} doesn't have: ${r.missing.join(' ')}`); if(r.over) say('bad','The text is longer than its line, so some letters run off the end.'); return {paths:paths.flat(),...(r.over?{over:true}:{})};
}
const holed=ps=>ps.length>1;
async function newText(at){const last=picked().filter(s=>s.t==='text').pop()?.p||JSON.parse(localStorage.getItem('metalfab-text')||'null')||{font:fontList.includes('Arial')?'Arial':fontList[0],size:20,spacing:0,line:1.2,align:'left',bend:0,bridge:0}; const p={...plainText(last),text:'Text',bend:0}; try{const g=await textGeo(p); add([newShape('text',{p,geo:g,m:G.move(...at)})]); useTool('select'); $('words')?.focus(); $('words')?.select()}catch(e){oops(e)}}
let textWait; const textNow=new Map();
function retext(id,more){const s=shape(id); if(!s) return; const p={...(textNow.get(id)||s.p),...more}; if(dated({t:'text',p})) p.day=today(); textNow.set(id,p); clearTimeout(textWait); textWait=setTimeout(async()=>{const {text,...style}=plainText(p); if(!lesson) localStorage.setItem('metalfab-text',JSON.stringify(style)); try{const g=await textGeo({...p,text:p.text||' '}); if(textNow.get(id)!==p) return; textNow.delete(id); if(!g.paths.length&&p.text.trim()) return; commit({...doc,shapes:doc.shapes.map(o=>o.id===id?{...o,p,geo:g}:o)})}catch(e){textNow.delete(id); oops(e)}},160)}

// ------------------------------------------------ commands
const toPath=s=>{const {p,...o}=s; return {...o,t:'path',m:[1,0,0,1,0,0],geo:{paths:geoOf(s).paths.map(q=>G.mapPath(q,s.m))},...(s.start?{start:G.at(s.m,...s.start)}:{})}};
function copies(list){const map={}, tag=Math.random().toString(36).slice(2,7); return list.map(s=>({...s,id:ids++,group:s.group.map(g=>map[g]??=g.split('~')[0]+'~'+tag+Object.keys(map).length)}))}
const tidyName=s=>s, need=(n,t)=>picked().length>=n||(say('bad',t||`Select ${n===1?'a shape':n+' or more shapes'} first.`),false);
// Groups and touching sets move as one when lining things up
function units(){const m=new Map(); for(const s of picked()){const k=s.group[0]||'s'+s.id; m.set(k,[...(m.get(k)||[]),s])} return [...m.values()].map(l=>({ids:new Set(l.map(s=>s.id)),b:G.joinBox(l.map(boxOf))}))}
function shiftUnits(f){const u=units(), m=new Map(); u.forEach((x,i)=>{const d=f(x.b,i,u); if(d) for(const id of x.ids) m.set(id,d)}); edit(s=>m.has(s.id)?xf(s,m.get(s.id)):s)}
function align(kx,ky){const u=units(); if(!u.length) return need(1); const ref=u.length>1?u[u.length-1].b:{x:0,y:0,w:BED,h:BED}; shiftUnits(b=>G.move(kx===null?0:ref.x+ref.w*kx-b.x-b.w*kx,ky===null?0:ref.y+ref.h*ky-b.y-b.h*ky)); if(u.length===1) say('','Lined up with the bed. With several shapes, they line up with the last one you picked.')}
const kerfOf=()=>{const l=picked().map(layerOf).find(l=>l.role==='cut')||doc.layers.find(l=>l.role==='cut'); return l.kerf};
function butt(){                                     // parts one kerf apart, so one cut serves both
  const u=units(); if(u.length<2) return need(2,'Select two or more parts first.'); if(u.some(x=>[...x.ids].some(i=>layerOf(shape(i)).role!=='cut'))) return say('bad','Only parts on cut layers can share cut lines.'); const k=kerfOf(); if(!k) return say('bad','This layer\'s kerf is 0, so there is no cut width to share.');
  const b=G.joinBox(u.map(x=>x.b)), across=b.w>=b.h, o=across?'x':'y', d=across?'w':'h', list=u.map((x,i)=>({b:x.b,i})).sort((a,c)=>a.b[o]-c.b[o]), first=list[0].b, to=[]; let at=first[o];
  for(const {b,i} of list){to[i]=across?[at-b.x,first.y-b.y]:[first.x-b.x,at-b.y]; at+=b[d]+k} shiftUnits((b,i)=>G.move(...to[i])); say('','Lined up in one '+(across?'row':'column')+', one kerf apart. Straight sides that touch are cut once.');
}
function spread(k){
  const u=units(); if(u.length<3) return say('bad','Select three or more shapes to space out.'); const d=k?'h':'w', o=k?'y':'x', list=u.map((x,i)=>({b:x.b,i})).sort((a,b)=>a.b[o]-b.b[o]), first=list[0].b[o], end=Math.max(...list.map(x=>x.b[o]+x.b[d])), gap=(end-first-list.reduce((a,x)=>a+x.b[d],0))/(list.length-1);
  let at=first; const to=[]; for(const {b,i} of list){to[i]=at-b[o]; at+=b[d]+gap} shiftUnits((b,i)=>k?G.move(0,to[i]):G.move(to[i],0));
}
function sameSize(k){const u=units(); if(u.length<2) return need(2); const r=u[u.length-1].b; shiftUnits(b=>G.about(b.x+b.w/2,b.y+b.h/2,k==='h'?(keepRatio?r.h/b.h:1):r.w/b.w,k==='w'?(keepRatio?r.w/b.w:1):r.h/b.h))}
const stockBox=()=>G.joinBox(doc.shapes.filter(s=>layerOf(s).role==='stock').map(boxOf)), zoomSheet=()=>{const b=stockBox(); if(!b) return say('bad','This drawing has no sheet outline.'); whole=false; fitTo(b)};
const toCenter=r=>{const b=selBox(); if(b&&r) transform(G.move(r.x+r.w/2-b.x-b.w/2,r.y+r.h/2-b.y-b.h/2)); else need(1)};
const aboutSel=f=>()=>{const b=selBox(); b?transform(f(b.x+b.w/2,b.y+b.h/2)):need(1)};
async function boolean(op){if(!need(op==='union'?1:2,'Select two or more closed shapes first.')) return; const p=picked(); try{const r=await call('/combine',{...outgoing(p),op}); if(!r.paths.length) return say('bad','Nothing would be left.'); swap(p,[pathShape(toFit(r.paths),{layer:p[0].layer})])}catch(e){oops(e)}}
async function offsetShapes(){if(!need(1)) return; const r=await ask('Offset','Makes a new outline a set distance from the selected shapes.',[{id:'d',label:'Distance, mm',value:3},{id:'side',label:'Direction',type:'select',value:'1',options:[['Outward','1'],['Inward','-1'],['Both','0']]},{id:'join',label:'Corners',type:'select',value:'round',options:[['Round','round'],['Sharp','miter']]},{id:'n',label:'How many',value:1},{id:'gone',label:'Remove the original',type:'tick'}]); if(!r||!(r.d>0)) return;
  const p=picked(), out=[]; try{for(let i=1;i<=Math.min(50,Math.max(1,Math.round(r.n)));i++) for(const s of r.side==='0'?[1,-1]:[+r.side]){const q=(await call('/offset',{...outgoing(p),d:s*r.d*i,join:r.join})).paths; if(q.length) out.push(pathShape(toFit(q),{layer:p[0].layer}))} if(!out.length) return say('bad','Nothing would be left; use a smaller distance.'); r.gone?swap(p,out):add(out)}catch(e){oops(e)}}
async function gridArray(){if(!need(1)) return; const b=selBox(), r=await ask('Grid of copies',`The selection is ${R(b.w,2)} × ${R(b.h,2)} mm.`,[{id:'c',label:'Columns',value:3},{id:'r',label:'Rows',value:2},{id:'x',label:'Gap across, mm',value:3},{id:'y',label:'Gap down, mm',value:3},{id:'o',label:'Shift every other row by half',type:'tick'},{id:'s',label:'Turn every other one by 180°',type:'tick'},{id:'k',label:'Share cut lines (sets both gaps to the kerf)',type:'tick'},...(picked().some(counts)?[{id:'up',label:'Count up the numbers in the text',type:'tick',value:true}]:[])]); if(!r) return; if(r.k){if(r.o) return say('bad','Shared cut lines need straight rows, so leave the half shift off.'); r.x=r.y=kerfOf()} const C=Math.round(r.c), W=Math.round(r.r); if(!(C>0&&W>0&&C*W<=3000)||!isFinite(r.x+r.y)) return say('bad','Use up to 3000 copies in all.');
  const p=picked(), out=[]; if(r.up) say('','Making the copies…'); for(let j=0;j<W;j++) for(let i=0;i<C;i++){if(!i&&!j) continue; let M=G.move(i*(b.w+r.x)+(r.o&&j%2?(b.w+r.x)/2:0),j*(b.h+r.y)); if(r.s&&(i+j)%2) M=G.mul(M,G.turn(180,b.x+b.w/2,b.y+b.h/2)); const c=copies(p).map(s=>xf(s,M)); try{out.push(...(r.up?await refilled(c,s=>counts(s)&&{num:(s.p.num??1)+j*C+i}):c))}catch(e){return oops(e)}} const keep=[...sel]; add(out,false); pick([...keep,...out.map(s=>s.id)])}
async function ringArray(){if(!need(1)) return; const b=selBox(), r=await ask('Ring of copies','Copies the selection round a center point.',[{id:'n',label:'How many in all',value:6},{id:'a',label:'Total angle',value:360},{id:'x',label:'Center X, mm',value:R(b.x+b.w/2,2)},{id:'y',label:'Center Y, mm',value:R(b.y+b.h*1.5+20,2)},{id:'t',label:'Turn the copies to follow the ring',type:'tick',value:true}]); if(!r) return; const n=Math.round(r.n); if(!(n>1&&n<=2000)||!isFinite(r.a+r.x+r.y)) return; const p=picked(), out=[], step=Math.abs(r.a)>=360?r.a/n:r.a/(n-1);
  for(let i=1;i<n;i++){const T=G.turn(step*i,r.x,r.y), c=G.at(T,b.x+b.w/2,b.y+b.h/2), M=r.t?T:G.move(c[0]-b.x-b.w/2,c[1]-b.y-b.h/2); out.push(...copies(p).map(s=>xf(s,M)))} const keep=[...sel]; add(out,false); pick([...keep,...out.map(s=>s.id)])}
async function fitOnStock(){
  let p=picked().filter(s=>layerOf(s).role==='cut'); if(!p.length) p=cutting().filter(unlocked); if(!p.length) return say('bad','There are no parts to place.');
  const inP=new Set(p.map(s=>s.id)), groups=new Set(p.map(s=>s.group[0]).filter(Boolean)); p=[...p,...doc.shapes.filter(s=>!inP.has(s.id)&&groups.has(s.group[0])&&unlocked(s)&&['cut','guide'].includes(layerOf(s).role))];      // the rest of a group comes along, whatever layer it's on
  const r=await ask('Fit on stock',`Packs ${sel.length?'the selected parts':'all parts'} onto the metal that's left, staying clear of every earlier cut. A group is placed as one part.`,[{id:'gap',label:'Gap between parts or groups, mm',value:2},{id:'margin',label:'Gap to edges and old cuts, mm',value:2},{id:'turns',label:'Turning allowed',type:'select',value:'quarter',options:[['None','none'],['Half turns','half'],['Quarter turns','quarter'],['Any 30° step','any']]},{id:'corner',label:'Start from',type:'select',value:'front-left',options:[['Front left','front-left'],['Front right','front-right'],['Back left','back-left'],['Back right','back-right']]},{id:'n',label:'Copies of each',value:1},{id:'fill',label:'Make as many copies as will fit',type:'tick'},{id:'share',label:'Share cut lines (no gap between copies)',type:'tick'}],[['Place','ok'],['Cancel','']]); if(!r||!isFinite(r.gap+r.margin)) return;
  try{await placeOnStock(p,r)}catch(e){oops(e)}
}
async function placeOnStock(p,r,before=()=>{}){         // before: a last look just ahead of the change
  // shapes in a group, or inside one another, stay together as one part
  const bag=partsOf(p), kerf=r.share?layerOf(p[0]).kerf:0, stock=doc.shapes.filter(s=>layerOf(s).role==='stock'); let list=bag.map(b=>({b,copy:false})); const area=b=>b.reduce((a,s)=>Math.max(a,boxOf(s).w*boxOf(s).h),0);
  if(r.share&&bag.length>1) throw Error('Sharing cut lines works with copies of one part. Select just one.'); if(r.share&&!kerf) throw Error('This layer\'s kerf is 0, so there is no cut width to share.');
  const sets=n=>Array.from({length:n},(_,i)=>bag.map(b=>({b,copy:i>0}))).flat(); let n=Math.max(1,Math.round(r.n)||1); if(r.fill){const sb=stockBox(); n=Math.max(1,Math.min(Math.floor(2500/bag.length),Math.ceil(sb.w*sb.h/bag.reduce((a,b)=>a+area(b),0)*1.6)))} list=sets(n); if(list.length>3000) throw Error('That\'s more than 3000 parts.');
  say('',`Placing ${list.length} parts…`); const ids0=new Set(p.map(s=>s.id)), one=b=>{const paths=b.flatMap(s=>geoOf(s).paths.filter(q=>q.closed).map(q=>G.mapPath(q,s.m))); return paths}, geos={}, keys=new Map(bag.map((b,i)=>{geos['p'+i]=r.share?one(b):block(b,one(b)); return [b,'p'+i]})), avoid=outgoing([...doc.shapes.filter(s=>!ids0.has(s.id)&&layerOf(s).role==='cut'&&layerOf(s).on),...keepOut()]), st=outgoing(stock);
  if(bag.some(b=>!geos[keys.get(b)].length)) throw Error('Some of these are open lines. Join or close them first, so I know their shape.');
  const lay=async l=>(await call('/nest',{geos:{...geos,...avoid.geos,...st.geos},shapes:l.map(x=>({geo:keys.get(x.b)})),stock:st.shapes,avoid:avoid.shapes,gap:r.gap,margin:r.margin,turns:r.turns,corner:r.corner,share:kerf})).places;
  let got=await lay(list);
    if(r.fill&&bag.length>1&&got.some(g=>!g)){       // whole sets only: the most where every part of every set fits
      let lo=0, hi=Math.min(n,Math.ceil(got.filter(Boolean).length/bag.length)+1), best=null; while(hi-lo>1){const m=(lo+hi)>>1; say('',`Trying ${m} of each…`); const g=await lay(sets(m)); g.every(Boolean)?(lo=m,best=g):hi=m} if(best){list=sets(lo); got=best} else {list=sets(1); got=await lay(list)}}
    const move=new Map(), extra=[]; let missed=0, put=0; got.forEach((g,i)=>{const x=list[i]; if(!g){if(!x.copy||!r.fill) missed++; return} put++; const M=G.mul(G.move(g[1],g[2]),G.turn(g[0])); if(x.copy) extra.push(...copies(x.b).map(s=>xf(s,M))); else for(const s of x.b) move.set(s.id,M)});
    before(); commit({...doc,shapes:[...doc.shapes.map(s=>move.has(s.id)?xf(s,move.get(s.id)):s),...extra]}); pick([...move.keys(),...extra.map(s=>s.id)]); clearTimeout(checkTimer); runCheck().then(()=>{if(missed) say('bad',`Placed ${put}. ${missed} didn't fit, and are where they were.`)}); fitTo(stockBox()); whole=false;
  return {put,missed,ids:[...move.keys(),...extra.map(s=>s.id)]};
}
function block(b,paths){                                // a group of separate parts takes up all the room round it, so nothing else is placed between them
  if(paths.length<2) return paths; const flat=paths.map(q=>G.flat(q,.1).map(v=>[v[0],v[1]])), size=l=>{const x=l.map(v=>v[0]), y=l.map(v=>v[1]); return (Math.max(...x)-Math.min(...x))*(Math.max(...y)-Math.min(...y))};
  const big=flat.reduce((a,l)=>size(l)>size(a)?l:a); if(flat.every(l=>l===big||inPoly(big,...l[0]))) return paths;      // one part with its holes
  const pts=b.flatMap(s=>geoOf(s).paths.flatMap(q=>G.flat(G.mapPath(q,s.m),.1).map(v=>[v[0],v[1]]))).sort((a,c)=>a[0]-c[0]||a[1]-c[1]), half=l=>{const h=[]; for(const c of l){while(h.length>1&&(h[h.length-1][0]-h[h.length-2][0])*(c[1]-h[h.length-2][1])-(h[h.length-1][1]-h[h.length-2][1])*(c[0]-h[h.length-2][0])<=0) h.pop(); h.push(c)} h.pop(); return h};
  return [G.line([...half(pts),...half([...pts].reverse())],true)];
}
function partsOf(p){                                    // group by group name, then by one box inside another
  const bags=[], by=new Map(); for(const s of p){const k=s.group[0]; if(k&&by.has(k)) by.get(k).push(s); else {const b=[s]; if(k) by.set(k,b); bags.push(b)}}
  const box=b=>G.joinBox(b.map(boxOf)), L=bags.map(b=>({b,q:box(b)})).sort((a,c)=>c.q.w*c.q.h-a.q.w*a.q.h), out=[];
  for(const x of L){const o=out.find(o=>x.q.x>=o.q.x&&x.q.y>=o.q.y&&x.q.x+x.q.w<=o.q.x+o.q.w&&x.q.y+x.q.h<=o.q.y+o.q.h&&o.b.some(s=>geoOf(s).paths.some(w=>w.closed&&inPoly(G.flat(G.mapPath(w,s.m),.2),x.q.x+x.q.w/2,x.q.y+x.q.h/2)))); o?o.b.push(...x.b):out.push(x)} return out.map(o=>o.b);
}
async function joinEnds(){if(!need(1)) return; const r=await ask('Join ends','Joins open lines whose ends are close together.',[{id:'t',label:'How close, mm',value:.1}]); if(!r||!(r.t>=0)) return; const p=picked(), was=p.flatMap(s=>geoOf(s).paths).filter(q=>!q.closed).length, out=G.join(p.flatMap(s=>geoOf(s).paths.map(q=>G.mapPath(q,s.m))),r.t); swap(p,out.map(q=>pathShape([q],{layer:p[0].layer}))); const left=out.filter(q=>!q.closed).length; say(left?'':'ok',`${was} open line(s) before, ${left} now.`)}
async function roundCorners(){if(!need(1)) return; const r=await ask('Round corners','Rounds every corner between straight sides.',[{id:'r',label:'Radius, mm',value:2}]); if(r?.r>0) edit(s=>s.t==='rect'?{...s,p:{...s.p,r:r.r}}:{...toPath(s),geo:{paths:geoOf(s).paths.map(q=>G.roundAll(G.mapPath(q,s.m),r.r))}})}
async function smoothShape(){if(!need(1)) return; const r=await ask('Smooth and simplify','Redraws with fewer points, staying within a distance of the original.',[{id:'t',label:'Within, mm',value:.05}]); if(!(r?.t>0)) return; const n=a=>a.reduce((x,s)=>x+geoOf(s).paths.reduce((y,q)=>y+q.n.length,0),0), was=n(picked()); edit(s=>({...toPath(s),geo:{paths:geoOf(s).paths.map(q=>G.simplify(G.mapPath(q,s.m),r.t))}})); setTimeout(()=>say('ok',`${was} points before, ${n(picked())} now.`),400)}
async function bridges(){if(!need(1)) return; const r=await ask('Stencil bridges','Adds strips of metal that hold loose middles, like the inside of an O, when a shape is cut out as a hole.',[{id:'w',label:'Bridge width, mm',value:1.5},{id:'two',label:'Bridge above and below',type:'tick'}]); if(!(r?.w>0)) return; const p=picked(); try{const o=await call('/bridge',{...outgoing(p),width:r.w,two:r.two}); swap(p,o.shapes.map((q,i)=>({...toPath(p[i]),geo:{paths:toFit(q)}})))}catch(e){oops(e)}}
function dropTwins(){const seen=new Set(), k=s=>{const b=boxOf(s); return b&&[b.x,b.y,b.w,b.h,geoOf(s).paths.reduce((a,p)=>a+p.n.length,0)].map(v=>v.toFixed(2)).join()}, out=doc.shapes.filter(s=>{if(!unlocked(s)||s.cut) return true; const q=k(s); return seen.has(q)?false:(seen.add(q),true)}), n=doc.shapes.length-out.length; commit({...doc,shapes:out}); say('ok',n?`Removed ${n} repeated shape(s).`:'No repeated shapes.')}
const paste=()=>{if(!clip) return; const d=5; clip=clip.map(s=>xf(s,G.move(d,d))); add(copies(clip.map(s=>doc.layers.some(l=>l.id===s.layer)?s:{...s,layer:active})))};
const breakUp=()=>{if(!need(1)) return; const p=picked(); swap(p,p.flatMap(s=>toPath(s).geo.paths.map(q=>pathShape([q],{layer:s.layer,side:s.side}))))};
const nudge=(x,y)=>sel.length&&transform(G.move(x,y));

// A photo becomes art that can be cut: Gemini redraws it, and SheetCut ties the loose pieces together.
async function metalArt(name,photo){
  const src=el('img',{src:photo}); await src.decode().catch(()=>{});
  for(;;){
    say('','Gemini is redrawing the photo. This can take a minute or two…'); let img;
    try{const r=await call('/notan',{picture:photo}); if(r.missing) return say('bad','Make metal art needs your own Gemini API key. The README says how to set it up.'); img=el('img',{src:r.picture}); await img.decode(); say('','')}catch(e){return say('bad',e.message||'Gemini\'s picture couldn\'t be read.')}
    const k=Math.min(1,1600/Math.max(img.naturalWidth,img.naturalHeight)), w=Math.round(img.naturalWidth*k), h=Math.round(img.naturalHeight*k), q=4, W=Math.ceil(w/q), H=Math.ceil(h/q);
    const paint=(i,w,h,blur='none')=>{const c=el('canvas',{width:w,height:h}), g=c.getContext('2d',{willReadFrequently:true}); g.filter=blur; g.drawImage(i,0,0,w,h); return g.getImageData(0,0,w,h).data}, d=paint(img,w,h), fine=paint(src,W,H,'blur(1px)'), wide=paint(src,W,H,'blur(3px)'), lum=(d,i)=>(d[4*i]+d[4*i+1]+d[4*i+2])/765;
    // a bridge looks natural where the photo is dark or has a crease, so those are the easy ways across
    const cost=Float32Array.from({length:W*H},(_,i)=>{const v=lum(fine,i); return .1+.9*v**2*(1-.8*Math.min(1,Math.max(0,(lum(wide,i)-v)/.08)))});
    // least and the bridges are real sizes, so they depend on how wide it will be cut
    const draw=(mm,ink)=>{const z=w/mm, c=el('canvas',{width:w,height:h,className:'wide'}), g=c.getContext('2d',{willReadFrequently:true}), dark=Uint8Array.from({length:w*h},(_,i)=>lum(d,i)<.5), {of,pieces}=G.blobs(dark,w,h), gone=new Set(pieces.slice(1).filter(p=>p.n<4*z*z).map(p=>p.id)), px=g.createImageData(w,h);
      for(let i=0;i<w*h;i++){if(gone.has(of[i])) of[i]=0; px.data.fill(of[i]?0:255,4*i,4*i+3); px.data[4*i+3]=255} g.putImageData(px,0,0);
      const lines=pieces.length-gone.size>1?G.ties(of,w,h,cost,q):[]; g.lineWidth=Math.max(3,1.5*z); g.lineCap=g.lineJoin='round'; g.strokeStyle=ink; for(const l of lines){g.beginPath(); l.forEach(p=>g.lineTo(...p)); g.stroke()} return {c,n:lines.length}};
    const seen=draw(400,'#1a6dff'), r=await ask('Metal art',`Black is the metal that stays. ${seen.n?`SheetCut added the bridge${seen.n>1?'s':''} in blue, so nothing falls out.`:'It\'s all one piece, so nothing falls out.'} Redraw is another paid call to Gemini.`,[{id:'w',label:'Width of the picture, mm',value:400}],[['Use it','ok'],['Redraw','again'],['Cancel','']],seen.c);
    if(!r) return; if(r.button==='again') continue; if(!(r.w>0)) return say('bad','The width has to be more than 0.');
    const last=draw(r.w,'#000').c; return traceFile(new File([await new Promise(f=>last.toBlob(f))],name),{w:r.w,least:4*(w/r.w)**2});
  }
}
async function traceFile(f,art){
  const img=await createImageBitmap(f).catch(()=>null); if(!img) return say('bad',`${f.name} couldn't be read as a picture.`);
  const k=Math.min(1,1600/Math.max(img.width,img.height)), w=Math.round(img.width*k), h=Math.round(img.height*k), c=el('canvas',{width:w,height:h}), g=c.getContext('2d',{willReadFrequently:true}); g.drawImage(img,0,0,w,h);
  const d=g.getImageData(0,0,w,h).data, raw=new Uint8Array(w*h); let solid=0, light=0; for(let i=0;i<w*h;i++){const a=d[4*i+3], v=.299*d[4*i]+.587*d[4*i+1]+.114*d[4*i+2]; raw[i]=255+(v-255)*a/255; if(a>127){solid++; light+=v>200}}
  if(solid<w*h*.98&&light>solid*.95) for(let i=0;i<w*h;i++) raw[i]=255-d[4*i+3];      // white art on a clear background: its shape is where it isn't clear
  g.globalCompositeOperation='destination-over'; g.fillStyle='#fff'; g.fillRect(0,0,w,h);
  const best=G.study(raw,w,h), grey=best.grey;
  // Potrace draws the outlines if it's installed. Without it, the simpler tracer in geom.js does.
  let found=[], mine=false, turn=0, wait; const o={level:best.level,smooth:1,least:best.least,flip:false}, view1=el('canvas',{width:w,height:h,className:'wide'});
  const send=v=>{let t=''; for(let i=0;i<v.length;i+=32768) t+=String.fromCharCode(...v.subarray(i,i+32768)); return btoa(t)};
  const redo=async()=>{
    const me=++turn, v=o.flip?grey.map(x=>255-x):grey; let p;
    if(!mine){const r=await call('/trace',{grey:send(v),w,h,level:o.level,smooth:o.smooth,least:o.least}); if(me!==turn) return; if(r.missing){mine=true; o.smooth=2} else p=r.paths}
    if(mine) p=G.trace(v,w,h,o.level,o.smooth,o.least).map(l=>G.line(l,true));
    found=p; const q=view1.getContext('2d'); q.drawImage(c,0,0); q.fillStyle='#fffb'; q.fillRect(0,0,w,h); q.beginPath();
    for(const {n} of p){q.moveTo(n[0][0],n[0][1]); n.forEach((a,i)=>{const b=n[(i+1)%n.length]; q.bezierCurveTo(a[4],a[5],b[2],b[3],b[0],b[1])}); q.closePath()}
    q.fillStyle='#ff4d1a55'; q.fill('evenodd'); q.strokeStyle='#d1330a'; q.lineWidth=Math.max(1,w/500); q.stroke();
  };
  try{await redo()}catch(e){return say('bad',e.message)}
  // A clear picture is simply traced. The settings open only when the result can't be trusted: soft shading, or next to nothing found.
  if(art){o.least=art.least; try{await redo()}catch(e){return say('bad',e.message)}}
  let r={w:art?art.w:100}; if(art?!found.length:best.soft>.35||best.dark<.0005||!found.length){
    const later=(k,num=true)=>v=>{o[k]=num?+v:v; clearTimeout(wait); wait=setTimeout(()=>redo().catch(e=>say('bad',e.message)),120)};
    const slide=(l,k,min,max,step=1)=>el('label',{},l,el('input',{type:'range',min,max,step,value:o[k],oninput:e=>later(k)(e.target.value)})), box=el('div',{className:'wide',style:'display:grid;gap:8px'},view1,slide('Darkness that counts as a shape','level',5,250),mine?slide('Smoothing','smooth',0,12):slide('Smoothing','smooth',0,1.33,.01),slide('Ignore specks smaller than','least',4,1500),el('label',{className:'tick'},el('input',{type:'checkbox',onchange:e=>later('flip',false)(e.target.checked)}),'Trace the other parts instead'));
    r=await ask('Trace picture','This picture is hard to trace, so check it first. The orange areas become shapes. For a photo, Make metal art redraws it for cutting: it sends the photo to Google\'s Gemini, as a paid call on your own key.'+(mine?' Potrace isn\'t installed, so this uses the simpler tracer. The README says how to get it.':''),[{id:'w',label:'Width of the picture, mm',value:100}],[['Trace','ok'],['Make metal art','art'],['Cancel','']],box); clearTimeout(wait); if(r?.button==='art') return metalArt(f.name.replace(/\.\w+$/,'')+'.png',c.toDataURL('image/jpeg',.92)); if(!r||!(r.w>0)) return; try{await redo()}catch(e){return say('bad',e.message)} if(!found.length) return say('bad','Nothing was found. Try another darkness.');
  }
  const z=r.w/w, tol=Math.max(.02,.5*z), paths=found.map(p=>mine?G.fitLoose(p.n.map(a=>[a[0]*z,a[1]*z]),true,tol):{closed:true,n:p.n.map(a=>a.map(v=>v*z))}); if(!jobName) jobName=f.name.replace(/\.\w+$/,''); toCut(); const s=pathShape(paths), b=boxOf(s), t=stockBox()||{x:0,y:0,w:BED,h:BED}; add([xf(s,G.move(t.x+t.w/2-b.x-b.w/2,t.y+t.h/2-b.y-b.h/2))]);
  if(!r.button) setTimeout(()=>say('ok',`Traced ${f.name}. The whole picture is ${r.w} mm wide`),50);
}

const togg=k=>()=>{show[k]=!show[k]; draw(); menuState()};
const CMD=[
 ['File',[['New','',async()=>{if(await leave()){if(player) endPreview(); if(!practising){if(M?.connected){say('','Taking any waiting job off the cutter…'); try{sawMachine(await drive('clear'))}catch(e){oops(e)}} calAgain(true)} try{await freshSheet()}catch(e){oops(e)} blank(); useTool('select'); changed(); wholeBed(); await newOnBed()}}],['Open drawing or picture…','Ctrl+O',()=>$('file').click()],['Open saved job…','Ctrl+Shift+O',browse],0,['Save','Ctrl+S',()=>save()],['Save as…','Ctrl+Shift+S',()=>save(true)],0,['Export SVG','',()=>exportAs('svg')],['Export DXF','',()=>exportAs('dxf')]]],
 ['Edit',[['Undo','Ctrl+Z',()=>undo(past,future)],['Redo','Ctrl+Y',()=>undo(future,past)],0,['Cut','Ctrl+X',()=>{if(sel.length){clip=picked(); edit(s=>s,[],()=>false)}}],['Copy','Ctrl+C',()=>{if(sel.length) clip=picked().map(s=>s)}],['Paste','Ctrl+V',paste],['Duplicate','Ctrl+D',()=>need(1)&&add(copies(picked()).map(s=>xf(s,G.move(5,5))))],['Delete','Delete',()=>{if(!(tool.id==='node'&&tool.del())&&sel.length) edit(s=>s,[],()=>false)}],0,['Select all','Ctrl+A',()=>pick(doc.shapes.filter(editable).map(s=>s.id))],['Select none','Ctrl+Shift+A',()=>pick([])],['Select the rest instead','Ctrl+I',()=>pick(doc.shapes.filter(s=>editable(s)&&!sel.includes(s.id)).map(s=>s.id))],['Select open lines','',()=>{pick(doc.shapes.filter(s=>editable(s)&&geoOf(s).paths.some(p=>!p.closed)).map(s=>s.id)); if(!sel.length) say('ok','Every shape is closed.')}],['Select everything on this layer','',()=>pick(doc.shapes.filter(s=>editable(s)&&s.layer===active).map(s=>s.id))],['Remove repeated shapes','',dropTwins]]],
 ['Arrange',[['Group','Ctrl+G',()=>{if(need(2)){const g='g'+Date.now().toString(36); edit(s=>({...s,group:[g,...s.group]}))}}],['Ungroup','Ctrl+Shift+G',()=>edit(s=>({...s,group:s.group.slice(1)}))],0,['Align left','Alt+L',()=>align(0,null)],['Align centers across','Alt+C',()=>align(.5,null)],['Align right','Alt+R',()=>align(1,null)],['Align backs','Alt+B',()=>align(null,0)],['Align centers down','Alt+M',()=>align(null,.5)],['Align fronts','Alt+F',()=>align(null,1)],['Center on each other','Alt+X',()=>align(.5,.5)],0,['Space evenly across','',()=>spread(0)],['Space evenly down','',()=>spread(1)],['Same width','',()=>sameSize('w')],['Same height','',()=>sameSize('h')],0,['Flip left to right','H',aboutSel((x,y)=>G.about(x,y,-1,1))],['Flip back to front','Shift+V',aboutSel((x,y)=>G.about(x,y,1,-1))],['Turn 90° right','.',aboutSel((x,y)=>G.turn(90,x,y))],['Turn 90° left',',',aboutSel((x,y)=>G.turn(-90,x,y))],0,['Move to middle of bed','',()=>toCenter({x:0,y:0,w:BED,h:BED})],['Move to middle of stock','',()=>toCenter(stockBox())],['Grid of copies…','',gridArray],['Ring of copies…','',ringArray],['Fill text from a list…','',fillFromList],['Butt up to share cut lines','',butt],['Fit on stock…','Ctrl+Shift+F',fitOnStock],]],
 ['Sheet',[['New sheet…','',newSheet],['Adjust sheet outline','',()=>adjustSheet(),()=>adjusting()],['Find the holes in the sheet…','',findOnBed],['Cuts on this sheet…','',sheetCuts]]],
 ['Shape',[['Weld into one','Alt+W',()=>boolean('union')],['Subtract the others from the first picked','Alt+S',()=>boolean('subtract')],['Keep only where they overlap','Alt+I',()=>boolean('intersect')],['Keep all but the overlap','',()=>boolean('exclude')],0,['Offset…','Alt+O',offsetShapes],['Round corners…','',roundCorners],['Stencil bridges…','',bridges],0,['Put text on a path','',textOnPath],['Put today\'s date in','',newDates],0,['Convert to path','Ctrl+Shift+C',()=>edit(toPath)],['Break apart','Alt+K',breakUp],['Make one shape of several','',()=>{if(need(2)){const p=picked(); swap(p,[pathShape(p.flatMap(s=>toPath(s).geo.paths),{layer:p[0].layer})])}}],['Join ends…','Alt+J',joinEnds],['Close open lines','',()=>edit(s=>({...toPath(s),geo:{paths:toPath(s).geo.paths.map(q=>q.n.length>2?{...q,closed:true}:q)}}))],['Smooth and simplify…','',smoothShape],['Forget chosen start points','',()=>edit(s=>({...s,start:undefined}))]]],
 ['Test',[['Test pieces…','',testPieces],['Next test piece','',nextTest],['Work out the kerf…','',kerfFromPiece]]],
 ['View',[['Fit to window','Ctrl+0',()=>wholeBed()],['Zoom to sheet','',()=>zoomSheet()],['Zoom to selection','Ctrl+Shift+E',()=>zoomSel()],['Zoom in','+',()=>zoom(1.3,...mid())],['Zoom out','-',()=>zoom(1/1.3,...mid())],0,['Bed snapshot','',togg('photo'),()=>show.photo],['Earlier cuts','',togg('cuts'),()=>show.cuts],['Grid','',togg('grid'),()=>show.grid],['Show the metal parts filled','Alt+Shift+W',togg('fill'),()=>show.fill],['Show the path and jogs','Alt+Shift+P',togg('path'),()=>show.path],0,['Preview the job','Alt+P',preview],['Show what comes loose','',()=>Loose.show(),()=>!!apart]]],
 ['Help',[['Cut your first part…','',()=>Lesson.start()]]],
];
const TIPS={'New':'For a sheet you just put in: an empty drawing, a new bed snapshot, and the sheet and its holes found in it', 'Open drawing or picture…':'Bring in a DXF, SVG, LightBurn, Illustrator or PDF file, or a picture to trace', 'Open saved job…':'Open a job saved from SheetCut',
  'Save':'Save the drawing and its G-code', 'Save as…':'Save under another name', 'Export SVG':'Write the drawing as an SVG file',
  'Export DXF':'Write the drawing as a DXF file', 'Undo':'Take back the last change', 'Redo':'Put back what you undid',
  'Cut':'Take the selection out, ready to paste', 'Copy':'Copy the selection', 'Paste':'Put in a copy of what you cut or copied',
  'Duplicate':'Copy the selection 5 mm over', 'Delete':'Remove the selected shapes, or the picked points', 'Select all':'Select everything that isn\'t locked or hidden',
  'Select none':'Clear the selection', 'Select the rest instead':'Swap what\'s selected for what isn\'t', 'Select open lines':'Find outlines that don\'t close',
  'Select everything on this layer':'Select all shapes on the current layer', 'Remove repeated shapes':'Delete shapes that lie exactly on top of another', 'Group':'Keep the selected shapes together',
  'Ungroup':'Take the group apart', 'Align left':'Line up left edges', 'Align centers across':'Line up centers, left to right',
  'Align right':'Line up right edges', 'Align backs':'Line up back edges', 'Align centers down':'Line up centers, back to front',
  'Align fronts':'Line up front edges', 'Center on each other':'Put the centers of all selected shapes on the last one\'s', 'Space evenly across':'Equal gaps, left to right',
  'Space evenly down':'Equal gaps, back to front', 'Same width':'Match the width of the last one selected', 'Same height':'Match the height of the last one selected',
  'Flip left to right':'Mirror the selection sideways', 'Flip back to front':'Mirror the selection back to front', 'Turn 90° right':'Turn the selection a quarter turn clockwise',
  'Turn 90° left':'Turn the selection a quarter turn counterclockwise', 'Move to middle of bed':'Center the selection on the bed', 'Move to middle of stock':'Center the selection on the sheet',
  'Grid of copies…':'Rows and columns of the selection', 'Ring of copies…':'Copies around a circle', 'Fill text from a list…':'One copy per row, with the text filled in',
  'Butt up to share cut lines':'Push parts together so they share one cut', 'Fit on stock…':'Pack parts onto the metal that\'s left', 'New sheet…':'Start an empty map for a new sheet',
  'Cuts on this sheet…':'Note how a cut came out, or take it off the map', 'Adjust sheet outline':'Drag the corners of the sheet\'s outline',
  'Find the holes in the sheet…':'For a sheet you just put in: clears the bed, takes a new snapshot and finds the holes. On Emulated it searches the snapshot you see', 'Weld into one':'Join overlapping shapes into one outline',
  'Subtract the others from the first picked':'Cut the other shapes out of the first one', 'Keep only where they overlap':'Leave only the area the shapes share', 'Keep all but the overlap':'Remove the area the shapes share',
  'Offset…':'Make an outline a set distance inside or outside', 'Round corners…':'Round corners with a radius', 'Stencil bridges…':'Tie loose middles to the part, so they don\'t fall out',
  'Put text on a path':'Run text along the other selected line', 'Put today\'s date in':'Update {date} in the text to today', 'Convert to path':'Turn the shape into points you can edit',
  'Break apart':'Make each outline a shape of its own', 'Make one shape of several':'Combine outlines into one shape, without welding', 'Join ends…':'Connect line ends that nearly touch',
  'Close open lines':'Close each open line with a straight one', 'Smooth and simplify…':'Fewer points, smoother lines', 'Forget chosen start points':'Let SheetCut choose where cuts start again',
  'Test pieces…':'A row of squares, each cut with a different setting', 'Next test piece':'Switch to the next piece that needs a hand setting', 'Work out the kerf…':'Get the kerf from a measured test piece',
  'Fit to window':'Show the whole bed', 'Zoom to sheet':'Fill the view with the sheet', 'Zoom to selection':'Fill the view with the selection', 'Zoom in':'Closer',
  'Zoom out':'Further away', 'Bed snapshot':'Show or hide the photo of the bed', 'Earlier cuts':'Show or hide metal that\'s already cut',
  'Grid':'Show or hide the grid', 'Show the metal parts filled':'Shade the parts you\'ll end up with', 'Show the path and jogs':'The path the laser really takes',
  'Preview the job':'Watch the cutting order', 'Show what comes loose':'See which pieces drop out', 'Cut your first part…':'A short lesson on the emulated machine'};
// These have a button in the bar, so the menu leaves them out. Their keys still work.
const IN_BAR=['Align left','Align centers across','Align right','Align backs','Align centers down','Align fronts'];
const mid=()=>[view.x+canvas.clientWidth/view.k/2,view.y+canvas.clientHeight/view.k/2], keys=new Map(), menuTicks=[];
let openMenu=null; const shut=()=>{if(openMenu){openMenu.hidden=true; openMenu.previousElementSibling.setAttribute('aria-expanded','false'); openMenu=null}};
for(const [title,items] of CMD){
  const box=el('div',{className:'menu',hidden:true},...items.map(i=>{if(!i) return el('hr'); const [label,key,f,on]=i; if(key) keys.set(key.toLowerCase(),f); const t=el('span',{textContent:label}); if(on) menuTicks.push([t,label,on]); return el('button',{title:TIPS[label],hidden:IN_BAR.includes(label),onclick:()=>{shut(); canvas.focus({preventScroll:true}); f()}},t,el('kbd',{textContent:key}))}));
  const top=el('button',{textContent:title,'aria-haspopup':'menu','aria-expanded':'false'}); const go=()=>{shut(); openMenu=box; box.hidden=false; top.setAttribute('aria-expanded','true'); menuState()}; top.onclick=()=>openMenu===box?shut():go(); top.onpointerenter=()=>{if(openMenu&&openMenu!==box) go()}; $('menus').append(el('div',{},top,box));
}
function menuState(){$('path').textContent=show.path?'Hide path':'Show path'; $('path').title='The path the laser really takes, lead-ins and jogs included (Alt+Shift+P)'; for(const [t,l,on] of menuTicks) t.textContent=(on()?'✓ ':'    ')+l}
addEventListener('pointerdown',e=>{if(openMenu&&!e.target.closest('#menus')) shut()},true);
const quick=(d,title,f)=>el('button',{className:'icon',title,'aria-label':title,innerHTML:svgIcon(d),onclick:f});
$('arrange').append(quick('M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.5 15.5L21 21','Zoom to sheet',()=>zoomSheet()),el('span',{className:'sep'}),quick('M4 3v18M8 6h10v4H8zM8 14h6v4H8z','Align left',()=>align(0,null)),quick('M12 3v18M6 6h12v4H6zM8 14h8v4H8z','Align centers across',()=>align(.5,null)),quick('M20 3v18M6 6h10v4H6zM10 14h6v4h-6z','Align right',()=>align(1,null)),quick('M3 4h18M6 8v10h4V8zM14 8v6h4V8z','Align backs',()=>align(null,0)),quick('M3 12h18M6 6v12h4V6zM14 8v8h4V8z','Align centers down',()=>align(null,.5)),quick('M3 20h18M6 6v10h4V6zM14 10v6h4v-6z','Align fronts',()=>align(null,1)),
  quick('M12 3v18M9 7l-6 10h6zM15 7l6 10h-6z','Flip left to right',aboutSel((x,y)=>G.about(x,y,-1,1))),quick('M19 12a7 7 0 11-2-5M17 3v4h-4','Turn 90° right',aboutSel((x,y)=>G.turn(90,x,y))),quick('M4 4h9v9H4zM11 11h9v9h-9z','Weld into one',()=>boolean('union')),quick('M4 4h16v16H4zM8 8h8v8H8z','Offset',offsetShapes),quick('M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z','Grid of copies',gridArray));
// The address a phone opens, as a QR code and in words.
const anyClickShuts=p=>{const d=$('dlg'); d.onclick=()=>d.close(); return p.finally(()=>d.onclick=null)};       // Escape shuts it too, as with any dialog
async function showAddress(){
  let r; try{r=await call('/address')}catch(e){return say('bad',e.message)}
  if($('dlg').open) return;
  if(!r.urls.length) return anyClickShuts(ask('Open on your phone',r.shared?'This PC isn\'t on a network. Connect it to the same Wi-Fi as your phone, then try again.':'SheetCut was started for this PC only. Start it again without --host 127.0.0.1.',[],[['Close','']]));
  const n=r.qr.length+8, d=r.qr.map((row,y)=>[...row].map((v,x)=>v==='1'?`M${x+4} ${y+4}h1v1h-1z`:'').join('')).join('');
  const box=el('div',{className:'wide qr'}); box.innerHTML=`<svg viewBox="0 0 ${n} ${n}" role="img" aria-label="QR code" shape-rendering="crispEdges"><path fill="#fff" d="M0 0h${n}v${n}H0z"/><path d="${d}"/></svg>`;
  box.append(el('b',{textContent:r.urls[0]}),...r.urls.slice(1).map(u=>el('span',{textContent:'or '+u})));
  return anyClickShuts(ask('Open on your phone','Point your phone\'s camera at the code. The phone has to be on the same network as this PC.',[],[['Close','']],box));
}
$('nest').onclick=fitOnStock; $('fitSheet').onclick=()=>zoomSheet(); $('onPhone').onclick=showAddress; $('play').onclick=preview; $('path').onclick=togg('path'); $('save').onclick=()=>save(); $('addLayer').onclick=()=>{const l=newLayer(); commit({...doc,layers:[...doc.layers.slice(0,doc.layers.findIndex(l=>l.role!=='cut')),l,...doc.layers.filter(l=>l.role!=='cut')]}); active=l.id; panels()};
$('file').onchange=async()=>{const f=[...$('file').files]; $('file').value=''; for(const x of f) await openFile(x)}; $('snap').onchange=()=>canvas.focus();

// ------------------------------------------------ mouse and keys
let panning=null;
let turned=false; canvas.addEventListener('mousedown',e=>{if(e.button===2&&e.buttons&1&&!player&&!apart&&!panning&&tool.quarter?.(mm(e),e)) turned=true});      // turned: that right click opens no menu
$('tips').addEventListener('pointerenter',()=>$('tips').style.setProperty('--yours',doc.layers.find(l=>l.role==='cut'&&l.on)?.color||'#3b82f6'));
canvas.addEventListener('pointerdown',e=>{turned=false; $('tips').classList.remove('open'); canvas.focus({preventScroll:true}); canvas.setPointerCapture(e.pointerId); if(e.button===1||space||(e.button===0&&apart)){panning=[e.clientX,e.clientY,view.x,view.y]; e.preventDefault(); return} if(e.button===0){if(player) endPreview(); tool.down(mm(e),e)}});
canvas.addEventListener('pointermove',e=>{const p=mm(e); $('where').textContent=`X ${p[0].toFixed(1)}  Y ${p[1].toFixed(1)} mm`; if(panning){whole=false; view.x=panning[2]-(e.clientX-panning[0])/view.k; view.y=panning[3]-(e.clientY-panning[1])/view.k; draw(); return} if(!player&&!apart) tool.move(p,e)});
const release=e=>{if(panning){panning=null; return} if(e.button===0&&!player&&!apart) tool.up(mm(e),e)}; canvas.addEventListener('pointerup',release); canvas.addEventListener('pointercancel',()=>{panning=null; tool.cancel?.()});
canvas.addEventListener('dblclick',e=>{if(!player&&!apart) tool.dbl?.(mm(e),e)}); canvas.addEventListener('contextmenu',e=>e.preventDefault()); canvas.addEventListener('auxclick',e=>e.preventDefault());
canvas.addEventListener('wheel',e=>{e.preventDefault(); zoom(Math.exp(-e.deltaY*(e.ctrlKey?.008:.0015)),...mm(e))},{passive:false});
addEventListener('keydown',e=>{
  if($('dlg').open) return; if(lesson) return e.key==='Escape'?document.activeElement?.blur():undefined; const a=document.activeElement, typing=/^(INPUT|TEXTAREA|SELECT)$/.test(a?.tagName)&&!['checkbox','range','color'].includes(a.type), k=e.key.toLowerCase(), combo=(e.ctrlKey||e.metaKey?'ctrl+':'')+(e.altKey?'alt+':'')+(e.shiftKey?'shift+':'')+k;
  if(k==='escape'){if(openMenu) shut(); else if(typing) a.blur(); else if(apart) Loose.hide(); else if(player) endPreview(); else if(!tool.cancel?.()&&tool.id!=='select') useTool('select'); return}
  if(typing&&!['ctrl+s','ctrl+o','ctrl+shift+s'].includes(combo)) return;
  if(e.key==='?'){$('tips').classList.toggle('open'); return}
  if(k==='tab'&&Sizer.open){e.preventDefault(); Sizer.enter(); return}
  if(k===' '&&a===canvas){space=true; canvas.style.cursor='grab'; e.preventDefault(); return}
  if(k==='enter'&&tool.enter&&a===canvas){tool.enter(); return} if(k==='backspace'){e.preventDefault(); if(!tool.back?.()) keys.get('delete')(); return}
  if(k.startsWith('arrow')&&(a===canvas||a===document.body)){e.preventDefault(); const n=e.shiftKey?10:e.ctrlKey?.1:1; nudge(k==='arrowright'?n:k==='arrowleft'?-n:0,k==='arrowdown'?n:k==='arrowup'?-n:0); return}
  const f=keys.get(combo)||(combo==='ctrl+shift+z'&&keys.get('ctrl+y'))||(combo==='='&&keys.get('+'))||(combo==='shift++'&&keys.get('+')); if(f){e.preventDefault(); if(typing) a.blur(); if(Sizer.open&&!/^(shift\+)?[-+=]$|^ctrl\+0$/.test(combo)&&(tool.cancel(),combo==='ctrl+z')) return; f(); return}
  if(!e.ctrlKey&&!e.altKey&&!e.metaKey&&!e.shiftKey) for(const t in TOOLS) if(TOOLS[t].key===k){useTool(t); return}
});
addEventListener('keyup',e=>{if(e.key===' '){space=false; canvas.style.cursor='default'}});
addEventListener('dragover',e=>{e.preventDefault(); document.body.classList.add('over')}); addEventListener('dragleave',e=>{if(!e.relatedTarget) document.body.classList.remove('over')});
addEventListener('drop',async e=>{e.preventDefault(); document.body.classList.remove('over'); for(const f of [...e.dataTransfer.files]) await openFile(f)});
addEventListener('beforeunload',keepNow); addEventListener('pointerdown',e=>{if(Sizer.open&&e.target!==canvas) tool.cancel?.()},true);
new ResizeObserver(()=>whole?wholeBed():draw()).observe(canvas);

// ------------------------------------------------ start
(async()=>{
  try{const s=await call('/state'); if(s.version!==3) throw Error('SheetCut was updated while it was running. Close its window and start it again, then reload this page; your drawing is kept.'); S=s}catch(e){return oops(e)}
  blank(); tool=TOOLS.select; practicePanel(); photo.onload=draw; loadPhoto(); call('/machine').then(backToCutter).catch(oops);
  try{const k=JSON.parse(localStorage.getItem('metalfab-now')); if(k?.doc?.shapes?.some(s=>!['stock','guide'].includes(s.layer))){unpack(k.doc); jobName=k.name||''; savedAs=k.savedAs||null; saved=null}}catch{}
  changed(); hint(); wholeBed(); call('/fonts').then(r=>{fontList=r.fonts; shapePanel()}).catch(oops); try{seenPractice(await pretend()); practiceCuts=(await pretend({do:'cuts'})).cuts; draw()}catch{}
  AI.start(); if(S.trouble) say('bad',S.trouble);
})();
