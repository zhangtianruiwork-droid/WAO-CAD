'use strict';

// The kernel ran in WAO CAD. This viewer only applies saved row-major
// transforms to the exported meshes. Separation is a display offset in Z.
const $ = id => document.getElementById(id);
const zh = /^zh(-cn)?$/i.test(new URL(location.href).searchParams.get('lang') || '');
const tr = (en,cn) => zh ? cn : en;
const canvas = $('model'), ctx = canvas.getContext('2d');
const toggles = [...document.querySelectorAll('.part input')];
if (zh) {
  document.documentElement.lang = 'zh-CN';
  document.title = '轴与衬套装配 · WAO CAD';
  for (const el of document.querySelectorAll('[data-cn]')) el.textContent = el.dataset.cn;
  for (const el of document.querySelectorAll('[data-home]')) el.href = './?lang=zh';
  canvas.setAttribute('aria-label','轴与衬套三维装配');
}
$(zh ? 'chinese' : 'english').setAttribute('aria-current','page');
const deg = Math.PI / 180;
const colors = [[170,199,224],[252,117,39],[106,136,165]];
const project = (x,y,z,cy,sy,cp,sp,cr,sr) => {
  const a = x*cy-y*sy, b = x*sy+y*cy;
  const v = b*sp + z*cp;
  return [a*cr+v*sr, a*sr-v*cr, z*sp-b*cp];
};
let data, drag, frame, timer, yaw=70, pitch=34;
function redraw() {
  if (!frame) frame = requestAnimationFrame(draw);
}

function draw() {
  frame=0;
  if (!data || canvas.clientWidth < 2) return;
  const ratio = drag ? 1 : Math.min(2,Math.max(1.5,devicePixelRatio || 1));
  const w = Math.round(canvas.clientWidth*ratio), h = Math.round(canvas.clientHeight*ratio);
  if (canvas.width !== w || canvas.height !== h) {canvas.width=w; canvas.height=h;}
  const explode = Number($('explosion').value)/100;
  const poses = data.frames[Number($('sample').value)].poses;
  const roll = (w/h<1.14 ? 32 : 69)*deg;
  const basis = [Math.cos(yaw*deg),Math.sin(yaw*deg),Math.cos(pitch*deg),Math.sin(pitch*deg),
    Math.cos(roll),Math.sin(roll)];
  let l=Infinity, r=-Infinity, top=Infinity, bottom=-Infinity;
  const projected = data.parts.map(({points},k) => {
    const m=poses[k], result=new Float32Array(points.length);
    for (let i=0;i<points.length;i+=3) {
      const x=points[i], y=points[i+1], z=points[i+2];
      const [u,v,d]=project(m[0]*x+m[1]*y+m[2]*z+m[3],m[4]*x+m[5]*y+m[6]*z+m[7],
        m[8]*x+m[9]*y+m[10]*z+m[11]+explode*[0,104,210][k],...basis);
      result[i]=u; result[i+1]=v; result[i+2]=d;
      // Keep the camera frame stable when components are hidden.
      l=Math.min(l,u); r=Math.max(r,u); top=Math.min(top,v); bottom=Math.max(bottom,v);
    }
    return result;
  });
  const scale=Math.min(.87*w/(r-l),.73*h/(bottom-top));
  const ox=w*.5-(l+r)*scale/2, oy=h*.512-(top+bottom)*scale/2;
  const buffer=ctx.createImageData(w,h), pixels=buffer.data;
  const depth=new Float32Array(w*h).fill(-Infinity);
  for (const [k,p] of projected.entries()) {
    if (!toggles[k].checked) continue;
    const triangles=data.parts[k].triangles, color=colors[k];
    for (let j=0;j<p.length;j+=3) {
      p[j]=ox+p[j]*scale; p[j+1]=oy+p[j+1]*scale; p[j+2]*=scale;
    }
    // Orthographic z-buffer. Lighting is illustrative and never used for measurements.
    for (let j=0;j<triangles.length;j+=3) {
      const a=triangles[j]*3,b=triangles[j+1]*3,c=triangles[j+2]*3;
      const x=p[b]-p[a], y=p[b+1]-p[a+1], u=p[c]-p[a],v=p[c+1]-p[a+1];
      const det=x*v-y*u;
      if (Math.abs(det)<1e-6) continue;
      const dz=p[b+2]-p[a+2],ez=p[c+2]-p[a+2];
      let nx=y*ez-dz*v,ny=dz*u-x*ez;
      const inv=Math.sign(det)/Math.hypot(nx,ny,det);
      nx*=inv; ny*=inv;
      const nz=det*inv;
      const lit=.41+.67*Math.max(0,-.49*nx-.66*ny+.59*nz)+.16*Math.max(0,.76*nx+.34*ny);
      const spec=96*Math.pow(Math.max(0,.43*nx-.52*ny+.73*nz),18)+49*Math.pow(1-nz,3);
      const red=lit*color[0]+spec, green=lit*color[1]+spec, blue=lit*color[2]+spec;
      const x0=Math.max(0,Math.floor(Math.min(p[a],p[b],p[c])));
      const x1=Math.min(w-1,Math.ceil(Math.max(p[a],p[b],p[c])));
      const y0=Math.max(0,Math.floor(Math.min(p[a+1],p[b+1],p[c+1])));
      const y1=Math.min(h-1,Math.ceil(Math.max(p[a+1],p[b+1],p[c+1])));
      for (let py=y0;py<=y1;py++) {
        const dy=py+.5-p[a+1];
        for (let px=x0;px<=x1;px++) {
          const dx=px+.5-p[a], m=(dx*v-dy*u)/det, n=(dy*x-dx*y)/det;
          if (m< -1e-6 || n< -1e-6 || m+n>1.000001) continue;
          const i=py*w+px, z=p[a+2]+m*dz+n*ez;
          if (z<=depth[i]) continue;
          depth[i]=z;
          pixels[4*i]=red; pixels[4*i+1]=green; pixels[4*i+2]=blue; pixels[4*i+3]=255;
        }
      }
    }
  }
  ctx.putImageData(buffer,0,0);
}

function update() {
  const gap=Number($('explosion').value), ix=Number($('sample').value);
  $('percent').value=gap+'%';
  $('angle').value=(data ? data.frames[ix].degrees : ix*45)+'°';
  $('toggle').textContent=gap ? tr('Assemble','合拢') : tr('Explode','分解');
  $('viewLabel').textContent=gap ? tr('Exploded view','分解视图') : tr('Assembled','装配视图');
  if (data) {
    const pose=data.frames[ix];
    $('check').textContent=tr('Pose ','位姿 ')+(ix+1)+' / '+data.frames.length+'   ·   '+
      pose.tested+tr(' pairs, ',' 对组件，')+pose.collisions.length+tr(' collisions',' 处干涉');
  }
  for (const box of toggles) box.disabled=box.checked && toggles.filter(t=>t.checked).length===1;
  redraw();
}
function stop() {
  clearInterval(timer); timer=null;
  $('play').textContent=tr('Play samples ▶','播放采样 ▶');
}
$('play').onclick=()=>{
  if (timer) return stop();
  if (!data) return;
  if (+$('sample').value===8) $('sample').value=0;
  update();
  $('play').textContent=tr('Pause Ⅱ','暂停 Ⅱ');
  timer=setInterval(()=>{
    $('sample').value=Number($('sample').value)+1; update();
    if (+$('sample').value===8) stop();
  },650);
};
$('toggle').onclick=()=>{ $('explosion').value=+$('explosion').value ? 0 : 100; update(); };
$('explosion').oninput=update;
$('sample').oninput=()=>{stop(); update();};
for (const box of toggles) box.onchange=update;
$('reset').onclick=()=>{
  stop(); yaw=70; pitch=34;
  $('explosion').value=100; $('sample').value=0;
  toggles.forEach(t=>t.checked=true); update();
};
function orbit(x,y) {
  yaw+=x; pitch=Math.min(89,Math.max(-89,pitch+y)); redraw();
}
canvas.onpointerdown=e=>{
  canvas.setPointerCapture(e.pointerId); drag=[e.clientX,e.clientY,e.pointerId];
};
canvas.onpointermove=e=>{
  if (drag && e.pointerId===drag[2]) {
    orbit((e.clientX-drag[0])*.5,(e.clientY-drag[1])*.45);
    drag=[e.clientX,e.clientY,e.pointerId];
  }
};
canvas.onlostpointercapture=()=>{drag=null; redraw();};
canvas.onkeydown=e=>{
  const step={ArrowUp:[0,8],ArrowDown:[0,-8],ArrowLeft:[-8,0],ArrowRight:[8,0]}[e.key];
  if (step) {e.preventDefault(); orbit(...step);}
};
new ResizeObserver(redraw).observe(canvas);
fetch('./assets/ax3/scene.json').then(response=>{
  if (!response.ok) throw new Error('Missing scene');
  return response.json();
}).then(scene=>{
  if (!ctx || scene.parts.length!==3 || scene.frames.length!==9) throw new Error('Incomplete assembly');
  data=scene; document.body.classList.add("live"); update(); $('loading').hidden=true;
}).catch(()=>{
  $('loading').textContent=tr('Viewer unavailable. Download STEP to inspect the assembly.',
    '未能加载模型，请下载 STEP 查看装配。');
});
