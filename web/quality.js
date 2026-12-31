const $=s=>document.getElementById(s),E=v=>String(v??'').replace(/[&<>"']/g,s=>'&#'+s.charCodeAt(0)+';')
const option=(v,t,s)=>'<option value="'+E(v)+'" '+(v===s?'selected':'')+'>'+E(t)+'</option>'
const select=(map,active)=>Object.entries(map).map(([k,v])=>option(k,v,active)).join('')
const block=(title,body)=>'<section class="card"><h3>'+title+'</h3>'+body+'</section>'
const input=(id,title,v,type='text')=>'<label>'+E(title)+'<input type="'+type+'" step="any" id="'+id+'" value="'+E(v)+'"></label>'
const grid=body=>'<div class="formgrid">'+body+'</div>'
const notes=s=>'<p class="note">'+E(s)+'</p>'
const qp=new URLSearchParams(location.search)
let info,mode=qp.get('mode')==='post'?'post':'gdt',busy=false,record,runs=[],draft,source,dirty=false,pointIndex=0
const key=()=>({id:$('part').value,revision:$('rev').value})
const base=job=>'/study/'+key().id+'/'+key().revision+'/'+job+'/'
const kind=()=>mode==='post'?'cam':'drawing'
const date=x=>new Date(x).toLocaleString('zh-CN',{hour12:false})
function status(s,bad=false){$('status').textContent=s;$('status').className=bad?'bad':''}
async function call(op,args={}){
 const r=await fetch('/api/'+op,{method:'POST',headers:{'Content-Type':'application/json','X-WAO':'workbench','X-WAO-Language':document.documentElement?.lang||'zh'},body:JSON.stringify(args)})
 const v=await r.json();if(!v.ok)throw Error(v.message||v.code||'请求错误');return v
}
async function work(fn){
 if(busy)return
 try{busy=true;document.body.classList.add('busy');status('读取并核对工程记录…');await fn()}
 catch(e){status(e.message,true)}
 finally{busy=false;document.body.classList.remove('busy')}
}
const ok=()=>!dirty||confirm('切换后会丢弃未归档的参数，继续吗？')
function page(result){
 $('form').hidden=result;$('result').hidden=!result;$('edit').classList.toggle('selected',!result)
 $('view').disabled=!record;$('view').classList.toggle('selected',result)
 $('run').disabled=!source||result
}
const parse=(raw,name)=>{try{return JSON.parse(raw)}catch{throw Error(name+' JSON 格式有误')}}
function numbers(s,n,label){
 if(/^[,，]|[,，]$|[,，]\s*[,，]/.test(s.trim()))throw Error('存在空的数值字段 · '+label)
 let v=s.trim().split(/[,，\s]+/).map(Number)
 if(!s.trim()||(n&&v.length!==n)||!v.every(Number.isFinite))throw Error('请检查'+label+'中的数字')
 return v
}
const keys=['feature','kind','tol','refs','modifier','measured','basic','anchor','uncertainty','setup','shift']
function formGdt(){
 const d=draft
 const rows=d.frames.map((f,i)=>{
 const more=Object.fromEntries(Object.entries(f).filter(([k])=>!keys.includes(k)))
 return '<section class="card frame"><h3>框格 '+(i+1)+'<button class="reject" data-drop="'+i+'">移除</button></h3>'+
 grid(input('f'+i,'受控要素',f.feature)+'<label>几何特征<select id="k'+i+'">'+select(info.kinds,f.kind)+'</select></label>'+input('t'+i,'公差 / mm',f.tol,'number'))+
 grid(input('r'+i,'有序基准 · A,B,C',(f.refs||[]).join(','))+'<label>材料要求<select id="m'+i+'">'+select({RFS:'RFS',MMC:'MMC',LMC:'LMC'},f.modifier||'RFS')+'</select></label>'+input('b'+i,'理论尺寸 · 逗号分隔',(f.basic||[]).join(',')))+
 grid(input('x'+i,'实测几何偏差 · 可留空',f.measured,'number')+input('a'+i,'图面锚点 X, Y',(f.anchor||[]).join(','))+'<button data-anchor="'+i+'">在图上定位 '+(i+1)+'</button>')+
 grid(input('unc'+i,'误差扩展不确定度 ± mm',f.uncertainty,'number')+'<label>测点坐标<select id="setup'+i+'">'+select({local:'已按基准对齐',datum:'3-2-1 目标找正'},f.setup==='321'?'datum':'local')+'</select></label><label>基准浮动<select id="shift'+i+'">'+select({fixed:'固定',xy:'圆柱基准 XY 平移'},f.shift?'xy':'fixed')+'</select></label>')+
 '<details '+(Object.keys(more).length?'open':'')+'><summary>尺寸界限、复合框格与坐标测量</summary><textarea rows="5" id="more'+i+'">'+E(JSON.stringify(more,null,2))+'</textarea><small>可填 size、lower、points、nominals、normal 或 offsets。size.uncertainty 是尺寸扩展不确定度。未填不确定度按 0。空对象表示无附加数据。</small></details></section>'
 }).join('')
 $('form').innerHTML=block('基准与标注','<label>符号规则<select id="standard">'+select({ISO:'ISO 模式',ASME:'ASME 模式'},d.standard)+'</select></label><label>基准要素 · 可按需增删<textarea id="datums" rows="4">'+E(JSON.stringify(d.datums,null,2))+'</textarea></label><div class="minor">默认参数是演示值，请按设计图定义基准和公差。实测值未知时保持空白。</div>')+
 '<details><summary>实测坐标、表面找正与复合带选项</summary>'+notes('3-2-1 找正依次引用三个基准。在上方各基准中填写 targets 三维测点数组，按主、次、第三基准分别提供 3、2、1 点。主平面的点序定义 +Z，次基准两点连线定义 +X。')+
 notes('位置度点组在附加参数中填写 nominals 理论 XY 数组和 points 实测 XYZ 数组，按测点顺序一一对应。用点组时留空理论尺寸与实测几何偏差。')+
 notes('基准平移适用于主平面和一个圆柱材料基准，如 A,B:M。B 的 size.actual 须为测得的有效配合尺寸。复合平移在下段设 lower.translate 为 true，沿用上段点组，允许共同平移并保持上下公差带嵌套。两类平移不叠加，均固定方向。')+
 notes('读数的扩展不确定度区间跨越允许界限时，结果为人工复核。筛查不替代完整量具校准、不确定度预算和工程签审。')+'</details>'+
 '<div class="source" id="paper"><img id="preview" src="'+base(source.job)+'drawing.svg" alt="作为锚点定位的原工程图"></div><p class="tag" id="target">点击框格中的定位按钮，再点图面。</p>'+rows+
 '<button id="append">＋ 新增公差框格</button><details><summary>输入结构与测量规则</summary><pre>'+E(JSON.stringify(info.rules,null,2))+'</pre></details>'
 $('append').onclick=()=>work(async()=>{captureGdt();draft.frames.push({feature:'',kind:'flatness',tol:0.05});dirty=true;formGdt();$('f'+(draft.frames.length-1)).focus();status('已添加框格')})
 document.querySelectorAll('[data-drop]').forEach(b=>b.onclick=()=>work(async()=>{captureGdt();draft.frames.splice(+b.dataset.drop,1);dirty=true;formGdt();status('已移除框格')}))
 document.querySelectorAll('[data-anchor]').forEach(b=>b.onclick=()=>{pointIndex=+b.dataset.anchor;$('target').textContent='请在工程图上单击，标记框格 '+(pointIndex+1);$('paper').scrollIntoView({block:'center'})})
 const mark=()=>{
  $('paper').querySelectorAll('.mark').forEach(a=>a.remove())
  d.frames.forEach((f,i)=>{const a=$('a'+i).value.split(',').map(Number);if(a.length===2&&a.every(Number.isFinite)){
   let tag=document.createElement('span');tag.className='mark';tag.textContent=i+1;tag.style.left=(100*a[0]/420)+'%';tag.style.top=(100*a[1]/297)+'%';$('paper').append(tag)
  }})
 }
 pointIndex=null;mark()
 $('paper').onclick=ev=>{
  if(pointIndex===null)return
  const r=$('preview').getBoundingClientRect()
  $('a'+pointIndex).value=[420*(ev.clientX-r.left)/r.width,297*(ev.clientY-r.top)/r.height].map(v=>v.toFixed(2)).join(',')
  dirty=true;mark();$('target').textContent='已定位框格 '+(pointIndex+1);pointIndex=null
 }
}
function captureGdt(){
 const datums=parse($('datums').value,'基准')
 const frames=draft.frames.map((_,i)=>{
  const more=parse($('more'+i).value,'附加参数')
  const f={...more,feature:$('f'+i).value.trim(),kind:$('k'+i).value,tol:+$('t'+i).value,modifier:$('m'+i).value}
  const refs=$('r'+i).value.trim();if(refs)f.refs=refs.toUpperCase().split(/[,，\s]+/)
  if($('x'+i).value!=='')f.measured=+$('x'+i).value
  if($('unc'+i)?.value)f.uncertainty=Number($('unc'+i).value)
  if($('setup'+i)?.value==='datum')f.setup='321'
  if($('shift'+i)?.value==='xy')f.shift=true
  if($('b'+i).value.trim())f.basic=numbers($('b'+i).value,0,'理论尺寸')
  if($('a'+i).value.trim())f.anchor=numbers($('a'+i).value,2,'锚点')
  return f
 })
 draft={drawing:source.job,standard:$('standard').value,datums,frames}
}
function formPost(){
 const d=draft,n=(id,title,v)=>input(id,title,v,'number'),m=d.machine||{...info.machine,flute:Math.min(d.tool.stickout,40),shank:d.tool.diameter}
 $('form').innerHTML=notes('会生成包含真实运动指令的离线审阅文件。下列参数初始为示例，请核对现场设备、装夹和刀具。WAO 不连接机床。')+
 block('控制器与速度',grid('<label>模板<select id="controller">'+select({linuxcnc:'LinuxCNC',grbl:'Grbl 1.1'},d.controller)+'</select></label>'+n('rpm','主轴转速 / rpm',d.rpm)+n('maxrpm','最高转速 / rpm',d.maxrpm)+n('maxfeed','最大进给 / mm/min',d.maxfeed)))+
 block('刀具与刀柄',grid(n('num','预装刀号',d.tool.number)+n('dia','平底刀直径 / mm',d.tool.diameter)+n('shaft','伸出长度 / mm',d.tool.stickout)+n('holder','刀柄直径 / mm',d.tool.holder)))+
 block('三轴运动校核',input('vlim','X Y Z 最大进给 / mm/min',m.speed.join(', '))+input('accl','X Y Z 最大加速度 / mm/s²',m.acceleration.join(', '))+grid(n('flute','有效刃长 / mm',m.flute)+n('shankD','刀杆直径 / mm',m.shank))+'<small>按逐段停稳估计时间。刃长需覆盖毛坯深度及净距，刀杆不大于刀柄。</small>')+
 block('机床坐标和夹具',input('limits','机床刀尖行程 · 最小 XYZ，再最大 XYZ / mm',d.limits.join(', '))+input('offset','G54 原点在机床坐标中的位置 / mm',d.offset.join(', '))+n('clamp','夹具净距 / mm',d.clamp)+'<label>夹具盒数组 · G54 坐标 [最小 XYZ, 最大 XYZ]<textarea id="boxes" rows="4">'+E(JSON.stringify(d.boxes))+'</textarea></label><small>空数组代表未校核夹具。刀尖机床坐标等于刀位加 G54 偏置。</small>')+
 notes('默认手动预装刀并按刀尖建立 G54，无附加偏置。程序不覆盖初始就位与退出运动。主轴等待 3 秒不能证明达到目标转速。')
}
function capturePost(){
 const n=id=>{if(!$(id).value.trim())throw Error('缺少参数 '+id);return +$(id).value}
 draft={machine:{speed:numbers($('vlim').value,3,'最大进给'),acceleration:numbers($('accl').value,3,'加速度'),flute:n('flute'),shank:n('shankD')},cam:source.job,controller:$('controller').value,rpm:n('rpm'),maxfeed:n('maxfeed'),maxrpm:n('maxrpm'),clamp:n('clamp'),tool:{number:n('num'),diameter:n('dia'),stickout:n('shaft'),holder:n('holder')},limits:numbers($('limits').value,6,'行程'),offset:numbers($('offset').value,3,'偏置'),boxes:parse($('boxes').value,'夹具')}
}
const getJob=async job=>{const k={...key(),job};await call('eng_verify',k);return call('eng_inspect',k)}
async function renderJob(r){
 record=r;const s=r.summary,b=base(r.job)
 $('links').innerHTML='<hr><h3>归档下载</h3>'+r.files.map(f=>'<a class="action" download href="'+b+E(f)+'?download">'+E(f)+'</a>').join('')+'<button id="check">核验本次与来源归档</button>'
 $('check').onclick=()=>work(async()=>{await getJob(r.job);status('源模型、上游归档与当前结果校验一致')})
 const stats=mode==='gdt'?{'框格段':s.count,'通过':s.pass,'超差':s.fail,'待测':s.pending,'复核':s.review}:{'控制器':s.controller,'程序行':s.lines,'刀位数':s.moves,'起点':s.first.join(', '),'转速':s.rpm}
 $('summary').innerHTML='<hr><b>'+date(r.time_ms)+'</b><table>'+Object.entries(stats).map(([k,v])=>'<tr><td>'+E(k)+'</td><td>'+E(v)+'</td></tr>').join('')+'</table>'+s.warnings.map(notes).join('')
 if(mode==='gdt'){
  const fixed=x=>x==null?'—':Number(Number(x).toPrecision(7))
  const extra=s.rows.filter(r=>r.alignment||r.translation||r.uncertainty||r.size?.uncertainty).map(v=>{
   const a=v.alignment,t=v.translation,interval=x=>x?.map(fixed).join(' 至 ')||'待测'
   const detail=[v.method,a?'3-2-1 原点 ['+a.origin.map(fixed).join(', ')+']':'',t?'点数 '+t.sites+' · 共用平移 ['+t.xy.map(fixed).join(', ')+'] · 平移限值 '+fixed(t.max_mm)+' · 平移前误差 '+fixed(t.before_mm):'','实测区间 '+interval(v.reading_interval)+' · 允许区间 '+interval(v.allowed_interval)].filter(Boolean).join(' ｜ ')
   return '<p><b>F'+E(v.index)+'.'+E(v.segment)+' · '+E(v.feature)+'</b></p>'+notes(detail)
  }).join('')
  $('result').innerHTML=block('框格检查','<table><tr><th>要素</th><th>项目</th><th>允许</th><th>实测</th><th>状态</th></tr>'+s.rows.map(v=>'<tr>'+[v.feature,v.label,fixed(v.allowed),fixed(v.measured),v.status].map(x=>'<td>'+E(x)+'</td>').join('')+'</tr>').join('')+'</table>')+(extra?block('找正与判定记录 · mm',extra):'')+'<img alt="形位公差图及附表" id="output" src="'+b+'tolerance.svg">'
  $('output').onclick=()=>$('output').classList.toggle('big')
 }else{
  if(s.replay){
   $('links').insertAdjacentHTML('afterbegin','<a class="action" href="/machine.html?'+E(new URLSearchParams({id:r.id,revision:r.revision,job:r.job}).toString())+'">机床仿真与程序核验 →</a>')
   $('summary').insertAdjacentHTML('beforeend',notes('逐段停稳时间 '+(s.replay.seconds/60).toFixed(2)+' min，估计去除 '+s.replay.estimated_removed_mm3.toFixed(1)+' mm³。'))
  }
  const response=await fetch(b+'program.nc');if(!response.ok)throw Error('无法读取已归档程序');const text=await response.text()
  $('result').innerHTML=notes('仅供离线审阅。必须由工艺人员在匹配的控制器环境中仿真、校核起点和换刀等操作。')+'<pre>'+E(text)+'</pre>'
 }
 page(true);status('已核验归档 '+r.job)
}
async function render(src,history){
 record=null;source=null;dirty=false;$('result').innerHTML=$('links').innerHTML=$('summary').innerHTML=$('form').innerHTML='';page(false)
 const g=mode==='gdt',title=g?'形位公差':'CAM 后处理'
 for(const m of ['gdt','post'])$(m).classList.toggle('selected',m===mode)
 $('title').textContent=title;$('make').textContent=g?'生成基础工程图':'生成示例粗加工刀路'
 $('srcLabel').textContent=g?'基础工程图':'粗加工刀路'
 $('help').innerHTML='<hr><small>'+(g?'仅对已填写的公差和测量值进行筛查。未测量项目不会自动判合格。':'导出的 NC 包含运动指令。需要根据实际控制器、刀具、夹具和机床行程重新验证。')+'</small>'
 $('back').href='/engineering.html?'+new URLSearchParams(key())
 const list=runs.filter(x=>x.mode===kind())
 $('src').innerHTML=list.map(x=>option(x.job,date(x.time_ms),src)).join('')
 $('runs').innerHTML=runs.filter(x=>x.mode===mode).map(x=>'<button data-job="'+E(x.job)+'">'+date(x.time_ms)+'</button>').join('')||'<p>暂无归档</p>'
 if(!list.length){$('origin').textContent='尚无来源记录';$('form').innerHTML=block('先准备来源','使用左侧按钮生成演示数据，或在工程图与分析中自定义参数。');return status('需先生成同版本的来源记录。')}
 if(src&&src!==$('src').value)throw Error('找不到上游档案')
 source=await getJob($('src').value)
 $('origin').textContent=g?source.summary.projection+' · '+source.summary.scale:source.summary.points+' 个刀位 · Ø'+source.summary.diameter_mm+' mm'
 draft=structuredClone(history?.options||(g?info.example:info.post))
 if(!history&&!g)draft.tool.diameter=source.summary.diameter_mm
 if(g)formGdt();else formPost()
 page(false)
 if(history)await renderJob(history);else status('请核对来源与示例参数')
}
async function reload(job,preferred){
 $('run').disabled=true;$('links').innerHTML='';source=null;record=null;page(false);$('form').innerHTML=''
 runs=(await call('eng_runs',key())).runs
 const rec=job?await getJob(job):null
 if(rec)mode=rec.mode
 if(!['post','gdt'].includes(mode))throw Error('请选择公差或后处理记录')
 await render(rec?.options[kind()]||preferred,rec)
}
async function load(rev,job,preferred){
 const v=await call('studio_inspect',{id:$('part').value,...(rev?{revision:rev}:{})})
 $('rev').innerHTML=v.history.map(h=>option(h.revision,h.revision+' · '+h.note,v.revision)).join('')
 await reload(job,preferred)
}
for(const m of ['gdt','post'])$(m).onclick=()=>{if(ok())work(async()=>{mode=m;await render()})}
$('runs').onclick=ev=>{if(ev.target.dataset.job&&ok())work(()=>reload(ev.target.dataset.job))}
$('form').oninput=()=>{dirty=true}
$('edit').onclick=()=>page(false);$('view').onclick=()=>page(true)
$('make').onclick=()=>{if(ok())work(async()=>{const r=await call('eng_'+kind(),{...key(),options:{}});await reload(null,r.job)})}
$('run').onclick=()=>work(async()=>{
 if(mode==='gdt')captureGdt();else capturePost()
 status('正在检查来源与参数…')
 const r=await call('eng_'+mode,{...key(),options:draft})
 await reload(r.job)
})
for(const id of ['part','rev','src']){
 $(id).onfocus=()=>{$(id).dataset.last=$(id).value}
 $(id).onchange=()=>{if(!ok()){$(id).value=$(id).dataset.last;return}
  $(id).dataset.last=$(id).value;work(()=>id==='part'?load():id==='rev'?reload():render($('src').value))}
}
window.waoUnsaved=()=>dirty||busy
window.addEventListener('beforeunload',ev=>{if(window.waoUnsaved()){ev.preventDefault();ev.returnValue=''}})
work(async()=>{
 info=await call('quality_describe')
 const {projects}=await call('studio_list')
 $('part').innerHTML=projects.map(p=>option(p.id,p.name+' / '+p.id,qp.get('id'))).join('')
 $('blank').hidden=!!projects.length;$('design').hidden=!projects.length
 for(const id of ['gdt','post','make'])$(id).disabled=!projects.length
 if(projects.length)await load(qp.get('revision'),qp.get('job'),qp.get('src'));else status('请先创建零件')
})
