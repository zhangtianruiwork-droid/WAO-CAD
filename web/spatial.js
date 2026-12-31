import {T,OrbitControls} from './vendor.js'
const $=s=>document.querySelector(s), V=T.Vector3
const v=xyz=>new V(...xyz)
export const colors=['#1765e3','#05917e','#d08029','#9655c2','#ca5266','#5d7595']
const fmt=(n,k=3)=>n==null?'—':Number(n.toFixed(k)).toLocaleString('zh-CN',{maximumFractionDigits:k})

export function parameters(p,field,block){
 const vector=(name,k,a)=>`<div class="vector">${name}<div>${a.map((x,i)=>`<label><span>${'XYZ'[i]}</span><input type="number" step="any" data-path="${k}.${i}" value="${x}"></label>`).join('')}</div></div>`
 const rows=(a,k,obj)=>a.map(([id,name])=>field(name,k+id,obj[id])).join('')
 const d=p.drive
 return block('曲柄驱动','O → B',rows([['length','杆长 mm'],['mass','质量 kg'],['rpm','初始转速 rpm'],['alpha','加速 rad/s²'],['start','起点 °'],['end','终点 °'],['steps','轨迹采样数']],'drive.',d)+field('干涉采样数','checks',p.checks??10)+
  vector('固定点 O · mm','drive.origin',d.origin)+vector('曲柄转轴','drive.axis',d.axis)+vector('零角参考方向','drive.reference',d.reference))+
 block('负载与环境','末端输出',rows([['payload','附加质量 kg'],['drag','轴阻力矩 N·m']],'',p)+vector('恒定外力 · N','force',p.force)+vector('重力加速度 · m/s²','gravity',p.gravity))+
 p.stages.map((s,i)=>{
  const k='stages.'+i+'.',r=s.type==='rocker'
  return block('P'+(i+1)+' · '+(r?'双球铰摇杆':'双球铰滑块'),(s.from?'P'+s.from:'B')+' → P'+(i+1),
   rows([['length','连杆长 mm'],['mass','连杆质量 kg'],...(r?[['radius','摇杆长 mm']]:[]),['out_mass',r?'摇杆质量 kg':'滑块质量 kg'] ],k,s)+
   `<label class="field">分支<select data-path="${k}branch"><option value="1">正向 +</option><option value="-1" ${s.branch<0?'selected':''}>反向 −</option></select></label>`+
   vector('固定点 D'+(i+1)+' · mm',k+'center',s.center)+vector(r?'输出转轴':'导轨方向',k+'axis',s.axis))
 }).join('')+block('模型假设','理想约束','<p>均匀细杆和集中负载。给定输入运动，求驱动力矩。质量参数独立于绑定几何。忽略销轴与连杆轴向自旋惯量。设计 JSON 可组合一至六组支链。</p>')
}
export function readout(f,node,line){
 const xyz=f.xyz?.[node]
 const str=a=>a?a.map(x=>fmt(x,2)).join(' / '):'—'
 const norm=v=>v?fmt(Math.hypot(...v)):'—'
 let body=line('XYZ · mm',str(xyz))+line('速率 · mm/s',norm(f.v?.[node]))+line('加速度 · mm/s²',norm(f.acc?.[node]))
 body+=line('点自由度 / 锁定后',f.xyz?f.dof+' / '+f.locked:'—')+line('传动角下限',fmt(f.angle,2)+'°')+
 line('输入角速度 · rad/s',fmt(f.omega))+line('惯性力矩 · N·m',fmt(f.inertia,5))+line('重力补偿 · N·m',fmt(f.gravity,5))+
 line('外载及阻力 · N·m',fmt(f.load,5))+line('输入轴功率 · W',fmt(f.power,5))
 return body
}
export function diagnostic(f,names){
 if(!f.xyz)return `<div class="notice bad">第 ${f.stage+1} 节 · ${names[f.status]} · ${fmt(f.gap,5)} mm</div>`
 let code=f.status==='ok'?'':`<div class="notice warn">第 ${f.critical+1} 节 · ${names[f.status]} · ${fmt(f.angle)}°</div>`
 if(f.reversals.length)code+=`<div class="notice warn">${f.reversals.map(i=>'P'+(i+1)).join(' / ')} · 瞬时换向</div>`
 return code
}
export function trace(sol){
 const csv=['frame,time_s,angle_deg,omega_rad_s,node,x_mm,y_mm,z_mm,vx_mm_s,vy_mm_s,vz_mm_s,ax_mm_s2,ay_mm_s2,az_mm_s2,point_dof,locked_dof,min_angle_deg,error_mm,status,reversal_stages,torque_Nm,power_W,inertia_Nm,gravity_Nm,load_Nm,kinetic_J,potential_J']
 const empty=['','','']
 sol.frames.forEach((f,i)=>sol.labels.forEach((label,j)=>csv.push([i,f.time,f.theta,f.omega,label,
   ...(f.xyz?.[j]||empty),...(f.v?.[j]||empty),...(f.acc?.[j]||empty),f.dof,f.locked,f.angle,f.error,f.status,
   f.reversals?.map(k=>k+1).join(' '),f.torque,f.power,f.inertia,f.gravity,f.load,f.kinetic,f.potential].join(','))))
 return csv.join('\r\n')
}
export class Scene{
 constructor(){
  this.canvas=$('#solid')
  const canvas=this.canvas,context=canvas.getContext('webgl2',{alpha:true,antialias:true})
  if(context){
   this.renderer=new T.WebGLRenderer({canvas,context,antialias:true,alpha:true})
   this.renderer.setPixelRatio(Math.min(devicePixelRatio,2))
  }else this.ctx=canvas.getContext('2d')
  this.camera=new T.OrthographicCamera(-100,100,100,-100,1,4000)
  this.camera.up.set(0,0,1)
  this.controls=new OrbitControls(this.camera,canvas)
  this.controls.minZoom=.2;this.controls.maxZoom=12;this.controls.screenSpacePanning=true
  this.stage=new T.Scene()
  this.stage.add(new T.HemisphereLight(0xffffff,0xb9c9dd,1.7))
  for(const xyz of [[1,-2,2],[-2,0,1]]){
   const light=new T.DirectionalLight(0xffffff,1.8)
   light.position.copy(v(xyz));this.stage.add(light)
  }
  this.objects=new T.Group()
  this.stage.add(this.objects)
  this.controls.addEventListener('change',()=>this.render())
  document.querySelectorAll('[data-camera]').forEach(e=>e.onclick=()=>this.snap(e.dataset.camera))
  new ResizeObserver(()=>this.resize()).observe(canvas)
  this.resize()
  this.snap('iso')
 }
 resize(){
  const w=this.canvas.clientWidth,h=this.canvas.clientHeight
  if(!w||!h)return
  this.w=w;this.h=h
  const k=200/Math.max(60,Math.min(w-84,h-170))
  Object.assign(this.camera,{left:-w*k/2,right:w*k/2,bottom:-h*k/2,top:h*k/2})
  this.camera.updateProjectionMatrix()
  if(this.renderer)this.renderer.setSize(w,h,false)
  else {this.canvas.width=w;this.canvas.height=h}
  this.render()
 }
 snap(which){
  this.camera.position.copy(v(({iso:[.75,-1,.72],xy:[0,-.001,1],xz:[0,-1,0],yz:[1,0,0]})[which])).normalize().multiplyScalar(500)
  this.camera.zoom=1;this.camera.updateProjectionMatrix()
  this.controls.target.set(0,0,0);this.controls.update()
  document.querySelectorAll('[data-camera]').forEach(e=>e.classList.toggle('active',e.dataset.camera===which))
  this.render()
 }
 reset(sol,p){
  this.objects.traverse(m=>{m.geometry?.dispose();m.material?.dispose()})
  this.objects.clear()
  this.sol=sol;this.params=p;this.frame=null;this.traceIndex=null;this.paths=[]
  const points=sol.frames.flatMap(f=>f.xyz||[])
  const min=[0,1,2].map(i=>points.length?Math.min(...points.map(x=>x[i])):0)
  const max=[0,1,2].map(i=>points.length?Math.max(...points.map(x=>x[i])):1)
  const center=v(min).lerp(v(max),.5)
  const ratio=170/Math.max(.01,v(max).distanceTo(v(min)))
  this.toScene=x=>v(x).sub(center).multiplyScalar(ratio)
  const model=(geometry,color)=>{
   const mesh=new T.Mesh(geometry,new T.MeshPhongMaterial({color,specular:0x62869a,shininess:35}))
   this.objects.add(mesh)
   return mesh
  }
  this.segments=sol.members.map((m,i)=>model(m.role==='slider'?new T.BoxGeometry(6,10,6):new T.CylinderGeometry(1.8,1.8,1,20),colors[i%6]))
  this.nodes=sol.labels.map((_,i)=>model(new T.SphereGeometry(i%2?2.5:3.2,18,12),i%2?'#8aa8c7':'#344965'))
  this.guides=[]
  for(const g of [p.drive,...p.stages]){
   const o=this.toScene(g.origin||g.center),n=v(g.axis).normalize()
   let before=11,after=11
   if(g.type==='slider'){
    const idx=p.stages.indexOf(g)*2+3
    const offsets=sol.frames.filter(f=>f.xyz).map(f=>this.toScene(f.xyz[idx]).sub(o).dot(n))
    before=8-Math.min(0,...offsets);after=8+Math.max(0,...offsets)
   }
   const guide=model(new T.CylinderGeometry(.65,.65,before+after,14),'#9faec4')
   guide.position.copy(o).addScaledVector(n,(after-before)/2)
   guide.quaternion.setFromUnitVectors(new V(0,1,0),n)
   this.guides.push([o.clone().addScaledVector(n,-before),o.clone().addScaledVector(n,after)])
  }
  this.snap('iso')
 }
 show(f,index,trail){
  if(this.traceIndex!==index){
   this.traceIndex=index
   for(const m of this.paths){this.objects.remove(m);m.geometry.dispose();m.material.dispose()}
   this.paths=[];let pts=[]
   const push=()=>{
    if(pts.length>1){
     const line=new T.Line(new T.BufferGeometry().setFromPoints(pts),new T.LineBasicMaterial({color:0x1774e8}))
     line.points=pts;this.objects.add(line);this.paths.push(line)
    }
    pts=[]
   }
   this.sol.frames.forEach(s=>s.xyz?pts.push(this.toScene(s.xyz[index])):push());push()
  }
  this.paths.forEach(m=>m.visible=trail)
  this.frame=f;this.objects.visible=!!f.xyz
  if(f.xyz){
   this.coords=f.xyz.map(this.toScene)
   this.nodes.forEach((m,i)=>{m.position.copy(this.coords[i]);m.material.color.set(i===index?'#e17216':i%2?'#8aa8c7':'#344965')})
   this.segments.forEach((mesh,i)=>{
    const m=this.sol.members[i],a=this.coords[m.a],b=this.coords[m.b],slide=m.role==='slider'
    mesh.position.copy(a).lerp(b,.5)
    mesh.quaternion.setFromUnitVectors(new V(0,1,0),slide?v(m.axis).normalize():b.clone().sub(a).normalize())
    if(!slide)mesh.scale.y=a.distanceTo(b)
   })
  }
  this.render()
 }
 render(){
  if(!this.w||!this.frame)return
  const svg=$('#diagram')
  const project=p=>{const a=p.clone().project(this.camera);return [(a.x+1)*this.w/2,(1-a.y)*this.h/2]}
  this.camera.updateMatrixWorld()
  if(this.renderer)this.renderer.render(this.stage,this.camera)
  else this.ctx.clearRect(0,0,this.w,this.h)
  if(!this.frame.xyz){svg.innerHTML='<text x="50%" y="50%" text-anchor="middle" fill="#a93721">该姿态无有效解</text>';return}
  if(!this.renderer){
   const c=this.ctx
   const path=(points,color,width)=>{
    c.lineCap='round';c.strokeStyle=color;c.lineWidth=width
    c.beginPath();points.forEach((p,i)=>i?c.lineTo(...project(p)):c.moveTo(...project(p)));c.stroke()
   }
   this.guides.forEach(g=>path(g,'#899bb7',2))
   this.paths.forEach(p=>{if(p.visible)path(p.points,'#1672e4',2)})
   this.sol.members.forEach((m,i)=>path([this.coords[m.a],this.coords[m.b]],colors[i%6],10))
  }
  svg.innerHTML=this.coords.map((p,i)=>{
   const [x,y]=project(p),selected=i===this.traceIndex
   const fill=this.renderer?'transparent':selected?'#e17216':i%2?'#829cba':'#314662'
   return `<g data-point="${i}"><circle cx="${x}" cy="${y}" r="9" fill="${fill}" stroke="${selected?'#e3822a':'transparent'}" stroke-width="1.6"/><text x="${x+10}" y="${y-10}" fill="${selected?'#b95808':'#2c4568'}">${this.sol.labels[i].toUpperCase()}</text></g>`
  }).join('')
 }
}
