import {T,OrbitControls} from './vendor.js'
const V=T.Vector3
const $=s=>document.querySelector(s)
const make=(positions,colors)=>{
 const geo=new T.BufferGeometry()
 geo.setAttribute('position',new T.Float32BufferAttribute(positions,3))
 if(colors)geo.setAttribute('color',new T.Float32BufferAttribute(colors,3))
 return geo
}
const palette=[0x1340a9,0x159bea,0x22c7af,0xa9d839,0xffcc35,0xec571a,0xc42243].map(c=>new T.Color(c))
const color=v=>{
 const p=Math.min(5.99999,Math.max(0,v*6)),a=Math.floor(p)
 return palette[a].clone().lerp(palette[a+1],p-a)
}
export class Field{
 constructor(host) {
  this.host=host
  this.renderer=new T.WebGLRenderer({antialias:true,alpha:true})
  this.renderer.setPixelRatio(Math.min(devicePixelRatio,2))
  this.canvas=this.renderer.domElement
  host.append(this.canvas)
  this.camera=new T.OrthographicCamera(-1,1,1,-1,.001,1e6)
  this.camera.up.set(0,0,1)
  this.ctl=new OrbitControls(this.camera,this.canvas)
  this.ctl.addEventListener('change',()=>this.draw())
  this.scene=new T.Scene()
  this.scene.add(new T.HemisphereLight(0xffffff,0xbbcce0,1.65))
  const light=new T.DirectionalLight(0xffffff,1.65);light.position.set(1,-2,3);this.scene.add(light)
  this.group=new T.Group();this.scene.add(this.group)
  this.radius=100
  this.center=new V()
  new ResizeObserver(()=>this.resize()).observe(host)
  this.canvas.addEventListener('pointermove',e=>this.inspect(e))
  this.canvas.addEventListener('pointerleave',()=>$('#probe').hidden=true)
 }
 resize(){
  const w=this.host.clientWidth,h=this.host.clientHeight
  if(w<1||h<1)return
  const v=this.radius*.78*Math.max(1,h/w),a=w/h
  Object.assign(this.camera,{left:-v*a,right:v*a,top:v,bottom:-v})
  this.camera.updateProjectionMatrix()
  this.renderer.setSize(w,h)
  this.draw()
 }
 fit(ortho=false){
  this.ctl.target.copy(this.center)
  this.camera.zoom=1
  this.camera.position.copy(this.center).add(new V(...(ortho?[0,-.001,3]:[1.45,-2.2,1.65])).multiplyScalar(this.radius))
  this.ctl.update();this.resize()
 }
 draw(){this.renderer.render(this.scene,this.camera)}
 clear(){
  this.pause();this.pick=null;$('#probe').hidden=true
  for(const obj of this.group.children){obj.geometry?.dispose();obj.material?.dispose()}
  this.group.clear();this.sim=null
 }
 bounds(box){
  const [x,y,z,u,v,w]=box
  this.center.set((x+u)*.5,(y+v)*.5,(z+w)*.5)
  this.radius=Math.hypot(u-x,v-y,w-z)
 }
 geometry(mesh,dim=false){
  let g=make(mesh.positions)
  g.setAttribute('normal',new T.Float32BufferAttribute(mesh.normals,3))
  this.group.add(new T.Mesh(g,new T.MeshStandardMaterial({color:0x84a8cc,roughness:.72,metalness:.09,side:T.DoubleSide,transparent:dim,opacity:dim?.6:1,polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:2})))
  const p=[]
  for(const edge of mesh.edges)for(let i=3;i<edge.length;i+=3)p.push(...edge.slice(i-3,i+3))
  this.group.add(new T.LineSegments(make(p),new T.LineBasicMaterial({color:0x213851,transparent:true,opacity:.55})))
 }
 model(mesh,box){this.clear();this.bounds(box);this.geometry(mesh);this.fit()}
 elasticity(result,data,component,def,keepView=false){
  this.clear()
  this.bounds(result.bbox)
  const {coords,cells,displacement,stress,fixed,loaded}=data
  const scale=def?Math.min(this.radius*.07/(result.summary.max_displacement_mm||1),1e6):0
  const pts=coords.map((p,i)=>p.map((v,j)=>v+displacement[i][j]*scale))
  const faces=[[0,2,3,1],[4,5,7,6],[0,1,5,4],[1,3,7,5],[2,6,7,3],[0,4,6,2]]
  const surfaces=new Map()
  cells.forEach((cell,k)=>{
   for(const f of faces){
    const indices=f.map(a=>cell[a])
    const key=indices.slice().sort((a,b)=>a-b).join(',')
    if(surfaces.has(key))surfaces.delete(key)
    else surfaces.set(key,{indices,k})
   }
  })
  const positions=[],colors=[],lines=[],info=[]
  const nodal=['temperature','voltage','displacement'].includes(component)
  const amounts=component==='displacement'?displacement.map(v=>Math.hypot(...v)):data[component]
  const floor=['temperature','voltage'].includes(component)?amounts.reduce((s,v)=>Math.min(s,v),Infinity):0
  const peak=amounts.reduce((s,v)=>Math.max(s,v),-Infinity)
  for(const {indices,k} of surfaces.values()){
   for(const j of [0,1,2,2,3,0]){
    const ix=indices[j],value=amounts[nodal?ix:k]
    positions.push(...pts[ix]);colors.push(...color((value-floor)/(peak-floor||1)).toArray())
   }
   for(let j=0;j<4;j++)lines.push(...pts[indices[j]],...pts[indices[(j+1)%4]])
   info.push(k,k)
  }
  const obj=new T.Mesh(make(positions,colors),new T.MeshBasicMaterial({side:T.DoubleSide,vertexColors:true,polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:1}))
  this.group.add(obj,new T.LineSegments(make(lines),new T.LineBasicMaterial({color:0x09204d,transparent:true,opacity:.26})))
  this.pick={obj,info,data,component}
  for(const [idx,c] of [[fixed,0x091b55],[loaded,0xf24900]]){
    this.group.add(new T.Points(make(idx.flatMap(i=>pts[i])),new T.PointsMaterial({color:c,size:4,sizeAttenuation:false})))
  }
  if(!keepView)this.fit();else this.draw()
  return {peak,scale,floor}
 }
 inspect(e){
  if(!this.pick||e.buttons)return
  const {obj,info,data,component}=this.pick,box=this.canvas.getBoundingClientRect()
  const ray=new T.Raycaster()
  ray.setFromCamera({x:(e.clientX-box.x)*2/box.width-1,y:1-(e.clientY-box.y)*2/box.height},this.camera)
  const hit=ray.intersectObject(obj,false)[0],tag=$('#probe')
  tag.hidden=!hit
  if(!hit)return
  const k=info[hit.faceIndex]
  const u=Math.max(...data.cells[k].map(i=>Math.hypot(...data.displacement[i])))
  const extra={temperature:'°C',voltage:'V',current:'A/mm²',joule:'W/mm³',flux:'W/mm²'}
  const cells=data.cells[k], nodal=['temperature','voltage'].includes(component)
  const value=nodal?cells.reduce((a,i)=>a+data[component][i],0)/8:data[component][k]
  const probe=extra[component]?`　${nodal?'中心 ':''}${value.toPrecision(5)} ${extra[component]}`:''
  if(data.intermediate){tag.textContent=`单元 ${k+1}${probe}`;return}
  tag.textContent=`单元 ${k+1}${probe}　${data.stress[k].toPrecision(5)} MPa　|u|max ${u.toPrecision(4)} mm`
 }
 milling(data,mesh){
  this.clear()
  this.bounds(data.stock)
  this.geometry(mesh,true)
  const [x,y,z,u,v,w]=data.stock
  const blank=new T.LineSegments(new T.EdgesGeometry(new T.BoxGeometry(u-x,v-y,w-z)),new T.LineBasicMaterial({color:0x8497ad}))
  blank.position.copy(this.center);this.group.add(blank)
  const positions=[],colors=[]
  const palette=[0x91a4ba,0xef7840,0x00848c,0xaeb7c7].map(c=>new T.Color(c).toArray())
  for(let i=1;i<data.moves.length;i++){
   const [k,p]=data.moves[i]
   positions.push(...data.moves[i-1][1],...p);colors.push(...palette[k],...palette[k])
  }
  const full=make(positions,colors)
  this.group.add(new T.LineSegments(full,new T.LineBasicMaterial({vertexColors:true,transparent:true,opacity:.19})))
  const progress=make(positions,colors)
  this.group.add(new T.LineSegments(progress,new T.LineBasicMaterial({vertexColors:true})))
  const h=Math.max(data.tool*2.5,this.radius*.13)
  const mill=new T.Mesh(new T.CylinderGeometry(data.tool*.5,data.tool*.5,h,32),new T.MeshStandardMaterial({color:0xffab32,metalness:.45,roughness:.28}))
  mill.rotation.x=Math.PI*.5;this.group.add(mill)
  this.sim={data,progress,mill,h}
  this.fit()
  this.seek(0)
 }
 seek(frac){
  if(!this.sim)return
  const {data,progress,mill,h}=this.sim
  const span=data.moves.length-1,t=frac*span,i=Math.min(span-1,Math.floor(t))
  const [,a]=data.moves[i],[k,b]=data.moves[i+1]
  const p=a.map((v,j)=>v+(b[j]-v)*(t-i))
  mill.position.set(p[0],p[1],p[2]+h/2)
  progress.setDrawRange(0,Math.floor(t)*2)
  $('#step').value=Math.round(frac*10000)
  $('#position').textContent=`${['快移','下刀','进给','抬刀'][k]}    X ${p[0].toFixed(1)}   Y ${p[1].toFixed(1)}   Z ${p[2].toFixed(1)}`
  this.frac=frac;this.draw()
 }
 pause(){
  cancelAnimationFrame(this.frame);this.playing=false
  if($('#play'))$('#play').textContent='播放'
 }
 play(){
  if(this.playing)return this.pause()
  if(!this.sim)return
  if(this.frac>=1)this.seek(0)
  const start=performance.now(),initial=this.frac
  this.playing=true;$('#play').textContent='暂停'
  const frame=t=>{
   if(!this.playing)return
   const frac=Math.min(1,initial+(t-start)/30000)
   this.seek(frac)
   if(frac>=1)this.pause();else this.frame=requestAnimationFrame(frame)
  }
  this.frame=requestAnimationFrame(frame)
 }
}
