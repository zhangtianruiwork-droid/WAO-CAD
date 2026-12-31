import {T,icons} from './vendor.js'
import {Viewer} from './viewer.js'

const $=s=>document.querySelector(s), all=s=>[...document.querySelectorAll(s)]
const key=JSON.stringify,copy=v=>JSON.parse(key(v))
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
for(const i of all('[data-i]')){
 i.outerHTML='<svg class="ico" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8" fill="none" stroke-linecap="round" stroke-linejoin="round">'+(icons[i.dataset.i]||icons.Box).map(([t,attrs])=>'<'+t+' '+Object.entries(attrs).map(([k,v])=>k+'="'+v+'"').join(' ')+'/>').join('')+'</svg>'
}
const num=(x,d=3)=>Number(x.toFixed(d))
const fmt=arr=>arr.map(x=>num(x)).join(' / ')
const row=(name,v)=>'<div class="line"><span>'+esc(name)+'</span><b>'+esc(v)+'</b></div>'
const section=(name,txt,caption='')=>'<div class="block"><div class="sectionhead">'+esc(name)+'<span>'+esc(caption)+'</span></div>'+txt+'</div>'
const choice=(act,a,b)=>'<button class="outline choice" data-action="'+esc(act)+'">'+esc(a)+'<span>'+esc(b)+'</span></button>'
const field=(title,id,v,lo=-5000,hi=5000)=>'<label>'+esc(title)+'<input type="number" step="any" data-field="'+id+'" required min="'+lo+'" max="'+hi+'" value="'+esc(v)+'"></label>'
const submit=(op,label)=>'<button class="primary full" data-action="'+op+'">'+label+'</button>'
const api=async(name,payload={})=>{
 const r=await fetch('/api/studio_'+name,{method:'POST',headers:{'Content-Type':'application/json','X-WAO':'workbench','X-WAO-Language':document.documentElement?.lang||'zh'},body:key(payload)})
 const a=await r.json()
 if(!r.ok||!a.ok)throw Error(a.message||a.code||'本机服务未返回结果')
 return a
}
const model=new Viewer($('#view'),()=>{},()=>{})
const dialog=$('dialog')
let s=null,base=null,id,saved,rendered,tail=[],selection=[2,2],undo=[],redo=[],sample,drag,busy=false,ratio=1,shader,timeout
const stale=()=>key(s)!==rendered
const dirty=()=>key(s)!==saved
const toggled=name=>$('#'+name).classList.contains('on')
function template(kind){
 const K=[0,0,0,0,.5,1,1,1,1]
 const Z=[[0,0,0,0,0],[0,13,26,18,0],[0,28,43,23,0],[0,14,20,10,0],[0,0,0,0,0]]
 function pole(i,j){
  const a=i-2,b=j-2
  if(kind==='wing')return [36*a+4*b,24*b,10+4*a*b+2*b*b+11*(1-Math.abs(a)/2),1+.15*(2-Math.abs(a))]
  if(kind==='saddle')return [36*a,24*b,6*a*b,1]
  return [36*a,24*b,Z[i][j],i===2&&j===2?1.7:1]
 }
 return {degree:[3,3],knots:[K,K.slice()],poles:Z.map((r,i)=>r.map((_,j)=>pole(i,j))),trim:[0,1,0,1],thickness:6}
}
function modal(title,txt){
 $('#modalTitle').textContent=title
 $('#modal').innerHTML=txt+'<div class="notice bad" id="error" hidden></div>'
 if(!dialog.open)dialog.showModal()
 dialog.scrollTop=0
}
function error(msg=''){
 const e=$(dialog.open?'#error':'#propsErr');e.hidden=!msg;e.textContent=msg
}
function toast(msg){
 clearTimeout(timeout);$('#msg').hidden=false;$('#msg').textContent=msg
 timeout=setTimeout(()=>$('#msg').hidden=true,3000)
}
async function work(msg,fn){
 if(busy)return
 error();busy=true;$('#busy span').textContent=msg;$('#busy').hidden=false
 $('#modal').inert=true;$('#close').disabled=true
 try{await fn()}catch(e){error(e.message)}finally{
  $('#busy').hidden=true;$('#modal').inert=false;$('#close').disabled=false;busy=false
 }
}
let which=0
const patches=()=>[s,...(s.patches||[])]
const part=()=>patches()[which]
const solo=q=>({poles:q.poles,knots:q.knots,degree:q.degree,thickness:q.thickness,trim:q.trim})
const point=()=>part().poles[selection[0]][selection[1]]
function linkPole(){
 const [i,j]=selection,all=patches()
 if(which>0&&i===0)all[which-1].poles.at(-1)[j]=point().slice()
 if(which+1<all.length&&i===part().poles.length-1)all[which+1].poles[0][j]=point().slice()
}
function patchSummary(report){
 const a=report.surface,n=patches().length
 const m=which?a.patches[which-1]:a
 probe(m)
 $('#seamReport').innerHTML=section('接缝与裁剪',row('总片数 / 孔洞',n+' / '+a.holes)+row('外轮廓',a.clipped?'XY 投影裁剪':'参数域')+
 a.seams.map((q,i)=>'<p><em>片 '+(i+1)+' → '+(i+2)+' · '+q.sampled+' 采样</em></p>'+row('间隙 · mm',q.gap_mm.toExponential(2))+row('法向夹角 · °',num(q.normal_deg,6))+row('曲率跳差 · mm⁻¹',q.curvature_jump_per_mm.toExponential(2))).join('')+
 (a.seams.length?'<p>报告按裁剪前的全接缝取样，不能证明全域连续。</p>':'')) 
 $('#report').innerHTML=section('片 '+(which+1)+' · 连续性与采样',
 row('结点下界 · U / V',m.continuity.join(' / '))+row('高斯最小值',m.sampled_gaussian[0].toExponential(3))+row('高斯最大值',m.sampled_gaussian[1].toExponential(3))+row('最小 |Nz|',num(m.min_abs_normal_z,5))+row('中点核对 · mm',m.occt_probe_error_mm.toExponential(1))+'<p>曲率范围取有限采样，单位 mm⁻²。控制网过度扭曲可能造成自交。</p>',m.samples+' 点')+
 section('实体复核',row('包围盒 · mm',fmt(report.bbox.slice(0,3).map((q,i)=>report.bbox[i+3]-q)))+row('体积 · mm³',num(report.volume_mm3))+row('面积 · mm²',num(report.area_mm2))+row('回读体积差 · mm³',report.step.volume_error_mm3.toExponential(2)),report.faces+' 面')
}
let shown
function select(i,j){
 selection=[i,j]
 $('#index').textContent='控制点   U'+(i+1)+' · V'+(j+1)
 all('#grid button').forEach(b=>b.classList.toggle('on',b.dataset.p===selection.join(',')))
 $('#pointFields').innerHTML=['X · mm','Y · mm','Z · mm','权重'].map((label,k)=>field(label,'p'+k,point()[k],k===3?.05:-5000,k===3?20:5000)).join('')
 model.invalidate()
}
function editor(){
 which=Math.min(which,patches().length-1)
 const p=part(),n=p.poles.length,m=p.poles[0].length
 $('#which').innerHTML=patches().map((_,i)=>'<option value="'+i+'">片 '+(i+1)+'</option>').join('')
 $('#which').value=String(which);$('#grade').value=s.join||'G0'
 $('#grade').disabled=$('#match').disabled=patches().length<2
 $('#split').disabled=patches().length>=6
 if(!stale()&&shown)patchSummary(shown)
 $('#netTitle').innerHTML='有理 B 样条 <span>'+n+' × '+m+' 控制点</span>'
 $('#grid').style.gridTemplateColumns='repeat('+m+',1fr)'
 $('#grid').innerHTML=p.poles.map((r,i)=>r.map((_,j)=>'<button data-p="'+i+','+j+'" title="U'+(i+1)+' · V'+(j+1)+'"></button>').join('')).reverse().join('')
 $('#trimFields').innerHTML=['U 起点','U 终点','V 起点','V 终点'].map((label,i)=>field(label,'t'+i,p.trim[i],0,1)).join('')
 $('#thickness').innerHTML=field('沿 −Z 拉伸 · mm','h',s.thickness,.01)
 select(Math.min(n-1,selection[0]),Math.min(m-1,selection[1]))
 status()
}
function status(){
 const unsaved=dirty(),old=stale()
 $('#title').textContent=base?.name||'自由曲面'
 $('#revision').textContent=(base?.revision||'草稿')+(unsaved?' *':'')
 $('#state').textContent=old?'实体待重建':'片 '+(which+1)+' · '+part().degree.join(' × ')+' 次'
 $('#state').classList.toggle('warn',old)
 $('#health').textContent=old?'曲面已修改，重建后显示实体结果':'实体与 STEP 回读通过'+(tail.length?' · 含 '+tail.length+' 个后续特征':'')
 $('#health').className=old?'warn':'ok'
 $('#sample').hidden=old;$('#report').hidden=old;$('#seamReport').hidden=old
 $('#undo').disabled=!undo.length;$('#redo').disabled=!redo.length
 $('#expert').disabled=!base||unsaved
 $('#engineering').href='/engineering.html'+(base?'?id='+encodeURIComponent(id):'')
 $('#downloads').innerHTML=base&&!unsaved?'<div class="row">'+[['part.step','STEP'],['part.stl','STL'],['project.zip','零件包']].map(([f,l])=>'<a class="btn" download href="/studio-file/'+encodeURIComponent(id)+'/'+esc(base.revision)+'/'+f+'?download">'+l+'</a>').join('')+'</div>':'<p>保存版本后可导出 STEP、STL 及带参数的完整零件包。</p>'
 model.invalidate()
}
function checkpoint(){
 undo.push(copy(s));if(undo.length>60)undo.shift();redo=[];error()
}
function probe(a){
 sample=a
 $('#u').value=a.probe[0];$('#v').value=a.probe[1]
 $('#sample').innerHTML=row('位置 · mm',fmt(a.point))+row('单位法线',fmt(a.normal))+row('主曲率 · mm⁻¹',a.principal_per_mm.map(x=>num(x,6)).join(' / '))+row('高斯曲率 · mm⁻²',a.gaussian_per_mm2.toExponential(4))+'<p>内部重结点取右侧导数。曲率以控制网参数方向为准，仅描述原始曲面。</p>'
 model.invalidate()
}
function stripe(){
 const mat=model.parts.flange?.material
 if(!mat||!shader)return
 mat.fragmentShader=toggled('zebra')?`varying vec3 n;
 void main(){
   vec3 R=reflect(vec3(0.,0.,-1.),normalize(n));
   float w=sin(24.*R.x+5.*R.y);
   float h=max(0.02,fwidth(w));
   gl_FragColor=vec4(mix(vec3(.10,.17,.25),vec3(.96,.98,1.),smoothstep(-h,h,w)),1.);
 }`:shader
 mat.needsUpdate=true;model.invalidate()
}
function draw(r,mesh,fit){
 const [x,y,z,X,Y,Z]=r.bbox
 const dims=[X-x,Y-y,Z-z]
 ratio=130/Math.max(...dims)
 model.load(mesh,{outer:Math.max(130,Math.hypot(...dims)*ratio*.85),material:'steel',thickness:14,rise:12})
 model.group.scale.setScalar(ratio)
 model.group.position.set(-(X+x)*ratio/2,-(Y+y)*ratio/2,26*.51-(Z+z)*ratio/2)
 shader=model.parts.flange.material.fragmentShader
 stripe()
 if(fit)model.snap('iso')
 shown=r;patchSummary(r)
}
const features=surface=>[{op:'add',shape:'nurbs',name:base?.features[0].name||'有理 B 样条曲面',surface},...tail]
async function rebuild(fit=false){
 const p=await api('preview',{id,features:features(s),mesh:true,...(base?{base:base.revision}:{})})
 draw(p.report,p.mesh,fit);rendered=key(s);status()
}
async function begin(item,kind='crown'){
 if(item&&item.features[0].shape!=='nurbs')throw Error('此零件没有自由曲面基体')
 let next=item?.features[0].surface||template(kind)
 if(!item&&kind==='joined'){
  const seed=(await api('describe')).nurbs.example
  next=(await api('surface',{surface:seed,refine:['split',.5]})).surface
  next.outline=[[-49,-34],[42,-34],[53,-22],[53,8],[42,29],[15,29],[4,21],[-45,21],[-52,15]]
  next.holes=[{center:[-24,0],diameter:9},{points:[[20,-8],[31,-8],[34,5],[19,5]]}]
 }
 const nextId=item?.id||'surf-'+Date.now().toString(36)
 const p=await api('preview',{id:nextId,features:item?.features||[{op:'add',shape:'nurbs',surface:next}],mesh:true,...(item?{base:item.revision}:{})})
 dialog.close();base=item;s=copy(next);id=nextId;tail=item?.features.slice(1)||[]
 saved=rendered=key(s);undo=[];redo=[];selection=[Math.floor(s.poles.length/2),Math.floor(s.poles[0].length/2)]
 which=0;draw(p.report,p.mesh,true);editor()
}
const safe=()=>!dirty()||confirm('当前曲面尚未保存。确定放弃修改？')
function valid(){
 const node=$('#editor input:invalid')
 if(node){node.reportValidity();throw Error('请先修正无效输入')}
}
async function act(op){
 if(op.startsWith('fresh-'))return begin(null,op.slice(6))
 if(op.startsWith('load-'))return begin(await api('inspect',{id:op.slice(5)}))
 if(op==='open'||op==='revision'){
  if(!safe())return
  const parts=(await api('list')).projects.filter(v=>v.root_shape==='nurbs')
  modal('打开自由曲面',parts.map(p=>choice('load-'+p.id,p.name,p.id+' · '+p.revision)).join('')||'<p>本机还没有已保存的自由曲面。</p>');return
 }
 if(op==='new'){
  if(safe())modal('新建自由曲面',choice('fresh-joined','双片检修罩','拼接 · 异形外缘 · 双孔')+choice('fresh-crown','流线罩壳','有理曲面 · 中心加权')+choice('fresh-saddle','鞍形板','双曲抛物面')+choice('fresh-wing','扭转面板','变权 · 斜边'))
  return
 }
 if(!s)throw Error('请先新建或打开曲面')
 switch(op){
  case 'undo':case 'redo':{
   const [from,to]=op==='undo'?[undo,redo]:[redo,undo]
   if(from.length){to.push(copy(s));s=from.pop();editor()}
   break
  }
  case 'reset':checkpoint();s=JSON.parse(saved);editor();break
  case 'preview':valid();await rebuild();break
  case 'expert':if(base&&!dirty()){busy=false;location.href='/studio.html?id='+encodeURIComponent(base.id)}break
  case 'save':{
   valid()
   modal('保存曲面版本','<p>重建曲面基体，重新执行 '+tail.length+' 个后续特征并核验 STEP。</p><label>零件名<input maxlength="64" id="name" value="'+esc(base?.name||'自由曲面板')+'"></label><label>项目编号<input id="partId" maxlength="24" value="'+esc(id)+'" '+(base?'disabled':'')+'></label><label>修改说明<input id="note" maxlength="240" value="调整自由曲面"></label>'+submit('commit','重建并保存'))
   break
  }
  case 'commit':{
   if(stale())await rebuild()
   const p=await api('commit',{id:$('#partId').value.trim(),name:$('#name').value.trim(),note:$('#note').value.trim(),features:features(s),...(base?{base:base.revision}:{})})
   id=p.id;base=p;saved=key(s);dialog.close();status();toast('已保存 '+id+' · '+p.revision)
   break
  }
  case 'json':modal('曲面参数 JSON','<p>poles 为按 U、V 排列的 [x,y,z,权重]。次数为 2–5，每方向 3–12 个控制点。此处只修改基体，保留后续特征。</p><textarea id="payload" spellcheck="false">'+esc(JSON.stringify(s,null,2))+'</textarea>'+submit('apply','检查并替换曲面'));break
  case 'knots':modal('次数与结点','<p>完整结点向量以空格或逗号分隔。两端为 0 和 1，各重复次数加一遍。V 方向同步全部曲面。直接修改结点会改变形状。</p>'+['U','V'].map((label,i)=>'<label>'+label+' 向次数<input id="d'+i+'" type="number" min="2" max="5" value="'+part().degree[i]+'"></label><label>'+label+' 向结点向量<input id="k'+i+'" value="'+esc(part().knots[i].join(' '))+'"></label>').join('')+submit('apply','检查并应用'));break
  case 'split':modal('拆分片 '+(which+1),'<p>在当前片内沿 U 插入结点，将控制网拆成两片。两侧共享同一条边界。要求完整 U 域，最多 6 片。</p><label>U 参数<input id="at" type="number" value="0.5" min=".001" max=".999" step="any"></label>'+submit('splitgo','保形拆分并重建'));break
  case 'match':modal('沿 U 匹配切向','<p>按曲面顺序，用前一片尾部推算下一片的前两排控制点和权重，匹配齐次一阶导数。操作会改变曲面形状，可用撤销恢复。</p>'+submit('matchgo','匹配并重建'));break
  case 'contour':modal('外边界与孔洞','<p>沿 Z 方向投影裁剪。用毫米填写 XY 坐标，轮廓自动闭合，外边界留 [] 可恢复完整范围。请避免自交、孔洞相交和越界。</p><label>多边形外轮廓 · 3 至 64 点<textarea class="loop" id="outline">'+esc(key(s.outline||[]))+'</textarea></label><label>圆孔或多边形孔 · 最多 12 个<textarea class="loop" id="holes">'+esc(key(s.holes||[]))+'</textarea></label><p>示例  [{"center":[-20,0],"diameter":8},{"points":[[10,-5],[24,-5],[17,8]]}]</p>'+submit('cutgo','检查并裁剪'));break
  case 'apply':case 'refine':case 'splitgo':case 'matchgo':case 'cutgo':{
   valid()
   let next=copy(s),refine
   const list=[next,...(next.patches||[])]
   if(op==='apply'&&$('#payload'))next=JSON.parse($('#payload').value)
   else if(op==='apply'){
    for(const [i,p] of list.entries())for(const j of [0,1]){
     if(j===0&&i!==which)continue
     p.degree[j]=$('#d'+j).valueAsNumber
     p.knots[j]=$('#k'+j).value.trim().split(/[\s,，]+/).map(Number)
    }
   }else if(op==='matchgo')refine=['match',1]
   else if(op==='cutgo'){
    for(const k of ['outline','holes']){
     const v=JSON.parse($('#'+k).value)
     if(!Array.isArray(v))throw Error('裁剪参数需为数组')
     if(v.length)next[k]=v;else delete next[k]
    }
   }else if(op==='refine'&&$('#direction').value==='v')refine=['v',$('#knot').valueAsNumber]
   else{
    const action=op==='splitgo'?['split',$('#at').valueAsNumber]:['u',$('#knot').valueAsNumber]
    const single=(await api('surface',{surface:solo(part()),refine:action})).surface
    list.splice(which,1,solo(single),...(single.patches||[]))
    next={...next,...list[0],patches:list.slice(1)}
   }
   const r=await api('surface',{surface:next,...(refine?{refine}:{})})
   dialog.close();checkpoint();s=r.surface;editor();await rebuild()
   break
  }
  case 'probe':case 'center':{
   valid()
   const request=op==='probe'?{probe:[$('#u').valueAsNumber,$('#v').valueAsNumber]}:{}
   if(stale())await rebuild()
   const a=(await api('surface',{surface:solo(part()),...request})).analysis
   probe(a);break
  }
 }
}
const project=([x,y,z])=>{
 const p=new T.Vector3(x,y,z).applyMatrix4(model.group.matrixWorld).project(model.camera)
 return [(1+p.x)*model.w/2,(1-p.y)*model.h/2]
}
const drawViewer=model.draw.bind(model)
model.draw=now=>{
 drawViewer(now)
 if(!s||!model.w)return
 const net=$('#net');let svg=''
 if(toggled('netToggle')){
  const q=part().poles.map(r=>r.map(project))
  const path=(r,c)=>'<polyline fill="none" stroke="'+c+'" stroke-width="1.3" stroke-opacity=".82" points="'+r.map(p=>p.join(',')).join(' ')+'"/>'
  svg=q.map(r=>path(r,'#237bba')).join('')+q[0].map((_,j)=>path(q.map(r=>r[j]),'#207c76')).join('')
  for(const [i,p] of patches().entries())if(i!==which){
   const other=p.poles.map(r=>r.map(project))
   svg+='<g opacity=".47" stroke-dasharray="4,3">'+other.map(r=>path(r,'#455b71')).join('')+other[0].map((_,j)=>path(other.map(r=>r[j]),'#455b71')).join('')+'</g>'
  }
  for(const [i,r] of q.entries())for(const [j,[x,y]] of r.entries()){
   const active=selection[0]===i&&selection[1]===j
   svg+='<circle data-p="'+i+','+j+'" cx="'+x+'" cy="'+y+'" r="'+(active?6:4.5)+'" stroke-width="1.6" stroke="'+(active?'#a34604':'#154480')+'" fill="'+(active?'#ffb74a':'white')+'"/>'
  }
 }
 if(sample&&!stale()&&toggled('normal')){
  const [x,y]=project(sample.point)
  const [u,v]=project(sample.point.map((q,i)=>q+sample.normal[i]*24/ratio))
  svg+='<path d="M'+x+' '+y+' L'+u+' '+v+'" stroke="#c62e51" stroke-width="2"/><circle cx="'+x+'" cy="'+y+'" r="4" stroke="white" fill="#c62e51"/><text x="'+(u+3)+'" y="'+v+'" fill="#b22344" font-weight="600">N</text>'
 }
 net.innerHTML=svg
}
const net=$('#net')
net.onpointerdown=e=>{
 if(!e.target.dataset.p||busy||e.button!==0)return
 select(...e.target.dataset.p.split(',').map(Number))
 const [x,y,z]=point(),[a,b]=project(point())
 const directions=[[x+1,y,z],[x,y+1,z],[x,y,z+1]].map(p=>{const [u,v]=project(p);return [u-a,v-b]})
 drag={start:[x,y,z],x:e.clientX,y:e.clientY,directions,xy:e.shiftKey}
 net.setPointerCapture(e.pointerId)
}
net.onpointermove=e=>{
 if(!drag)return
 const {start,directions,xy}=drag,dx=e.clientX-drag.x,dy=e.clientY-drag.y
 if(!drag.moved&&Math.hypot(dx,dy)<3)return
 const [[a,b],[c,d],[u,v]]=directions
 const det=a*d-b*c,h=u*u+v*v
 if(xy?Math.abs(det)<1e-5:h<1e-5){toast('请切换至等轴测视角');return}
 if(!drag.moved){checkpoint();drag.moved=true}
 const delta=xy?[(dx*d-c*dy)/det,(a*dy-b*dx)/det,0]:[0,0,(u*dx+v*dy)/h]
 delta.forEach((m,k)=>{if(m)point()[k]=Math.max(-5000,Math.min(5000,num(start[k]+m,3)))})
 linkPole();select(...selection);status()
}
net.onlostpointercapture=()=>{
 if(drag?.moved)work('重建曲面并核验 STEP…',()=>rebuild())
 drag=null
}
$('#editor').addEventListener('change',e=>{
 if(!s||busy)return
 if(e.target.id==='which'){which=Number(e.target.value);selection=[1,1];editor();return}
 if(e.target.id==='grade'){checkpoint();s.join=e.target.value;status();return}
 const el=e.target,k=el.dataset.field
 if(!k||busy)return
 if(!el.checkValidity()){el.reportValidity();return}
 checkpoint()
 if(k==='h')patches().forEach(p=>p.thickness=el.valueAsNumber)
 else if(k[0]==='p'){point()[+k[1]]=el.valueAsNumber;linkPole()}
 else if(+k[1]>=2)patches().forEach(p=>p.trim[+k[1]]=el.valueAsNumber)
 else part().trim[+k[1]]=el.valueAsNumber
 status()
})
$('#close').onclick=()=>dialog.close()
dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault()})
document.addEventListener('click',e=>{
 const btn=e.target.closest('button')
 if(!btn||busy||btn.id==='close')return
 if(btn.dataset.p){select(...btn.dataset.p.split(',').map(Number));return}
 if(btn.dataset.view){model.snap(btn.dataset.view);return}
 if(btn.dataset.side){document.body.classList.toggle('no'+btn.dataset.side);return}
 if(['zebra','normal','edges','netToggle'].includes(btn.id)){
  btn.classList.toggle('on');model.edge=toggled('edges');stripe();return
 }
 work('正在处理自由曲面…',()=>act(btn.dataset.action||btn.id))
})
window.waoUnsaved=()=>busy||!!s&&dirty()
window.addEventListener('beforeunload',e=>{if(window.waoUnsaved()){e.preventDefault();e.returnValue=''}})
if(!model.renderer){$('#zebra').disabled=true;$('#zebra').title='斑马纹需要 WebGL 2'}
if(innerWidth<=970)document.body.classList.add('noleft')
if(innerWidth<=740)document.body.classList.add('noright')
work('生成自由曲面实体…',async()=>{
 const openId=new URLSearchParams(location.search).get('id')
 await begin(openId?await api('inspect',{id:openId}):null)
})

