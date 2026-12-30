'use strict';
// Geometry for the drawing screen. All in mm, Y down.
// A path is {closed, n:[[x,y, inx,iny, outx,outy],...]}: handles are absolute and equal the point when there's no curve.
// A matrix is [a,b,c,d,e,f] as in SVG.
const G = (() => {
const hyp = Math.hypot, PI = Math.PI;
const mul = (m, n) => [m[0]*n[0]+m[2]*n[1], m[1]*n[0]+m[3]*n[1], m[0]*n[2]+m[2]*n[3], m[1]*n[2]+m[3]*n[3], m[0]*n[4]+m[2]*n[5]+m[4], m[1]*n[4]+m[3]*n[5]+m[5]];
const inv = m => {const d = m[0]*m[3]-m[1]*m[2]; return [m[3]/d, -m[1]/d, -m[2]/d, m[0]/d, (m[2]*m[5]-m[3]*m[4])/d, (m[1]*m[4]-m[0]*m[5])/d]};
const at = (m, x, y) => [m[0]*x+m[2]*y+m[4], m[1]*x+m[3]*y+m[5]];
const move = (x, y) => [1,0,0,1,x,y];
const about = (x, y, sx, sy) => [sx,0,0,sy,x-sx*x,y-sy*y];
const turn = (deg, x=0, y=0) => {const t = deg*PI/180, c = Math.cos(t), s = Math.sin(t); return [c,s,-s,c,x-c*x+s*y,y-s*x-c*y]};
const node = (x, y) => [x,y,x,y,x,y];
const mapPath = (p, m) => ({closed:p.closed, n:p.n.map(q => [...at(m,q[0],q[1]), ...at(m,q[2],q[3]), ...at(m,q[4],q[5])])});
const line = (pts, closed=false) => ({closed, n:pts.map(p => node(p[0],p[1]))});
const straight = (a, b) => a[4]===a[0]&&a[5]===a[1]&&b[2]===b[0]&&b[3]===b[1];
const segs = p => {const out=[]; for (let i=0; i<p.n.length-(p.closed?0:1); i++) out.push([p.n[i], p.n[(i+1)%p.n.length]]); return out};
const bez = (a, b, t) => {const u=1-t, A=u*u*u, B=3*u*u*t, C=3*u*t*t, D=t*t*t; return [A*a[0]+B*a[4]+C*b[2]+D*b[0], A*a[1]+B*a[5]+C*b[3]+D*b[1]]};

function box(paths, m=[1,0,0,1,0,0]) {
  let x0=1/0, y0=1/0, x1=-1/0, y1=-1/0;
  const add = p => {if(p[0]<x0)x0=p[0]; if(p[0]>x1)x1=p[0]; if(p[1]<y0)y0=p[1]; if(p[1]>y1)y1=p[1]};
  for (const p0 of paths) {
    const p = mapPath(p0, m);
    for (const q of p.n) add(q);
    for (const [a,b] of segs(p)) if (!straight(a,b)) for (const k of [0,1]) {
      const P=a[k], Q=a[4+k], R=b[2+k], S=b[k], A=-P+3*Q-3*R+S, B=2*(P-2*Q+R), C=Q-P;
      const ts = Math.abs(A)<1e-9 ? (Math.abs(B)<1e-12?[]:[-C/B]) : (d => d<0?[]:[(-B+Math.sqrt(d))/(2*A),(-B-Math.sqrt(d))/(2*A)])(B*B-4*A*C);
      for (const t of ts) if (t>0&&t<1) add(bez(a,b,t));
    }
  }
  return x0>x1 ? null : {x:x0, y:y0, w:x1-x0, h:y1-y0};
}
const joinBox = bs => {bs=bs.filter(Boolean); if(!bs.length) return null; const x=Math.min(...bs.map(b=>b.x)), y=Math.min(...bs.map(b=>b.y)); return {x,y,w:Math.max(...bs.map(b=>b.x+b.w))-x,h:Math.max(...bs.map(b=>b.y+b.h))-y}};

function flat(p, tol=0.01) {
  const out=[];
  for (const [a,b] of segs(p)) {
    out.push([a[0],a[1]]);
    if (straight(a,b)) continue;
    const d = Math.max(hyp(a[0]-2*a[4]+b[2],a[1]-2*a[5]+b[3]), hyp(a[4]-2*b[2]+b[0],a[5]-2*b[3]+b[1]));
    const m = Math.min(2000, Math.max(1, Math.ceil(Math.sqrt(.75*d/tol))));
    for (let i=1;i<m;i++) out.push(bez(a,b,i/m));
  }
  if (!p.closed&&p.n.length) out.push(p.n[p.n.length-1].slice(0,2));
  return out;
}

// ---- primitives, centred on 0,0
function arcTo(n, cx, cy, rx, ry, a, sweep) {      // adds nodes for an arc, starting from the last node if it matches
  const m=Math.max(1,Math.ceil(Math.abs(sweep)/(PI/4)-1e-9)), s=sweep/m, k=4/3*Math.tan(s/4);
  for (let i=0;i<=m;i++) {
    const t=a+s*i, x=cx+rx*Math.cos(t), y=cy+ry*Math.sin(t), dx=-k*rx*Math.sin(t), dy=k*ry*Math.cos(t);
    let q = !i&&n.length&&hyp(n[n.length-1][0]-x,n[n.length-1][1]-y)<1e-9 ? n[n.length-1] : null;
    if (!q) n.push(q=node(x,y));
    if (i) {q[2]=x-dx; q[3]=y-dy}
    if (i<m) {q[4]=x+dx; q[5]=y+dy}
  }
  return n;
}
function closeUp(n) {const a=n[0], b=n[n.length-1]; if (n.length>1&&hyp(a[0]-b[0],a[1]-b[1])<1e-7) {a[2]=b[2]; a[3]=b[3]; n.pop()} return {closed:true,n}}
const ellipse = (w, h) => [closeUp(arcTo([],0,0,w/2,h/2,0,2*PI))];
function rect(w, h, r=0) {
  r=Math.min(Math.max(0,r),w/2,h/2); const x=w/2, y=h/2;
  if (r<1e-6) return [line([[-x,-y],[x,-y],[x,y],[-x,y]],true)];
  const n=[]; arcTo(n,x-r,-y+r,r,r,-PI/2,PI/2); arcTo(n,x-r,y-r,r,r,0,PI/2); arcTo(n,-x+r,y-r,r,r,PI/2,PI/2); arcTo(n,-x+r,-y+r,r,r,PI,PI/2);
  return [closeUp(n)];
}
const polygon = (sides, r) => [line(Array.from({length:sides},(_,i)=>[r*Math.sin(2*PI*i/sides),-r*Math.cos(2*PI*i/sides)]),true)];
const star = (points, r, ratio) => [line(Array.from({length:2*points},(_,i)=>{const k=i%2?r*ratio:r; return [k*Math.sin(PI*i/points),-k*Math.cos(PI*i/points)]}),true)];

function spline(pts, closed) {                    // a smooth curve through every point
  const k=pts.length, get=i=>closed?pts[(i+k)%k]:pts[Math.max(0,Math.min(k-1,i))];
  return {closed, n:pts.map((p,i)=>{
    const a=get(i-1), b=get(i+1), la=hyp(p[0]-a[0],p[1]-a[1]), lb=hyp(p[0]-b[0],p[1]-b[1]), d=hyp(b[0]-a[0],b[1]-a[1])||1;
    const ux=(b[0]-a[0])/d, uy=(b[1]-a[1])/d;
    return [p[0],p[1], la?p[0]-ux*la/3:p[0], la?p[1]-uy*la/3:p[1], lb?p[0]+ux*lb/3:p[0], lb?p[1]+uy*lb/3:p[1]];
  })};
}

// ---- turning points back into smooth curves
function fit(pts, closed, tol=0.004, corner=25) {
  const N=pts.length; if (N<3) return line(pts,closed);
  const P=i=>pts[(i+N)%N], len=i=>hyp(P(i+1)[0]-P(i)[0],P(i+1)[1]-P(i)[1]);
  const dir=i=>Math.atan2(P(i+1)[1]-P(i)[1],P(i+1)[0]-P(i)[0]);
  const isCorner=i=>{
    if (!closed&&(i===0||i===N-1)) return true;
    let t=dir(i)-dir(i-1); t=Math.abs(((t+3*PI)%(2*PI))-PI)*180/PI;
    const a=len(i-1), b=len(i), r=a>b?a/b:b/a;
    return t>corner||r>6;                          // a much longer neighbour is a straight side meeting a curve
  };
  const c=[]; for (let i=0;i<N;i++) if (isCorner(i)) c.push(i);
  if (!c.length) c.push(0);
  const n=[], runs=closed?c.length:c.length-1;
  for (let k=0;k<runs;k++) {
    const a=c[k]; let b=k+1<c.length?c[k+1]:c[0]+N; if (b<=a) b+=N;
    const run=[]; for (let i=a;i<=b;i++) run.push(P(i));
    const loop=closed&&runs===1&&!isCorner(a);
    let ta=null, tb=null; if (loop) {const u=unit(P(a+1)[0]-P(a-1)[0],P(a+1)[1]-P(a-1)[1]); ta=u; tb=[-u[0],-u[1]]}
    for (const s of fitRun(run,ta,tb,tol)) {
      const last=n[n.length-1];
      if (!last) n.push([s[0][0],s[0][1],s[0][0],s[0][1],s[1][0],s[1][1]]); else {last[4]=s[1][0]; last[5]=s[1][1]}
      n.push([s[3][0],s[3][1],s[2][0],s[2][1],s[3][0],s[3][1]]);
    }
  }
  if (closed) {const a=n[0], b=n.pop(); a[2]=b[2]; a[3]=b[3]}
  return {closed, n};
}
const unit=(x,y)=>{const d=hyp(x,y)||1; return [x/d,y/d]};
function fitRun(p, ta, tb, tol) {
  const n=p.length;
  if (n===2) return [[p[0],p[0],p[1],p[1]]];
  const L=hyp(p[n-1][0]-p[0][0],p[n-1][1]-p[0][1]);
  if (L>1e-9&&p.every(q=>Math.abs((q[0]-p[0][0])*(p[n-1][1]-p[0][1])-(q[1]-p[0][1])*(p[n-1][0]-p[0][0]))/L<tol/4)) return [[p[0],p[0],p[n-1],p[n-1]]];
  ta=ta||endDir(p[0],p[1],p[2]); tb=tb||endDir(p[n-1],p[n-2],p[n-3]);
  // the middles of the sides count too, so a real polygon isn't rounded off
  const q=[p[0]], real=[0]; for (let i=1;i<n;i++) {q.push([(p[i-1][0]+p[i][0])/2,(p[i-1][1]+p[i][1])/2],p[i]); real.push(2*i)}
  let u=[0]; for (let i=1;i<q.length;i++) u.push(u[i-1]+hyp(q[i][0]-q[i-1][0],q[i][1]-q[i-1][1]));
  const T=u[u.length-1]; if (T<1e-9) return [[p[0],p[0],p[n-1],p[n-1]]]; u=u.map(v=>v/T);
  let worst, where;
  for (let round=0;round<5;round++) {
    const b=bezFit(q,u,ta,tb); worst=0; where=q.length>>1;
    for (let i=1;i<q.length-1;i++) {const c=cub(b,u[i]), d=hyp(c[0]-q[i][0],c[1]-q[i][1])/(i%2?1.6:1); if (d>worst) {worst=d; where=i}}
    if (worst<tol) return [b];
    if (worst>tol*12) break;
    u=u.map((t,i)=>newton(b,q[i],t));
  }
  let k=Math.min(n-2,Math.max(1,Math.round(where/2)));
  const t=unit(p[k-1][0]-p[k+1][0],p[k-1][1]-p[k+1][1]);
  return [...fitRun(p.slice(0,k+1),ta,t,tol), ...fitRun(p.slice(k),[-t[0],-t[1]],tb,tol)];
}
function endDir(a,b,c) {                            // direction at a of the circle through a, b, c
  const t=unit(b[0]-a[0],b[1]-a[1]), s=unit(c[0]-b[0],c[1]-b[1]), k=hyp(b[0]-a[0],b[1]-a[1])/(hyp(c[0]-a[0],c[1]-a[1])||1);
  const w=Math.atan2(t[0]*s[1]-t[1]*s[0],t[0]*s[0]+t[1]*s[1])*k, x=Math.cos(-w), y=Math.sin(-w); return [t[0]*x-t[1]*y,t[0]*y+t[1]*x];
}
const cub=(b,t)=>{const u=1-t,A=u*u*u,B=3*u*u*t,C=3*u*t*t,D=t*t*t; return [A*b[0][0]+B*b[1][0]+C*b[2][0]+D*b[3][0],A*b[0][1]+B*b[1][1]+C*b[2][1]+D*b[3][1]]};
function bezFit(q,u,ta,tb) {
  const a=q[0], z=q[q.length-1]; let c00=0,c01=0,c11=0,x0=0,x1=0;
  for (let i=0;i<q.length;i++) {
    const t=u[i], s=1-t, b1=3*s*s*t, b2=3*s*t*t, b0=s*s*s, b3=t*t*t, dx=q[i][0]-a[0]*(b0+b1)-z[0]*(b2+b3), dy=q[i][1]-a[1]*(b0+b1)-z[1]*(b2+b3);
    c00+=b1*b1; c01+=b1*b2*(ta[0]*tb[0]+ta[1]*tb[1]); c11+=b2*b2; x0+=b1*(ta[0]*dx+ta[1]*dy); x1+=b2*(tb[0]*dx+tb[1]*dy);
  }
  const d=c00*c11-c01*c01, L=hyp(z[0]-a[0],z[1]-a[1]); let l=(x0*c11-x1*c01)/d, r=(c00*x1-c01*x0)/d;
  if (!(l>L*1e-4&&r>L*1e-4)) l=r=L/3;
  return [a,[a[0]+ta[0]*l,a[1]+ta[1]*l],[z[0]+tb[0]*r,z[1]+tb[1]*r],z];
}
function newton(b,p,t) {
  const c=cub(b,t), s=1-t; let x1=0,y1=0,x2=0,y2=0;
  for (const [k,w] of [[0,s*s],[1,2*s*t],[2,t*t]]) {x1+=3*w*(b[k+1][0]-b[k][0]); y1+=3*w*(b[k+1][1]-b[k][1])}
  for (const [k,w] of [[0,s],[1,t]]) {x2+=6*w*(b[k+2][0]-2*b[k+1][0]+b[k][0]); y2+=6*w*(b[k+2][1]-2*b[k+1][1]+b[k][1])}
  const n=(c[0]-p[0])*x1+(c[1]-p[1])*y1, d=x1*x1+y1*y1+(c[0]-p[0])*x2+(c[1]-p[1])*y2; return d?Math.min(1,Math.max(0,t-n/d)):t;
}

// ---- editing
function nearest(paths, m, x, y) {                 // closest place on some paths: {d, path, seg, t, p}
  let best={d:1/0};
  paths.forEach((p0,i)=>{const p=mapPath(p0,m); segs(p).forEach(([a,b],j)=>{
    const k=straight(a,b)?1:24;
    const pts=[]; for (let q=0;q<=k;q++) pts.push(bez(a,b,q/k));
    for (let q=0;q<k;q++) {const [s,e]=[pts[q],pts[q+1]], dx=e[0]-s[0], dy=e[1]-s[1], t=Math.min(1,Math.max(0,((x-s[0])*dx+(y-s[1])*dy)/(dx*dx+dy*dy||1))), px=s[0]+dx*t, py=s[1]+dy*t, d=hyp(x-px,y-py);
      if (d<best.d) best={d,path:i,seg:j,t:straight(a,b)?lineT(t):(q+t)/k,p:[px,py]}}
  })});
  return best;
}
const lineT=t=>{let u=t; for (let i=0;i<12;i++) {const f=3*u*u-2*u*u*u-t, d=6*u*(1-u); if (Math.abs(d)<1e-6) break; u=Math.min(1,Math.max(0,u-f/d))} return u};
function split(a, b, t) {                          // cut one side in two: [new a, middle, new b]
  if (straight(a,b)) {const s=3*t*t-2*t*t*t; return [a,node(a[0]+(b[0]-a[0])*s,a[1]+(b[1]-a[1])*s),b]}
  const L=(p,q)=>[p[0]+(q[0]-p[0])*t,p[1]+(q[1]-p[1])*t], A=[a[0],a[1]],B=[a[4],a[5]],C=[b[2],b[3]],D=[b[0],b[1]], ab=L(A,B),bc=L(B,C),cd=L(C,D),x=L(ab,bc),y=L(bc,cd),z=L(x,y);
  return [[a[0],a[1],a[2],a[3],...ab],[...z,...x,...y],[b[0],b[1],...cd,b[4],b[5]]];
}
function insert(p, seg, t) {const n=p.n.map(q=>[...q]), j=(seg+1)%n.length, [a,m,b]=split(n[seg],n[j],t); n[seg]=a; n[j]=b; n.splice(seg+1,0,m); return {closed:p.closed,n}}
function fillet(p, i, r) {                         // round one corner between two straight sides; null if it can't
  const n=p.n, k=n.length; if (!p.closed&&(i===0||i===k-1)) return null;
  const a=n[(i+k-1)%k], b=n[i], c=n[(i+1)%k]; if (!straight(a,b)||!straight(b,c)) return null;
  const u=unit(a[0]-b[0],a[1]-b[1]), v=unit(c[0]-b[0],c[1]-b[1]), dot=u[0]*v[0]+u[1]*v[1], th=Math.acos(Math.max(-1,Math.min(1,dot)));
  if (th<.01||th>PI-.01) return null;
  let d=r/Math.tan(th/2); const room=Math.min(hyp(a[0]-b[0],a[1]-b[1]),hyp(c[0]-b[0],c[1]-b[1])); if (d>room+1e-9) return null;
  const s=[b[0]+u[0]*d,b[1]+u[1]*d], w=unit(u[0]+v[0],u[1]+v[1]), h=r/Math.sin(th/2), cx=b[0]+w[0]*h, cy=b[1]+w[1]*h;
  const a0=Math.atan2(s[1]-cy,s[0]-cx); let sw=Math.atan2(b[1]+v[1]*d-cy,b[0]+v[0]*d-cx)-a0; sw=((sw+3*PI)%(2*PI))-PI;
  const out=n.map(q=>[...q]); out.splice(i,1,...arcTo([],cx,cy,r,r,a0,sw)); return {closed:p.closed,n:out};
}
function roundAll(p, r) {let q=p; for (let i=p.n.length-1;i>=0;i--) q=fillet(q,i,r)||q; return q}
const reverse = p => ({closed:p.closed,n:p.n.slice().reverse().map(q=>[q[0],q[1],q[4],q[5],q[2],q[3]])});
function join(paths, tol) {                        // chain open paths whose ends meet
  const done=paths.filter(p=>p.closed), open=paths.filter(p=>!p.closed&&p.n.length>1).map(p=>({closed:false,n:p.n.map(q=>[...q])}));
  const near=(a,b)=>hyp(a[0]-b[0],a[1]-b[1])<=tol, end=p=>p.n[p.n.length-1];
  while (open.length) {
    let c=open.pop(), grew=true;
    while (grew) {
      grew=false; let best=null;
      open.forEach((q,i)=>{for (const [rev,front] of [[0,0],[1,0],[0,1],[1,1]]) {const e=front?c.n[0]:end(c), s=front?(rev?q.n[0]:end(q)):(rev?end(q):q.n[0]), d=hyp(e[0]-s[0],e[1]-s[1]); if (d<=tol&&(!best||d<best.d)) best={d,i,rev,front}}});
      if (best&&!(c.n.length>2&&near(c.n[0],end(c)))) {
        let q=open.splice(best.i,1)[0]; if (best.rev) q=reverse(q); const [a,b]=best.front?[q,c]:[c,q], x=end(a), y=b.n[0];
        c={closed:false,n:[...a.n.slice(0,-1),[x[0],x[1],x[2],x[3],y[4]+x[0]-y[0],y[5]+x[1]-y[1]],...b.n.slice(1)]}; grew=true;
      }
    }
    if (c.n.length>2&&near(c.n[0],end(c))) {const e=c.n.pop(), s=c.n[0]; s[2]=e[2]+s[0]-e[0]; s[3]=e[3]+s[1]-e[1]; c.closed=true}
    done.push(c);
  }
  return done;
}
// Trim: remove the piece of a line under the pointer, up to where other lines cross it. Curves become fine lines.
function trim(shape, others, x, y) {
  let hit=null; shape.forEach((p,i)=>{const f=flat(p,.004); if (p.closed) f.push(f[0]); for (let j=0;j+1<f.length;j++) {const [a,b]=[f[j],f[j+1]], dx=b[0]-a[0], dy=b[1]-a[1], t=Math.min(1,Math.max(0,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy||1))), d=hyp(x-a[0]-dx*t,y-a[1]-dy*t); if (!hit||d<hit.d) hit={d,i,j,t,f}}});
  if (!hit) return null;
  const f=hit.f, p=shape[hit.i], cuts=[], here=hit.j+hit.t;
  const lines=[]; for (const o of [...others,...shape.filter((_,i)=>i!==hit.i)]) {const g=flat(o,.004); if (o.closed) g.push(g[0]); for (let j=0;j+1<g.length;j++) lines.push([g[j],g[j+1]])}
  for (let j=0;j+1<f.length;j++) lines.push([f[j],f[j+1],j]);
  for (let j=0;j+1<f.length;j++) {const a=f[j], b=f[j+1], rx=b[0]-a[0], ry=b[1]-a[1], lx=Math.min(a[0],b[0])-1e-6, hx=Math.max(a[0],b[0])+1e-6, ly=Math.min(a[1],b[1])-1e-6, hy=Math.max(a[1],b[1])+1e-6;
    for (const [c,d,own] of lines) {
      if ((c[0]<lx&&d[0]<lx)||(c[0]>hx&&d[0]>hx)||(c[1]<ly&&d[1]<ly)||(c[1]>hy&&d[1]>hy)) continue;
      if (own!==undefined&&(Math.abs(own-j)<2||(p.closed&&Math.abs(own-j)>f.length-4))) continue;
      const sx=d[0]-c[0], sy=d[1]-c[1], den=rx*sy-ry*sx; if (Math.abs(den)<1e-12) continue;
      const t=((c[0]-a[0])*sy-(c[1]-a[1])*sx)/den, u=((c[0]-a[0])*ry-(c[1]-a[1])*rx)/den;
      if (t>=-1e-9&&t<=1+1e-9&&u>=-1e-6&&u<=1+1e-6) cuts.push(j+Math.min(1,Math.max(0,t)));
    }}
  cuts.sort((a,b)=>a-b);
  const pt=k=>{const j=Math.min(f.length-2,Math.floor(k)), t=k-j; return [f[j][0]+(f[j+1][0]-f[j][0])*t,f[j][1]+(f[j+1][1]-f[j][1])*t]};
  const piece=(a,b)=>{const o=[pt(a)]; for (let j=Math.floor(a)+1;j<b;j++) o.push(f[j]); o.push(pt(b)); const c=o.filter((q,i)=>!i||hyp(q[0]-o[i-1][0],q[1]-o[i-1][1])>1e-6); return c.length>1?fit(c,false):null};
  const below=cuts.filter(c=>c<here-1e-6).pop(), above=cuts.find(c=>c>here+1e-6), out=shape.filter((_,i)=>i!==hit.i), end=f.length-1;
  if (p.closed) {
    if (cuts.length<2) return cuts.length?null:out;
    const a=above??cuts[0], b=below??cuts[cuts.length-1];
    if (a<b) out.push(piece(a,b)); else {const o=[pt(a)]; for (let j=Math.floor(a)+1;j<end;j++) o.push(f[j]); for (let j=0;j<b;j++) o.push(f[j]); o.push(pt(b)); out.push(fit(o.filter((q,i)=>!i||hyp(q[0]-o[i-1][0],q[1]-o[i-1][1])>1e-6),false))}
  } else {if (below!==undefined) out.push(piece(0,below)); if (above!==undefined) out.push(piece(above,end))}
  return out.filter(Boolean);
}
const area = pts => {let s=0; for (let i=0;i<pts.length;i++) {const a=pts[i], b=pts[(i+1)%pts.length]; s+=a[0]*b[1]-b[0]*a[1]} return s/2};
const length = p => {const f=flat(p,.02); if (p.closed&&f.length) f.push(f[0]); let s=0; for (let i=1;i<f.length;i++) s+=hyp(f[i][0]-f[i-1][0],f[i][1]-f[i-1][1]); return s};

// ---- outlines from a picture: grey is width*height values 0..255; dark areas become shapes
function trace(grey, w, h, level, smooth=1, least=20) {
  const W=w+2, H=h+2, v=new Float32Array(W*H).fill(255); for (let y=0;y<h;y++) for (let x=0;x<w;x++) v[(y+1)*W+x+1]=grey[y*w+x];
  const q=i=>v[i]<level, frac=(a,b)=>{const d=v[b]-v[a]; return Math.min(.98,Math.max(.02,(level-v[a])/d))};
  // each square of four pixels links the two sides the outline passes through; key = pixel*2 (across) or +1 (down)
  const next=new Map(), X=k=>{const i=k>>1, y=Math.floor(i/W), x=i%W; return k&1?[x,y+frac(i,i+W)]:[x+frac(i,i+1),y]};
  for (let y=0;y<H-1;y++) for (let x=0;x<W-1;x++) {
    const i=y*W+x, a=q(i), b=q(i+1), c=q(i+W+1), d=q(i+W), n=a+2*b+4*c+8*d; if (!n||n===15) continue;
    const T=2*i, R=2*(i+1)+1, B=2*(i+W), L=2*i+1, go=(s,e)=>next.set(s,e);
    ({1:()=>go(T,L),2:()=>go(R,T),3:()=>go(R,L),4:()=>go(B,R),6:()=>go(B,T),7:()=>go(B,L),8:()=>go(L,B),9:()=>go(T,B),11:()=>go(R,B),12:()=>go(L,R),13:()=>go(T,R),14:()=>go(L,T),
      5:()=>{go(T,L);go(B,R)},10:()=>{go(R,T);go(L,B)}})[n]();
  }
  const out=[];
  while (next.size) {
    const s=next.keys().next().value; let k=s; const p=[];
    while (next.has(k)) {const e=next.get(k); next.delete(k); p.push(X(k)); k=e}
    if (p.length<4||Math.abs(area(p))<least) continue;
    let r=p; for (let i=0;i<smooth;i++) r=r.map((c,j)=>{const a=r[(j+r.length-1)%r.length], b=r[(j+1)%r.length]; return [(a[0]+2*c[0]+b[0])/4,(a[1]+2*c[1]+b[1])/4]});
    out.push(r);
  }
  return out;
}
// Good starting settings for a picture, so nobody has to know about tracing. Gives back the grey with the shapes dark, its light evened out if that helps,
// and the darkness and speck size to start from.
function study(grey, w, h) {
  const N=w*h, split=g=>{                          // the darkness that best parts dark from light, and how cleanly it does (1 is perfect)
    const c=new Float64Array(256); for (const v of g) c[v]++;
    let all=0, sq=0; for (let i=0;i<256;i++) {all+=i*c[i]; sq+=i*i*c[i]} const spread=sq/N-(all/N)**2; let n=0, sum=0, best=-1, level=128;
    for (let i=0;i<255;i++) {n+=c[i]; sum+=i*c[i]; if (!n||n===N) continue; const a=sum/n, b=(all-sum)/(N-n), q=n*(N-n)/N/N*(b-a)**2; if (q>best+1e-9) {best=q; level=(a+b)/2}}
    return {level:Math.min(250,Math.max(5,Math.round(level))), clean:spread>1?best/spread:0};
  };
  let g=grey, s=split(g), edge=0, of=0;            // what most of the border is made of is the background
  for (let x=0;x<w;x++) {edge+=(g[x]<s.level)+(g[N-1-x]<s.level); of+=2} for (let y=0;y<h;y++) {edge+=(g[y*w]<s.level)+(g[y*w+w-1]<s.level); of+=2}
  if (edge>of*.6) {g=g.map(v=>255-v); s=split(g)}
  if (s.clean<.88) {                               // perhaps a photo of a drawing: measure how light the paper is all over, and even it out
    const T=Math.max(8,Math.round(Math.max(w,h)/24)), W=Math.ceil(w/T), H=Math.ceil(h/T); const lit=new Float32Array(W*H), from=g; let p;
    for (let j=0;j<H;j++) for (let i=0;i<W;i++) {const v=[]; for (let y=j*T;y<Math.min(h,j*T+T);y+=2) for (let x=i*T;x<Math.min(w,i*T+T);x+=2) v.push(g[y*w+x]); v.sort((a,b)=>a-b); lit[j*W+i]=v[Math.floor(v.length*.85)]}
    const near=(r,f)=>{const o=new Float32Array(W*H); for (let j=0;j<H;j++) for (let i=0;i<W;i++) {const v=[]; for (let b=Math.max(0,j-r);b<=Math.min(H-1,j+r);b++) for (let a=Math.max(0,i-r);a<=Math.min(W-1,i+r);a++) v.push(p[b*W+a]); o[j*W+i]=f(v)} p=o};
    for (const r of [2,5,9]) {                     // look further for paper when the shapes are big
    p=lit; near(r,v=>Math.max(...v)); near(r,v=>v.reduce((a,b)=>a+b)/v.length);
    const even=new Uint8Array(N); for (let y=0;y<h;y++) for (let x=0;x<w;x++) {
      const u=Math.min(W-1,Math.max(0,(x+.5)/T-.5)), t=Math.min(H-1,Math.max(0,(y+.5)/T-.5)), i=Math.min(W-1,u|0), j=Math.min(H-1,t|0), i1=Math.min(W-1,i+1), j1=Math.min(H-1,j+1), a=u-i, b=t-j;
      even[y*w+x]=Math.min(255,from[y*w+x]*240/Math.max(20,(p[j*W+i]*(1-a)+p[j*W+i1]*a)*(1-b)+(p[j1*W+i]*(1-a)+p[j1*W+i1]*a)*b))}
    const e=split(even); if (e.clean>s.clean+.02) {g=even; s=e}}
  }
  // specks: the size of every separate blob and hole. Dust comes in crowds of tiny ones, so step over the crowds
  const seen=new Uint8Array(N), stack=new Int32Array(N), sizes=[];
  for (let k=0;k<N;k++) {if (seen[k]) continue; const d=g[k]<s.level; let top=0, n=0; stack[top++]=k; seen[k]=1;
    while (top) {const i=stack[--top], x=i%w; n++; for (const j of [x?i-1:-1,x<w-1?i+1:-1,i-w,i+w]) if (j>=0&&j<N&&!seen[j]&&(g[j]<s.level)===d) {seen[j]=1; stack[top++]=j}} sizes.push(n)}
  let least=Math.max(4,Math.round(N/160000)); const most=Math.max(60,N/4000), crowd=a=>sizes.filter(n=>n>=a&&n<2*a).length;
  while (least<most&&crowd(least)>25) least=Math.round(least*1.5);
  // would a slightly different darkness give another drawing? A clean edge moves less than a pixel; soft shading moves a lot
  let lo=0, nl=0, hi=0, nh=0, dark=0, line=0, soft=0; for (const v of g) if (v<s.level) {lo+=v; nl++} else {hi+=v; nh++}
  const band=.12*(hi/nh-lo/nl); for (let k=0;k<N;k++) {const d=g[k]<s.level; dark+=d; line+=(k%w&&d!==(g[k-1]<s.level))+(k>=w&&d!==(g[k-w]<s.level)); soft+=Math.abs(g[k]-s.level)<band}
  return {grey:g, level:s.level, least, clean:s.clean, dark:dark/N, soft:soft/Math.max(1,line)};
}
// The separate dark pieces of a picture, biggest first: {of: which piece each pixel is in, from 1, or 0, pieces: [{id, n, at}]}
function blobs(dark, w, h) {
  const N=w*h, of=new Int32Array(N), stack=new Int32Array(N), pieces=[];
  for (let k=0;k<N;k++) {if (of[k]||!dark[k]) continue; const id=pieces.length+1; let top=0, n=0; stack[top++]=k; of[k]=id;
    while (top) {const i=stack[--top], x=i%w; n++; for (const j of [x?i-1:-1,x<w-1?i+1:-1,i-w,i+w]) if (j>=0&&j<N&&!of[j]&&dark[j]) {of[j]=id; stack[top++]=j}} pieces.push({id,n,at:k})}
  return {of, pieces:pieces.sort((a,b)=>b.n-a.n)};
}
// Lines that tie all the pieces into one, by the easiest ways across. cost says how much each cell of a grid q pixels wide costs to cross.
function ties(of, w, h, cost, q) {
  const W=Math.ceil(w/q), H=Math.ceil(h/q), N=W*H, own=new Int32Array(N), spot=new Int32Array(N), far=new Float64Array(N).fill(Infinity), back=new Int32Array(N).fill(-1);
  for (let i=0;i<w*h;i++) if (of[i]) {const c=((i/w|0)/q|0)*W+((i%w)/q|0); if (!own[c]) {own[c]=of[i]; spot[c]=i}}
  const heap=[], up=(d,i)=>{let k=heap.length; heap.push([d,i]); while (k) {const p=k-1>>1; if (heap[p][0]<=d) break; heap[k]=heap[p]; k=p} heap[k]=[d,i]};
  const down=()=>{const out=heap[0], e=heap.pop(); if (heap.length) {let k=0; for (;;) {let c=2*k+1; if (c>=heap.length) break; if (c+1<heap.length&&heap[c+1][0]<heap[c][0]) c++; if (heap[c][0]>=e[0]) break; heap[k]=heap[c]; k=c} heap[k]=e} return out};
  const near=i=>{const x=i%W, y=i/W|0, o=[]; for (let b=-1;b<2;b++) for (let a=-1;a<2;a++) if ((a||b)&&x+a>=0&&x+a<W&&y+b>=0&&y+b<H) o.push([i+b*W+a,Math.hypot(a,b)]); return o};
  for (let i=0;i<N;i++) if (own[i]) {far[i]=0; up(0,i)}
  while (heap.length) {const [d,i]=down(); if (d>far[i]) continue; for (const [j,l] of near(i)) {const e=d+l*(cost[i]+cost[j])/2; if (e<far[j]) {far[j]=e; own[j]=own[i]; back[j]=i; up(e,j)}}}
  const best=new Map(); for (let i=0;i<N;i++) for (const [j,l] of near(i)) if (j>i&&own[i]!==own[j]) {const k=Math.min(own[i],own[j])+' '+Math.max(own[i],own[j]), e=far[i]+far[j]+l*(cost[i]+cost[j])/2; if (!(best.get(k)?.[0]<=e)) best.set(k,[e,i,j])}
  const root=new Map(), find=i=>{while (root.has(i)) i=root.get(i); return i}, out=[];
  for (const [,i,j] of [...best.values()].sort((a,b)=>a[0]-b[0])) {const a=find(own[i]), b=find(own[j]); if (a===b) continue; root.set(a,b);
    const walk=s=>{const p=[]; for (;back[s]>=0;s=back[s]) p.push([(s%W+.5)*q,((s/W|0)+.5)*q]); p.push([spot[s]%w+.5,(spot[s]/w|0)+.5]); return p}, p=[...walk(i).reverse(),...walk(j)];
    out.push(p.map((v,k)=>{if (!k||k===p.length-1) return v; const s=p.slice(Math.max(0,k-4),k+5); return [0,1].map(c=>s.reduce((t,u)=>t+u[c],0)/s.length)}))}
  return out;
}
// Fewer nodes: keep the shape within tol using as few curves as possible
function simplify(p, tol) {return p.closed||p.n.length>2?fitLoose(flat(p,Math.min(.01,tol/3)),p.closed,tol):p}
function fitLoose(pts, closed, tol) {
  const N=pts.length; if (N<4) return line(pts,closed);
  const far=Math.max(tol*4,.3), P=i=>closed?pts[(i%N+N)%N]:pts[Math.max(0,Math.min(N-1,i))];
  const back=(i,s)=>{let d=0,k=i; for (let c=0;c<200&&d<far;c++) {d+=hyp(P(k+s)[0]-P(k)[0],P(k+s)[1]-P(k)[1]); k+=s; if (!closed&&(k<=0||k>=N-1)) break} return P(k)};
  const bend=i=>{const a=back(i,-1), b=back(i,1), c=P(i); let t=Math.atan2(b[1]-c[1],b[0]-c[0])-Math.atan2(c[1]-a[1],c[0]-a[0]); return Math.abs(((t+3*PI)%(2*PI))-PI)*180/PI};
  const B=pts.map((_,i)=>bend(i)), c=[]; for (let i=0;i<N;i++) {if (!closed&&(i===0||i===N-1)) {c.push(i); continue} if (B[i]>50) {let top=true; for (let k=-6;k<=6;k++) {const j=closed?(i+k+N)%N:i+k; if (j!==i&&B[j]!==undefined&&hyp(pts[j][0]-pts[i][0],pts[j][1]-pts[i][1])<far&&(B[j]>B[i]||(B[j]===B[i]&&j<i))) top=false} if (top) c.push(i)}}
  if (!c.length) c.push(0,N>>1);
  if (closed&&c.length===1) c.push((c[0]+(N>>1))%N), c.sort((a,b)=>a-b);
  const n=[], runs=closed?c.length:c.length-1;
  for (let k=0;k<runs;k++) {
    const a=c[k]; let b=k+1<c.length?c[k+1]:c[0]+N; if (b<=a) b+=N; const run=[]; for (let i=a;i<=b;i++) run.push(P(i));
    const mid=i=>B[(i+N)%N]>50?null:unit(back(i,1)[0]-back(i,-1)[0],back(i,1)[1]-back(i,-1)[1]), ta=mid(a), tb=mid(b);
    for (const s of fitRun(run,ta||wide(run,far),tb?[-tb[0],-tb[1]]:wide(run.slice().reverse(),far),tol)) {const l=n[n.length-1]; if (!l) n.push([s[0][0],s[0][1],s[0][0],s[0][1],s[1][0],s[1][1]]); else {l[4]=s[1][0]; l[5]=s[1][1]} n.push([s[3][0],s[3][1],s[2][0],s[2][1],s[3][0],s[3][1]])}
  }
  if (closed) {const a=n[0], b=n.pop(); a[2]=b[2]; a[3]=b[3]}
  return {closed,n};
}
function wide(run,far) {let d=0,i=1; for (;i<run.length-1&&d<far;i++) d+=hyp(run[i][0]-run[i-1][0],run[i][1]-run[i-1][1]); return unit(run[i][0]-run[0][0],run[i][1]-run[0][1])}

// ---- typed sizes: 25.4, 1in, 3/8", 100/3, (2+1)*10
function parse(text) {
  const t=String(text).toLowerCase().replace(/,/g,'.').match(/\d*\.?\d+|mm|cm|in|"|[-+*/()]|\S/g)||[]; let i=0;
  const atom=()=>{let v; if (t[i]==='('){i++; v=sum(); if (t[i++]!==')') return NaN} else if (t[i]==='-'){i++; return -atom()} else if (t[i]==='+'){i++; return atom()} else v=/^[\d.]+$/.test(t[i]||'')?parseFloat(t[i++]):NaN; return v};
  let unitSeen=1; const prod=()=>{let v=atom(); while (t[i]==='*'||t[i]==='/') {const o=t[i++], b=atom(); v=o==='*'?v*b:v/b} const u={mm:1,cm:10,in:25.4,'"':25.4}[t[i]]; if (u){i++; v*=u} return v};
  const sum=()=>{let v=prod(); while (t[i]==='+'||t[i]==='-') {const o=t[i++], b=prod(); v=o==='+'?v+b:v-b} return v};
  const v=sum(); return i===t.length?v:NaN;
}
return {mul,inv,at,move,about,turn,node,mapPath,line,straight,segs,bez,box,joinBox,flat,ellipse,rect,polygon,star,spline,fit,fitLoose,simplify,nearest,split,insert,fillet,roundAll,reverse,join,trim,area,length,trace,study,blobs,ties,parse,arcTo,unit};
})();
