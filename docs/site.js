'use strict';

// The only geometry source is the pair of triangulated STEP exports shipped with this page.
const get = id => document.getElementById(id);
const canvas = get('part-view');
const lang = new URL(location.href).searchParams.get('lang');
let zh = /^zh(?:-cn)?$/i.test(lang ?? '');
let showPrompt = false;
let meshes, failed = false, mode = 'section', selected = 1;
const labels = [...document.querySelectorAll('[data-zh]')].map(el => [el, el.textContent]);
const descriptions = [...document.querySelectorAll('[data-label]')].map(el => [el, el.getAttribute('aria-label')]);
const text = (en, cn) => zh ? cn : en;
const decimal = new Intl.NumberFormat('en-US', {minimumFractionDigits:2, maximumFractionDigits:2});
const alts = [...document.querySelectorAll('[data-alt]')].map(el => [el, el.alt]);
const header = document.title;
let yaw = 27, pitch = 31, dragging, frame, copyTimer;

function translate() {
  document.documentElement.lang = text('en', 'zh-CN');
  document.title = text(header, 'WAO CAD — 面向工程师与 AI 智能体的本地优先参数化 3D CAD');
  for (const [el, en] of labels) el.textContent = text(en, el.dataset.zh);
  for (const [el, en] of descriptions) {
    el.title = text(en, el.dataset.label);
    el.setAttribute('aria-label', el.title);
  }
  for (const [el, en] of alts) el.alt = text(en, el.dataset.alt);
  get('english').setAttribute('aria-current',String(!zh));
  get('chinese').setAttribute('aria-current',String(zh));
  document.querySelector('.parallel').lang = text('zh-CN','en');
  for (const el of document.querySelectorAll('[data-doc="agents"]')) {
    el.href = 'https://github.com/zhangtianruiwork-droid/WAO-CAD/blob/main/docs/'+text('agents.md', 'agents.zh-CN.md');
  }
  document.querySelector('.readme').href = 'https://github.com/zhangtianruiwork-droid/WAO-CAD/blob/main/' + text('README.md', 'README.zh-CN.md');
  get('watch-demo').href = text('./watch.html?lang=en', './watch.html?lang=zh');
  get('copy-result').textContent = '';
  for (const el of document.querySelectorAll('[data-assembly]')) el.href = text('./assembly.html','./assembly.html?lang=zh');
  if (failed) showFailure();
  showPulley();
  refresh();
}
function showFailure() {
  failed = true;
  get('notice').textContent = text('Could not load the 3D sample. Reload this page to retry.', '三维样件未加载，请刷新页面重试。');
}
for (const language of ['english','chinese']) {
  get(language).addEventListener('click', event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    zh = language === 'chinese';
    translate();
    const loc = new URL(location.href);
    loc.searchParams.set('lang', zh ? 'zh' : 'en');
    history.replaceState(null, '', loc);
  });
}
for (const target of ['prompt','config']) {
  get('show-'+target).onclick = () => {
    showPrompt = target === 'prompt';
    get('show-prompt').setAttribute('aria-pressed',String(showPrompt));
    get('show-config').setAttribute('aria-pressed',String(!showPrompt));
    get('example').hidden = showPrompt;
    get('prompt').hidden = !showPrompt;
    get('copy-result').textContent = '';
  };
}
get('copy-config').onclick = async () => {
  clearTimeout(copyTimer);
  const source = get(showPrompt ? 'prompt' : 'config');
  try {
    await navigator.clipboard.writeText(source.textContent);
    get('copy-result').textContent = showPrompt ? text('Prompt copied.', '已复制指令。') : text('Copied. Update the path before use.', '已复制，请替换程序路径。');
  } catch {
    const range = document.createRange();
    range.selectNodeContents(source);
    window.getSelection().removeAllRanges();
    window.getSelection().addRange(range);
    get('copy-result').textContent = text('Text selected. Copy with Ctrl+C or ⌘C.', '已选中，请按 Ctrl+C 或 ⌘C 复制。');
  }
  copyTimer = setTimeout(() => { get('copy-result').textContent = ''; }, 3600);
};

// Orthographic projection, per-pixel depth testing and a section hatch. The mesh
// contains the real cut faces at y = 0. Geometry never interpolates between edits.
function draw() {
  frame = 0;
  if (!meshes || !canvas.clientWidth) return;
  const sample = meshes[selected], vertices = sample[mode];
  const resolution = dragging ? 1 : Math.min(2.5, Math.max(1.75, window.devicePixelRatio || 1));
  const w = Math.round(canvas.clientWidth * resolution);
  const h = Math.round(canvas.clientHeight * resolution);
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  const context = canvas.getContext('2d');
  const buffer = context.createImageData(w,h), pixels = buffer.data;
  const depth = new Float32Array(w*h).fill(-Infinity);
  const surfaces = new Uint8Array(w*h);
  const rad = Math.PI/180, c = Math.cos(yaw*rad), s = Math.sin(yaw*rad);
  const t = Math.cos(pitch*rad), q = Math.sin(pitch*rad);
  const project = (x,y,z) => {
    const a = c*x + s*y, b = c*y - s*x;
    return [a, b*q + z*t, -b*t + z*q];
  };
  let left = Infinity, right = -Infinity, low = Infinity, high = -Infinity;
  const points = [];
  for (let i=0; i<vertices.length; i+=3) {
    const p = project(vertices[i],vertices[i+1],vertices[i+2]);
    left = Math.min(left,p[0]); right = Math.max(right,p[0]);
    low = Math.min(low,p[1]); high = Math.max(high,p[1]);
    points.push(p);
  }
  const scale = Math.min(.88*w/(right-left), .72*h/(high-low), w/76);
  const screen = pt => [w*.5+(pt[0]-(left+right)*.5)*scale,
    h*.496-(pt[1]-(low+high)*.5)*scale, pt[2]*scale];
  for (let i=0; i<points.length; ++i) points[i] = screen(points[i]);
  for (let i=0; i<points.length; i+=3) {
    const a = points[i], b = points[i+1], d = points[i+2];
    const x=b[0]-a[0], y=b[1]-a[1], u=d[0]-a[0], v=d[1]-a[1];
    const det=x*v-y*u;
    if (Math.abs(det)<1e-6) continue;
    const dz=b[2]-a[2], ez=d[2]-a[2];
    const nx=y*ez-dz*v, ny=dz*u-x*ez, norm=Math.hypot(nx,ny,det);
    const light = Math.max(0,(-nx*.5-ny*.75+det*.45)*Math.sign(det)/norm);
    const hlt = Math.pow(Math.max(0,(nx*.35-ny*.34+det*.87)*Math.sign(det)/norm),9);
    const j=3*i;
    const cut = mode==='section' && vertices[j+1]===0 && vertices[j+4]===0 && vertices[j+7]===0;
    const horizontal = vertices[j+2]===vertices[j+5] && vertices[j+2]===vertices[j+8];
    const hole = !horizontal && !cut && [0,3,6].every(k => Math.hypot(vertices[j+k]+24,vertices[j+k+1])<3.001);
    const kind = cut ? 1 : horizontal ? 2 : hole ? 3 : 4;
    const reflect = light*92 + hlt*54 + 81;
    const x0 = Math.max(0,Math.floor(Math.min(a[0],b[0],d[0])));
    const x1 = Math.min(w-1,Math.ceil(Math.max(a[0],b[0],d[0])));
    const y0 = Math.max(0,Math.floor(Math.min(a[1],b[1],d[1])));
    const y1 = Math.min(h-1,Math.ceil(Math.max(a[1],b[1],d[1])));
    for (let iy=y0; iy<=y1; ++iy) {
      const ry=iy+.5-a[1];
      for(let ix=x0; ix<=x1; ++ix) {
        const rx=ix+.5-a[0], m=(rx*v-ry*u)/det, n=(ry*x-rx*y)/det;
        if (m< -1e-7 || n< -1e-7 || m+n>1.0000001) continue;
        const index=iy*w+ix, z=a[2]+m*dz+n*ez;
        if (z<=depth[index]) continue;
        depth[index]=z;
        surfaces[index]=kind;
        const at=index*4, gradient=(.68-ix/w)*31 + (.5-iy/h)*20;
        if (cut) {
          const hatch = ((ix+iy)/resolution)%9 < 1.2;
          pixels[at]=hatch ? 165 : 251+gradient*.23;
          pixels[at+1]=hatch ? 59 : 117+gradient;
          pixels[at+2]=hatch ? 25 : 57+gradient*.54;
        } else {
          const shine = Math.exp(-((ix/w+iy/h*.32-.51)**2)/.03);
          const luma = horizontal ? 173+gradient+40*shine : (reflect+gradient*.45)*(hole ? .52 : 1);
          pixels[at]=luma-15;
          pixels[at+1]=luma+3;
          pixels[at+2]=luma+19;
        }
        pixels[at+3]=255;
      }
    }
  }
  // Trace only silhouettes and boundaries between physical surfaces.
  for (let i=w; i<depth.length-w; ++i) {
    const k=surfaces[i];
    if (!k || k===surfaces[i-1] && k===surfaces[i-w] && k===surfaces[i+1] && k===surfaces[i+w]) continue;
    const at=i*4, highlight=k===1||k===2;
    pixels[at]=highlight?246:40;
    pixels[at+1]=highlight?(k===1?188:250):62;
    pixels[at+2]=highlight?(k===1?156:255):77;
  }
  context.putImageData(buffer,0,0);
  if (mode==='section' && c>.55 && Math.abs(pitch)<53) {
    const [px,py] = screen(project(-24,0,selected?15:12));
    context.save();
    context.scale(resolution,resolution);
    const x=px/resolution, y=py/resolution;
    const top=Math.max(17,Math.min(y-30,canvas.clientHeight*.2));
    const end=Math.max(24,x-35);
    context.lineWidth=1.15;
    context.strokeStyle='#eaf4ff';
    context.beginPath();
    context.moveTo(x,y);
    context.lineTo(end,top);
    context.lineTo(end-14,top);
    context.stroke();
    context.beginPath();
    context.arc(x,y,3.2,0,2*Math.PI);
    context.fillStyle='#0c1928';
    context.fill(); context.stroke();
    context.font='600 '+(canvas.clientWidth>460?13:11)+'px Consolas, monospace';
    const callout = selected ? text('2 mm wall','留底 2 mm') : text('Through','贯穿');
    const span = context.measureText(callout).width;
    const tx=Math.max(7,end-18-span);
    context.fillRect(tx-4,top-10,span+8,20);
    context.fillStyle='#fff';
    context.textBaseline='middle';
    context.fillText(callout,tx,top);
    context.restore();
  }
}
function schedule() { if (!frame) frame = requestAnimationFrame(draw); }
function refresh() {
  for (const id of ['section','whole']) get(id).setAttribute('aria-pressed', String(mode===id));
  get('before').setAttribute('aria-pressed', String(!selected));
  get('after').setAttribute('aria-pressed', String(!!selected));
  if (!meshes) return;
  const m=meshes[selected];
  get('bore').textContent = m.thickness>m.cut ? text('Blind','盲孔') : text('Through','通孔');
  get('volume').textContent = decimal.format(m.volume);
  get('faces').textContent = m.faces;
  get('cap').textContent = Math.max(0,m.thickness-m.cut)+' mm';
  schedule();
}
for (const id of ['section','whole']) get(id).onclick = () => { mode=id; refresh(); };
get('before').onclick = () => { selected=0; refresh(); };
get('after').onclick = () => { selected=1; refresh(); };
const home = () => { yaw=27; pitch=31; schedule(); };
get('reset-view').onclick = home;
function orbit(x,y) {
  yaw=(yaw+x)%360;
  pitch=Math.max(-82,Math.min(82,pitch+y));
  schedule();
}
canvas.onpointerdown = e => {
  if (!e.isPrimary || e.button!==0) return;
  dragging={x:e.clientX,y:e.clientY,id:e.pointerId};
  canvas.setPointerCapture(e.pointerId);
};
canvas.onpointermove = e => {
  if (e.pointerId!==dragging?.id) return;
  orbit((e.clientX-dragging.x)*.6,(e.clientY-dragging.y)*.5);
  dragging.x=e.clientX;
  dragging.y=e.clientY;
};
canvas.onlostpointercapture = () => { dragging=null; schedule(); };
canvas.onkeydown = e => {
  const movements={ArrowRight:[10,0],ArrowLeft:[-10,0],ArrowUp:[0,8],ArrowDown:[0,-8]};
  if (Object.hasOwn(movements,e.key)) orbit(...movements[e.key]);
  else if (e.key==='Home') home();
  else return;
  e.preventDefault();
};

// A frozen copy of examples/pulley.json keeps this GitHub Pages demo self-contained.
// The only edited geometric input is features[1].pattern.count. The two labels
// on the downloaded eight-hole variant also reflect its count.
const pulley = {
  "name": "单槽带轮 · 键槽与六孔腹板",
  "features": [
    {"op":"add","shape":"revolve","name":"轮毂、腹板与单槽轮缘","x":0,"y":0,"z":0,"points":[[10,0],[28,0],[28,4],[56,4],[56,0],[62,0],[64,2],[64,5],[57,9],[57,13],[64,17],[64,20],[62,22],[56,22],[56,18],[28,18],[28,25],[26,27],[10,27]]},
    {"op":"cut","shape":"cylinder","name":"腹板减重孔 · 六等分","diameter":17,"h":30,"x":42,"y":0,"z":-1,"pattern":{"type":"polar","count":6,"cx":0,"cy":0}},
    {"op":"cut","shape":"box","name":"键槽 · 宽 6","w":6,"d":6,"h":30,"x":0,"y":10,"z":-1},
    {"op":"cut","shape":"cylinder","name":"轮毂端面盲孔 · 三等分","diameter":5,"h":12,"x":19,"y":0,"z":16,"pattern":{"type":"polar","count":3,"cx":0,"cy":0}}
  ]
};
const measuredVolumes = {6:184162.910872, 8:177807.468934}; // docs/validation/wao-7.0.1.json
const mm3 = new Intl.NumberFormat('en-US', {minimumFractionDigits:3,maximumFractionDigits:3});
let holeCount = 6;

function point(radius, degrees) {
  const angle = degrees * Math.PI / 180;
  return [radius * Math.cos(angle), -radius * Math.sin(angle)];
}

function plotHoles(id, feature, symbol) {
  const layer = get(id);
  layer.replaceChildren();
  const count = feature.pattern.count;
  for (let i = 0; i < count; ++i) {
    const [x,y] = point(feature.x, 360 * i / count);
    const hole = document.createElementNS('http://www.w3.org/2000/svg', symbol ? 'use' : 'circle');
    hole.setAttribute('transform', `translate(${x} ${y})`);
    if (symbol) hole.setAttribute('href', symbol);
    else hole.setAttribute('r',feature.diameter/2);
    layer.append(hole);
  }
}

function showPulley() {
  const six = holeCount === 6;
  const design = structuredClone(pulley);
  const cut = design.features[1];
  if (!six) {
    cut.pattern.count = 8;
    design.name = '单槽带轮 · 键槽与八孔腹板';
    cut.name = '腹板减重孔 · 八等分';
  }
  plotHoles('web-holes', cut, '#web-hole');
  plotHoles('other-holes', {...cut, pattern:{count:six ? 8 : 6}});
  const angle = 360 / holeCount;
  const radial = r => point(r,angle).join(' ');
  get('spacing-arc').setAttribute('d', `M53 0H74M71 0A71 71 0 0 0 ${radial(71)}M${radial(53)}L${radial(74)}`);
  const [x,y] = point(80,angle/2);
  get('spacing-angle').setAttribute('x',x);
  get('spacing-angle').setAttribute('y',y + 2);
  get('spacing-angle').textContent = angle+'°';
  get('six').setAttribute('aria-pressed',String(six));
  get('eight').setAttribute('aria-pressed',String(!six));
  get('revision').textContent = six ? 'P0001' : 'P0002';
  get('hole-info').textContent = text(`${holeCount} holes, ${angle} degrees apart.`,`${holeCount} 孔，间距 ${angle}°。`);
  get('current-volume').textContent = mm3.format(measuredVolumes[holeCount]);
  get('volume-change').textContent = mm3.format(measuredVolumes[holeCount] - measuredVolumes[6]).replace('-', '−');
  get('pattern-summary').textContent = `${holeCount} × Ø${cut.diameter}`;
  get('tree-count').textContent = holeCount;
  const download = get('get-design');
  if (download.href.startsWith('blob:')) URL.revokeObjectURL(download.href);
  download.href = URL.createObjectURL(new Blob([JSON.stringify(design,null,2)+'\n'], {type:'application/json'}));
  download.download = get('design-file').textContent = `pulley-${holeCount}.json`;
}

get('six').onclick = () => { holeCount = 6; showPulley(); };
get('eight').onclick = () => { holeCount = 8; showPulley(); };
get('overlay').onchange = e => {
  get('other-holes').setAttribute('visibility',e.target.checked ? 'visible' : 'hidden');
};
plotHoles('hub-holes', pulley.features[3], '#hub-hole');

translate();
new ResizeObserver(schedule).observe(canvas);
fetch('./assets/wave.json').then(res => {
  if (!res.ok) throw new Error('Missing meshes');
  return res.json();
}).then(rows => {
  meshes=rows;
  get('notice').hidden=true;
  refresh();
}).catch(showFailure);
