'use strict';
// The cutter's photos, straightened to bed mm with its own calibration. The PC's page and the phone's both use this.
function blank4(width,height){return Object.assign(document.createElement('canvas'),{width,height})}
async function pixels(blob){const b=await createImageBitmap(blob), c=blank4(b.width,b.height), g=c.getContext('2d',{willReadFrequently:true}); g.drawImage(b,0,0); return {w:b.width,h:b.height,d:g.getImageData(0,0,b.width,b.height).data}}
function toPhoto(c,u,v){                             // straightened pixel -> raw photo pixel, as in tools/metalfab_overlay.py
  const d=c.h31*u+c.h32*v+c.h33, x=((c.h11*u+c.h12*v+c.h13)/d-c.cx)/c.fx, y=((c.h21*u+c.h22*v+c.h23)/d-c.cy)/c.fy, r=x*x+y*y, k=(1+r*(c.k1+r*(c.k2+r*c.k3)))/(1+r*(c.k4+r*(c.k5+r*c.k6)));
  return [(x*k+2*c.p1*x*y+c.p2*(r+2*x*x))*c.fx+c.cx,(y*k+c.p1*(r+2*y*y)+2*c.p2*x*y)*c.fy+c.cy];
}
function straighten(imgs,c,step=1){                  // several photos of the same thing under different lights become one: glare in one is filled from the others
  if(imgs.some(p=>p.w!==c.image_width||p.h!==c.image_height)) throw Error('the photo isn\'t the size the calibration was made for'); const w=Math.floor(c.work_w/step), h=Math.floor(c.work_h/step), out=new ImageData(w,h), o=out.data, W=imgs[0].w, H=imgs[0].h;
  for(let j=0;j<h;j++) for(let i=0;i<w;i++){const [x,y]=toPhoto(c,i*step,j*step), q=4*(j*w+i); o[q+3]=255; if(!(x>=0&&x<W-1&&y>=0&&y<H-1)) continue; const a=x|0, b=y|0, fx=x-a, fy=y-b, p=4*(b*W+a), A=(1-fx)*(1-fy), B=fx*(1-fy), C=(1-fx)*fy, D=fx*fy; let sum=0, s0=0, s1=0, s2=0;
    for(const {d} of imgs){const v=k=>A*d[p+k]+B*d[p+4+k]+C*d[p+4*W+k]+D*d[p+4*W+4+k], r=v(0), g=v(1), e=v(2), t=imgs.length>1?Math.max(.02,(255-Math.max(r,g,e))/255):1; sum+=t; s0+=t*r; s1+=t*g; s2+=t*e} o[q]=s0/sum; o[q+1]=s1/sum; o[q+2]=s2/sum}
  const v=blank4(w,h); v.getContext('2d').putImageData(out,0,0); return v;
}
// The marks on both bed pictures, always the same size on screen: a yellow plus where the height sensor was calibrated, a red dot in a white ring where the laser is
const HIDEHEAD=['cutting','cancelling','reconnecting'];     // the position isn't read during a cut
function bedMarks(ctx,px,{cal,head}){
  ctx.save(); ctx.setLineDash([]); ctx.globalAlpha=1;
  if(cal){const [x,y]=cal, r=11*px; for(const [w,c] of [[5,'#000'],[2.5,'#ffe600']]){ctx.strokeStyle=c; ctx.lineWidth=w*px; ctx.beginPath(); ctx.moveTo(x-r,y); ctx.lineTo(x+r,y); ctx.moveTo(x,y-r); ctx.lineTo(x,y+r); ctx.stroke()}}
  if(head){const [x,y]=head, ring=(r,w,c)=>{ctx.strokeStyle=c; ctx.lineWidth=w*px; ctx.beginPath(); ctx.arc(x,y,r*px,0,7); ctx.stroke()}; ring(9,5,'#000'); ring(9,2.5,'#fff'); ctx.fillStyle='#ff2d2d'; ctx.beginPath(); ctx.arc(x,y,3.5*px,0,7); ctx.fill()}
  ctx.restore();
}
