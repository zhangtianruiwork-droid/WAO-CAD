import {T,OrbitControls} from './vendor.js'
const V=T.Vector3
const colors={steel:[.57,.675,.80],aluminum:[.76,.81,.86],stainless:[.635,.69,.72],sleeve:[.91,.63,.29],shaft:[.37,.46,.595]}
const vertexShader=`varying vec3 n;varying vec3 p;
 void main(){n=normalize(normalMatrix*normal);p=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0);}`
const fragmentShader=`uniform vec3 paint;uniform float selected; varying vec3 n;varying vec3 p;
 void main(){
  vec3 N=normalize(n);
  vec3 R=reflect(vec3(0.,0.,-1.),N);
  float sky=.65+.20*N.y+.16*N.z-.20*N.x;
  float bands=.095*cos(R.x*8.+.78)+.16*pow(abs(R.x*.86+R.z*.43),12.);
  float light=pow(max(0.,dot(R,normalize(vec3(-.5,.65,.4)))),12.)*.48;
  light+=.32*pow(max(0.,dot(R,normalize(vec3(.75,.38,-.54)))),10.);
  float edge=pow(1.-max(N.z,0.),3.);
  vec3 c=paint*(sky+bands)+vec3(light+.105*edge);
  c+=vec3(0.,.1,.22)*selected;
  gl_FragColor=vec4(c,1.);
 }`
export class Viewer {
 constructor(host,onPick,onMeasure) {
  this.host=host;this.onPick=onPick;this.onMeasure=onMeasure
  let canvas=document.createElement('canvas');canvas.setAttribute('aria-label','三维装配 · 拖动旋转，滚轮缩放，右键平移')
  host.append(canvas);this.canvas=canvas
  let ctx=canvas.getContext('webgl2',{alpha:true,antialias:true})
  if(ctx){this.renderer=new T.WebGLRenderer({canvas,context:ctx,alpha:true,antialias:true});this.renderer.setPixelRatio(Math.min(devicePixelRatio,2))}
  else{this.ctx=canvas.getContext('2d')}
  this.scene=new T.Scene;this.camera=new T.OrthographicCamera(-100,100,100,-100,1,3000)
  this.camera.up.set(0,0,1);this.ctl=new OrbitControls(this.camera,canvas)
  this.ctl.minZoom=.18;this.ctl.maxZoom=16;this.ctl.zoomSpeed=1.1;this.ctl.screenSpacePanning=true
  this.ctl.addEventListener('change',()=>this.invalidate())
  this.group=new T.Group();this.scene.add(this.group);this.parts={};this.visible={flange:true,sleeve:true,shaft:true}
  this.explode=0;this.angle=0;this.edge=true;this.running=false;this.highlight='';this.points=[];this.measuring=false
  this.last=performance.now()
  new ResizeObserver(()=>{this.resize();this.invalidate()}).observe(host)
  this.snap('iso')
  canvas.addEventListener('pointerdown',e=>{this.down=[e.clientX,e.clientY]})
  canvas.addEventListener('pointerup',e=>{
   if(!this.down||e.button!==0||Math.hypot(e.clientX-this.down[0],e.clientY-this.down[1])>4)return
   let r=this.canvas.getBoundingClientRect(),s=new T.Raycaster
   s.setFromCamera({x:2*(e.clientX-r.left)/r.width-1,y:1-2*(e.clientY-r.top)/r.height},this.camera)
   let obj=s.intersectObjects(Object.values(this.parts).filter(m=>m.visible),false)[0]
   if(this.measuring&&obj){
    if(this.points.length===2)this.points=[]
    this.points.push(obj.point);this.onMeasure(this.points.length===2?this.points[0].distanceTo(this.points[1]):null)
    this.invalidate()
   }else if(!this.measuring)this.onPick(obj?.object.name||'')
  })
 }
 resize(){
  let w=this.host.clientWidth,h=this.host.clientHeight;if(!w||!h)return
  this.w=w;this.h=h;let span=(this.d||110)*1.36
  if(this.explode)span=Math.max(span,(this.d*.63+2.55*this.explode)*1.19)
  let scale=span/Math.min(w,h)
  Object.assign(this.camera,{left:-w*scale/2,right:w*scale/2,top:h*scale/2,bottom:-h*scale/2})
  this.camera.updateProjectionMatrix()
  if(this.renderer)this.renderer.setSize(w,h,false);else{this.canvas.width=w;this.canvas.height=h}
 }
 snap(name){
  const focus=new V(0,0,((this.spec?.thickness||14)+(this.spec?.rise||12))*.51+this.explode*.32)
  this.camera.position.copy(focus).add(new V(...({iso:[.72,-1,.82],top:[0,-.00001,1],front:[0,-1,0],right:[1,0,0],bottom:[0,-.00001,-1]}[name]||[.72,-1,.82])).normalize().multiplyScalar(460))
  this.camera.zoom=1;this.ctl.target.copy(focus);this.resize();this.ctl.update();this.invalidate()
 }
 load(mesh,spec){
  this.spec=spec;this.d=spec.outer;this.points=[]
  this.group.traverse(m=>{m.geometry?.dispose();m.material?.dispose()});this.group.clear()
  for(const [name,p] of Object.entries(mesh)){
   const paint=colors[name==='flange'?spec.material:name]
   const geo=new T.BufferGeometry()
   geo.setAttribute('position',new T.Float32BufferAttribute(p.positions,3))
   geo.setAttribute('normal',new T.Float32BufferAttribute(p.normals,3))
   const mat=new T.ShaderMaterial({vertexShader,fragmentShader,uniforms:{paint:{value:new V(...paint)},selected:{value:0}},polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:1})
   let m=new T.Mesh(geo,mat);m.name=name;m.visible=this.visible[name];this.parts[name]=m
   const lines=[]
   for(let e of p.edges)for(let i=0;i<e.length-3;i+=3)lines.push(...e.slice(i,i+6))
   const wire=new T.BufferGeometry();wire.setAttribute('position',new T.Float32BufferAttribute(lines,3))
   let w=new T.LineSegments(wire,new T.LineBasicMaterial({color:name==='sleeve'?0x774910:0x223346,transparent:true,opacity:.68}));w.visible=this.edge;m.add(w)
   this.group.add(m)
  }
  this.resize();this.invalidate()
 }
 invalidate(){if(!this.frame)this.frame=requestAnimationFrame(now=>this.draw(now))}
 draw(now){
  this.frame=0;if(!this.w||!this.host.clientWidth)return
  if(this.running&&this.spec){
   this.angle=(this.angle+Math.min(80,now-this.last)*this.spec.rpm*.006*this.rate)%360
   this.tick?.(this.angle);this.invalidate()
  }
  this.last=now
  for(let [key,m] of Object.entries(this.parts)){
   m.position.z=this.explode*({flange:-.56,sleeve:.4,shaft:1.42}[key])
   if(key==='shaft')m.rotation.z=this.angle*Math.PI/180
   m.visible=this.visible[key];m.children[0].visible=this.edge
   m.material.uniforms.selected.value=this.highlight===key?1:0
  }
  this.camera.updateMatrixWorld()
  this.scene.updateMatrixWorld()
  if(this.renderer)this.renderer.render(this.scene,this.camera);else this.software()
  const rot=this.camera.quaternion.clone().invert()
  let axes=[['X',1,0,0,'#c9524e'],['Y',0,1,0,'#169868'],['Z',0,0,1,'#356fde']]
  this.host.querySelector('#triad').innerHTML=axes.map(([k,x,y,z,c])=>{
   let v=new V(x,y,z).applyQuaternion(rot),a=45+v.x*28,b=46-v.y*28
   return `<path d="M45 46 L${a} ${b}" stroke="${c}" stroke-width="2"/><circle cx="${a}" cy="${b}" r="3" fill="${c}"/><text x="${45+v.x*39}" y="${49-v.y*39}" fill="${c}" font-size="11" font-weight="600" text-anchor="middle">${k}</text>`
  }).join('')+'<circle cx="45" cy="46" r="3" fill="#52617a"/>'
  let marks=this.host.querySelector('#marks')
  const screen=p=>{const q=p.clone().project(this.camera);return [(q.x+1)*this.w/2,(1-q.y)*this.h/2]}
  let pts=this.points.map(screen)
  marks.innerHTML=pts.map(([x,y])=>'<circle cx="'+x+'" cy="'+y+'" r="4" fill="#1981ff" stroke="white" stroke-width="2"/>').join('')+(pts.length===2?'<line x1="'+pts[0][0]+'" y1="'+pts[0][1]+'" x2="'+pts[1][0]+'" y2="'+pts[1][1]+'" stroke="#1981ff" stroke-width="2"/>':'')
 }
 // Orthographic software rasterization for desktops where WebGL2 is unavailable.
 software(){
  let {w,h,ctx}=this,im=ctx.createImageData(w,h),zbuf=new Float32Array(w*h).fill(Infinity)
  let proj=new T.Matrix4().multiplyMatrices(this.camera.projectionMatrix,this.camera.matrixWorldInverse)
  for(let m of Object.values(this.parts)){
   if(!m.visible)continue
   let rgb=m.material.uniforms.paint.value,verts=m.geometry.attributes.position.array,vs=new T.Matrix4().multiplyMatrices(proj,m.matrixWorld).elements
   const point=i=>{let x=verts[i],y=verts[i+1],z=verts[i+2];return [(vs[0]*x+vs[4]*y+vs[8]*z+vs[12]+1)*w*.5,(1-vs[1]*x-vs[5]*y-vs[9]*z-vs[13])*h*.5,vs[2]*x+vs[6]*y+vs[10]*z+vs[14]]}
   let normals=m.geometry.attributes.normal.array,nn=new V(),nm=new T.Matrix3().getNormalMatrix(new T.Matrix4().multiplyMatrices(this.camera.matrixWorldInverse,m.matrixWorld))
   for(let i=0;i<verts.length;i+=9){
    let [x,y,z]=point(i),[a,b,c]=point(i+3),[d,e,f]=point(i+6)
    let D=(a-x)*(e-y)-(d-x)*(b-y);if(D>=-1e-7)continue
    let x0=Math.max(0,Math.floor(Math.min(x,a,d))),x1=Math.min(w-1,Math.ceil(Math.max(x,a,d)))
    let y0=Math.max(0,Math.floor(Math.min(y,b,e))),y1=Math.min(h-1,Math.ceil(Math.max(y,b,e)))
    nn.fromArray(normals,i).applyMatrix3(nm)
    let brightness=.73+.19*nn.y+.19*nn.z-.26*nn.x+.12*Math.cos(nn.x*11),sel=m.material.uniforms.selected.value
    for(let Y=y0;Y<=y1;Y++)for(let X=x0;X<=x1;X++){
     let u=((X-x)*(e-y)-(Y-y)*(d-x))/D,v=((a-x)*(Y-y)-(b-y)*(X-x))/D
     if(u<0||v<0||u+v>1)continue
     let depth=z+u*(c-z)+v*(f-z),j=Y*w+X;if(depth>=zbuf[j])continue;zbuf[j]=depth
     im.data[4*j]=rgb.x*255*brightness;im.data[4*j+1]=rgb.y*255*brightness+sel*26;im.data[4*j+2]=rgb.z*255*brightness+sel*56;im.data[4*j+3]=255
    }
   }
  }
  if(this.edge)for(let j=w+1;j<zbuf.length-w-1;j++)if(zbuf[j]!==Infinity&&Math.max(zbuf[j-1],zbuf[j+1],zbuf[j-w],zbuf[j+w])-zbuf[j]>.002){
   for(let c=0;c<3;c++)im.data[4*j+c]*=.53
  }
  ctx.putImageData(im,0,0)
 }
}
