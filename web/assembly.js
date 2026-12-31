import {T,icons} from './vendor.js'
import {Viewer} from './viewer.js'
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)]
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const icon=k=>`<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${(icons[k]||icons.Box).map(([tag,o])=>'<'+tag+' '+Object.entries(o).map(([k,v])=>k+'="'+v+'"').join(' ')+'/>').join('')}</svg>`
$$('[data-i]').forEach(e=>e.outerHTML=icon(e.dataset.i))
const fmt=(v,n=3)=>Number(v).toLocaleString('zh-CN',{maximumFractionDigits:n})
const clone=x=>JSON.parse(JSON.stringify(x))
const dialog=$('dialog')
const line=(a,b)=>`<div class="line"><span>${a}</span><b>${b}</b></div>`
const block=(a,b,c='')=>`<div class="block"><div class="sectionhead">${a}<span>${c}</span></div>${b}</div>`
const field=(a,b)=>`<label class="field"><span>${a}</span>${b}</label>`
const row=(...args)=>'<div class="row">'+args.join('')+'</div>'
const btn=(a,t,i,c='outline')=>`<button data-a="${a}" class="${c}">${icon(i)}${t}</button>`
const input=(id,val,size=64)=>`<input id="${id}" maxlength="${size}" value="${esc(val)}">`
const select=(id,choices,val)=>`<select id="${id}">${choices.map(([k,v])=>`<option value="${esc(k)}" ${k===val?'selected':''}>${esc(v)}</option>`).join('')}</select>`
const modes={ground:'固定于世界',free:'自由定位',rigid:'刚性配合',hinge:'转动副',slider:'移动副',coaxial:'同轴配合',planar:'平面配合',ball:'球铰配合'}
const fields=['x','y','z','rx','ry','rz']
const freedom={ground:[],free:fields,rigid:[],hinge:['rz'],slider:['z'],coaxial:['z','rz'],planar:['x','y','rz'],ball:['rx','ry','rz']}
const axes={x:'X 位移',y:'Y 位移',z:'Z 位移',rx:'X 转角',ry:'Y 转角',rz:'Z 转角'}
const core={'$flange':'凸台法兰','$sleeve':'翻边轴套','$shaft':'横孔转轴'}
const palette=['#91abc8','#dea052','#7087a3','#73b7b5','#cc8796','#a097c9']
let busy=false,changed=false,selected=0,items=[],base=null,name='',plan=null,report=null,example=[],hidden=new Set()
let frame=0,timer=null,toastTimer,exploded=false,dirty=false,lastText='',undo=[],redo=[]
const assets=new Map(),meshFiles=new Map()
const api=async(op,data={})=>{
 const r=await (await fetch('/api/'+op,{method:'POST',headers:{'Content-Type':'application/json','X-WAO':'workbench','X-WAO-Language':document.documentElement?.lang||'zh'},body:JSON.stringify(data)})).json()
 if(!r.ok)throw Error(r.message||'本机请求失败')
 return r
}
function toast(text){
 clearTimeout(toastTimer);$('#msg').textContent=text;$('#msg').hidden=false;toastTimer=setTimeout(()=>$('#msg').hidden=true,3800)
}
function error(e){
 const node=$(dialog.open?'#modalError':'#problem')
 node.hidden=false;node.textContent=e.message||String(e)
}
function modal(title,html){
 $('#modalTitle').textContent=title;$('#box').innerHTML=html;$('#modalError').hidden=true
 if(!dialog.open)dialog.showModal()
 dialog.scrollTop=0
}
async function work(label,fn){
 if(busy)return
 busy=true;stop()
 $('#busy span').textContent=label;$('#busy').hidden=false
 const locks=dialog.open?[...dialog.querySelectorAll('button:enabled')]:[]
 locks.forEach(b=>b.disabled=true)
 try{return await fn()}finally{busy=false;$('#busy').hidden=true;locks.forEach(b=>b.disabled=false)}
}
async function sourceMesh(ref){
 const old=ref.part.startsWith('$')
 const path=old?'/file/R0001/mesh.json':'/studio-file/'+ref.part+'/'+ref.revision+'/mesh.json'
 if(!meshFiles.has(path)){
  const raw=await fetch(path)
  if(!raw.ok)throw Error('零件显示网格不可用 · '+ref.name)
  if(meshFiles.size>=24)meshFiles.delete(meshFiles.keys().next().value)
  meshFiles.set(path,await raw.json())
 }
 return meshFiles.get(path)[old?ref.part.slice(1):'flange']
}
const v3=T.Vector3
const asColor=s=>new v3(...[1,3,5].map(k=>parseInt(s.slice(k,k+2),16)/255))
class AssemblyView extends Viewer {
 async rebuild(solution,fit){
  const models=[]
  for(const ref of solution.bom)models.push(await sourceMesh(ref))
  this.parts=Object.create(null);this.visible=Object.create(null)
  super.load({flange:models[0]},{material:'steel',outer:118,thickness:20,rise:6})
  const proto=this.parts.flange,unique=[proto]
  const material=proto.material
  this.group.remove(proto);delete this.parts.flange
  for(let i=1;i<models.length;i++){
   let p=models[i],g=new T.BufferGeometry()
   g.setAttribute('position',new T.Float32BufferAttribute(p.positions,3))
   g.setAttribute('normal',new T.Float32BufferAttribute(p.normals,3))
   const mesh=new T.Mesh(g,material)
   const lines=[]
   for(let e of p.edges)for(let j=0;j<e.length-3;j+=3)lines.push(...e.slice(j,j+6))
   const wire=new T.BufferGeometry()
   wire.setAttribute('position',new T.Float32BufferAttribute(lines,3))
   mesh.add(new T.LineSegments(wire,proto.children[0].material))
   unique.push(mesh)
  }
  for(const e of solution.order){
   const m=unique[e.ref].clone()
   m.material=material.clone();m.name=e.key;m.matrixAutoUpdate=false
   this.parts[e.key]=m;this.group.add(m)
  }
  material.dispose()
  const low=[Infinity,Infinity,Infinity],high=low.map(x=>-x)
  for(const pose of [solution.pose,...solution.frames])for(const b of pose.boxes){
   for(let i=0;i<3;i++){low[i]=Math.min(low[i],b[i]);high[i]=Math.max(high[i],b[i+3])}
  }
  this.center=low.map((l,i)=>(l+high[i])/2)
  this.ratio=110/Math.max(0.001,...low.map((l,i)=>high[i]-l))
  this.points=[];this.measuring=false;$('#view').classList.remove('measure')
  $('[data-a=measure]').classList.remove('on')
  if(fit)this.snap('iso')
 }
 apply(){
  if(!plan)return
  const pose=frame?plan.frames[frame-1]:plan.pose
  const hits=hitKeys()
  const k=this.ratio*(exploded?.67:1)
  for(let i=0;i<plan.order.length;i++){
   const entry=plan.order[i],m=this.parts[entry.key],instance=items[entry.seed]
   if(!m||!instance)continue
   const r=pose.matrices[i],b=pose.boxes[i]
   const t=[0,1,2].map(j=>k*(r[j*4+3]-this.center[j])+(j===2?13:0))
   if(exploded){
    const delta=new v3(...[0,1,2].map(j=>(b[j]+b[j+3])/2-this.center[j]))
    if(delta.length()<1e-4)delta.set(0,0,1)
    delta.normalize().multiplyScalar(24)
    t[0]+=delta.x;t[1]+=delta.y;t[2]+=delta.z+((i+.5)/plan.order.length-.5)*36
   }
   m.matrix.set(k*r[0],k*r[1],k*r[2],t[0],k*r[4],k*r[5],k*r[6],t[1],k*r[8],k*r[9],k*r[10],t[2],0,0,0,1)
   m.matrixWorldNeedsUpdate=true
   m.material.uniforms.paint.value.copy(asColor(hits.has(entry.key)?'#e75a48':instance.color||palette[entry.seed%palette.length]))
   this.visible[entry.key]=!hidden.has(instance.key)
  }
  this.highlight=items[selected]?.key||''
  this.points=[];this.invalidate()
 }
}
const view=new AssemblyView($('#view'),key=>{
 if(busy||dirty||!plan)return
 const e=plan.order.find(o=>o.key===key)
 if(e){selected=e.seed;editor();tree();view.apply();if(innerWidth<740)document.body.classList.remove('noright')}
},d=>toast(d==null?'请选择第二点':'网格近似距离 '+fmt(d/view.ratio)+' mm'))
function hitKeys(){
 if(!report)return new Set()
 return new Set((frame?report.frames[frame-1]:report).collisions.flatMap(c=>[c.a,c.b]))
}
function tree(){
 const hits=hitKeys()
 $('#list').innerHTML=items.map((x,i)=>{
  const entry=plan?.order.find(e=>e.seed===i)
  const title=Object.hasOwn(core,x.part)?core[x.part]:(entry?plan.bom[entry.ref]?.name:x.part)
  const hit=plan?.order.some(e=>e.seed===i&&hits.has(e.key))
  return `<div class="row ${selected===i?'active':''} ${hidden.has(x.key)?'faded':''} ${hit?'hit':''}">
  <button class="part" data-select="${i}"><b class="partchip" style="background:${esc(x.color||palette[i%palette.length])}"></b><span>${esc(title)} ${x.pattern?' × '+x.pattern.count:''}
  <small>${esc(x.key)} · ${modes[x.mate?.type||'ground']}</small></span></button>
  <button class="eye" data-visible="${i}" title="显示或隐藏">${icon(hidden.has(x.key)?'EyeOff':'Eye')}</button></div>`
 }).join('')+btn('add','插入组件','Plus','add-row')
 $('#summary').innerHTML=line('实例 / 零件种类',plan?plan.order.length+' / '+plan.bom.length:'—')+line('独立自由度',plan?plan.total_dof:'—')+line('累计体积',report?fmt(report.volume_mm3,1)+' mm³':'—')+
 row(btn('bom','物料','Table'),btn('preview','干涉检查','Scan'))
}
function vec(label,key,value,free=['x','y','z'],axes=['x','y','z']){
 return `<div class="vtitle">${label}</div><div class="vec">${axes.map((a,i)=>`<label><span>${a.toUpperCase()}</span><input aria-label="${label} ${a}" data-v="${key}" data-n="${i}" type="number" step="any" ${free.includes(a)?'':'disabled'} value="${value?.[i]??0}"></label>`).join('')}</div>`
}
function editor(){
 const p=items[selected]
 if(!p){$('#editor').innerHTML=block('新建装配',btn('add','插入第一个组件','Plus'));return}
 const mate=p.mate||{type:'ground'},m=mate.type,independent=['ground','free'].includes(m)
 const free=m==='ground'?fields:freedom[m]
 const parents=items.filter(v=>v!==p).map(x=>[x.key,x.key])
 const driver=items.find(x=>x.drive)
 const pat=p.pattern,d=p.drive
 const more=`<details ${mate.target||mate.axis||mate.pivot||mate.local?'open':''}><summary>基准原点与方向</summary>
 <p>父件和子件分别定义配合坐标系。角度按固定 X、Y、Z 轴旋转，位移相对于父基准。</p>
 ${vec('父件基准点 · mm','mate.target',mate.target)}${vec('父件基准方向 · °','mate.axis',mate.axis)}
 ${vec('本件基准点 · mm','mate.pivot',mate.pivot)}${vec('本件基准方向 · °','mate.local',mate.local)}</details>`
 $('#editor').innerHTML=block('组件 · '+esc(p.key),row(`<input title="显示颜色" aria-label="显示颜色" type="color" id="color" value="${p.color||palette[selected%palette.length]}">`,btn('replace','替换','RefreshCw'),btn('copy','复制','Copy'),btn('remove','移除','Trash2'))+line('来源',esc(p.part)+' / '+esc(p.revision)),(plan?.dof[selected]??'—')+' DOF')+
 block('定位与配合',field('配合类型',select('mate',Object.entries(modes).filter(([k])=>parents.length||['ground','free'].includes(k)),m))+
 (independent?'':field('父组件',select('parent',parents,mate.parent)))+
 vec(independent?'全局位移 · mm':'沿基准轴位移 · mm','xyz',p.xyz,free)+vec('旋转 · °','rpy',p.rpy,free,fields.slice(3))+
 (independent?'':more)+(!free.length?'<p>刚性锁定全部自由度。通过基准调整相对位置。</p>':''))+
 block('实例阵列',field('排列方式',select('pattern',[['none','单个'],['linear','线性阵列'],['polar','圆周阵列']],pat?.type||'none'))+
 (pat?field('总数量',`<input type="number" id="count" min="2" max="512" value="${pat.count}">`)+
 (pat.type==='linear'?vec('父坐标系步距 · mm','pattern.delta',pat.delta):vec('绕父 Z 轴旋转中心 · mm','pattern.center',pat.center))+'<p>阵列副本共用配合参数。下级组件只跟随首件。</p>':''))+
 block('运动分析',driver&&driver!==p?`<p>当前驱动组件为 ${esc(driver.key)}。请先在该组件关闭驱动。</p>`:
 !freedom[m].length?'<p>选择含自由度的配合以启用运动驱动。</p>':
 field('驱动方向',select('drive',[['none','关闭'],...freedom[m].map(k=>[k,axes[k]])],d?.field||'none'))+
 (d?['start','end','steps'].map((k,i)=>field(['起点','终点','采样数'][i],`<input data-drive="${k}" type="number" step="any" value="${d[k]}">`)).join('')+'<p>按 2–16 个离散位置求解。位置之间可能发生未检出的碰撞。</p>':''))
}
function sync(){
 $('#title').textContent=name
 $('#revision').textContent=base?.revision||'草稿'
 $('#dirty').textContent=dirty?'参数已改，定位后更新预览':changed||!base?'当前装配尚未保存':'已保存 · '+base.revision
 $('#health').textContent=dirty?'显示上次求解结果':plan?plan.order.length+' 个实例 · '+plan.total_dof+' 自由度 · '+(report?report.status==='interference'?'检测到干涉':'检查位置未发现干涉':'已定位，干涉待检查'):'请插入组件'
 $('#health').className=dirty?'warn':report?report.status==='interference'?'bad':'ok':''
 $('[data-a=undo]').disabled=!undo.length
 $('[data-a=redo]').disabled=!redo.length
 $('[data-a=verify]').disabled=!base
 $('#kernel').textContent='Rattle · rustc 兼容 / '+(view.renderer?'WebGL 2':'CPU')
 $('#motion').hidden=!plan?.drive||dirty
 document.body.classList.toggle('assembly',!$('#motion').hidden)
 if(plan?.drive){
  const d=plan.drive
  $('#driver').textContent=d.key+' · '+d.field.toUpperCase()
  $('#frame').max=d.steps;$('#frame').value=frame
  $('#value').textContent=!frame?'静态':fmt(d.start+(d.end-d.start)*(frame-1)/(d.steps-1),1)+(d.field.length===2?'°':' mm')
 }
 const hit=report&&(frame?report.frames[frame-1]:report).collisions.length
 $('#verdict').className='pill '+(dirty?'warn':!report?'':hit?'bad':'ok')
 $('#verdict').textContent=dirty?'重新定位':!report?'检查干涉':hit?'干涉 '+hit+' 对':frame?'本帧无干涉':'静态无干涉'
}
function stop(){clearInterval(timer);timer=null;$('[data-a=play]').innerHTML=icon('Play')}
function pose(n){frame=n;view.apply();tree();sync()}
function remember(){
 undo.push(clone({items,selected}));if(undo.length>40)undo.shift()
 redo=[]
}
async function render(data,fit=true){
 await view.rebuild(data.plan,fit)
 plan=data.plan;report=data.report||null;frame=0;dirty=false
 $('#problem').hidden=true
 lastText=JSON.stringify(items)
 tree();editor();view.apply();sync()
}
async function load(data){
 const next=data.instances
 await view.rebuild(data.plan,true)
 name=data.name;base={id:data.id,revision:data.revision}
 selected=0;items=next;changed=dirty=false;hidden.clear();undo=[];redo=[];frame=0;plan=data.plan;report=data.report
 lastText=JSON.stringify(items)
 exploded=false;$('[data-a=explode]').classList.remove('on')
 tree();editor();view.apply();sync();dialog.close();$('#problem').hidden=true
}
async function update(next,idx=selected,history=true,fit=false){
 const res=await api('asm_solve',{instances:next})
 if(history)remember()
 items=next;selected=idx;changed=true
 await render(res,fit)
}
function mark(){
 stop();dirty=JSON.stringify(items)!==lastText;changed=true;sync();$('#problem').hidden=true
}
function requireFresh(){if(dirty)throw Error('请先点击「定位」，检查当前配合与坐标')}
async function inputChange(el){
 const p=items[selected]
 if(!p)return
 const n=el.valueAsNumber,v=el.value
 const coord=el.dataset.v
 if(!coord&&!el.dataset.drive&&!['mate','parent','pattern','count','drive','color'].includes(el.id))return
 if(el.type==='number'&&!Number.isFinite(n))throw Error('请输入有效数值')
 remember()
 if(coord){
  const [a,b]=coord.split('.'),target=b?p[a]:p
  target[b||a]??=[0,0,0]
  target[b||a][+el.dataset.n]=n
 }else if(el.dataset.drive)p.drive[el.dataset.drive]=n
 else if(el.id==='mate'){
  p.mate={type:v}
  if(!['ground','free'].includes(v)){
   p.mate.parent=items.find(x=>x!==p).key;p.xyz=[0,0,0];p.rpy=[0,0,0]
  }
  delete p.drive
 }else if(el.id==='parent')p.mate.parent=v
 else if(el.id==='pattern'){
  if(v==='none')delete p.pattern
  else p.pattern=v==='linear'?{type:v,count:3,delta:[120,0,0]}:{type:v,count:4,center:[-80,0,0]}
 }else if(el.id==='count')p.pattern.count=n
 else if(el.id==='drive'){
  if(v==='none')delete p.drive
  else p.drive={field:v,start:0,end:v.length===1?25:180,steps:9}
 }else if(el.id==='color')p.color=v
 mark()
 if(el.type==='select-one'){const pos=$('#editor').scrollTop;editor();$('#editor').scrollTop=pos}
}
function guarded(fn){return async(...args)=>{try{await fn(...args)}catch(e){error(e)}}}
function unique(){
 let i=1;while(items.some(x=>x.key==='p'+i))i++
 return 'p'+i
}
function freshName(){return 'asm'+Date.now().toString(36)}
function discard(){return !changed||confirm('放弃当前未保存的装配更改？')}
let insertMode='add',available=[],revisions=[]
async function choose(mode){
 if(mode!=='new')requireFresh()
 insertMode=mode
 const projects=(await api('studio_list')).projects
 available=[...projects,...Object.entries(core).map(([id,name])=>({id,name,revision:'R0001'}))]
 const title={add:'插入组件',new:'新建装配',replace:'替换零件或切换版本'}[mode]
 const ref=mode==='replace'?items[selected]:null
 modal(title,'<p>装配引用明确的已保存版本。零件更新后可用「替换」切换版本。</p>'+
 field('零件',select('part',available.map(e=>[e.id,e.name+' · '+e.id]),ref?.part||available[0].id))+
 '<div id="revOptions"></div>'+
 (mode!=='replace'?field('实例编号',input('key',mode==='new'?'base':unique(),24)):'')+
 (mode==='new'?field('装配名称',input('newName','新建装配')):'')+
 (mode==='add'?field('初始 X · mm','<input id="pos" type="number" value="0" step="any">'):'')+
 row(btn('insert',mode==='replace'?'替换并定位':'插入并定位','Plus','primary'))+
 (mode==='new'?row(btn('example','载入转动副示例','Boxes')):'')+
 '<p>需要更多零件时，先在零件工作台建模并保存。参考版本不会随零件修改自动变动。</p>')
 await refreshRev(ref?.revision)
}
let revisionToken=0
async function refreshRev(prior){
 const token=++revisionToken
 const id=$('#part').value
 $('#revOptions').innerHTML='<p>读取版本…</p>'
 $('[data-a=insert]').disabled=true
 const options=id.startsWith('$')?[['R0001','R0001']]:
  (await api('studio_inspect',{id})).history.map(e=>[e.revision,e.revision+' · '+e.note])
 if(token!==revisionToken||!$('#revOptions'))return
 revisions=options
 $('#revOptions').innerHTML=field('零件版本',select('pRev',options,prior||options[0][0]))
 $('[data-a=insert]').disabled=false
}
async function startDraft(next,title){
 const data=await api('asm_solve',{instances:next})
 base=null;items=next;selected=0;name=title;undo=[];redo=[];changed=true;hidden.clear()
 exploded=false;$('[data-a=explode]').classList.remove('on')
 await render(data)
 dialog.close()
}
function hitsTable(hits){
 if(!hits.length)return '<p class="ok">此姿态未发现高于阈值的实体重叠。</p>'
 return '<table><tr><th>组件 A</th><th>组件 B</th><th>干涉体积 mm³</th></tr>'+hits.map(h=>`<tr><td>${esc(h.a)}</td><td>${esc(h.b)}</td><td>${fmt(h.volume_mm3,6)}</td></tr>`).join('')+'</table>'
}
function reportModal(){
 const frames=report.frames.map((r,i)=>[i+1,r])
 const checks=[[0,report],...frames]
 modal('干涉检查 · '+(frame?'采样 '+frame:'静态'),line('实例配对',report.pairs)+
 line('静态精确布尔检查',report.tested+' 对')+
 (frames.length?line('运动采样发生干涉',frames.filter(([,r])=>r.collisions.length).length+' / '+frames.length+' 帧'):'')+
 hitsTable((frame?report.frames[frame-1]:report).collisions)+
 (frames.length?'<h4>逐帧查看</h4><div class="row">'+checks.map(([i,r])=>`<button class="outline ${r.collisions.length?'bad':'ok'}" data-frame="${i}">${i||'静态'} · ${r.collisions.length} 对</button>`).join('')+'</div>':'')+
 '<p>对候选包围盒用 OCCT 计算公共实体。高于 0.000001 mm³ 记为干涉。仅检查静态和离散采样位置，未覆盖连续运动、变形或制造偏差。隐藏组件仍参与计算。</p>')
}
async function changeHistory(back){
 const from=back?undo:redo,to=back?redo:undo
 if(!from.length)return
 to.push(clone({items,selected}))
 const prev=from.pop()
 items=prev.items;selected=prev.selected;editor();mark()
 if(!dirty){tree();view.apply();return}
 await work('重算配合…',async()=>render(await api('asm_solve',{instances:items})))
}
const actions={
 left(){document.body.classList.toggle('noleft')},
 right(){document.body.classList.toggle('noright')},
 close(){dialog.close()},
 new(){if(discard())return choose('new')},
 add(){return choose('add')},
 replace(){return choose('replace')},
 example(){return work('解算转动副…',()=>startDraft(clone(example),'法兰转轴 · 装配示例'))},
 undo(){return changeHistory(true)},redo(){return changeHistory(false)},
 async insert(){
  const item={part:$('#part').value,revision:$('#pRev').value}
  if(!revisions.some(r=>r[0]===item.revision))throw Error('请选择有效版本')
  if(insertMode==='new'){
   const first={...item,key:$('#key').value.trim(),mate:{type:'ground'}}
   return work('创建装配…',()=>startDraft([first],$('#newName').value.trim()||'新建装配'))
  }
  const next=clone(items)
  if(insertMode==='replace')Object.assign(next[selected],item)
  else next.push({...item,key:$('#key').value.trim(),xyz:[$('#pos').valueAsNumber,0,0],mate:{type:'free'}})
  await work('定位组件…',()=>update(next,insertMode==='replace'?selected:next.length-1,true,true))
  dialog.close()
 },
 async copy(){
  requireFresh()
  const p=clone(items[selected]),m=plan.pose.matrices[plan.order.findIndex(e=>e.seed===selected)]
  p.key=unique();p.mate={type:'free'};p.xyz=[m[3]+60,m[7],m[11]]
  p.rpy=[0,0,0];delete p.drive;delete p.pattern
  await work('复制组件…',()=>update([...items,p],items.length,true,true))
 },
 async remove(){
  requireFresh()
  if(items.length===1)throw Error('装配至少需要保留一个组件')
  if(items.some(x=>x.mate?.parent===items[selected].key))throw Error('此组件仍被其他配合引用，请先解除引用')
  await work('移除组件…',()=>update(items.filter((_,i)=>i!==selected),Math.max(0,selected-1),true,true))
 },
 async solve(){await work('计算配合与运动…',async()=>render(await api('asm_solve',{instances:items})))},
 async preview(){
  await work('按姿态检查实体干涉…',async()=>render(await api('asm_preview',{instances:items})))
  reportModal()
 },
 report(){stop();if(dirty)return actions.solve();if(!report)return actions.preview();reportModal()},
 save(){
  modal('保存装配版本',field('装配名称',input('name',name))+
   (base?line('当前版本',esc(base.id)+' / '+base.revision):field('项目 ID',input('id',freshName(),24)))+
   field('修改说明',input('note','',240))+
   '<p>保存会重算配合与干涉，写入带组件结构的 STEP 和 BOM，并回读全部实例。存在干涉的设计将保留风险标记。</p>'+
   row(btn('commit','检查并保存','Save','primary'))+(base?row(btn('saveas','另存为新装配','Copy')):''))
 },
 saveas(){modal('另存装配',field('名称',input('name',name+' · 副本'))+field('项目 ID',input('id',freshName(),24))+field('说明',input('note','',240))+row(btn('commit','检查并保存','Save','primary')))},
 async commit(){
  const payload={name:$('#name').value,id:$('#id')?.value.trim()||base?.id,instances:items,note:$('#note').value}
  if(!$('#id'))payload.base=base.revision
  await work('重建装配、检查干涉并回读 STEP…',async()=>load(await api('asm_commit',payload)))
  toast('已保存 '+base.revision)
  if(report.status==='interference')reportModal()
 },
 async open(){
  const r=await api('asm_list')
  modal('打开装配',r.projects.length?r.projects.map(v=>`<button class="entry" data-open="${v.id}"><span>${esc(v.name)}<br><small>${v.id} · ${v.count} 个实例</small></span><span class="grow"></span><small>${v.revision}</small></button>`).join(''):'<p>当前还没有已保存的装配。</p>'+row(btn('new','新建装配','Plus')))
 },
 async history(){
  if(!base)return actions.open()
  const latest=await api('asm_inspect',{id:base.id})
  modal('版本历史 · '+esc(base.id),row(btn('reload','加载最新版','RefreshCw'))+latest.history.map(v=>`<div class="item-card"><b>${v.revision} · ${esc(v.note)}</b><p>${esc(v.actor)}　${esc(v.time)} · ${v.count} 个实例</p><button class="outline" data-restore="${v.revision}">恢复为新版本</button></div>`).join(''))
 },
 async reload(){if(discard())await work('读取最新装配…',async()=>load(await api('asm_inspect',{id:base.id})))},
 json(){
  modal('装配 JSON','<p>可直接粘贴 AI 生成的 instances 数组或已保存的 spec.json。先在本机求解，应用后仍须保存。</p><textarea id="raw" aria-label="实例定义" spellcheck="false"></textarea>'+
   row(btn('grammar','显示配合语法','SquareTerminal'),btn('parse','替换草稿并求解','RefreshCw','primary'))+'<pre id="grammar" hidden></pre>')
  $('#raw').value=JSON.stringify({instances:items},null,2)
 },
 async grammar(){
  const g=await api('asm_describe')
  $('#grammar').textContent=JSON.stringify(g,null,2);$('#grammar').hidden=false
 },
 async parse(){
  const obj=JSON.parse($('#raw').value)
  await work('验证设计数据…',()=>update(Array.isArray(obj)?obj:obj.instances,0,true,true))
  dialog.close()
 },
 bom(){
  requireFresh()
  modal('物料清单 · 当前草稿','<table><tr><th>组件</th><th>版本</th><th>数量</th><th>单件 mm³</th></tr>'+
    plan.bom.map(b=>`<tr><td>${esc(Object.hasOwn(core,b.part)?core[b.part]:b.name)}<br>${esc(b.part)}</td><td>${b.revision}</td><td>${b.count}</td><td>${fmt(b.volume_mm3)}</td></tr>`).join('')+
    '</table>'+line('实例合计',plan.order.length)+line('累计体积',fmt(plan.bom.reduce((n,b)=>n+b.count*b.volume_mm3,0))+' mm³')+
    '<p>按零件编号及引用版本分组。累计体积包含重叠区域。保存后可导出明细 CSV。</p>')
 },
 async verify(){
  if(!base)throw Error('请先保存装配版本')
  await work('重新读取装配 STEP…',async()=>{
   const v=(await api('asm_verify',base)).step
   modal('装配 STEP 复核 · '+base.revision,line('有效实体',v.solids)+line('总体积',fmt(v.volume_mm3,6)+' mm³')+line('回读体积差',fmt(v.volume_error_mm3,9)+' mm³')+line('最大包围盒坐标向量差',fmt(v.max_bbox_error_mm,9)+' mm')+'<p>校验文件摘要，并以同一 OCCT 内核复核各实例体积和包围盒。只验证已保存版本。</p>')
  })
 },
 export(){
  if(!base)return actions.save()
  const files={'assembly.step':'装配 STEP','bom.csv':'物料清单','motion.csv':'姿态与干涉','spec.json':'设计 JSON','plan.json':'配合计划','report.json':'检查结果','project.zip':'工程包与组件'}
  modal('导出 · '+base.revision,(changed?'<p class="warn">当前存在未保存的更改，以下链接仅指向已保存版本。</p>':'')+
   '<div class="files">'+Object.entries(files).map(([f,t])=>`<a class="btn" download="${base.id}-${base.revision}-${f}" href="/assembly-file/${base.id}/${base.revision}/${f}">${icon('Download')}${t}</a>`).join('')+'</div>'+row(btn('verify','回读 STEP','RefreshCw')))
 },
 explode(){
  requireFresh()
  if(view.measuring)actions.measure()
  exploded=!exploded;$('[data-a=explode]').classList.toggle('on',exploded);view.apply()
  if(exploded)toast('仅改变显示位置，干涉检查使用实际配合位置')
 },
 play(){
  requireFresh()
  if(timer){stop();return}
  if(!plan?.drive)return
  if(view.measuring)actions.measure()
  $('[data-a=play]').innerHTML=icon('Pause')
  pose(frame%plan.drive.steps+1)
  timer=setInterval(()=>pose(frame%plan.drive.steps+1),350)
 },
 reset(){stop();pose(0)},
 measure(){
  stop();if(exploded)actions.explode()
  view.measuring=!view.measuring;view.points=[];view.invalidate()
  $('#view').classList.toggle('measure',view.measuring)
  $('[data-a=measure]').classList.toggle('on',view.measuring)
  if(view.measuring)toast('请在网格上选择两个点')
 },
 edges(){view.edge=!view.edge;$('[data-a=edges]').classList.toggle('on',view.edge);view.invalidate()},
 iso(){view.snap('iso')},fit(){view.snap('iso')},top(){view.snap('top')},front(){view.snap('front')},rightview(){view.snap('right')}
}
document.addEventListener('click',guarded(async e=>{
 const b=e.target.closest('button')
 if(!b||busy||b.disabled)return
 const {a,select,visible,open,restore,frame:f}=b.dataset
 if(a){if(a!=='play')stop();await actions[a]?.();return}
 if(select!=null){
  requireFresh();selected=+select;editor();tree();view.apply()
  if(innerWidth<740)document.body.classList.remove('noright')
 }else if(visible!=null){
  requireFresh();const k=items[+visible].key
  if(hidden.has(k))hidden.delete(k);else hidden.add(k)
  tree();view.apply()
 }else if(open&&discard())await work('读取装配…',async()=>load(await api('asm_inspect',{id:open})))
 else if(restore&&discard())await work('重建历史装配…',async()=>load(await api('asm_restore',{id:base.id,base:base.revision,revision:restore})))
 else if(f!=null){dialog.close();pose(+f)}
}))
$('#editor').addEventListener('change',guarded(e=>inputChange(e.target)))
dialog.addEventListener('change',guarded(async e=>{if(e.target.id==='part')await refreshRev()}))
dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault()})
$('#frame').oninput=e=>{stop();pose(+e.target.value)}
document.addEventListener('keydown',guarded(async e=>{
 if(busy||dialog.open||!(e.ctrlKey||e.metaKey))return
 const key=e.key.toLowerCase(),a={s:'save',z:'undo',y:'redo',enter:'solve'}[key]
 if(a){e.preventDefault();document.activeElement?.blur();await actions[a]()}
}))
window.addEventListener('beforeunload',e=>{if(changed){e.preventDefault();e.returnValue=''}})
async function main(){
 try{
  if(innerWidth<=970)document.body.classList.add('noleft')
  if(innerWidth<=740)document.body.classList.add('noright')
  busy=true
  const [desc,list]=await Promise.all([api('asm_describe'),api('asm_list')])
  example=desc.example
  if(list.projects.length)await load(await api('asm_inspect',{id:list.projects[0].id}))
  else {await startDraft(clone(example),'法兰转轴 · 装配示例');changed=false}
 }catch(e){error(e);$('#health').textContent='载入失败，尝试新建或打开装配'}
 finally{busy=false;$('#busy').hidden=true}
}
main()



window.waoUnsaved=()=>Boolean(dirty||changed||busy)
