import {T,icons} from './vendor.js'
import {Viewer} from './viewer.js'

const $=s=>document.querySelector(s)
const all=s=>[...document.querySelectorAll(s)]
const key=JSON.stringify, copy=v=>JSON.parse(key(v))
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const icon=name=>'<svg class="ico" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8" fill="none" stroke-linecap="round" stroke-linejoin="round">'+(icons[name]||icons.Box).map(([tag,obj])=>'<'+tag+' '+Object.entries(obj).map(([k,v])=>k+'="'+v+'"').join(' ')+'/>').join('')+'</svg>'
all('[data-i]').forEach(n=>n.outerHTML=icon(n.dataset.i))
const fmt=(v,d=3)=>Number(v.toFixed(d)).toLocaleString('zh-CN',{maximumFractionDigits:d})
const labels={U:'U 形槽',L:'L 形折边',Z:'Z 形折边',folded:'折弯实体',flat:'展开毛坯',frame:'平面框架',cage:'立体框架',stand:'四腿支架',smooth:'平滑放样',ruled:'直纹放样',ellipse:'椭圆',rectangle:'矩形',bolt:'外六角螺栓',socket:'内六角螺钉',nut:'六角螺母',washer:'平垫圈'}
const hints={
 sheet:'宽度与折边均为切点之间的直线长度。角度为相对于展开平面的转角。四孔直径填 0 可取消开孔，孔心边距从中部直段边缘起算。',
 weldment:'四角采用直切对接，纵梁抵住横梁，立柱位于上下框架之间。方管截面以直角简化。定尺计算每根成品预留一次锯缝。',
 surface:'每个截面可设置位置、形状与转角，Z 坐标按升序排列。缩进为 0 时生成实心体，否则由内外放样形成贯通薄壁。缩进沿截面轴测量，非等法向壁厚。',
 fastener:'粗牙公制装配模型。螺纹线仅供显示，STEP 中保留公称直径。未计入牙型、倒角、圆角或配合公差，不用作加工依据。'
}
const reportTitle={sheet:'折弯表',weldment:'切割明细',surface:'截面清单',fastener:'规格表'}
const altTitle={sheet:'展开图',weldment:'排料图',surface:'截面表',fastener:'规格表'}
const dialog=$('dialog')
const ctl=new Viewer($('#view'),()=>{},dist=>{$('#mode').textContent=dist==null?'选择第二点':'近似距离 '+fmt(dist/ratio)+' mm'})
let desc,kind,p,init,base=null,tail=[],preview=null,vision='',alternate=false,ratio=1,mod=false,busy=false,delay,timer,refreshCamera=true
const draftId=()=>'fab-'+Date.now().toString(36)
let id=draftId()
const last=()=>key(p)===vision&&preview
const changed=()=>mod&&key(p)!==key(init)
const guard=()=>!changed()||confirm('工艺参数尚未保存，确定离开当前设计吗？')
const api=async(op,data={})=>{
 const r=await fetch('/api/'+op,{method:'POST',headers:{'Content-Type':'application/json','X-WAO':'workbench','X-WAO-Language':document.documentElement?.lang||'zh'},body:key(data)})
 const res=await r.json()
 if(!r.ok||!res.ok)throw Error(res.message||res.code||'本机服务没有返回结果')
 return res
}
function show(title,html){
 $('#modalTitle').textContent=title
 $('#modal').innerHTML=html+'<div class="notice bad" id="err" hidden></div>'
 if(!dialog.open)dialog.showModal()
 dialog.scrollTop=0
}
function error(msg){
 const e=$(dialog.open?'#err':'#propsErr')
 if(e){e.textContent=msg;e.hidden=!msg}
 if(msg&&!dialog.open){$('#health').textContent='需要复核 · '+msg;$('#health').className='bad'}
}
function toast(msg){
 clearTimeout(timer);$('#msg').hidden=false;$('#msg').textContent=msg
 timer=setTimeout(()=>$('#msg').hidden=true,3200)
}
function block(name,html,small=''){
 return `<div class="block"><div class="sectionhead">${esc(name)}<span>${esc(small)}</span></div>${html}</div>`
}
const row=(name,v)=>'<div class="line"><span>'+esc(name)+'</span><b>'+esc(v)+'</b></div>'
const numeric=(field,label,v,min,max,unit='mm')=>`<label class="field"><span>${esc(label)}</span><span class="control"><input type="number" data-k="${field}" min="${min}" max="${max}" step="any" value="${esc(v)}" required><span class="unit">${esc(unit)}</span></span></label>`
const select=(field,label,v,choices)=>`<label class="field"><span>${esc(label)}</span><select data-k="${field}">${choices.map(c=>`<option value="${esc(c)}" ${c===v?'selected':''}>${esc(labels[c]||c)}</option>`).join('')}</select></label>`
function editor(active=0){
 const form=desc.forms[kind]
 let html=''
 for(const [k,[label,_,a,b,unit]] of Object.entries(form)){
  if(k==='profiles'||(k==='left'&&p.profile==='L')||(k==='inset'&&p.hole===0)||(k==='height'&&p.type==='frame')||(k==='length'&&['washer','nut'].includes(p.type)))continue
  html+=Array.isArray(a)?select(k,label,p[k],a):numeric(k,label,p[k],a,b,unit)
 }
 html=block('设计参数',html)
 if(kind==='surface'){
  const dim=['宽 X','深 Y','位置 Z','偏移 X','偏移 Y','旋转角']
  html+=block('截面顺序',p.profiles.map((r,i)=>`<details class="profile" ${i===active?'open':''}><summary>截面 ${i+1}<small>${esc(labels[r[6]])} · Z ${esc(r[2])}</small></summary>${select(i+'.6','类型',r[6],['ellipse','rectangle'])}${dim.map((s,j)=>numeric(i+'.'+j,s,r[j],j<2?1:j===5?-360:-1000,j===5?360:j<=2?2000:1000,j===5?'°':'mm')).join('')}<button class="outline full" data-rm="${i}" ${p.profiles.length<3?'disabled':''}>删除截面</button></details>`).join('')+`<button class="outline full" id="addSection" ${p.profiles.length>=8?'disabled':''}>${icon('Plus')}添加截面</button>`,p.profiles.length+' / 8')
 }
 $('#editor').innerHTML=html+'<div class="block"><p class="tip">'+hints[kind]+'</p></div>'
 $('#kind').textContent=desc.names[kind]
 $('#title').textContent=base?.name||desc.names[kind]
 all('nav [data-page]').forEach(b=>b.classList.toggle('active',b.dataset.page===kind))
 $('#altTab').textContent=altTitle[kind]
}
function begin(k,item){
 clearTimeout(delay);delay=undefined
 const f=item?.features?.[0]
 if(!desc.forms[k]||item&&f.shape!=='fabrication')throw Error('此零件没有制造基体，请到零件工作台修改。')
 const defaults=Object.fromEntries(Object.entries(desc.forms[k]).map(([field,v])=>[field,copy(v[1])]))
 kind=k;base=item||null;id=base?.id||draftId();tail=item?.features.slice(1)||[]
 p={...defaults,...copy(f?.params||{})};init=copy(p);mod=false;alternate=false;refreshCamera=true
 preview=null;vision='';$('#report').innerHTML='';$('#downloads').innerHTML=''
 $('#editor').scrollTop=0
 $('#view').hidden=true
 switchView(false);editor();status()
}
function status(){
 const ok=!!last()
 $('#revision').textContent=base?base.revision+(changed()?' *':''):'草稿'
 $('#health').className=ok?'ok':'warn'
 $('#health').textContent=ok?'实体有效 · STEP 回读通过':'待重建与复核'
 $('#mode').textContent=ok?(base&&!changed()?base.id+' · '+base.revision:'预览 · 未保存'):(preview?'显示上次实体':'计算中')
 $('#dirty').textContent=ok?(base&&!changed()?'当前版本已保存':'已通过几何检查，可保存到零件库'):'修改后将自动重建'
 $('#save').disabled=!ok||(base&&!changed())||busy
 $('#expert').disabled=!base||changed()||busy
 $('#altTab').disabled=!ok
 $('#table').disabled=!ok
 $('#downloads').hidden=!ok
 $('#report').style.opacity=ok?'1':'.5'
}
function resetMeasure(){
 ctl.points=[];ctl.measuring=false
 $('#view').classList.remove('measure');$('#measure').classList.remove('on');ctl.invalidate()
}
function switchView(alt){
 alternate=alt
 $('#modelTab').classList.toggle('on',!alt)
 $('#altTab').classList.toggle('on',alt)
 $('#view').hidden=alt||!preview;$('#toolbar').hidden=alt||!preview
 $('#paper').hidden=!alt
 if(alt&&last())paper()
 else if(preview){ctl.resize();ctl.invalidate()}
}
function display(mesh,report,geom){
 const [x,y,z,X,Y,Z]=report.bbox
 const dims=[X-x,Y-y,Z-z]
 ratio=130/Math.max(...dims)
 ctl.load(mesh,{outer:Math.max(130,Math.hypot(...dims)*ratio*.85),material:'steel',thickness:14,rise:12})
 ctl.group.scale.setScalar(ratio)
 ctl.group.position.set(-(X+x)*ratio/2,-(Y+y)*ratio/2,26*.51-(Z+z)*ratio/2)
 if(kind==='fastener'&&geom.thread_length>0&&p.type!=='nut'&&ctl.renderer) {
  const rad=geom.diameter*.502
  const turns=geom.thread_length/geom.pitch
  const n=Math.ceil(turns*24),points=[]
  for(let i=0;i<=n;i++){
   const angle=2*Math.PI*turns*i/n
   points.push(new T.Vector3(Math.cos(angle)*rad,Math.sin(angle)*rad,-geom.thread_length*(1-i/n)))
  }
  const coil=new T.Line(new T.BufferGeometry().setFromPoints(points),new T.LineBasicMaterial({color:0x354867}))
  ctl.parts.flange.add(coil)
 }
 if(refreshCamera)ctl.snap('iso')
 refreshCamera=false;resetMeasure()
}
function table(){
 const [cols,...rows]=preview.plan.documents.rows
 const cells=(r,s)=>'<tr>'+r.map(i=>'<'+s+'>'+esc(i)+'</'+s+'>').join('')+'</tr>'
 return '<div class="scroll"><table><thead>'+cells(cols,'th')+'</thead><tbody>'+rows.map(r=>cells(r,'td')).join('')+'</tbody></table></div>'
}
function paper(){
 const g=preview.plan.geometry
 let body=table()
 if(kind==='sheet'){
  body=`<img alt="展开轮廓与折线" src="data:image/svg+xml;charset=utf-8,${encodeURIComponent(preview.plan.documents.svg)}"><p>${fmt(g.flat_width)} × ${fmt(p.length)} mm　·　蓝色向上折，橙色向下折　·　折线不参与切割</p>`
 }
 if(kind==='weldment'){
  body=g.scrap.map((w,i)=>`<div>原料 ${i+1}　·　余 ${fmt(w)} mm</div><div class="saw">${g.cuts.map((c,j)=>g.bars[j]===i+1?`<span class="dir${c[3]}" title="${j+1} 号件 · ${fmt(c[4])} mm" style="width:${100*(c[4]+p.kerf)/p.stock}%">${j+1}</span>`:'').join('')}</div>`).join('')+'<p>编号与切割明细对应。每段长度含一次锯缝。斜纹区域为余料。</p>'+table()
 }
 $('#paper').innerHTML=`<article><h3>${altTitle[kind]}　·　${esc(desc.names[kind])}</h3>${body}</article>`
}
function report(){
 const r=preview.report,g=preview.plan.geometry
 let body='',warn=''
 if(kind==='sheet'){
  body=row('展开宽度',fmt(g.flat_width)+' mm')+row('单折弯曲余量',fmt(g.allowance)+' mm')+row('折弯次数',g.bend_centers.length)+row('净展开面积',fmt(g.flat_area,1)+' mm²')
  body+=g.bend_centers.map((x,i)=>row('折线 '+(i+1)+' 距左缘',fmt(x)+' mm')).join('')
  warn='中性层余量按 θ × (R + Kt) 计算。K 因子需要用实际材料和模具校准。'
 }else if(kind==='weldment'){
  body=row('型材用量',fmt(g.length/1000)+' m')+row('切割件',g.cuts.length+' 根')+row('定尺',g.scrap.length+' 根')+row('净材利用率',fmt(100*g.yield_ratio,2)+' %')+row('锯缝总长',fmt(p.kerf*g.cuts.length)+' mm')+row('余料合计',fmt(g.scrap.reduce((a,v)=>a+v,0))+' mm')
  warn='按净长降序依次装入首根可用原料。未计端部修整、焊缝和热变形。'
 }else if(kind==='surface'){
  body=row('截面数',g.sections.length)+row('沿 Z 跨距',fmt(g.sections.at(-1)[2]-g.sections[0][2])+' mm')+g.areas.map((v,i)=>row('截面 '+(i+1)+' 净面积',fmt(v,2)+' mm²')).join('')
  warn='放样后的几何完整性由内核检查。请另行复核最小壁厚和曲面连续性。'
 }else{
  body=row('规格',p.size)+row('类别',labels[p.type])+row('头高或厚度',fmt(g.head_height)+' mm')+row(['nut','bolt'].includes(p.type)?'对边宽度':'外径',fmt(g.span)+' mm')
  if(p.type!=='washer')body+=row('螺距',fmt(g.pitch)+' mm')
  if(p.type==='socket')body+=row('内六角对边',fmt(g.socket)+' mm')+row('槽深',fmt(g.depth)+' mm')
  if(g.bore)body+=row('简化内径',fmt(g.bore)+' mm')
  warn=hints.fastener
 }
 if(tail.length)warn+=' 此表仅对应首个制造特征，不包含其后 '+tail.length+' 个加工特征。'
 const bbox=r.bbox.slice(0,3).map((x,i)=>fmt(r.bbox[i+3]-x,2)).join(' × ')
 $('#report').innerHTML=block('制造参数',body+'<div class="notice">'+esc(warn)+'</div>')+block('最终实体',row('包围盒',bbox)+row('体积',fmt(r.volume_mm3,2)+' mm³')+row('表面积',fmt(r.area_mm2,2)+' mm²')+row('回读体积差',r.step.volume_error_mm3.toExponential(2)+' mm³'),r.faces+' 个面')
 const out=(type,name)=>`<button data-dl="${type}" class="outline">${icon('Download')}${name}</button>`
 const files=kind==='sheet'?'<div class="row">'+out('dxf','DXF 展开')+out('svg','SVG')+'</div>':''
 $('#downloads').innerHTML=out('csv',reportTitle[kind]+' · CSV')+files+(base&&!changed()?`<a class="btn" download href="/studio-file/${encodeURIComponent(id)}/${esc(base.revision)}/project.zip?download">${icon('FileDown')}零件包 · STEP / STL</a>`:'<small>保存后可下载 STEP 和 STL 文件。</small>')
}
async function rebuild(){
 clearTimeout(delay)
 const plan=await api('fab_plan',{kind,params:p})
 if(base?.features[0]?.name)plan.features[0].name=base.features[0].name
 const features=[...plan.features,...tail]
 const data=await api('studio_preview',{id,features,...(base?{base:base.revision}:{}),mesh:true})
 preview={plan,features,report:data.report};vision=key(p)
 display(data.mesh,data.report,plan.geometry)
 report();switchView(alternate);status()
}
async function task(text,fn){
 if(busy)return
 clearTimeout(delay);busy=true;error('')
 $('#busy span').textContent=text;$('#busy').hidden=false;dialog.inert=true
 document.querySelector('main').inert=true
 try{await fn()}
 catch(e){error(e.message)}
 finally{
  document.querySelector('main').inert=false
  $('#busy').hidden=true;dialog.inert=false;busy=false
  if(preview&&last())status()
 }
}
function queue(){
 mod=true;error('');status();switchView(false)
 clearTimeout(delay)
 if(!$('#editor input:invalid')&&!dialog.open)delay=setTimeout(()=>task('重建工艺件并回读 STEP…',rebuild),820)
}
async function fresh(k,item){
 if(!guard())return
 return task('准备参数与预览…',async()=>{
  begin(k,item);dialog.close()
  await rebuild()
 })
}
async function list(){
 const data=await api('studio_list')
 show('打开工艺件','<p>这里列出零件库中的项目。请选择首个特征为制造基体的零件。</p>'+data.projects.map(j=>`<button class="entry" data-id="${esc(j.id)}"><b>${esc(j.name)}</b><small>${esc(j.id)} · ${esc(j.revision)}</small></button>`).join('')+(data.projects.length?'':'<div class="notice">本机暂无已保存的零件。</div>'))
}
function save(){
 if(!last())return
 const name=base?.name||desc.names[kind]
 show('保存工艺件到零件库',`<label>零件名称<input id="name" maxlength="64" value="${esc(name)}"></label>
 <label>项目 ID<input id="partid" value="${esc(id)}" ${base?'readonly':''} maxlength="24"></label>
 <label>修改说明<input id="reason" maxlength="240" value="${esc((base?'修改':'创建')+desc.names[kind])}"></label>
 <p>${tail.length?'当前模型将保留其余 '+tail.length+' 个加工特征。':''}保存前将重新生成 STEP 并进行回读检查。</p>
 <button class="primary full" id="commit">${icon('Save')}重建并保存</button>`)
}
async function commit(){
 const name=$('#name').value.trim(),value=$('#partid').value.trim()
 if(!name||!/^[a-z][a-z0-9_-]{0,23}$/.test(value))throw Error('请填写名称，项目 ID 使用小写字母开头的 1–24 位小写字母、数字、_ 或 -。')
 const data=await api('studio_commit',{id:value,name,note:$('#reason').value.trim(),features:preview.features,...(base?{base:base.revision}:{})})
 base=data;id=value;init=copy(p);mod=false;preview.report=data.report
 $('#title').textContent=name;dialog.close();report();status();toast('已保存 '+value+' · '+data.revision)
}
function download(type){
 if(!last())return
 const text=preview.plan.documents[type]
 if(!text)return
 const url=URL.createObjectURL(new Blob([type==='csv'?'\ufeff':'',text],{type:{csv:'text/csv',dxf:'application/dxf',svg:'image/svg+xml'}[type]}))
 const a=document.createElement('a');a.download=id+'-'+kind+'.'+type;a.href=url;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),15000)
}
$('#editor').addEventListener('input',e=>{
 const el=e.target,field=el.dataset.k
 if(!field||busy)return
 const v=el.tagName==='SELECT'?el.value:(Number.isFinite(el.valueAsNumber)?el.valueAsNumber:null)
 if(field.includes('.')){
  const [i,j]=field.split('.')
  p.profiles[i][j]=v
  el.closest('details').querySelector('small').textContent=labels[p.profiles[i][6]]+' · Z '+(p.profiles[i][2]??'')
 }else{
  p[field]=v
  if(['profile','type'].includes(field))editor()
 }
 el.closest('label')?.classList.add('changed')
 queue()
})
$('#editor').addEventListener('change',e=>{if(e.target.dataset.k==='hole')editor()})
document.addEventListener('click',e=>{
 const b=e.target.closest('button')
 if(!b||b.disabled||busy||!desc)return
 const d=b.dataset
 if(d.view){ctl.snap(d.view);resetMeasure();status();return}
 if(d.side){document.body.classList.toggle('no'+d.side);return}
 if(d.page&&d.page!==kind)return fresh(d.page)
 if(d.id)return task('打开工艺件…',async()=>{
  if(!guard())return
  const item=await api('studio_inspect',{id:d.id})
  if(item.features[0].shape!=='fabrication')throw Error('请选择以制造特征起始的零件。普通零件可以在零件工作台打开。')
  begin(item.features[0].kind,item);dialog.close();await rebuild()
 })
 if(d.dl)return download(d.dl)
 if(d.rm!==undefined){p.profiles.splice(+d.rm,1);editor(Math.max(0,+d.rm-1));queue();return}
 switch(b.id){
  case 'addSection':{
   const row=copy(p.profiles.at(-1));row[2]=Math.min(2000,(row[2]??0)+35)
   p.profiles.push(row);editor(p.profiles.length-1);$('#editor').scrollTop=$('#editor').scrollHeight;queue();break
  }
  case 'modelTab':switchView(false);break
  case 'altTab':switchView(true);break
  case 'table':show(reportTitle[kind],table()+'<button class="outline full" data-dl="csv">下载 CSV</button>');break
  case 'close':dialog.close();break
  case 'new':fresh(kind);break
  case 'open':case 'revision':task('读取本机项目…',list);break
  case 'expert':location.href='/studio.html?id='+encodeURIComponent(id);break
  case 'reset':p=copy(init);editor();queue();break
  case 'preview':task('重建工艺件并回读 STEP…',rebuild);break
  case 'save':save();break
  case 'commit':task('保存工艺件…',commit);break
  case 'edges':ctl.edge=!ctl.edge;ctl.invalidate();b.classList.toggle('on',ctl.edge);break
  case 'measure':ctl.measuring=!ctl.measuring;ctl.points=[];ctl.invalidate();b.classList.toggle('on',ctl.measuring);$('#view').classList.toggle('measure',ctl.measuring);status();if(ctl.measuring)$('#mode').textContent='选取两个表面点';break
 }
})
dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault()})
window.addEventListener('beforeunload',e=>{if(changed()){e.preventDefault();e.returnValue=''}})
window.addEventListener('keydown',e=>{
 if(busy||dialog.open||!desc)return
 if((e.ctrlKey||e.metaKey)&&e.key==='Enter'){e.preventDefault();task('重建工艺件…',rebuild)}
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'){e.preventDefault();if(!$('#save').disabled)save()}
})
if(innerWidth<=970)document.body.classList.add('noleft')
if(innerWidth<=740)document.body.classList.add('noright')
task('载入工艺特征…',async()=>{
 desc=await api('fab_describe')
 const query=new URLSearchParams(location.search)
 const pick=query.get('id')
 let selected=desc.forms[query.get('kind')]?query.get('kind'):'sheet'
 let item=null
 if(pick){
  try{item=await api('studio_inspect',{id:pick});if(item.features[0].shape!=='fabrication')throw Error('请选择以制造基体起始的零件。');selected=item.features[0].kind}
  catch(e){item=null;toast(e.message)}
 }
 begin(selected,item);await rebuild()
})


window.waoUnsaved=()=>Boolean(changed())
