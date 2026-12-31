import {T} from './vendor.js'
import {Field} from './field.js'
const $=id=>document.getElementById(id)
const pick=new URLSearchParams(location.search)
const key={id:pick.get('id'),revision:pick.get('revision'),job:pick.get('job')}
const fmt=(n,d=2)=>Number(n).toLocaleString('zh-CN',{maximumFractionDigits:d})
const xyz=a=>a.map(n=>fmt(n,2)).join(' / ')
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x))
const stamp=sec=>[Math.floor(sec/3600),Math.floor(sec/60)%60,Math.floor(sec)%60].map(v=>String(v).padStart(2,'0')).join(':')
function metrics(name,pairs){
 const root=$(name)
 for(const [label,v] of pairs){
  const item=document.createElement('div'),key=document.createElement('span'),value=document.createElement('b')
  item.className='metric';key.textContent=label;value.textContent=v;item.append(key,value);root.append(item)
 }
}
async function api(op){
 const res=await fetch('/api/'+op,{method:'POST',headers:{'Content-Type':'application/json','X-WAO':'workbench','X-WAO-Language':document.documentElement?.lang||'zh'},body:JSON.stringify(key)})
 const v=await res.json()
 if(!v.ok)throw Error(v.message||'未通过归档核验')
 return v
}
const csvEscape=encodeURIComponent
const file=name=>'/study/'+[key.id,key.revision,key.job,name].map(csvEscape).join('/')
async function read(name){
 const r=await fetch(file(name),{cache:'no-store'})
 if(!r.ok)throw Error('读取失败 '+name)
 return r.text()
}
function sample(trace,t){
 let i=0,hi=trace.length-1
 while(i<hi){const mid=(i+hi)>>1;if(trace[mid][11]<t)i=mid+1;else hi=mid}
 const r=trace[i],a=trace[Math.max(0,i-1)].slice(2,5),b=r.slice(2,5)
 const [length,dt,end,v,acc,ta]=r.slice(9)
 const sec=clamp(t-end+dt,0,dt),remaining=dt-sec
 const dist=sec<ta?.5*acc*sec*sec:remaining<ta?length-.5*acc*remaining*remaining:v*(sec-.5*ta)
 const ratio=length>0?clamp(dist/length,0,1):1
 const position=b.map((val,j)=>a[j]+(val-a[j])*ratio)
 return {position,i,r,v:Math.min(v,sec*acc,remaining*acc),from:a}
}
// Reflect each accepted horizontal feed or vertical plunge on the archived lattice.
function raster(data){
 const {stock,tool,summary,trace}=data,[nx,ny]=summary.grid,[dx,dy]=summary.sample_mm
 const values=new Float64Array(nx*ny).fill(stock[5]),radius=tool.diameter/2
 let prev=-1,total=0,lastTime=-1
 const cut=(a,b,k)=>{
  if(k!==1&&k!==2)return
  const iy=Math.max(0,Math.floor((b[1]-radius-stock[1])/dy)),ny1=Math.min(ny-1,Math.floor((b[1]+radius-stock[1])/dy))
  const low=Math.min(a[0],b[0]),high=Math.max(a[0],b[0])
  const ix=Math.max(0,Math.floor((low-radius-stock[0])/dx)),nx1=Math.min(nx-1,Math.floor((high+radius-stock[0])/dx))
  for(let y=iy;y<=ny1;y++){
   const y2=(stock[1]+(y+.5)*dy-b[1])**2
   for(let x=ix;x<=nx1;x++){
    const h=x+y*nx,px=stock[0]+(x+.5)*dx
    if(y2+(px-clamp(px,low,high))**2<=radius**2&&values[h]>b[2]){
     total+=(values[h]-b[2])*dx*dy;values[h]=b[2]
    }
   }
  }
 }
 return {values,update(p,t){
  if(t<lastTime){prev=-1;total=0;values.fill(stock[5])}
  for(let n=Math.max(1,prev);n<p.i;n++)cut(trace[n-1].slice(2,5),trace[n].slice(2,5),trace[n][1])
  cut(p.from,p.position,p.r[1]);prev=p.i;lastTime=t
  return total
 }}
}
function viewport(data,grid){
 const {summary:s,stock:b,trace,boxes,offset,limits,tool}=data,m=s.machine,[nx,ny]=s.grid,[dx,dy]=s.sample_mm
 const view=new Field($('viewport')),group=view.group
 const outline=(box,col,solid=false)=>{
  const [x,y,z,X,Y,Z]=box
  const geom=new T.BoxGeometry(X-x,Y-y,Z-z)
  const object=solid?new T.Mesh(geom,new T.MeshStandardMaterial({color:col,roughness:.7,transparent:true,opacity:.8})):
   new T.LineSegments(new T.EdgesGeometry(geom),new T.LineBasicMaterial({color:col,transparent:true,opacity:.68}))
  object.position.set((x+X)/2,(y+Y)/2,(z+Z)/2);group.add(object)
  return object
 }
 const travel=limits.map((v,i)=>v-offset[i%3])
 const soft=outline(travel,0xac5e53);soft.visible=false
 outline(b,0x6c91b3)
 for(const box of boxes){outline(box,0xed7543,true);outline(box,0x9b4517)}
 const mesh=new T.InstancedMesh(new T.BoxGeometry(dx,dy,1),new T.MeshStandardMaterial({roughness:.88}),nx*ny)
 mesh.frustumCulled=false;group.add(mesh)
 const matrix=new T.Matrix4(),tint=new T.Color(),last=new Float64Array(nx*ny).fill(NaN)
 const updateMap=()=>{
  const target=$('target').checked
  const heights=target?data.target_heights:grid.values
  for(let j=0;j<heights.length;j++){
   const h=Math.max(0,(heights[j]??b[2])-b[2])
   if(last[j]===h)continue
   last[j]=h
   const x=b[0]+(j%nx+.5)*dx,y=b[1]+(Math.floor(j/nx)+.5)*dy
   matrix.makeScale(h>0?1:0,h>0?1:0,h).setPosition(x,y,b[2]+h*.5)
   mesh.setMatrixAt(j,matrix)
   const ratio=h/(b[5]-b[2])
   tint.setRGB(.15+ratio*.22,.32+ratio*.20,.44+ratio*.27)
   mesh.setColorAt(j,tint)
  }
  mesh.instanceMatrix.needsUpdate=true;mesh.instanceColor.needsUpdate=true
 }
 const cutter=new T.Group()
 group.add(cutter)
 const cylinder=(diameter,start,end,color)=>{
  if(end<=start)return
  const object=new T.Mesh(new T.CylinderGeometry(diameter*.5,diameter*.5,end-start,48),new T.MeshStandardMaterial({color,roughness:.34,metalness:.28}))
  object.rotation.x=Math.PI/2;object.position.z=(start+end)/2;cutter.add(object)
 }
 cylinder(tool.diameter,0,m.flute,0xe7a534)
 cylinder(m.shank,m.flute,tool.stickout,0x8296ad)
 cylinder(tool.holder,tool.stickout,tool.stickout+tool.holder,0x263d59)
 const path=new T.Line(new T.BufferGeometry().setFromPoints(trace.map(r=>new T.Vector3(...r.slice(2,5)))),new T.LineBasicMaterial({color:0x00817a,transparent:true,opacity:.42}))
 group.add(path);path.visible=false
 const scale=()=>view.bounds(soft.visible?travel:[...b.slice(0,5),trace[0][4]+tool.stickout+tool.holder])
 $('iso').onclick=()=>view.fit()
 $('top').onclick=()=>view.fit(true)
 $('lines').onchange=()=>{path.visible=$('lines').checked;view.draw()}
 $('target').onchange=()=>{last.fill(NaN);updateMap();view.draw()}
 $('travel').onchange=()=>{soft.visible=$('travel').checked;scale();view.fit()}
 scale();view.fit()
 return p=>{updateMap();cutter.position.set(...p.position);path.geometry.setDrawRange(0,p.i+1);view.draw()}
}
function fallback(data,grid){
 $('buttons').hidden=true
 const c=document.createElement('canvas'),host=$('viewport')
 host.replaceChildren(c)
 const ctx=c.getContext('2d'),[nx,ny]=data.summary.grid,b=data.stock
 return p=>{
  const w=c.width=host.clientWidth,h=c.height=host.clientHeight
  const q=Math.min(.84*w/(b[3]-b[0]),.8*h/(b[4]-b[1]))
  ctx.fillStyle='#41536d';ctx.fillText('无 WebGL · 俯视回放',18,18)
  ctx.translate(w/2,h/2);ctx.scale(q,-q);ctx.translate(-(b[3]+b[0])/2,-(b[4]+b[1])/2)
  const [dx,dy]=data.summary.sample_mm
  for(let i=0;i<grid.values.length;i++){
   const v=(grid.values[i]-b[2])/(b[5]-b[2])
   ctx.fillStyle='hsl(210 43% '+(91-45*v)+'%)'
   ctx.fillRect(b[0]+i%nx*dx,b[1]+Math.floor(i/nx)*dy,dx+.1,dy+.1)
  }
  ctx.fillStyle='#c36624'
  for(const [x,y,z,X,Y] of data.boxes)ctx.fillRect(x,y,X-x,Y-y)
  ctx.fillStyle='#f4be33';ctx.beginPath();ctx.arc(p.position[0],p.position[1],data.tool.diameter/2,0,Math.PI*2);ctx.fill()
 }
}
async function start(){
 if(!key.id||!key.revision||!key.job)throw Error('请从后处理页打开一条已验证的机床记录。')
 const verified=await api('eng_verify'),record=await api('eng_inspect')
 if(!verified.parent_match||!record.summary.replay||record.mode!=='post')throw Error('请先生成 7.0 后处理记录。')
 const [raw,nc]=await Promise.all([read('replay.json'),read('program.nc')])
 const data=JSON.parse(raw),lines=nc.split('\n'),s=data.summary,trace=data.trace,tool=data.tool
 if(s.blocks!==trace.length||trace.length!==record.summary.moves)throw Error('归档刀位记录数量不一致')
 $('status').textContent='已核验本机归档和来源　/　仅用于审阅，不连接机床。橙色表示夹具，金色表示刃部，深蓝为刀柄。'
 $('back').href='quality.html?'+new URLSearchParams({...key,mode:'post'})
 $('name').textContent=record.name+' · '+key.revision
 $('total').textContent=stamp(s.seconds)
 $('export').href=file('trajectory.csv')+'?download';$('export').hidden=false
 document.querySelector('main').hidden=false
 metrics('stats',[['模板',s.controller==='grbl'?'Grbl 1.1':'LinuxCNC'],['运动段',s.blocks],['逐段停稳估时',fmt(s.seconds/60)+' min'],['轴向峰值 mm/s',xyz(s.peak_axis_mm_s)],['行程余量 mm',xyz(s.min_travel_margin_mm)],['G54 偏置 mm',xyz(data.offset)],['估计去除',fmt(s.estimated_removed_mm3)+' mm³'],['采样网格',s.grid.join(' × ')],['采样点过切',s.sampled_gouges]])
 metrics('tool',[['刀具','T'+tool.number+' · Ø '+tool.diameter],['刃长 / 伸长 mm',s.machine.flute+' / '+tool.stickout],['刀杆 / 刀柄 Ø',s.machine.shank+' / '+tool.holder],['夹具盒数量',s.fixture_count||'未指定夹具'],['最小净距要求',fmt(data.clamp)+' mm'],['动态参数',s.default_machine?'示例估算':'用户输入']])
 const grid=raster(data)
 let show
 try{show=viewport(data,grid)}catch{show=fallback(data,grid)}
 let time=0,index=0,handle=0
 function seek(t){
  time=clamp(t,0,s.seconds)
  const p=sample(trace,time),r=p.r
  index=p.i
  $('cursor').value=time/s.seconds*100000
  $('phase').textContent=time<3?'主轴等待':['转移','下刀','切削','退刀'][r[1]]
  $('feed').textContent=fmt(p.v*60)+' mm/min'
  $('stamp').textContent=stamp(time)
  $('code').textContent='L'+r[0]+'  ·  '+(p.i+1)+' / '+s.blocks+'\n'+lines[r[0]-1]
  $('coords').innerHTML=p.position.map((v,i)=>`<tr><td>${'XYZ'[i]}</td><td>${fmt(v,4)}</td><td>${fmt(v+data.offset[i],4)}</td></tr>`).join('')
  $('removed').textContent='已去除 '+fmt(grid.update(p,time),1)+' mm³'
  show(p)
 }
 function pause(){cancelAnimationFrame(handle);handle=0;$('play').textContent='播放'}
 $('cursor').oninput=()=>{pause();seek(+$('cursor').value/100000*s.seconds)}
 $('prev').onclick=()=>{pause();seek(index?trace[index-1][11]:0)}
 $('next').onclick=()=>{pause();seek(trace[Math.min(trace.length-1,index+1)][11])}
 $('play').onclick=()=>{
  if(handle)return pause()
  if(time>=s.seconds)seek(0)
  let prev=performance.now();$('play').textContent='暂停'
  const tick=t=>{
   seek(time+Math.max(0,t-prev)*.001*Number($('speed').value));prev=t
   if(time>=s.seconds)return pause()
   handle=requestAnimationFrame(tick)
  }
  handle=requestAnimationFrame(tick)
 }
 seek(0)
}
start().catch(e=>{$('status').textContent=e.message;$('status').classList.add('bad')})
