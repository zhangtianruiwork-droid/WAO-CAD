import { icons } from './vendor.js'
import { Viewer } from './viewer.js'
import { setupStudioAI } from './assist.js'
import { openSketch, fromFeature } from './sketch.js'

const $ = s => document.querySelector(s)
const $$ = s => [...document.querySelectorAll(s)]
const dialog = $('#studioDialog')
const clone = v => structuredClone(v)
const key = v => JSON.stringify(v)
function sameTree(a,b){
 if(a===b)return true
 if(!a||!b||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false
 const fields=Object.keys(a)
 return fields.length===Object.keys(b).length&&fields.every(k=>Object.hasOwn(b,k)&&sameTree(a[k],b[k]))
}
const esc = s => String(s ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const fmt = (v,n=3) => Number(v).toLocaleString('zh-CN',{maximumFractionDigits:n})
const icon = k => `<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${(icons[k]||icons.Box).map(([tag,o])=>'<'+tag+' '+Object.entries(o).map(([k,v])=>k+'="'+v+'"').join(' ')+'/>').join('')}</svg>`
$$('[data-icon]').forEach(e=>e.outerHTML=icon(e.dataset.icon))
const button = (a,i,t,css='',show=false,disabled=false) => `<button title="${t}" aria-label="${t}" data-act="${a}" class="${css}" ${disabled?'disabled':''}>${icon(i)}${show?t:''}</button>`
const line = (a,b) => `<div class="line"><span>${a}</span><b>${b}</b></div>`
const block = (a,b,sub='') => `<div class="block"><div class="sectionhead">${a}<span>${sub}</span></div>${b}</div>`
const field = (label,input) => `<label class="field"><span>${label}</span>${input}</label>`
const hint = t => `<p class="tip">${t}</p>`
const option = (choices,val) => Object.entries(choices).map(([k,title])=>`<option value="${k}" ${k===val?'selected':''}>${title}</option>`).join('')
const select = (k,label,choices,v) => field(label,`<select data-key="${k}">${option(choices,v)}</select>`)
const shapes = {
 sketch:['PencilRuler','约束草图','尺寸、几何关系与求解'],
 box:['Box','矩形拉伸','长、宽与高度'], cylinder:['Cylinder','圆形拉伸','直径与高度'],
 polygon:['PencilRuler','轮廓拉伸','闭合多边形草图'], revolve:['Rotate3d','轮廓旋转','截面绕 Z 轴旋转'],
 fillet:['RotateCcw','圆角','指定边组与半径']
}
const kinds = {box:'矩形',cylinder:'圆形',polygon:'多边形',revolve:'回转体',step:'STEP 基体',sketch:'约束草图',nurbs:'自由曲面',fabrication:'制造基体'}
const isStep = f => ['step','fabrication','nurbs'].includes(f?.shape)
const locked = () => isStep(draft.features[0])
const opname = f => f.op==='fillet'?'圆角':(f.op==='cut'?'切除':'添加')+' · '+kinds[f.shape]
const featureTitle = f => f.name || opname(f)
const shapesIcon = f => f.pattern?.type==='polar'?'Aperture':f.pattern?'LayoutGrid':shapes[f.op==='fillet'?'fillet':f.shape]?.[0]||'Box'
const shortSize = f => isStep(f) ? '只读' : f.pattern ? '×'+f.pattern.count : f.op==='fillet' ? 'R'+f.radius : f.shape==='cylinder' ? 'Ø'+f.diameter : f.shape==='revolve'||f.mode==='revolve' ? '360°' : 'H'+f.h
const templates = {
 plate:['Box','法兰安装座','凸台、沉孔、阵列',[
  {op:'add',name:'安装底板',shape:'box',w:150,d:90,x:0,y:0,z:0,h:12},
  {op:'fillet',name:'外缘圆角',radius:10,edges:'vertical'},
  {op:'add',name:'定位凸台',shape:'cylinder',diameter:66,x:0,y:0,z:12,h:18},
  {op:'cut',name:'中心通孔',shape:'cylinder',diameter:36,x:0,y:0,z:-1,h:32},
  {op:'cut',name:'轴承沉孔',shape:'cylinder',diameter:48,x:0,y:0,z:23,h:8},
  {op:'cut',name:'前排安装孔',shape:'cylinder',diameter:10,x:-59,y:-30,z:-1,h:14,pattern:{type:'linear',count:2,dx:118,dy:0}},
  {op:'cut',name:'后排安装孔',shape:'cylinder',diameter:10,x:-59,y:30,z:-1,h:14,pattern:{type:'linear',count:2,dx:118,dy:0}},
  {op:'cut',name:'端面孔阵列',shape:'cylinder',diameter:4,x:28.5,y:0,z:15,h:16,pattern:{type:'polar',count:6,cx:0,cy:0}}
 ]],
 block:['Cuboid','矩形毛坯','单特征起步',[{op:'add',name:'毛坯',shape:'box',w:100,d:60,h:20,x:0,y:0,z:0}]],
 round:['Cylinder','圆柱毛坯','单特征起步',[{op:'add',name:'毛坯',shape:'cylinder',diameter:70,h:36,x:0,y:0,z:0}]],
 bush:['Rotate3d','阶梯轴套','回转截面',[{op:'add',name:'轴套截面',shape:'revolve',x:0,y:0,z:0,points:[[13,0],[30,0],[30,8],[20,8],[20,36],[13,36]]}]],
 prism:['PencilRuler','六角毛坯','多边形草图',[{op:'add',name:'六角轮廓',shape:'polygon',x:0,y:0,z:0,h:25,points:[[-36,0],[-18,-31.177],[18,-31.177],[36,0],[18,31.177],[-18,31.177]]}]]
}
const newId = () => 'part-'+Date.now().toString(36)
const create = (k,id=newId()) => ({id,name:templates[k][1],features:clone(templates[k][3])})
const record = v => ({id:v.id,name:v.name,features:clone(v.features)})
const endpoint = (v,file) => '/studio-file/'+encodeURIComponent(v.id)+'/'+encodeURIComponent(v.revision)+'/'+file
const api = async (name,body={},scope='studio') => {
 const req = await fetch('/api/'+scope+'_'+name,{method:'POST',headers:{'Content-Type':'application/json','X-WAO':'workbench','X-WAO-Language':document.documentElement?.lang||'zh'},body:key(body)})
 const r = await req.json()
 if(!req.ok || !r.ok) throw new Error(r.message || r.code || '工作台请求失败')
 return r
}
let draft=create('plate','mount-plate'), base=null, selected=0, report=null, rendered='', pending=false
let timer, ratio=1, changed=false, undos=[], redos=[]
let draftNote=''
const dirty = () => !base || key(draft)!==key(record(base))
const stale = () => key(draft)!==rendered
const engineeringUrl=()=>'/engineering.html'+(base?'?id='+encodeURIComponent(base.id):'')
let approvedNavigation=false,nextWorkbench='',originalJson=null
function jsonChanged(){return dialog.open&&originalJson!==null&&$('#json')&&$('#json').value!==originalJson}
function confirmDialogClose(){
 if(jsonChanged()&&!confirm('设计 JSON 尚未应用，确定放弃本次编辑吗？'))return false
 if($('#note'))draftNote=$('#note').value
 return true
}
function downloadDraft(spec){
 const d=spec??clean()
 const contents={name:d.name,features:d.features,note:d.note??draftNote}
 const ref=URL.createObjectURL(new Blob([JSON.stringify(contents,null,2)],{type:'application/json'}))
 const a=document.createElement('a')
 a.href=ref;a.download=draft.id+'-draft.json';document.body.append(a);a.click();a.remove()
 setTimeout(()=>URL.revokeObjectURL(ref),60000)
}
const conflict = () => changed && dirty() && !confirm('当前草稿仍有未保存的修改，确定放弃吗？')
const baseArg = () => base ? {base:base.revision} : {}
function toast(text,bad=false) {
 clearTimeout(timer)
 $('#msg').hidden=false
 $('#msg').textContent=text
 $('#msg').className=bad?'error':''
 timer=setTimeout(()=>$('#msg').hidden=true,bad?5500:3000)
}
function error(text='') {
 const e=$(dialog.open?'#modalError':'#propsErr')
 e.hidden=!text; e.textContent=text
 if(text) {
  if(dialog.open)e.scrollIntoView({block:'nearest'})
  else { $('#health').textContent='重建未完成'; $('#health').className='bad'; toast(text,true) }
 }
}
function show(title,body) {
 originalJson=null
 $('#modal').innerHTML=`<div class="head"><b id="modalTitle">${title}</b>${button('close','X','关闭')}</div><div class="content">${body}<div id="modalError" role="alert" class="notice bad" hidden></div></div>`
 if(!dialog.open)dialog.showModal()
 dialog.scrollTop=0
}
function waiting(message) {
 pending=!!message
 $('#busy').hidden=!pending
 $('#busy span').textContent=message || ''
 dialog.dataset.wait=message || ''
 dialog.inert=pending
}
dialog.addEventListener('cancel',e=>{if(pending||!confirmDialogClose())e.preventDefault()})
async function work(message,fn) {
 if(pending)throw new Error('正在计算，请稍候')
 waiting(message)
 try { return await fn() }
 finally { waiting('') }
}
const ctl = new Viewer($('#view'),()=>{},distance=>{
 $('#mode').textContent=distance==null?'选择第二点':'网格距离 ≈ '+fmt(distance/ratio)+' mm'
})
ctl.canvas.setAttribute('aria-label','三维零件 · 拖动旋转，滚轮缩放，右键平移')
function resetMeasure() {
 ctl.measuring=false; ctl.points=[]
 $('#view').classList.remove('measure')
 $('[data-act=measure]').classList.remove('on')
 ctl.invalidate()
}
// Uniform view scaling keeps tiny and metre-scale parts inside the same camera clip range.
function display(mesh,r,reset=false) {
 const [x,y,z,X,Y,Z]=r.bbox
 const dims=[X-x,Y-y,Z-z]
 ratio=130/Math.max(...dims)
 const outer=Math.max(130,Math.hypot(...dims)*ratio*.83)
 ctl.load(mesh,{material:'steel',outer,thickness:14,rise:12})
 ctl.group.scale.setScalar(ratio)
 ctl.group.position.set(-(X+x)*ratio/2,-(Y+y)*ratio/2,26*.51-(Z+z)*ratio/2)
 if(reset)ctl.snap('iso')
 resetMeasure()
 rendered=key(draft);report=r
}
function status() {
 $$('[data-engineering]').forEach(a=>{a.href=engineeringUrl();a.title=base?'打开 '+base.name+' 的已保存版本，未保存的草稿不参与分析':'使用前请先保存零件'})
 const out=stale(), modified=dirty(), valid=report?.valid && report?.step?.valid
 const rev=base?.revision
 $('#title strong').textContent=draft.name
 document.title='WAO CAD · '+draft.name
 $('#revision').textContent=rev?rev+(modified?' *':''):'草稿'
 $('#health').textContent=out?'待重建':valid?'实体与 STEP 回读通过':'请复核计算结果'
 $('#health').className=out||!valid?'warn':'ok'
 $('#dirty').textContent=out?'参数已变更，预览可检查几何结果':modified?'预览就绪，保存后可导出文件':'当前版本已保存到本机'
 $('#mode').textContent=ctl.measuring?'选择两个表面点':out?(report?'显示上次结果 · 待预览':'待预览'):modified?'草稿预览 · 未保存':draft.id+' · '+rev
 $('#mode').className='pill'+(out?' warn':'')
 $('[data-act=undo]').disabled=!undos.length
 $('[data-act=redo]').disabled=!redos.length
 $('[data-act=save]').disabled=!modified
 $('[data-act=verify]').disabled=!base
 if($('#trace'))$('#trace').hidden=out
 if(report) {
  const b=report.bbox
  $('#summary').innerHTML=`<div class="sectionhead">${out?'上次计算':'实体属性'}<span>${report.faces} 个面</span></div>`+
   line('包围盒',b.slice(0,3).map((x,i)=>fmt(b[i+3]-x,2)).join(' × '))+
   line('体积',fmt(report.volume_mm3,2)+' mm³')+line('表面积',fmt(report.area_mm2,2)+' mm²')
 }
}
function tree() {
 $('#sequence').innerHTML=`<button class="item" data-act="meta">${icon('Cuboid')}<span>${esc(draft.name)}</span><div class="grow"></div><small>${draft.features.length}</small></button>`+
  draft.features.map((f,i)=>`<button class="node ${i===selected?'active':''}" data-index="${i}" title="${esc(featureTitle(f)+' · '+opname(f))}">${icon(shapesIcon(f))}<span>${esc(featureTitle(f))}</span><small>${esc(shortSize(f))}</small></button>`).join('')+
  button('add','Plus','添加特征','',true,draft.features.length>=32)
}
const numeric = (k,label,v,min=-5000,max=5000,unit='mm') => field(label,`<div class="control"><input type="number" data-key="${k}" required step="${unit==='个'?1:'any'}" min="${min}" max="${max}" value="${esc(v??'')}"><span class="unit">${unit}</span></div>`)
function editor() {
 const f=draft.features[selected], first=selected===0, last=selected===draft.features.length-1
 const dims=(keys)=>keys.map(([k,t])=>numeric(k,t,f[k],.01)).join('')
 const cannotMoveUp=first || (selected===1 && (locked()||f.op!=='add'))
 let content=`<div class="block"><div class="head-tools"><b>${first?'基础实体':opname(f)}</b>${button('up','ArrowRight','向前移动','up',false,cannotMoveUp)}${button('down','ArrowRight','向后移动','down',false,last||first&&draft.features[1]?.op!=='add')}${button('duplicate','Copy','复制特征','',false,draft.features.length>=32)}${button('delete','Trash2','删除特征','',false,first&&draft.features[1]?.op!=='add')}</div><input aria-label="特征名称" data-key="name" value="${esc(f.name)}" maxlength="64" placeholder="${opname(f)}"></div>`
 if(f.shape==='nurbs'){
  content=block('自由曲面',hint('控制网和权重由曲面工作台管理，可在此继续加工。')+'<a class="btn full" href="/surface.html'+(base?'?id='+encodeURIComponent(base.id):'')+'">编辑控制网</a>','基体')
 } else if(f.shape==='fabrication'){
  const target='/manufacture.html'+(base?'?id='+encodeURIComponent(base.id):'')
  content=block('制造基体',hint('基体参数由制造设计工作台管理。在这里可添加拉伸、切孔和圆角。')+
   '<a class="btn full" href="'+target+'">打开制造设计</a>','只读')+
   block('生成参数','<pre class="studio-params">'+esc(JSON.stringify(f.params,null,2))+'</pre>',esc(f.kind))
 } else if(isStep(f)) {
  content=block('STEP 基体',hint('保留导入时的几何和坐标，单位换算为毫米。原始建模特征树不可用。')+
    hint('可在基体后追加切除、拉伸、旋转和圆角，并单独编辑这些特征。')+
    button('add','Plus','添加特征','outline full',true,draft.features.length>=32),'只读')+
    block('本机源文件',`<div class="source">${esc(f.asset)}</div>`+hint('保存后可在完整零件包中找到 source.step。'),'SHA-256')
 } else if(f.op==='fillet') {
  content+=block('圆角',select('edges','选择边组',{vertical:'竖直边',top:'顶面边',bottom:'底面边',all:'全部边'},f.edges)+numeric('radius','半径',f.radius,.01)+hint('计算顺序会影响圆角选择的边组。'))
 } else {
  const rotate=f.shape==='revolve'||f.mode==='revolve'
  let profile=''
  if(f.shape==='box')profile=dims([['w','长度 X'],['d','宽度 Y']])
  if(f.shape==='cylinder')profile=dims([['diameter','直径 Ø']])
  if(f.points || f.pointsText!=null) {
   const text=f.pointsText??f.points.map(p=>p.join(', ')).join('\n')
   profile=hint(rotate?'每行一个截面点，输入半径与相对 Z 值。轮廓绕 Z 轴旋转一周。':'每行输入一个相对坐标 X, Y。最后一点与起点自动闭合。')+
    `<textarea aria-label="轮廓点" data-key="pointsText" rows="5" spellcheck="false">${esc(text)}</textarea>`
  }
  if(f.shape==='sketch'){
   const solution=report?.sketches?.find(s=>s.index===selected+1)
   profile=line('几何',f.sketch.profile==='circle'?'圆形':f.sketch.points.length+' 个顶点')+
    line('约束数量',f.sketch.constraints?.length??0)+
    (solution&&!stale()?line('自由度',solution.dof)+(solution.redundant?line('冗余方程',solution.redundant):''):'')+
    button('editSketch','PencilRuler','编辑草图与约束','outline full',true)
  }else if(!f.points||f.points.length<=64)profile+=button('editSketch','PencilRuler','转换为约束草图','outline full',true)
  content+=block(shapes[f.shape][1],(first?'':select('op','布尔运算',{add:'合并',cut:'切除'},f.op))+profile+(rotate?'':dims([['h','高度 +Z']])),rotate?'360°':'局部 XY 面')
  content+=block('起始位置',numeric('x','X 坐标',f.x??0)+numeric('y','Y 坐标',f.y??0)+numeric('z','起始 Z',f.z??0),
   f.shape==='polygon'?'轮廓原点':rotate?'轴心':'底面中心')
  const angles=f.rotation??[0,0,0]
  content+=block('工作平面',select('plane','法向',{xy:'+Z · XY 平面',xz:'+Y · XZ 平面',yz:'+X · YZ 平面',custom:'自定义旋转'},
   angles.every(v=>v===0)?'xy':key(angles)==='[-90,0,0]'?'xz':key(angles)==='[0,90,0]'?'yz':'custom')+
   '<details class="orientation" '+(f.rotation?'open':'')+'><summary>旋转角度</summary>'+
   angles.map((v,i)=>numeric('rot.'+i,'绕 '+'XYZ'[i]+' 轴',v,-360,360,'°')).join('')+hint('以特征起点为中心，按全局 X、Y、Z 轴顺序旋转后再阵列。')+'</details>')
  const p=f.pattern
  let array=select('array','排列方式',{none:'单个',linear:'线性阵列',polar:'圆周阵列'},p?.type??'none')
  if(p) {
   array+=numeric('pattern.count','实例总数',p.count,2,32,'个')
   array+=p.type==='linear'?numeric('pattern.dx','X 间距',p.dx??0)+numeric('pattern.dy','Y 间距',p.dy??0):
     numeric('pattern.cx','圆心 X',p.cx??0)+numeric('pattern.cy','圆心 Y',p.cy??0)+hint('包含原特征，沿整圆等角度分布。')
  }
  content+=block('阵列',array)
 }
 const operations=report?.trace?.filter(p=>p.index===selected+1)??[]
 if(operations.length) {
  const delta=operations.reduce((sum,p)=>sum+p.delta_mm3,0)
  content+='<div id="trace">'+block('特征测量',
   line('体积变化',(delta>0?'+':'')+fmt(delta)+' mm³')+
   line('此步结束体积',fmt(operations.at(-1).volume_mm3)+' mm³'),operations.length+' 次运算')+'</div>'
 }
 $('#editor').innerHTML=content
}
function redraw(scroll=false) {
 tree();editor();status()
 if(scroll) {
  $('#editor').scrollTop=0
  $('#sequence .active')?.scrollIntoView({block:'nearest'})
 }
}

function checkpoint(){
 undos.push({draft:clone(draft),selected,draftNote})
 if(undos.length>80)undos.shift()
 redos=[];changed=true
 $('#propsErr').hidden=true
}
function undo(from,to) {
 if(!from.length)return
 to.push({draft,selected,draftNote})
 const item=from.pop()
 draft=item.draft;selected=item.selected;draftNote=item.draftNote
 changed=true;$('#propsErr').hidden=true;redraw(true)
}
$('#editor').addEventListener('focusin',e=>delete e.target.dataset.editing)
$('#editor').addEventListener('input',e=>{
 const el=e.target,k=el.dataset.key,f=draft.features[selected]
 if(!k||isStep(f))return
 if(!el.dataset.editing || el.tagName==='SELECT')checkpoint()
 el.dataset.editing='1'
 const v=el.type==='number'?(Number.isFinite(el.valueAsNumber)?el.valueAsNumber:null):el.value
 if(k==='plane'){
  f.rotation=({xy:[0,0,0],xz:[-90,0,0],yz:[0,90,0],custom:[...(f.rotation||[0,0,0])]})[v]
 }else if(k.startsWith('rot.')){
  f.rotation??=[0,0,0];f.rotation[Number(k.at(-1))]=v
  $('[data-key=plane]').value='custom'
 }else if(k==='array'){
  if(v==='none')delete f.pattern
  else f.pattern=v==='linear'?{type:v,count:2,dx:25,dy:0}:{type:v,count:4,cx:0,cy:0}
 }else if(k.startsWith('pattern.')) f.pattern[k.split('.')[1]]=v
 else f[k]=v
 if(el.tagName==='SELECT')editor()
 tree();status()
})
function clean() {
 const d=clone(draft)
 for(const [i,f] of d.features.entries()){
  if(f.pointsText!=null){
   f.points=f.pointsText.trim().split(/\r?\n/).filter(s=>s.trim()).map(s=>{
    const pair=s.trim().split(/\s*[,，]\s*|\s+/).map(t=>t?Number(t):NaN)
    if(pair.length!==2||pair.some(n=>!Number.isFinite(n)))throw new Error('第 '+(i+1)+' 个特征的轮廓每行需要两个坐标值')
    return pair
   })
   delete f.pointsText
  }
 }
 return d
}
function reveal(){
 document.body.classList.remove('noright')
 if(innerWidth<=970)document.body.classList.add('noleft')
}
function reorder(delta) {
 const i=selected,j=i+delta
 if(j<0||j>=draft.features.length||isStep(draft.features[i])||isStep(draft.features[j]))return
 checkpoint()
 const f=draft.features.splice(i,1)[0]
 draft.features.splice(j,0,f)
 selected=j;redraw(true)
}
function addFeature(shape){
 if(shape==='sketch')return editSketch(false,$('#operation').value)
 if(draft.features.length>=32)throw new Error('每个零件最多 32 个特征')
 const top=Math.round((report?.bbox[5]??10)*1000)/1000
 const bottom=Math.round((report?.bbox[2]??0)*1000)/1000
 let f={op:$('#operation').value,shape,x:0,y:0}
 if(locked() && report) {
  const [x,y,,X,Y]=report.bbox
  f.x=Math.round((x+X)*500)/1000
  f.y=Math.round((y+Y)*500)/1000
 }
 const cut=f.op==='cut'
 f.z=cut?bottom-1:top-1
 if(shape!=='revolve')f.h=cut?top-bottom+2:11
 if(shape==='box')Object.assign(f,{w:38,d:22})
 if(shape==='cylinder')f.diameter=cut?12:48
 if(shape==='polygon')f.points=[[-18,-12],[18,-12],[24,0],[18,12],[-18,12],[-24,0]]
 if(shape==='revolve')f.points=[[10,0],[24,0],[24,5],[18,5],[18,15],[10,15]]
 if(shape==='fillet')f={op:'fillet',radius:1,edges:'top'}
 checkpoint();draft.features.push(f);selected=draft.features.length-1
 dialog.close();reveal();redraw(true)
}
function startDraft(next){
 draft=next;selected=0;base=null;changed=false;undos=[];redos=[];draftNote=''
}
async function preview(next=clean(),mode='edit'){
 const data=await api('preview',{...next,...(mode==='new'?{}:baseArg()),mesh:true})
 if(mode==='new') startDraft(record(data))
 else {
  if(mode==='import'){checkpoint();selected=0}
  draft=record(data)
 }
 display(data.mesh,data.report,mode!=='edit'||!report)
 $('#propsErr').hidden=true;redraw(mode!=='edit')
}
async function loadSaved(data,first=false){
 const res=await fetch(endpoint(data,'mesh.json'))
 if(!res.ok)throw new Error('无法读取三维网格，请重新打开项目')
 const mesh=await res.json()
 base=data;draft=record(data)
 selected=first?0:Math.min(selected,draft.features.length-1)
 changed=false;undos=[];redos=[];draftNote=''
 display(mesh,data.report,first)
 $('#propsErr').hidden=true;redraw(first)
}
function editSketch(editing=false,target='new'){
 if(target!=='new'&&!editing&&draft.features.length>=32)throw Error('每个零件最多 32 个特征')
 const current=editing?fromFeature(clean().features[selected]):null
 if(dialog.open)dialog.close()
 openSketch({current,target,report,first:editing&&selected===0,apply:async(f,choice)=>{
  if(choice==='new'&&conflict())throw Error('保留原草稿，未新建零件')
  const next=choice==='new'?{name:'草图零件',id:newId(),features:[f]}:clean()
  const idx=choice==='new'?0:editing?selected:next.features.length
  next.features[idx]=f
  await work('草图求解与实体重建…',async()=>{
   const data=await api('preview',{...next,...(choice==='new'?{}:baseArg()),mesh:true})
   if(choice==='new'){startDraft(record(data));changed=true}
   else {checkpoint();draft=record(data)}
   selected=idx;display(data.mesh,data.report,true)
   $('#propsErr').hidden=true;reveal();redraw(true)
   draftNote='约束草图 · '+(editing?'修改':f.op==='cut'?'切除':'合并')+' · '+f.sketch.constraints.length+' 项约束'
  })
  toast('草图已求解，实体与 STEP 回读通过。请保存版本。')
 }})
}
const time=t=>new Date(t).toLocaleString('zh-CN',{hour12:false})
const tiles=(list,a)=>'<div class="filelist">'+Object.entries(list).map(([k,[i,t,d]])=>`<button class="tile outline" data-${a}="${k}">${icon(i)}<span>${t}<small>${d}</small></span></button>`).join('')+'</div>'
const saveFields=()=>field('零件名称',`<input id="name" maxlength="64" value="${esc(draft.name)}">`)+field('项目 ID',`<input id="pid" maxlength="24" value="${esc(draft.id)}" ${base?'readonly':''}>`)
const rename=()=>({id:$('#pid').value.trim(),name:$('#name').value.trim()})
const row=(a,t,i='Check')=>`<div class="row">${button(a,i,t,'primary',true)}</div>`
const files={'part.step':'实体 STEP','part.stl':'网格 STL','spec.json':'设计参数','report.json':'检验记录','plan.json':'特征计划','project.zip':'完整零件包'}
const actions={
 workspace(){show('切换工作台','<div class="filelist">'+[
  ['native','Database','SOLIDWORKS 原生编辑'],['surface','Layers','NURBS 自由曲面'],['linkage','Boxes','闭环机构'],['quality','FilePenLine','形位公差与 CAM 后处理'],['assembly','Boxes','通用装配'],['manufacture','Layers','曲面、钣金、焊件与标准件'],
  ['engineering','FilePenLine','工程图、分析与加工'],['','Box','法兰装配示例']
 ].map(([url,i,name])=>'<a class="btn" href="'+(url==='engineering'?engineeringUrl():url?'/'+url+'.html':'/')+'">'+icon(i)+name+'</a>').join('')+'</div>')},
 sketch(){editSketch()},
 editSketch(){editSketch(true,'edit')},
 left(){document.body.classList.toggle('noleft'); if(innerWidth<=740)document.body.classList.add('noright')},
 right(){document.body.classList.toggle('noright'); if(innerWidth<=970)document.body.classList.add('noleft')},
 close(){if(confirmDialogClose())dialog.close()},
 downloadDraft,
 leave(){
  if(!nextWorkbench)return
  approvedNavigation=true
  location.assign(nextWorkbench)
  setTimeout(()=>{approvedNavigation=false},800)
 },
 fit(){ctl.snap('iso')},
 measure(){
  if(ctl.measuring)resetMeasure()
  else {ctl.measuring=true;$('#view').classList.add('measure');$('[data-act=measure]').classList.add('on')}
  status()
 },
 edges(){ctl.edge=!ctl.edge;$('[data-act=edges]').classList.toggle('on',ctl.edge);ctl.invalidate()},
 undo(){undo(undos,redos)},redo(){undo(redos,undos)},
 up(){reorder(-1)},down(){reorder(1)},
 duplicate(){if(isStep(draft.features[selected]))return;checkpoint();draft.features.splice(selected,0,clone(draft.features[selected]));selected++;redraw(true)},
 delete(){if(isStep(draft.features[selected]))return;checkpoint();draft.features.splice(selected,1);selected=Math.max(0,selected-1);redraw(true)},
 new(){show('新建零件',tiles({sketch:shapes.sketch,...templates,step:['Upload','导入 STEP','本机单实体文件']},'template')+hint('保存时可以自定义项目名称和编号。')+button('showcase','Boxes','导入 7 个示例零件和装配','outline full',true))},
 showcase(){
  show('导入本机示例库',hint('将创建安装座、衬套、转轴、钣金、曲面、焊件和标准件共 7 个零件项目，以及 1 个三组件装配。自动分配新的项目编号，逐件保存，不覆盖旧项目。')+
   (changed&&dirty()?'<div class="notice warn">完成后将打开示例安装座，放弃当前未保存的草稿。若要保留草稿，请取消并先保存。</div>':'')+
   '<div class="row">'+button('close','X','取消','outline',true)+button('importShowcase','Boxes','创建示例项目','primary',true)+'</div>')
 },
 async importShowcase(){
  const saved=[],parts=new Map()
  try{
   await work('检查本机项目编号…',async()=>{
    const [{showcase:{parts:library,assembly}},a,b]=await Promise.all([import('./showcase.js'),api('list'),api('list',{},'asm')])
    const taken=new Set([...a.projects,...b.projects].map(item=>item.id))
    let prefix='',i=1
    do{prefix='demo'+String(i++).padStart(2,'0')+'-'}while([...library,assembly].some(v=>taken.has(prefix+v.id)))
    // Creation never passes a base revision. A concurrent claim must fail, never update it.
    for(const {id,name,features} of library){
     waiting('正在创建 '+name+' · '+(parts.size+1)+' / 8')
     const part=await api('commit',{id:prefix+id,name,features,note:'导入本机示例库'})
     parts.set(id,part);saved.push(name+' · '+part.id)
    }
    waiting('正在装配并检查干涉 · 8 / 8')
    const instances=assembly.instances.map(v=>({...v,part:parts.get(v.part).id,revision:parts.get(v.part).revision}))
    const kit=await api('commit',{id:prefix+assembly.id,name:assembly.name,instances,note:'导入本机示例库'},'asm')
    saved.push(assembly.name+' · '+kit.id)
    waiting('打开示例安装座…')
    await loadSaved(parts.get('mount'),true)
    show('示例已保存 · '+esc(prefix.slice(0,-1)),hint('已打开法兰安装座。点击「打开」可选择其他零件。')+
     hint('进入「通用装配 → 打开」选择 '+esc(kit.id)+'。制造件可在「制造设计 → 打开」按 '+esc(prefix)+' 前缀查找和修改。')+
     '<div class="row"><a class="btn" href="/assembly.html">通用装配</a><a class="btn" href="/manufacture.html?id='+encodeURIComponent(parts.get('sheet').id)+'">打开钣金件</a>'+button('close','Check','继续编辑','primary',true)+'</div>')
   })
  }catch(e){
   show('示例导入未完成','<div class="notice bad">'+esc(e.message)+'</div>'+
    hint(saved.length?'以下项目已保留，可从相应工作台的「打开」查看。再次导入会使用新的编号。':'尚未确认任何项目保存成功。')+
    saved.map(v=>'<div>'+esc(v)+'</div>').join('')+row('close','关闭'))
  }
 },
 step(){
  show('导入 STEP · 新建零件',hint('请选择来源可信的单实体 .step 或 .stp 文件，最大 12 MiB。文件仅在本机读取和存储。')+
   '<input type="file" id="stepFile" accept=".stp,.step" aria-label="选择本机 STEP 文件">'+
   '<div class="notice">导入后的几何将作为固定基体，尺寸统一换算为毫米。原始特征树不会恢复，可以在基体上继续创建可编辑特征。</div>'+
   row('uploadStep','导入并预览','Upload'))
 },
 async uploadStep(){
  const file=$('#stepFile').files?.[0]
  if(!file || !/\.ste?p$/i.test(file.name))throw new Error('请选择扩展名为 .step 或 .stp 的文件')
  if(!file.size || file.size>12*1024*1024)throw new Error('文件不能为空，大小不得超过 12 MiB')
  if(conflict())return
  await work('读取 STEP 并检查实体…',async()=>{
   const response=await fetch('/import-step',{method:'POST',headers:{'Content-Type':'application/octet-stream','X-WAO':'workbench','X-WAO-Language':document.documentElement?.lang||'zh'},body:file})
   const result=await response.json()
   if(!response.ok || !result.ok || typeof result.asset!=='string' || !/^[0-9a-f]{64}$/.test(result.asset))
    throw new Error(result.message||'未能导入 STEP，请检查文件格式和实体数量')
   const name=Array.from(file.name.replace(/\.ste?p$/i,'').replace(/[\u0000-\u001f]/g,' ').trim()).slice(0,64).join('')||'导入零件'
   await preview({id:newId(),name,features:[{op:'add',shape:'step',asset:result.asset,name:'STEP 基体'}]},'new')
   changed=true;draftNote='导入 STEP 基体'
  })
  dialog.close();toast('已生成新零件草稿，保存后可导出')
 },
 add(){show('添加特征',field('布尔运算','<select id="operation"><option value="add">合并实体</option><option value="cut">切除材料</option></select>')+hint('新特征添加至末尾，需与已有实体相交。圆角直接作用于当前边组。')+tiles(shapes,'shape'))},
 meta(){show('零件信息',saveFields()+hint(base?'已保存项目的编号固定。':'项目 ID 可使用小写字母、数字、连字符及下划线，以小写字母开头。')+row('rename','更新草稿'))},
 rename(){
  const r=rename()
  if(!/^[a-z][a-z0-9_-]{0,23}$/.test(r.id)||!r.name)throw new Error('请填写名称和有效的项目 ID')
  checkpoint();Object.assign(draft,r);dialog.close();redraw()
 },
 async open(){
  const {projects}=await work('读取本机项目…',()=>api('list'))
  show('打开本机项目',projects.map(p=>`<button class="open-entry" data-open="${esc(p.id)}">${icon('Cuboid')}<span><b>${esc(p.name)}</b><br><small>${esc(p.id)} · ${esc(time(p.time))}</small></span>${esc(p.revision)}${icon('ChevronRight')}</button>`).join('')||hint('尚未保存过零件。可从新建模板开始。')+row('new','新建零件','Plus'))
 },
 async history(){
  if(!base)return show('版本历史',hint('当前为未保存的草稿。保存后，每个版本都将保留完整特征参数和检验记录。')+row('save','保存版本','Save'))
  const fresh=await work('读取版本记录…',()=>api('inspect',{id:base.id}))
  show('版本历史 · '+esc(base.id),hint('恢复会创建新版本，并保留之前的修改记录。')+fresh.history.map(p=>`<div class="item-card"><div class="row"><b>${esc(p.revision)}</b><small>${esc(time(p.time))}</small><div class="grow"></div>${p.revision===base.revision?'已打开':`<button class="outline" data-restore="${esc(p.revision)}">恢复</button>`}</div><p>${esc(p.note)}</p><small>${esc(p.actor)}</small></div>`).join(''))
 },
 json(){
  const d=clean()
  show('设计 JSON',hint('可粘贴 AI 生成的名称和特征数组，或导出的 spec.json。预览后只更新本机草稿，项目编号保持不变。')+
   '<input type="file" id="draftFile" accept=".json,application/json" aria-label="读取本机草稿文件">'+
   hint('草稿文件仅含特征参数和说明。导入件或制造件需先打开对应基体。')+
   `<textarea id="json" aria-label="设计 JSON" spellcheck="false">${esc(JSON.stringify({name:d.name,features:d.features},null,2))}</textarea>`+
   `<div class="row">${button('copy','Copy','复制','outline',true)}${button('draftFile','Download','导出草稿','outline',true)}${button('import','RefreshCw','校验并预览','primary',true)}</div>`)
  originalJson=$('#json').value
  const editor=$('#json')
  $('#draftFile').onchange=async e=>{
   const file=e.target.files?.[0]
   if(!file)return
   if(file.size>1048576)return error('草稿文件不能超过 1 MiB')
   if(jsonChanged()&&!confirm('文件将替换编辑框内的内容，是否继续？'))return
   try{const content=await file.text();JSON.parse(content);editor.value=content;error()}
   catch{error('草稿不是有效的 JSON 文件')}
  }
 },
 draftFile(){
  const spec=JSON.parse($('#json').value)
  if(!Array.isArray(spec?.features))throw Error('草稿必须包含 features 数组')
  downloadDraft({name:spec.name??draft.name,features:spec.features,note:spec.note??draftNote})
 },
 async copy(){await navigator.clipboard.writeText($('#json').value);$('[data-act=copy]').textContent='已复制'},
 async import(){await applySpec(JSON.parse($('#json').value));dialog.close()},
 async preview(){await work('重建实体并回读 STEP…',()=>preview());toast('几何预览完成')},
 save(){
  clean()
  show('保存零件版本',saveFields()+field('修改说明',`<input id="note" maxlength="240" value="${esc(draftNote)}" placeholder="可选">`)+
   hint('以毫米为单位。保存前会检查特征和实体，并重新读取 STEP 文件。')+row('commit','重建并保存','Save'))
 },
 async commit(){
  const request={...clean(),...rename(),...baseArg(),note:$('#note').value.trim(),actor:'WAO Desktop'}
  await work('重建并保存本机版本…',async()=>loadSaved(await api('commit',request)))
  dialog.close();toast('已保存 '+base.revision)
 },
 async verify(){
  const {step}=await work('重新读取已保存的 STEP…',()=>api('verify',{id:base.id,revision:base.revision}))
  show('STEP 复核 · '+esc(base.revision),line('实体有效性',step.valid?'通过':'未通过')+line('体积',fmt(step.volume_mm3,5)+' mm³')+line('回读体积误差',fmt(step.volume_error_mm3,9)+' mm³')+line('表面积',fmt(step.area_mm2,5)+' mm²')+hint('仅复核已保存的几何数据。草稿和实际加工公差不在此范围内。'))
 },
 async export(){
  if(!base)return show('导出零件',hint('保存版本后可导出 STEP、STL、设计数据和检验记录。')+row('save','保存版本','Save'))
  const desktop=(await (await fetch('/local.json')).json()).desktopAdapter===true
  show('导出 · '+esc(base.revision),(dirty()?'<div class="notice warn">当前有未保存修改。以下文件对应上次保存的版本。</div><br>':'')+
   '<div class="filelist">'+Object.entries(files).map(([k,v])=>`<a download="${esc(base.id)}-${base.revision}-${k}" href="${endpoint(base,k)}" class="btn">${icon('FileDown')}${v}</a>`).join('')+'</div>'+(desktop?'<a class="btn outline full" href="/native.html?part='+encodeURIComponent(base.id)+'&revision='+encodeURIComponent(base.revision)+'">用桌面适配器生成 SOLIDWORKS 零件</a>':'')+row('verify','复核已保存的 STEP','RefreshCw'))
 }
}
async function applySpec(spec) {
 if(!spec||!Array.isArray(spec.features))throw new Error('需要包含 features 数组的设计对象')
 const features=clone(spec.features)
 if(locked()){
  const f=features[0],original=draft.features[0]
  if(['fabrication','nurbs'].includes(original.shape)?!sameTree(f,original):(!isStep(f)||f.shape!=='step'||f.op!=='add'||f.asset!==original.asset||(f.name!=null&&f.name!==original.name)||Object.keys(f).some(k=>!['name','asset','op','shape'].includes(k))))
   throw new Error('首项基体为只读，请保留此特征并在其后追加操作。若要替换整个模型，请新建零件。')
  features[0]=clone(original)
 }
 if(features.slice(locked()?1:0).some(isStep))throw new Error('请通过「新建 → 导入 STEP」或制造设计工作台创建固定基体。')
 await work('检查设计并生成预览…',()=>preview({id:draft.id,name:spec.name??draft.name,features},'import'))
 draftNote=typeof spec.note==='string'?spec.note.replace(/[\u0000-\u001f]/g,' ').trim().slice(0,240):''
}
document.addEventListener('click',async e=>{
 const anchor=e.target.closest('a[href]:not([download])')
 if(anchor&&anchor.origin===location.origin){
  if(pending){e.preventDefault();return}
  if(changed&&dirty()&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey){
   e.preventDefault();nextWorkbench=anchor.href
   show('切换工作台前保留修改',hint('当前草稿还没有保存。切换工作台会丢弃修改。建议先保存版本，再打开工程图或装配。')+
     '<div class="row">'+button('save','Save','保存版本','primary',true)+button('downloadDraft','Download','导出草稿','outline',true)+'</div>'+
     hint('导出草稿只保留特征参数和修改说明，导入的 STEP 源文件不包含在内。')+
     '<div class="row">'+button('close','X','继续编辑','outline',true)+button('leave','ArrowRight','放弃草稿并切换','outline',true)+'</div>')
  }
  return
 }
 const b=e.target.closest('button')
 if(!b || b.disabled || pending)return
 const {act,snap,index,template,shape,open,restore}=b.dataset
 try{
  if(snap)ctl.snap(snap)
  else if(index!=null){selected=Number(index);reveal();redraw(true)}
  else if(shape)addFeature(shape)
  else if(template==='step')actions.step()
  else if(template==='sketch')actions.sketch()
  else if(template&&!conflict()){
   await work('创建零件预览…',()=>preview(create(template),'new'));dialog.close()
  }else if(open&&!conflict()){
   await work('打开本机版本…',async()=>loadSaved(await api('inspect',{id:open}),true));dialog.close()
  }else if(restore&&confirm('将 '+restore+' 恢复为最新版本？未保存的修改会被放弃。')){
   await work('恢复并重新检查实体…',async()=>loadSaved(await api('restore',{id:base.id,base:base.revision,revision:restore,actor:'WAO Desktop'}),true));dialog.close();toast('已恢复到新版本 '+base.revision)
  }else if(act&&Object.hasOwn(actions,act))await actions[act]()
 }catch(err){error(err.message)}
})
document.addEventListener('keydown',e=>{
 if(!(e.ctrlKey||e.metaKey))return
 if(e.key.toLowerCase()==='s')e.preventDefault()
 if(pending||$('dialog[open]'))return
 const act={s:'save',z:e.shiftKey?'redo':'undo',y:'redo',enter:'preview'}[e.key.toLowerCase()]
 if(!act||(['undo','redo'].includes(act)&&e.target.closest('input,textarea')))return
 e.preventDefault();$('[data-act='+act+']').click()
})
window.waoUnsaved=()=>Boolean(changed&&dirty()||jsonChanged()||$('#sketchDialog[data-unsaved]'))
window.addEventListener('beforeunload',e=>{if(!approvedNavigation&&window.waoUnsaved()){e.preventDefault();e.returnValue=''}})
if(innerWidth<=970)document.body.classList.add('noleft')
if(innerWidth<=740)document.body.classList.add('noright')
setupStudioAI(()=>{const {name,features}=clean();return {name,features}},applySpec)
async function init(){
 waiting('载入本机零件…')
 try {
  const {projects}=await api('list')
  const id=new URLSearchParams(location.search).get('id')
  if(id)await loadSaved(await api('inspect',{id}),true)
  else if(projects.length)await loadSaved(await api('inspect',{id:projects[0].id}),true)
  else await preview(draft,'new')
 } catch(err){redraw();error(err.message)}
 finally{waiting('')}
}
init()

