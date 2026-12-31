import {openAI} from './assist.js'
import {icons} from './vendor.js'
import {Viewer} from './viewer.js'
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)]
const ico=(k,small=false)=>`<svg class="ico${small?' tiny':''}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${(icons[k]||icons.Box).map(([tag,obj])=>'<'+tag+' '+Object.entries(obj).map(([k,v])=>k+'="'+v+'"').join(' ')+'/>').join('')}</svg>`
$$('[data-icon]').forEach(el=>el.outerHTML=ico(el.dataset.icon))
const esc=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const fmt=(v,n=3)=>Number(Number(v).toFixed(n)).toLocaleString('zh-CN',{maximumFractionDigits:n})
const file=(name,rev=model.revision)=>'/file/'+rev+'/'+name
const btn=(action,icon,title,css='',text='')=>`<button data-action="${action}" title="${title}" aria-label="${title}" class="${css}">${ico(icon)}${text}</button>`
const line=(k,v,cls='')=>`<div class="line"><span>${k}</span><b class="${cls}">${v}</b></div>`
const block=(title,body,sub='')=>`<div class="block"><div class="sectionhead">${title}<span>${sub}</span></div>${body}</div>`
const tip=t=>`<p class="tip">${t}</p>`
const notice=(t,s='')=>`<div class="notice ${s}">${ico(s==='ok'?'CircleCheck':s?'TriangleAlert':'GitBranch')}<div>${esc(t)}</div></div>`
const api=async(name,body={})=>(await fetch('/api/'+name,{method:'POST',headers:{'Content-Type':'application/json','X-WAO':'workbench','X-WAO-Language':document.documentElement?.lang||'zh'},body:JSON.stringify(body)})).json()
let desc,model,draft,page='model',active='root',pending=false,ctl,toastTimer,zoom=1,proposed=null,dirtyTimer,mode='iso'
const hidden=new Set(),names={flange:'凸台法兰',sleeve:'翻边轴套',shaft:'横孔转轴'}
const statuses={interference:'检测到干涉',passed:'几何检查通过',review:'需复核'}
const colors={passed:'ok',review:'warn',interference:'bad'}
const featureList={
 flange:[['sketch','PencilRuler','基准草图','outer'],['disc','ArrowUpFromLine','拉伸底板','thickness'],['rim','RotateCcw','外缘圆角','fillet'],['hub','Cylinder','拉伸凸台','rise'],['bore','Circle','切除中心孔','bore'],['hole','CircleDot','安装孔','hole'],['array','Aperture','圆周阵列','count']],
 sleeve:[['turn','Rotate3d','回转轴套','bush'],['seat','Layers','翻边定位','bore']],
 shaft:[['revolve','Rotate3d','旋转轮廓','journal'],['pin','CircleDot','横向通孔','pin']]}
const actions={left:()=>document.body.classList.toggle('noleft'),right:()=>document.body.classList.toggle('noright')}
function toast(s,bad=false,ms=3600){
 clearTimeout(toastTimer);let e=$('#msg');e.className=bad?'error':'';e.textContent=s;e.hidden=false
 toastTimer=setTimeout(()=>e.hidden=true,ms)
}
function busy(s=''){pending=!!s;$('#busy').hidden=!s;$('#busy span').textContent=s}
function modal(title,html){
 $('#modal').innerHTML=`<div class="head">${title}${btn('close','X','关闭')}</div><div class="content">${html}</div>`
 if(!$('dialog').open)$('dialog').showModal()
 $('dialog').scrollTop=0
}
actions.close=()=>$('dialog').close()
const params=()=>Object.fromEntries(Object.entries(draft).filter(([k,v])=>v!==model.spec[k]))
function field(k){
 let [name,min,max]=desc.parameters[k]||['法兰材料']
 let u=({count:'个',rpm:'rpm',tol:'± mm'})[k]||'mm',v=draft[k]
 return `<label class="field ${v!==model.spec[k]?'changed':''}"><span>${name}</span><div class="control">${k==='material'?'<select data-field="material">'+Object.entries(desc.materials).map(([m,t])=>'<option value="'+m+'" '+(v===m?'selected':'')+'>'+t+'</option>').join('')+'</select>':`<input aria-label="${name}" data-field="${k}" type="number" value="${v??''}" min="${min}" max="${max}" step="${['count','rpm'].includes(k)?1:.001}" title="${min} – ${max}"><span class="unit">${u}</span>`}</div></label>`
}
const fields=(...keys)=>keys.map(field).join('')
function tree(){
 const p=model.spec,r=model.report
 let h=`<div class="head">模型结构${btn('left','PanelLeft','隐藏结构树')}</div><div class="scroll treebody"><div class="item root ${active==='root'?'active':''}" data-feature="root">${ico('Boxes')}法兰滑动轴承<div class="grow"></div>${ico('ChevronDown',true)}</div>`
 for(let [id,items] of Object.entries(featureList)){
  let closed=hidden.has(id),vis=ctl.visible[id]
  h+=`<div class="item ${vis?'':'faded'} ${active===id?'active':''}" data-feature="${id}"><button class="caret" data-toggle="${id}" title="展开或折叠">${ico(closed?'ChevronRight':'ChevronDown')}</button><span class="partchip ${id}"></span>${names[id]}<div class="grow"></div><button class="eye" title="显示或隐藏零件" data-eye="${id}">${ico(vis?'Eye':'EyeOff',true)}</button></div>`
  if(!closed)for(const [key,icon,title,k] of items)h+=`<div class="node ${active===key?'active':''}" data-feature="${key}">${ico(icon,true)}${title}<small>${k==='count'?p[k]+' ×':k==='fillet'?(p[k]?'R'+p[k]:'抑制'):k==='pin'?'Ø7':(['outer','bore','bush','journal','hole'].includes(k)?'Ø':'')+p[k]}</small></div>`
 }
 h+=`<div class="divider"></div><div class="minor">装配关系</div><div class="item" data-page="assembly">${ico('Crosshair')}同轴配合<div class="grow"></div>${ico('Check',true)}</div><div class="item" data-page="assembly">${ico('Layers')}端面贴合<div class="grow"></div>${ico('Check',true)}</div><div class="item" data-page="assembly">${ico('Rotate3d')}转动副<div class="grow"></div>1 DOF</div></div>`
 h+=`<div class="summary">${line('实体数','3 件')}${line('总质量',fmt(model.plan.total_g,2)+' g')}${line('检查结果',statuses[model.status],colors[model.status])}</div>`
 const scroll=$('#tree .scroll')?.scrollTop||0
 $('#tree').innerHTML=h;$('#tree .scroll').scrollTop=scroll
}
function selectFeature(k){
 active=k
 let part=Object.keys(names).find(id=>k===id||featureList[id].some(x=>x[0]===k))
 ctl.highlight=part||'';ctl.invalidate()
 if(k==='sketch'){showPage('sketch');return}
 if(page==='sketch'||page==='drawing'||!['model','inspect','assembly'].includes(page))showPage('model')
 if(page==='model'&&['sleeve','shaft','turn','seat','revolve','pin'].includes(k))showPage('assembly')
 else if(page==='assembly'&&part==='flange'&&k!=='flange')showPage('model')
 tree()
 if(innerWidth<=970)document.body.classList.add('noleft')
 let key=part?featureList[part].find(x=>x[0]===k)?.[3]:''
 if(k==='pin')toast('横孔 Ø7 mm · 轴顶向下 9 mm · 贯穿 Y 方向')
 else if(key){
  if(innerWidth<=740)document.body.classList.remove('noright')
  let input=$('[data-field="'+key+'"]')
  if(input){input.focus({preventScroll:true});input.select();input.scrollIntoView({block:'nearest'})}
 }
}
function right(){
 const p=model.spec,r=model.report,c=r.checks,m=model.plan,meas=r.step.measurements
 let h='',title={model:'设计参数',sketch:'约束草图',assembly:'装配与运动',drawing:'图纸属性',inspect:'工程检验'}[page]
 if(page==='model'){
  h+=block('法兰基体',fields('outer','thickness','fillet','material'),'AX-01')
  h+=block('同心凸台',fields('boss','rise','bore'),'基准 B')
  h+=block('安装孔阵列',fields('count','hole','pcd'),'等角分布')
  h+=block('已建实体',line('法兰体积',fmt(r.parts.flange.volume_mm3,1)+' mm³')+line('有效外缘余量',fmt(c.outer_web_um/1000)+' mm')+line('孔位角间隔',fmt(m.angle_step_deg,2)+'°'))
 }
 if(page==='sketch'){
  h+=block('平面约束',fields('outer','bore','boss','count','pcd','hole')+tip('XY 平面，圆心固定于原点。统一孔径，首孔与 +X 轴重合，其余孔等角约束。'))
  h+=block('求解状态','<div id="sketchstate"></div>')+`<div class="block"><button class="outline full" data-page="model">${ico('Box')}返回实体视图</button></div>`
 }
 if(page==='assembly'){
  h+=block('同轴与端面',fields('bore','bush','journal','offset')+tip('轴套外径跟随中心孔，翻边压在凸台上。转轴沿 Z 定位，保留旋转自由度。'))
  h+=block('运动分析',fields('rpm')+line('转动周期',fmt(m.motion.period_s,4)+' s')+line('表面线速度',fmt(m.motion.surface_m_s,4)+' m/s')+line('角速度',fmt(m.motion.rad_s,3)+' rad/s')+`<a class="btn full" href="${file('motion.csv')}?download">${ico('Download')}导出 73 点轨迹</a>`,'匀速 · 无载荷')
  h+=block('装配检查',pairs()+`<button class="outline full" data-action="bom">${ico('Table')}物料清单 · 3 项</button>`)
 }
 if(page==='drawing'){
  h+=block('AX-01 · 凸台法兰',fields('material','tol','position','runout')+tip('尺寸公差同时用于中心孔、轴套内径与轴径。位置度用于安装孔，圆跳动用于凸台上端面。'))
  h+=block('工程图输出',`<div class="row">${btn('paperout','ZoomOut','缩小图纸','outline')}${btn('paperfit','Expand','适应页面','outline')}${btn('paperin','ZoomIn','放大图纸','outline')}</div><button data-action="print" class="primary full">${ico('Printer')}打印 / 保存 PDF</button><a class="btn full" href="${file('drawing.svg')}?download">下载 A3 图纸 · SVG</a><a class="btn full" href="${file('flange.dxf')}?download">下载平面轮廓 · DXF</a>`+tip('DXF 为 1:1 外圆与通孔的平面参考轮廓。用于复核，未作生产签审。'),'A3 横向')
 }
 function pairs(){return r.interferences.map(o=>line(names[o.a].slice(-2)+' / '+names[o.b].slice(-2),o.volume_mm3>1e-5?'相交 '+fmt(o.volume_mm3,2)+' mm³':o.distance_mm>1e-6?fmt(o.distance_mm)+' mm':'贴合',o.volume_mm3>1e-5?'bad':'ok')).join('')}
 if(page==='inspect'){
  h+=block('STEP 实体复核',line('有效实体',r.step.solids+' / 3','ok')+line('孔数 / 孔径',meas.count+' × Ø'+fmt(meas.hole_mm))+line('实测外径',fmt(meas.outer_mm)+' mm')+line('孔位最大误差',meas.max_hole_error_mm<.000001?'< 0.000001 mm':fmt(meas.max_hole_error_mm,7)+' mm')+line('体积差',r.step.volume_error_mm3.toExponential(2)+' mm³')+`<button class="outline full" data-action="verify">${ico('RefreshCw')}重新读取 4 个 STEP</button>`)
  h+=block('干涉与配合',pairs()+line('直径间隙范围',fmt(c.min_clearance_um)+' ~ '+fmt(c.max_clearance_um)+' μm',c.min_clearance_um<=0?'bad':'ok')+tip('按轴套内孔与轴径的对称公差计算。距离为实体最小表面距离。'))
  h+=block('制造规则',line('孔外侧余量',fmt(c.outer_web_um/1000)+' mm')+line('孔内侧余量',fmt(c.inner_web_um/1000)+' mm')+line('孔间净距',fmt(c.between_um/1000)+' mm')+line('安装孔深径比',fmt(m.manufacturing.drill_ratio,2))+line('建议孔径上限',fmt(c.limits.max_hole_um/1000)+' mm')+tip('演示规则要求孔边余量至少 3 mm，轴套壁厚至少 2 mm，安装孔深径比超过 3 时提示复核。'))
  h+=block('形位实测',`<button class="outline full" data-action="gauge">${ico('Ruler')}录入实测值</button>`+tip('按单孔截面和一周端面读数进行复核。'))
 }
 let alerts=c.warnings.map(k=>notice(desc.labels[k]||k,'warn')).join('')
 $('#properties').innerHTML=`<div class="head">${title}${btn('right','PanelRight','隐藏参数区')}</div><div class="scroll">${alerts}${h}</div>${page==='inspect'?'':`<div class="actionbar"><div id="propsErr" hidden></div><div id="dirty"></div><div class="row">${btn('reset','RotateCcw','放弃未提交的更改','outline')}<button id="apply" class="primary" data-action="apply">${ico('RefreshCw')}重建并保存</button></div></div>`}`
 updateDirty()
}
function updateDirty(){
 let n=Object.keys(params()).length
 if($('#dirty')){
  $('#dirty').textContent=n?n+' 项待重建 · 导出仍使用 '+model.revision:'已保存至本机 · '+model.revision
  $('#apply').disabled=!n
  $('#propsErr').hidden=true
 }
 if(page==='sketch')sketch()
}
function sketch(){
 const p=draft, s=365/Math.max(p.outer,90), cx=280,cy=248
 const circ=(x,y,r,fill='none',col='#2160ba',dash='')=>`<circle cx="${x}" cy="${y}" r="${r}" stroke="${col}" stroke-width="1.7" fill="${fill}" stroke-dasharray="${dash}"/>`
 let n=Math.max(0,Math.min(16,Math.floor(p.count)))
 let a=circ(cx,cy,p.outer*s/2,'#dfeafb')+circ(cx,cy,p.boss*s/2,'#c4dbfa')+circ(cx,cy,p.bore*s/2,'#f6faff')+circ(cx,cy,p.pcd*s/2,'none','#7894b2','9 5')
 for(let i=0;i<n;i++)a+=circ(cx+Math.cos(i*2*Math.PI/n)*p.pcd*s/2,cy-Math.sin(i*2*Math.PI/n)*p.pcd*s/2,p.hole*s/2,'#fff')
 $('#paper').innerHTML=`<svg viewBox="0 0 560 510"><path fill="none" d="M97 65V37H463V65 M97 33V41M463 33V41" stroke="#275086"/>${a}<path d="M280 55V440M73 248H486" stroke="#7d9ac4" stroke-dasharray="12 4 2 4"/><g font-size="15" fill="#224d87" text-anchor="middle"><text x="280" y="26">Ø${p.outer}</text><text x="280" y="241">Ø${p.bore}</text><text x="280" y="474">${n} × Ø${p.hole}　·　PCD ${p.pcd}　·　${n?fmt(360/n,2):'–'}°</text></g></svg>`
 let v=$('#sketchstate');if(v)v.innerHTML=tip('正在预检约束…')
}
function toolbar(){
 $('#stage').classList.toggle('assembly',page==='assembly')
 let paper=['drawing','sketch'].includes(page)
 $('#paper').hidden=!paper;$('#view').hidden=paper;$('#toolbar').hidden=paper;$('#motion').hidden=page!=='assembly'
 $('#hud').hidden=paper
 $('#hud').innerHTML=`<div class="row">${btn('views','Rotate3d','切换视角','pill',({iso:'等轴测',front:'正视图',top:'俯视图',right:'右视图'}[mode])+ico('ChevronDown',true))}</div>${btn('intent','SquareTerminal','离线指令 / JSON','pill ai','设计指令')}`
 $('#toolbar').innerHTML=btn('fit','Scan','适合窗口')+btn('zoom','ZoomIn','放大')+btn('out','ZoomOut','缩小')+'<span class="sep"></span>'+btn('sketch','PencilRuler','约束草图')+btn('edges','Box','边线显示',ctl.edge?'on':'')+btn('explode','UnfoldVertical','分解视图',ctl.explode?'on':'')+btn('distance','Ruler','两点测距',ctl.measuring?'on':'')+'<span class="sep"></span>'+btn('bom','Table','物料清单')
 if(page==='assembly'){
  $('#motion').innerHTML=btn('play',ctl.running?'Pause':'Play','播放或暂停','primary')+`<input type="range" min="0" max="360" step="0.1" aria-label="转角" id="angle" value="${ctl.angle}"><span class="deg">${fmt(ctl.angle,1)}°</span><select title="播放倍率" id="rate">${[1,.25,.1,.01].map(rate=>'<option value="'+rate+'" '+(ctl.rate===rate?'selected':'')+'>'+rate+'×</option>').join('')}</select>`
  ctl.tick=a=>{if($('#angle')){$('#angle').value=a;$('.deg').textContent=fmt(a,1)+'°'}}
 }
 if(page==='drawing'){$('#paper').innerHTML=`<img src="${file('drawing.svg')}" alt="法兰工程图" style="width:${zoom*100}%">`}
 else if(page==='sketch')sketch()
 else $('#paper').innerHTML=''
}
function showPage(p){
 if(p!=='assembly'){ctl.running=false;ctl.angle=0}
 page=p
 $$('nav [data-page]').forEach(el=>el.classList.toggle('active',el.dataset.page===(p==='sketch'?'model':p)))
 if(innerWidth<=970)document.body.classList.add('noleft')
 if(innerWidth>740)document.body.classList.remove('noright')
 if(p==='sketch')active='sketch'
 else if(active==='sketch')active='root'
 toolbar();tree();right();if(page==='sketch')previewSoon()
 ctl.invalidate()
}
function previewSoon(){
 clearTimeout(dirtyTimer)
 let expected=JSON.stringify(params())
 dirtyTimer=setTimeout(async()=>{
  let v=await api('preview',{base:model.revision,changes:JSON.parse(expected)})
  if(JSON.stringify(params())!==expected)return
  if($('#propsErr')){$('#propsErr').hidden=v.ok;$('#propsErr').innerHTML=v.ok?'':notice(v.message,'bad')}
  if($('#sketchstate'))$('#sketchstate').innerHTML=v.ok?notice('同心、等径、等角约束满足','ok'):notice(v.message,'bad')
 },220)
}
let draftNote=''
async function activate(data,first=false){
 if(!data.ok)throw Error(data.message)
 draftNote=''
 model=data;draft={...model.spec};$('#revision').textContent=model.revision
 $('#health').className=colors[model.status]
 $('#health').innerHTML=ico(model.status==='passed'?'CircleCheck':'TriangleAlert',true)+' '+statuses[model.status]+'　·　'+model.report.step.solids+' 个实体'
 $('#kernel').textContent='OCCT 8.0　/　'+(ctl.renderer?'WebGL 2':'CPU 视图')
 $('#calc').textContent='Rattle 源码 · '+(model.plan.engine==='rustc-compat'?'rustc 兼容构建':model.plan.engine)
 let mesh=await (await fetch(file('mesh.json'))).json()
 ctl.load(mesh,model.spec);ctl.running=false;ctl.angle=0;ctl.rate=model.spec.rpm>600?.01:model.spec.rpm>120?.1:1
 if(first)ctl.snap('iso')
 if(model.status==='interference')ctl.highlight='shaft'
 else ctl.highlight=''
 showPage(page)
}
async function commit(changes,note,from){
 if(pending)return
 actions.close();busy('重建实体 · 检查干涉 · 回读 STEP…')
 try{
  let r=await api(from?'restore':'commit',{base:model.revision,changes,note,revision:from})
  if(!r.ok){
    if(r.code==='REVISION_CONFLICT')modal('当前模型已经更新',notice(r.message,'warn')+`<button class="full primary" data-action="reload">读取最新版本并放弃未保存修改</button>`)
    else{toast(r.message,true,6500);if($('#propsErr')){$('#propsErr').hidden=false;$('#propsErr').innerHTML=notice(r.message,'bad')}}
    return
  }
  if(page==='sketch')page='model'
  await activate(r);toast('已保存 '+model.revision+' · '+statuses[model.status],model.status!=='passed')
 }finally{busy()}
}
actions.apply=()=>commit(params(),draftNote||undefined)
actions.reload=async()=>{actions.close();await activate(await api('inspect'))}
actions.reset=()=>{draftNote='';draft={...model.spec};right();if(page==='sketch')previewSoon()}
actions.sketch=()=>showPage('sketch')
actions.fit=()=>{mode='iso';ctl.snap('iso');toolbar()}
actions.edges=()=>{ctl.edge=!ctl.edge;ctl.invalidate();toolbar()}
actions.distance=()=>{
 if(!ctl.measuring){ctl.running=false;ctl.angle=0;ctl.explode=0;ctl.resize()}
 ctl.measuring=!ctl.measuring;ctl.points=[];$('#view').classList.toggle('measure',ctl.measuring);ctl.invalidate();toolbar()
 toast(ctl.measuring?'选取模型上的两个点 · 网格近似测距':'已退出测距')
}
actions.explode=()=>{if(ctl.measuring)actions.distance();ctl.explode=ctl.explode?0:Math.max(58,model.spec.outer*.6,model.spec.thickness+model.spec.rise+39);actions.fit()}
actions.zoom=()=>{ctl.camera.zoom=Math.min(16,ctl.camera.zoom*1.22);ctl.camera.updateProjectionMatrix();ctl.invalidate()}
actions.out=()=>{ctl.camera.zoom=Math.max(.18,ctl.camera.zoom/1.22);ctl.camera.updateProjectionMatrix();ctl.invalidate()}
actions.views=()=>modal('正交视角',`<div class="row">${Object.entries({iso:'等轴测',front:'正视图',top:'俯视图',right:'右视图'}).map(([k,n])=>'<button class="outline" data-view="'+k+'">'+n+'</button>').join('')}</div>`+tip('左键拖动旋转，滚轮缩放，右键拖动平移。单击实体可选中零件。'))
actions.play=()=>{
 if(ctl.measuring)actions.distance()
 ctl.running=!ctl.running;ctl.last=performance.now();toolbar();ctl.invalidate()
}
actions.paperin=()=>{zoom=Math.min(4,zoom*1.3);toolbar()}
actions.paperout=()=>{zoom=Math.max(.6,zoom/1.3);toolbar()}
actions.paperfit=()=>{zoom=1;toolbar()}
actions.print=()=>window.print()
actions.bom=()=>modal('物料清单 · '+model.revision,`<table><tr><th>件号</th><th>名称</th><th>材料</th><th>数量</th><th>质量 g</th></tr>${model.report.bom.map(row=>'<tr>'+[...row.slice(0,4),fmt(row[6],2)].map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')}</table>${line('总质量',fmt(model.plan.total_g,2)+' g')}${tip('质量按各零件的实体体积与标称材料密度估算。')}<a class="btn full" href="${file('bom.csv')}?download">下载 BOM · CSV</a>`)
actions.verify=async()=>{
 busy('从本机 STEP 文件重新量测…')
 try{let v=await api('verify',{revision:model.revision})
 modal('STEP 文件复核 · '+model.revision,!v.ok?notice(v.message,'bad'):notice('4 个文件已通过独立回读与几何尺寸比对','ok')+line('有效实体数',v.step.solids)+line('总体积',fmt(v.step.volume_mm3,4)+' mm³')+line('重读体积差',v.step.volume_error_mm3.toExponential(3)+' mm³')+line('最大孔位误差',v.step.measurements.max_hole_error_mm.toExponential(3)+' mm')+tip('本次使用同一 OCCT 内核重新读取 3 个零件和 1 个装配文件。验证结果与版本已记录。装配干涉与制造要求另见检验页。'))
 }finally{busy()}
}
actions.export=()=>{
 let files={'project.zip':'整套工程包','assembly.step':'装配实体','flange.step':'凸台法兰','sleeve.step':'翻边轴套','shaft.step':'横孔转轴','drawing.svg':'A3 工程图','flange.dxf':'法兰轮廓','bom.csv':'物料清单','motion.csv':'运动轨迹','report.json':'检验报告','spec.json':'可编辑参数','plan.json':'特征定义'}
 modal('导出已保存版本 · '+model.revision,(model.status!=='passed'?notice('此版本仍有风险或干涉，仅供复查。','warn'):'')+tip('工程包包含 STEP、图纸、参数、特征定义、CSV、修改记录与检验结果。')+`<div class="filelist">${Object.entries(files).map(([f,t])=>`<a class="btn" href="${file(f)}?download">${ico('FileDown')}${t}<small>${f.split('.')[1].toUpperCase()}</small></a>`).join('')}</div>`)
}
function diff(from,changes){
 return Object.entries(changes).map(([k,v])=>line(desc.parameters[k]?.[0]||'法兰材料',esc(desc.materials[from[k]]||from[k])+' → '+esc(desc.materials[v]||v))).join('')
}
actions.history=async()=>{
 let data=await api('history')
 modal('本机版本 · '+data.versions.length+' 版',`<div class="row"><button class="outline" data-action="audit">${ico('History')}查看操作审计</button><button class="outline" data-action="reload">${ico('RefreshCw')}加载最新版</button></div>`+data.versions.map((m,i)=>`<div class="item-card"><b>${m.revision}　${esc(m.note)}</b><p><small>${esc(m.time.replace('T',' ').slice(0,19))}　·　${esc(m.actor)}　·　${statuses[m.status]}</small></p>${m.base?diff(data.versions[i+1]?.spec||{},m.changes):line('首版','Ø'+m.spec.outer+' / '+m.spec.count+' 孔')}<div class="row"><a class="btn" href="${file('project.zip',m.revision)}?download">下载工程包</a>${i?'<button class="outline" data-restore="'+m.revision+'">恢复为新版本</button>':''}</div></div>`).join(''))
}
actions.audit=async()=>{
 let v=await api('audit')
 modal('操作审计 · 最近 150 条',v.events.map(e=>`<div class="item-card"><b>${esc(e.name)}　${esc(e.data.revision)}</b>　<span class="${e.data.ok?'ok':'bad'}">${e.data.ok?'执行成功':'拒绝或失败'}</span><br><small>${esc(e.time)}</small><pre>${esc(JSON.stringify(e.data,null,2))}</pre></div>`).join(''))
}
actions.gauge=()=>{
 modal('实测判定 · '+model.revision,tip('输入一个安装孔的截面中心偏差及凸台端面一整周指示表的极值。数据会连同版本号保存至本机审计记录。')+['中心偏差 ΔX','中心偏差 ΔY','指示表最小读数','指示表最大读数'].map((k,i)=>`<label class="field">${k} · mm<input type="number" id="g${i}" step="0.001" required></label>`).join('')+`<div class="row"><button data-action="readings" class="outline">填入示例值</button><button class="primary" data-action="measure">计算并记录</button></div><div id="result"></div>`+tip('此项是单截面位置与端面跳动的简化判定，未评估完整孔轴线。'))
}
actions.readings=()=>[.03,-.04,.02,.07].forEach((x,i)=>$('#g'+i).value=x)
actions.measure=async()=>{
 let [dx,dy,reading_min,reading_max]=[0,1,2,3].map(i=>$('#g'+i).valueAsNumber)
 let v=await api('measure',{revision:model.revision,dx,dy,reading_min,reading_max}),g=v.measurement
 $('#result').innerHTML=!v.ok?notice(v.message,'bad'):line('位置度偏差 / 上限',fmt(g.actual_position,5)+' / '+model.spec.position+' mm',g.position_ok?'ok':'bad')+line('端面跳动 / 上限',fmt(g.actual_runout,5)+' / '+model.spec.runout+' mm',g.runout_ok?'ok':'bad')+notice(g.ok?'输入读数在本版公差范围内':'输入读数超出公差范围',g.ok?'ok':'bad')
}
actions.connect=()=>openAI('assembly',()=>({design:model.spec,base:model.revision}),spec=>{
 if(Object.keys(params()).length&&!confirm('将替换未保存的参数草稿，继续？'))throw Error('已保留原草稿')
 draftNote=spec.note;draft={...model.spec,...spec.changes};active='root';showPage('model');updateDirty();previewSoon();toast('已填入参数草稿，请核对后应用')
})
actions.studio=()=>{if(!Object.keys(params()).length||confirm('离开将放弃未提交的参数，继续？'))location.href='/studio.html'}
const examples=['把孔数改为 10，厚度改为 16 mm','材料改为 6061 铝，圆角 3 mm','轴径 28.2 mm，转速 120 rpm']
actions.intent=()=>{
 proposed=null
 modal('设计指令',`<p>离线解析中英文参数指令，或粘贴 AI 生成的 JSON 修改项。当前以 ${model.revision} 为基线。应用后将替代未提交的手动修改。</p><textarea id="input" maxlength="500" aria-label="输入设计指令" placeholder='例如 {"count":10,"pcd":88}'>${examples[0]}</textarea><div class="row">${['调整孔阵列','更换材料','测试过盈'].map((text,i)=>`<button data-example="${i}" class="outline">${text}</button>`).join('')}</div><div id="proposal"></div><div class="row"><button data-action="parse" class="outline">预检指令</button><button class="primary" id="accept" data-action="accept" disabled>应用并重建</button></div>`+tip('受限参数语法，不调用云端模型。先预检，再决定是否提交。'))
}
actions.parse=async()=>{
 proposed=null;$('#accept').disabled=true
 let text=$('#input').value.trim(),res
 try{
  if(text.startsWith('{')){
   let obj=JSON.parse(text);res=await api('preview',{base:model.revision,changes:obj.changes||obj})
  }else res=await api('intent',{base:model.revision,text})
 }catch(e){res={ok:false,message:'JSON 格式有误或服务不可用'}}
 if(!$('#input')||$('#input').value.trim()!==text)return
 if(res.ok&&!Object.keys(res.changes).length)res={ok:false,message:'与当前设计相同'}
 if(res.ok){proposed={changes:res.changes,note:text};$('#accept').disabled=false}
 let risk=res.checks?.warnings||[]
 $('#proposal').innerHTML='<div class="item-card">'+(res.ok?diff(model.spec,res.changes)+(risk.length?notice(risk.map(k=>desc.labels[k]).join(' '),'warn'):notice('尺寸预检通过，提交时将进行实体复核。','ok')):notice(res.message,'bad'))+'</div>'
}
actions.accept=()=>proposed&&commit(proposed.changes,proposed.note)
document.addEventListener('click',async e=>{
 let el=e.target.closest('[data-action],[data-page],[data-toggle],[data-eye],[data-feature],[data-view],[data-example],[data-restore]')
 if(!el||pending)return
 const d=el.dataset
 try{
 if(d.action)await actions[d.action]?.()
 else if(d.page)showPage(d.page)
 else if(d.toggle){hidden.has(d.toggle)?hidden.delete(d.toggle):hidden.add(d.toggle);tree()}
 else if(d.eye){ctl.visible[d.eye]=!ctl.visible[d.eye];ctl.invalidate();tree()}
 else if(d.feature)selectFeature(d.feature)
 else if(d.view){mode=d.view;ctl.snap(mode);toolbar();actions.close()}
 else if(d.example!==undefined){$('#input').value=examples[+d.example];$('#input').dispatchEvent(new Event('input',{bubbles:true}))}
 else if(d.restore)await commit({},'从 '+d.restore+' 恢复',d.restore)
 }catch(err){busy();toast(err.message,true)}
})
document.addEventListener('input',e=>{
 const el=e.target,k=el.dataset.field
 if(k){draft[k]=k==='material'?el.value:(Number.isFinite(el.valueAsNumber)?el.valueAsNumber:null)
  el.closest('label').classList.toggle('changed',draft[k]!==model.spec[k]);updateDirty();previewSoon()}
 if(el.id==='input'){proposed=null;$('#proposal').innerHTML='';$('#accept').disabled=true}
 if(el.id==='angle'){ctl.angle=+el.value;$('.deg').textContent=fmt(ctl.angle,1)+'°';if(ctl.running){ctl.running=false;setTimeout(toolbar,0)}ctl.invalidate()}
 if(el.id==='rate')ctl.rate=+el.value
})
document.addEventListener('keydown',e=>{
 if(pending||!model||document.querySelector("#assistant[open]"))return
 if((e.ctrlKey||e.metaKey)&&e.key==='Enter'&&!$('dialog').open){e.preventDefault();if(Object.keys(params()).length)actions.apply()}
 if(e.key==='Escape'&&ctl.measuring&&!$('dialog').open)actions.distance()
})
async function main(){
 try{
 if(innerWidth<=970)document.body.classList.add('noleft')
 if(innerWidth<=740)document.body.classList.add('noright')
 ctl=new Viewer($('#view'),k=>selectFeature(k||'root'),d=>toast(d===null?'请选择第二点':'两点距离约 '+fmt(d)+' mm · 网格量测',false,6000))
 desc=await api('describe')
 await activate(await api('inspect'),true);busy()
 window.addEventListener('focus',async()=>{
  if(pending||$('dialog').open||!model)return
  let v=await api('history')
  if(v.versions[0].revision!==model.revision)toast('有新版本。请在历史中加载最新模型。',false,5200)
 })
 }catch(e){$('#busy span').textContent='启动失败 · '+e.message;console.error(e)}
}
main()

window.waoUnsaved=()=>Boolean(pending||Boolean(model&&Object.keys(params()).length))
