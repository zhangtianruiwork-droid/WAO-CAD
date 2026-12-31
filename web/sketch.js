// One persistent sketch feature drives an exact OCCT prism or body of revolution.
// The native solver projects every edited sketch; the drawing never substitutes for it.
const relations={
 fixed:['固定点',1,2,'指定点的 X、Y 坐标'],
 horizontal:['水平',2,0,'两点的 Y 相同'],vertical:['竖直',2,0,'两点的 X 相同'],
 distance:['距离',2,1,'两点间的实际长度'],dx:['水平尺寸',2,1,'终点 X 减起点 X，可为负'],
 dy:['竖直尺寸',2,1,'终点 Y 减起点 Y，可为负'],
 x:['X 坐标',1,1,'点的绝对 X 坐标'],y:['Y 坐标',1,1,'点的绝对 Y 坐标'],
 direction:['方向角',2,1,'从局部 X 正向逆时针量至 AB'],
 parallel:['平行',4,0,'线段 AB 与 CD 平行'],perpendicular:['垂直',4,0,'线段 AB 与 CD 垂直'],
 equal:['等长',4,0,'线段 AB 与 CD 等长'],angle:['夹角',4,1,'从 AB 逆时针旋转至 CD 的角度'],
 midpoint:['中点',3,0,'C 位于线段 AB 中点'],on_line:['点在线上',3,0,'C 位于 AB 所在直线上'],
 symmetric:['对称',4,0,'点 A、B 关于直线 CD 对称'],coincident:['重合',2,0,'两点重合可能使闭合轮廓退化']
}
const copy=o=>structuredClone(o)
const esc=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const fmt=(v,n=5)=>String(Number(Number(v).toFixed(n)))
const make=(type,refs,value)=>value===undefined?{type,refs}:{type,refs,value}
const plus=(a,b)=>a.map((v,i)=>v+b[i])
const minus=(a,b)=>a.map((v,i)=>v-b[i])
const len=(a,b)=>Math.hypot(...minus(a,b))
const labelRefs=r=>r.map(i=>'P'+(i+1)).join(' · ')
const units=t=>['angle','direction'].includes(t)?'°':'mm'
const opts=(items,chosen)=>Object.entries(items).map(([k,v])=>`<option value="${k}" ${k===chosen?'selected':''}>${v}</option>`).join('')
const input=(v,extra='')=>`<input type="number" required step="any" value="${fmt(v,9)}" ${extra}>`
const segAngle=(a,b)=>Math.atan2(b[1]-a[1],b[0]-a[0])*180/Math.PI
function rectangle(a,b) {
 const [x,y]=a,[X,Y]=b
 return {profile:'polygon',points:[[x,y],[X,y],[X,Y],[x,Y]],constraints:[
  make('fixed',[0],[x,y]),make('horizontal',[0,1]),make('vertical',[1,2]),make('horizontal',[2,3]),make('vertical',[3,0]),
  make('dx',[0,1],X-x),make('dy',[1,2],Y-y)
 ]}
}
function circle(a,b){
 return {profile:'circle',points:[a,b],constraints:[make('fixed',[0],[...a]),make('direction',[0,1],segAngle(a,b)),make('distance',[0,1],len(a,b))]}
}
function free(points) {return {profile:'polygon',points,constraints:[]}}
function newProfile(mode='extrude'){
 return mode==='revolve'?rectangle([8,0],[25,24]):rectangle([-40,-25],[40,25])
}
export function fromFeature(source){
 const f=copy(source)
 if(f.shape==='sketch'){
  f.mode??='extrude';f.sketch.constraints??=[];f.sketch.profile??='polygon'
  return f
 }
 const {w,d,diameter,points,shape}=f
 let sketch
 if(shape==='box')sketch=rectangle([-w/2,-d/2],[w/2,d/2])
 else if(shape==='cylinder')sketch=circle([0,0],[diameter/2,0])
 else if(points?.length>=3&&points.length<=64)sketch=free(points)
 else throw Error('草图编辑器仅接受圆形或 3–64 个顶点的单轮廓')
 delete f.w;delete f.d;delete f.diameter;delete f.points
 return {...f,shape:'sketch',sketch,mode:shape==='revolve'?'revolve':'extrude'}
}

export function openSketch({current,target,report,first,apply}) {
 const dialog=document.createElement('dialog')
 dialog.id='sketchDialog'
 const editing=!!current
 const roof=Number((report?.bbox?.[5]??10).toFixed(5)),bottom=Number((report?.bbox?.[2]??0).toFixed(5))
 let model=copy(current||{shape:'sketch',op:target==='cut'?'cut':'add',name:'约束草图',mode:'extrude',x:0,y:0,z:0,h:12,sketch:newProfile()})
 let s=model.sketch,draw='',chosen=[],active=-1,cursor=null,drag=null,rev=0,last=null,pending=false
 let undos=[],redos=[],zoom=1,focus=[0,0],spacing=5,scale=3,width=600,height=460
 let changed=false,zEdited=false,hEdited=false
 function mark(){changed=true;dialog.dataset.unsaved='true'}
 const $=sel=>dialog.querySelector(sel)
 const $$=sel=>[...dialog.querySelectorAll(sel)]
 const flags=editing?(first?{add:'基础特征'}:{add:'合并实体',cut:'切除材料'}):{new:'新建零件',add:'追加合并',cut:'追加切除'}
 const presets={box:'矩形',circle:'圆',prism:'六角形',shoulder:'阶梯截面'}
 dialog.innerHTML=`<div class="head"><b>${editing?'编辑约束草图':'创建约束草图'}</b><span>局部坐标 · mm</span>
  <button data-tool="undo" title="撤销（Ctrl + Z）">↶ 撤销</button><button data-tool="redo" title="重做（Ctrl + Y）">↷ 重做</button>
  <div class="grow"></div><button title="关闭草图" data-tool="close">✕</button></div>
  <div id="skLayout"><section id="skLeft">
   <div id="skTools">
    <button data-tool="select">选择</button><button data-tool="poly">折线</button><button data-tool="box">矩形</button><button data-tool="circle">圆</button>
    <select aria-label="预设轮廓" id="skPreset"><option value="">载入预设</option>${opts(presets,'')}</select>
    <div class="grow"></div><select aria-label="捕捉间距" id="skSnap"><option value="1">捕捉 1 mm</option><option value=".1">0.1 mm</option><option value="5">5 mm</option><option value=".001">0.001 mm</option></select>
    <button data-tool="fit">适配</button>
   </div>
   <div id="skDesk">
    <svg id="skCanvas" role="img" aria-label="参数草图，拖动顶点调整形状"></svg>
    <div id="skBadge"></div><div id="skHelp"></div>
   </div>
   <div id="skInfo"></div>
  </section><section id="skInspector">
    <div class="skGroup">
     <h3>特征设置</h3>
     <div class="skGrid"><label>应用方式<select id="skTarget">${opts(flags,editing?model.op:target)}</select></label>
     <label>成形方式<select id="skMode">${opts({extrude:'拉伸',revolve:'旋转 360°'},model.mode)}</select></label>
     <label id="skHeightRow">高度 · +Z${input(model.h??12,'id="skHeight" min="0.01" max="5000"')}</label>
     <label>起始 Z${input(model.z??0,'id="skZ" min="-5000" max="5000"')}</label></div>
     <p id="skAxes"></p>
    </div>
    <div class="skGroup">
     <h3>添加约束<button data-tool="clearRefs">清空选择</button></h3>
     <div id="skSelected"></div>
     <select aria-label="约束类型" id="skType">${opts(Object.fromEntries(Object.entries(relations).map(([k,v])=>[k,v[0]])),'distance')}</select>
     <div id="skRelation"></div>
     <button class="outline full" data-tool="add">添加并求解</button>
    </div>
    <div class="skGroup"><h3>约束与尺寸<span id="skTotal"></span></h3><div id="skRelations"></div></div>
    <details class="skGroup" id="skCoords"><summary>点坐标与顶点编辑</summary><div id="skPoints"></div></details>
  </section></div>
  <div id="skFoot"><div id="skMessage" role="status"></div><button class="outline" data-tool="solve">求解草图</button><button class="primary" data-tool="apply">完成并预览</button></div>`
 document.body.append(dialog)
 const svg=$('#skCanvas')
 const message=(text='',good=false)=>{const el=$('#skMessage');el.textContent=text;el.className=good?'ok':'bad'}
 function remember(){
  undos.push(copy(s));if(undos.length>70)undos.shift()
  redos=[];mark();last=null;rev++;message()
 }
 function undo(from,to) {
  if(!from.length||pending)return
  to.push(copy(s));s=from.pop()
  last=null;rev++;draw='';chosen=[];active=-1;cursor=null
  if((s.profile==='polygon'&&s.points.length<3)||(s.profile==='circle'&&s.points.length<2))draw=s.profile==='circle'?'circle':'poly'
  render();if(!draw)solve()
 }
 function fit(){
  const P=s.points.map(a=>[...a])
  if(!P.length)return
  if(s.profile==='circle'&&P.length===2){
   const r=len(...P)
   P.push(plus(P[0],[r,r]),minus(P[0],[r,r]))
  }
  const ext=[0,1].map(j=>P.map(a=>a[j]))
  const lo=ext.map(a=>Math.min(...a)),hi=ext.map(a=>Math.max(...a))
  focus=lo.map((v,i)=>(v+hi[i])/2)
  zoom=Math.max(.005,Math.min((svg.clientWidth-100)/Math.max(.01,hi[0]-lo[0]),(svg.clientHeight-120)/Math.max(.01,hi[1]-lo[1]),2000))
 }
 function project([a,b]){return [width/2+(a-focus[0])*scale,height/2-(b-focus[1])*scale]}
 function world([a,b]){return [(a-width/2)/scale+focus[0],(height/2-b)/scale+focus[1]]}
 function mouse(e){const r=svg.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top]}
 function point(e){
  const step=Number($('#skSnap').value)
  return world(mouse(e)).map(a=>Number((Math.round(a/step)*step).toFixed(5)))
 }
 function drawCanvas(){
  width=svg.clientWidth;height=svg.clientHeight;scale=zoom
  if(!width||!height)return
  const pts=s.points.map(project)
  const [X,Y]=project([0,0])
  const ratio=45/scale,power=10**Math.floor(Math.log10(ratio))
  spacing=[1,2,5,10].map(n=>n*power).find(n=>n>=ratio)??power*10
  const grid=spacing*scale
  const pair=p=>p.join(',')
  const segment=(p,q,cls,extra='')=>`<line x1="${p[0]}" y1="${p[1]}" x2="${q[0]}" y2="${q[1]}" class="${cls}" ${extra}/>`
  const text=([x,y],v,cls)=>`<text x="${x}" y="${y}" class="${cls}">${esc(v)}</text>`
  const arc=(p,r,cls)=>`<circle cx="${p[0]}" cy="${p[1]}" r="${r}" class="${cls}"/>`
  let out=`<defs><pattern x="${X%grid}" y="${Y%grid}" id="skGrid" width="${grid}" height="${grid}" patternUnits="userSpaceOnUse">
   <path d="M ${grid} 0 H0 V ${grid}" fill="none" stroke="#d8e0ec" stroke-width="1.2"/></pattern></defs>
   <rect x="0" y="0" width="100%" height="100%" fill="url(#skGrid)"/>`
  out+=segment([0,Y],[width,Y],'axisX')+segment([X,0],[X,height],'axisY')
  const revMode=$('#skMode').value==='revolve'
  if(Y>20&&Y<height-35)out+=text([width-15,Y-8],revMode?'R':'X','axisText')
  if(X>15&&X<width-30)out+=text([X+13,22],revMode?'Z':'Y','axisText')
  const circ=s.profile==='circle'
  const refs=active>=0?s.constraints[active]?.refs??[]:chosen
  let screen=pts
  if(draw&&cursor){
   const end=project(cursor)
   if(draw==='box'&&pts.length)screen=[pts[0],[end[0],pts[0][1]],end,[pts[0][0],end[1]]]
   else if(pts.length)screen=[...pts,end]
   out+=segment([end[0],0],[end[0],height],'guide')+segment([0,end[1]],[width,end[1]],'guide')
  }
  if(circ&&screen.length>1){
   out+=arc(screen[0],len(screen[0],screen[1]),'shape')
   out+=segment(screen[0],screen[1],'guide')
  }
  if(!circ&&screen.length>=2){
   out+=`<polygon points="${screen.map(pair).join(' ')}" class="shape ${draw?'drawing':''}"/>`
  }
  if(!draw&&pts.length>=2){
   for(let i=0;i<(circ?1:pts.length);i++){
    const j=(i+1)%pts.length,a=pts[i],b=pts[j],activeEdge=refs.some((v,k)=>k%2===0&&((v===i&&refs[k+1]===j)||(v===j&&refs[k+1]===i)))
    const mid=plus(a,b).map(v=>v/2)
    if(activeEdge)out+=segment(a,b,'highlight')
    if(pts.length<=12&&len(a,b)>62){
     const vec=minus(b,a)
     const label=plus(mid,[vec[1]/len(a,b)*15,-vec[0]/len(a,b)*15+4])
     out+=text(label,(circ?'R ':'')+fmt(len(s.points[i],s.points[j]),3),'dimension')
    }
    out+=segment(a,b,'edgePick','data-seg="'+i+'"')
   }
  }
  if(active>=0&&refs.length>=2){
   for(let i=0;i+1<refs.length;i+=2)out+=segment(pts[refs[i]],pts[refs[i+1]],'relation')
  }
  for(const [i,p] of pts.entries()){
   const selected=refs.includes(i)
   const locked=s.constraints.some(r=>r.type==='fixed'&&r.refs[0]===i)
   const cl=selected?'selected':locked?'fixed':''
   if(selected)out+=arc(p,11,'halo')
   out+=`<g data-point="${i}" class="skPoint ${cl}">${arc(p,5,'dot')}${arc(p,11,'pick')}</g>`
   if(selected||pts.length<=20)out+=text(plus(p,[12,-10]),'P'+(i+1),'number')
  }
  svg.innerHTML=out
  $('#skInfo').textContent=(cursor?'X '+fmt(cursor[0],3)+'   Y '+fmt(cursor[1],3)+'   ·   ':'')+'网格 '+fmt(spacing,4)+' mm   ·   滚轮缩放，空白处拖动画布'
  $('#skHelp').textContent=draw?draw==='poly'?'单击放置顶点，点击起点或按 Enter 闭合':draw==='box'?'依次点击矩形的两个对角':'依次点击圆心与圆周点':'拖动顶点调整轮廓，选择点或边添加约束'
 }
 function badge(){
  const b=$('#skBadge')
  if(draw){b.textContent='绘制中 · '+s.points.length+' 点';b.className='';return}
  if(!last){b.textContent='待求解';b.className='';return}
  b.className=!last.ok?'bad':last.redundant?'warn':last.dof?'':'ok'
  b.textContent=!last.ok?'约束未解':(last.dof?'欠定义':'完全定义')+' · '+last.dof+' 自由度'+(last.redundant?' · '+last.redundant+' 个冗余方程':'')
 }
 function propose(type,ids){
  const [a,b,c,d]=ids.map(i=>s.points[i])
  if(!a)return 0
  if(type==='fixed')return a
  if(type==='x')return a[0]
  if(type==='y')return a[1]
  if(!b)return 0
  if(type==='dx')return b[0]-a[0]
  if(type==='dy')return b[1]-a[1]
  if(type==='distance')return len(a,b)
  if(type==='direction')return segAngle(a,b)
  if(type==='angle'&&c&&d)return (segAngle(c,d)-segAngle(a,b)+540)%360-180
  return 0
 }
 function relation(){
  const k=$('#skType').value
  const [,n,v,help]=relations[k]
  $('#skSelected').textContent=chosen.length?labelRefs(chosen):'在图中选择 '+n+' 个点，或在下方指定'
  const values=chosen.length===n?chosen:Array.from({length:n},(_,i)=>chosen[i]??Math.min(i,s.points.length-1))
  const suggested=propose(k,values)
  const names=Object.fromEntries(s.points.map((p,i)=>[i,'P'+(i+1)]))
  $('#skRelation').innerHTML=`<p>${help}</p><div class="skRef">${values.map((i,j)=>`<label>${'ABCD'[j]}<select data-ref="${j}">${opts(names,String(i))}</select></label>`).join('')}</div>`+
   (v===0?'':`<div class="skRef skValues">${[suggested].flat().map(val=>input(val,'data-value aria-label="约束值"')).join('')}<span>${units(k)}</span></div>`)
  $('[data-tool=add]').disabled=!!draw
 }
 function list(){
  $('#skTotal').textContent=s.constraints.length
  $('#skRelations').innerHTML=s.constraints.map((q,i)=>{
   const v=q.value!==undefined?[q.value].flat().map((a,j)=>input(a,`data-rel="${i}" data-part="${j}" aria-label="约束 ${i+1} 的尺寸"`)).join('')+'<span>'+units(q.type)+'</span>':''
   return `<div class="skRel ${active===i?'on':''} ${last?.bad?.includes(i)?'fail':''}"><div><button data-rel-select="${i}">${i+1} · ${relations[q.type][0]} <small>${labelRefs(q.refs)}</small></button><button data-del="${i}" title="删除约束">×</button></div>${v?'<div class="skRef">'+v+'</div>':''}</div>`
  }).join('')||'<p>尚无约束，所有点均可自由移动。</p>'
  $('#skPoints').innerHTML=s.points.map(([x,y],i)=>`<div class="skRef"><button data-choose="${i}">P${i+1}</button>${input(x,'data-pos="'+i+'" data-axis="0" aria-label="X"')}${input(y,'data-pos="'+i+'" data-axis="1" aria-label="Y"')}${s.profile==='polygon'&&!draw?'<button data-insert="'+i+'" title="后插中点">+</button><button data-remove="'+i+'" title="删除点和关联约束">−</button>':''}</div>`).join('')
 }
 function render(){
  $('#skHeightRow').hidden=$('#skMode').value==='revolve'
  $('#skAxes').textContent=$('#skMode').value==='revolve'?'横坐标为半径，须非负。纵坐标为局部 Z。':'沿工作平面法向拉伸，可在特征面板调整方向。'
  $('[data-tool=undo]').disabled=!undos.length
  $('[data-tool=redo]').disabled=!redos.length
  $$('[data-tool]').forEach(b=>b.classList.toggle('on',b.dataset.tool===(draw||'select')))
  drawCanvas();relation();list();badge()
 }
 async function solve(){
  if(draw){message('请先完成绘制');return false}
  const generation=++rev
  $('#skBadge').textContent='正在求解…'
  try{
   const res=await fetch('/api/studio_solve',{method:'POST',headers:{'X-WAO':'workbench','X-WAO-Language':document.documentElement?.lang||'zh','Content-Type':'application/json'},body:JSON.stringify({sketch:s})})
   const answer=await res.json()
   if(generation!==rev||!dialog.open)return false
   last=answer
   if(answer.ok)s.points=answer.points
   message(answer.ok?(answer.redundant?'部分约束重复，尺寸相容。':''):answer.message,answer.ok)
   render()
   return answer.ok
  }catch(e){
   if(generation===rev){message('本机求解服务未响应');last=null;badge()}
   return false
  }
 }
 function choose(ids){
  active=-1
  const n=relations[$('#skType').value][1]
  if(chosen.length>=n||chosen.length+ids.length>n)chosen=[]
  chosen.push(...ids.slice(0,n))
  relation();list();drawCanvas()
 }
 function setProfile(p){
  remember();s=p;active=-1;chosen=[];draw=''
  if(s.profile==='circle')$('#skMode').value='extrude'
  fit();render();solve()
 }
 function startDraw(mode){
  if(draw===mode&&s.points.length)return finishPath()
  remember();chosen=[];active=-1;s=free([]);draw=mode;cursor=null
  if(draw==='circle'){s.profile='circle';$('#skMode').value='extrude'}
  render()
 }
 function finishPath(){
  if(!draw)return
  if(draw!=='poly'||s.points.length<3){message('请继续绘制，或撤销返回');return}
  draw='';cursor=null
  render();solve()
 }
 function append(p){
  const p0=s.points[0]
  if(s.points.length>=64){message('每张草图最多 64 个点');return}
  if(p0&&len(s.points.at(-1),p)<.01){message('请指定不同的位置');return}
  remember()
  if(p0&&draw==='box'){
   if(Math.abs(p0[0]-p[0])<.01||Math.abs(p0[1]-p[1])<.01){message('矩形的宽、高不能为零');return}
   s=rectangle(p0,p);draw=''
  }else if(p0&&draw==='circle'){s=circle(p0,p);draw=''}
  else s.points.push(p)
  render();if(!draw)solve()
 }
 svg.addEventListener('pointerdown',e=>{
  if(pending||e.button>1)return
  const {point:index,seg}=e.target.closest('[data-point],[data-seg]')?.dataset||{}
  if(draw&&e.button===0){
   if(index==='0'&&draw==='poly'&&s.points.length>=3)finishPath()
   else append(point(e))
   return
  }
  if(seg!=null&&e.button===0){choose([+seg,(+seg+1)%s.points.length]);return}
  drag={id:e.pointerId,i:e.button===0&&index!=null?+index:null,start:mouse(e),origin:[...focus],moved:false}
  svg.setPointerCapture(e.pointerId)
 })
 svg.addEventListener('pointermove',e=>{
  if(pending)return
  cursor=point(e)
  if(drag){
   const [dx,dy]=minus(mouse(e),drag.start)
   if(!drag.moved&&Math.hypot(dx,dy)<3)return
   if(drag.i!=null){
    if(!drag.moved){remember();active=-1;chosen=[drag.i]}
    s.points[drag.i]=cursor
   }else focus=minus(drag.origin,[dx/scale,-dy/scale])
   drag.moved=true;drawCanvas()
  }else if(draw)drawCanvas()
  else $('#skInfo').textContent='X '+fmt(cursor[0],3)+'    Y '+fmt(cursor[1],3)+'    ·    网格 '+fmt(spacing,4)+' mm    ·    滚轮缩放，空白处拖动画布'
 })
 function endDrag(e){
  if(!drag||e.pointerId!==drag.id)return
  const {moved,i}=drag
  drag=null
  if(i!=null){
   if(moved){render();solve()}
   else choose([i])
  }else if(!moved&&!draw){chosen=[];active=-1;render()}
 }
 svg.addEventListener('pointerup',endDrag)
 svg.addEventListener('pointercancel',endDrag)
 svg.addEventListener('wheel',e=>{
  e.preventDefault()
  const a=mouse(e),b=world(a)
  zoom=Math.max(.005,Math.min(5000,zoom*Math.exp(-Math.sign(e.deltaY)*.18)))
  scale=zoom;focus=plus(focus,minus(b,world(a)));drawCanvas()
 },{passive:false})
 function dimensions(){
  const selected=$('#skTarget').value
  if(editing)return
  if(!zEdited)$('#skZ').value=selected==='cut'?bottom-1:selected==='add'?Math.max(bottom,roof-1):0
  if(!hEdited)$('#skHeight').value=selected==='cut'?fmt(roof-bottom+2):12
 }
 function readInputs(nodes){
  if(nodes.some(x=>!x.validity.valid||!Number.isFinite(x.valueAsNumber)))throw Error('请检查输入值和范围')
  return nodes.map(n=>n.valueAsNumber)
 }
 async function applySketch(){
  if(draw){finishPath();if(draw)return}
  const mode=$('#skMode').value
  if(mode==='revolve'&&s.profile==='circle')throw Error('旋转需要非负半径的多边形轮廓')
  const [z]=readInputs([$('#skZ')])
  const h=mode==='extrude'?readInputs([$('#skHeight')])[0]:null
  const choice=$('#skTarget').value
  pending=true;dialog.classList.add('working')
  try{
   if(!await solve())return
   const feature={...model,sketch:copy(s),mode,op:choice==='cut'?'cut':'add',z}
   if(mode==='extrude')feature.h=h
   else delete feature.h
   message('正在重建并回读 STEP…',true)
   await apply(feature,editing?'edit':choice)
   dialog.close()
  }finally{pending=false;dialog.classList.remove('working')}
 }
 function addRelation(){
  if(draw||s.constraints.length>=160)throw Error('请完成绘制，且每张草图最多 160 个约束')
  const type=$('#skType').value,refs=$$('[data-ref]').map(e=>Number(e.value))
  const dims=readInputs($$('[data-value]'))
  if(refs.length>=2&&refs[0]===refs[1]||refs.length===4&&refs[2]===refs[3])throw Error('线段两端不能使用同一点')
  if(type==='distance'&&dims[0]<=0)throw Error('距离必须为正')
  remember();s.constraints.push(make(type,refs,dims.length===2?dims:dims[0]))
  active=s.constraints.length-1;chosen=[]
  render();solve()
 }
 function split(i,remove){
  if(!remove&&s.points.length===64)throw Error('最多 64 个顶点')
  if(remove&&s.points.length===3)throw Error('至少保留 3 个顶点')
  remember();active=-1;chosen=[]
  if(remove){
   s.points.splice(i,1)
   s.constraints=s.constraints.filter(q=>!q.refs.includes(i))
  }else{
   const mid=plus(s.points[i],s.points[(i+1)%s.points.length]).map(v=>v/2)
   s.points.splice(i+1,0,mid)
  }
  for(const q of s.constraints)q.refs=q.refs.map(j=>j>i?j+(remove?-1:1):j)
  render();solve()
 }
 dialog.addEventListener('input',e=>{
  if(pending)return
  const el=e.target
  if(el.id==='skZ')zEdited=true
  if(el.id==='skHeight')hEdited=true
  if(['skZ','skHeight','skTarget','skMode'].includes(el.id)||el.dataset.rel!=null||el.dataset.pos!=null)mark()
 })
 dialog.addEventListener('change',e=>{
  const el=e.target,{ref,pos,axis,rel,part}=el.dataset
  if(pending)return
  try{
   if(el.id==='skTarget')dimensions()
   else if(el.id==='skMode'){mark();render()}
   else if(el.id==='skType'){chosen=chosen.slice(0,relations[el.value][1]);active=-1;render()}
   else if(el.id==='skPreset'&&el.value){
    const mode=$('#skMode').value
    const val=el.value
    if(val==='shoulder')$('#skMode').value='revolve'
    setProfile(({box:newProfile(mode),circle:circle([0,0],[24,0]),prism:free([[-24,0],[-12,-21],[12,-21],[24,0],[12,21],[-12,21]]),
     shoulder:free([[12,0],[28,0],[28,8],[19,8],[19,38],[12,38]])})[val])
    el.value=''
   }else if(ref!=null){
    chosen=$$('[data-ref]').map(x=>Number(x.value));active=-1;render()
   }else if(pos!=null||rel!=null){
    const [v]=readInputs([el]);remember()
    if(pos!=null){s.points[pos][axis]=v;chosen=[+pos];active=-1}
    else{
     const q=s.constraints[rel]
     if(Array.isArray(q.value))q.value[part]=v
     else q.value=v
     active=+rel;chosen=[]
    }
    drawCanvas();badge();solve()
   }
  }catch(error){message(error.message)}
 })
 dialog.addEventListener('click',async e=>{
  const b=e.target.closest('button')
  if(!b||pending)return
  const {tool,del,relSelect,remove,insert,choose:id}=b.dataset
  try{
   if(tool==='undo')undo(undos,redos)
   else if(tool==='redo')undo(redos,undos)
   else if(tool==='close'){if(!changed||confirm('放弃本次草图编辑？'))dialog.close()}
   else if(tool==='fit'){fit();drawCanvas()}
   else if(tool==='select')finishPath()
   else if(['poly','circle','box'].includes(tool))startDraw(tool)
   else if(tool==='clearRefs'){chosen=[];active=-1;render()}
   else if(tool==='add')addRelation()
   else if(tool==='solve')await solve()
   else if(tool==='apply')await applySketch()
   else if(del!=null){remember();s.constraints.splice(+del,1);active=-1;render();solve()}
   else if(relSelect!=null){active=+relSelect;chosen=s.constraints[active].refs.slice();render()}
   else if(id!=null)choose([+id])
   else if(insert!=null||remove!=null)split(Number(insert??remove),remove!=null)
  }catch(e){message(e.message)}
 })
 dialog.addEventListener('keydown',e=>{
  if(pending)return
  if(e.key==='Enter'&&draw==='poly'){e.preventDefault();finishPath()}
  if(e.target.closest('input,select'))return
  if(e.ctrlKey&&e.key.toLowerCase()==='z'){e.preventDefault();undo(undos,redos)}
  if(e.ctrlKey&&e.key.toLowerCase()==='y'){e.preventDefault();undo(redos,undos)}
 })
 dialog.addEventListener('cancel',e=>{if(pending||changed&&!confirm('放弃本次草图编辑？'))e.preventDefault()})
 const observer=new ResizeObserver(drawCanvas)
 dialog.addEventListener('close',()=>{rev++;observer.disconnect();dialog.remove()})
 dialog.showModal();dimensions();fit();render();observer.observe(svg);solve()
}

