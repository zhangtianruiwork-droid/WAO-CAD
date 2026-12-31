const $=id=>document.getElementById(id),e=s=>String(s??'').replace(/[&<>"']/g,v=>'&#'+v.charCodeAt(0)+';')
const opt=(v,t=v)=>'<option value="'+e(v)+'">'+e(t)+'</option>'
const val=n=>typeof n==='number'?+n.toFixed(7):n
const table=(head,rows)=>'<table><thead><tr>'+head.map(t=>'<th>'+e(t)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(t=>'<td>'+e(val(t))+'</td>').join('')+'</tr>').join('')+'</tbody></table>'
const card=(t,x)=>'<div class="card"><h3>'+e(t)+'</h3>'+x+'</div>'
let active,busy=false,hasDesktop=true
function status(t,bad=false){const f=$('author').open?$('buildState'):$('open').open?$('warn'):$('status');f.className=bad?'bad':'';f.textContent=t}
async function work(fn){
 if(busy)return
 try{busy=true;document.body.classList.add('busy');status('读取本机数据…');await fn()}
 catch(error){status(error.message,true)}
 finally{busy=false;document.body.classList.remove('busy')}
}
async function api(op,args={},headers={}){
 const res=await fetch(op.startsWith('/')?op:'/api/native_'+op,{method:'POST',headers:{'X-WAO':'workbench','X-WAO-Language':document.documentElement?.lang||'zh','Content-Type':args instanceof File?'application/octet-stream':'application/json',...headers},body:args instanceof File?args:JSON.stringify(args)})
 const v=await res.json()
 if(!v.ok)throw Error(v.message||v.code||'操作失败')
 return v
}
async function refresh(){
 const {projects,desktopAdapter}=await api('list')
 if(desktopAdapter===false){hasDesktop=false;$('engine').options[1].disabled=true;$('engine').options[1].textContent='此独立包未包含桌面适配器'}
 $('projects').innerHTML=projects.map(p=>'<button data-project="'+e(p.id)+'" class="'+(active?.id===p.id?'selected':'')+'">'+e(p.file)+'<small>'+e(p.id)+' · '+e(p.revision)+'</small></button>').join('')||'<p>尚无原生项目</p>'
 return projects
}
function editor(){
 const r=active, ds=r.dimensions.filter(x=>x.editable), cs=(r.components||[]).filter(x=>x.local)
 const choices=[...(ds.length?[['dimension','修改驱动尺寸']]:[]),...(cs.length?[['suppression','组件压缩 / 解除']]:[]),...(r.sheets?[['scale','修改当前图页比例']]:[]),['property','添加或修改文本属性'],['activate',r.sheets?'切换图页':'切换活动配置']]
 const latest=hasDesktop&&r.revision===r.history.at(-1)
 $('editor').innerHTML=(latest?'<select id="op">'+choices.map(x=>opt(...x)).join('')+'</select><div id="args"></div><button class="primary" id="commit">重建并保存新版本</button><p>更新工作副本后将关闭文档并重新打开，核对本次编辑。原归档保留。</p>':'<p class="note">旧桌面项目需使用兼容版并切换到最新版本。</p>')+'<hr><h3>导出与复核</h3>'+['package.zip',r.exchange,'summary.json'].filter(Boolean).map(n=>'<a class="action" download href="/native/'+e(r.id)+'/'+e(r.revision)+'/'+e(n)+'">'+e(n==='package.zip'?'下载原生文件包':n==='summary.json'?'导出版本数据':n)+'</a>').join('')+'<button id="verify">核验文件摘要</button>'+(/\.sldprt$/i.test(r.file)?'<hr><h3>转到 WAO</h3><label>新的零件编号<input id="target" value="part-'+Date.now().toString(36)+'"></label><button id="convert">创建可加工的 STEP 基体</button><small>限单实体，12 MiB 内。驱动尺寸留在原生项目，新零件可追加特征。</small>':'')
 $('verify').onclick=()=>work(async()=>{await api('verify',{id:r.id,revision:r.revision});status('原生文件、交换文件和版本摘要校验一致')})
 if($('convert'))$('convert').onclick=()=>work(async()=>{const v=await api('/native-exchange',{id:r.id,revision:r.revision,target:$('target').value});busy=false;location.href='/studio.html?id='+encodeURIComponent(v.id)})
 if(!latest)return
 $('op').onchange=()=>{
  const sel=(a,items)=>'<label>'+a+'<select id="name">'+items.map(s=>opt(s)).join('')+'</select></label>'
  $('args').innerHTML={
   dimension:sel('尺寸',ds.map(d=>d.name))+'<label>设计值 <span id="unit"></span><input id="value" type="number" step="any"></label>',
   suppression:sel('顶层组件',cs.map(c=>c.name))+'<label>目标状态<select id="value">'+opt('suppress','压缩')+opt('resolve','解除并还原')+'</select></label>',
   scale:'<label>图上长度<input type="number" min="0.01" step="any" value="1" id="n"></label><label>实际长度<input type="number" min="0.01" step="any" value="2" id="d"></label>',
   property:'<label>文件属性名<input id="name" placeholder="项目编号"></label><label>文本值<input id="value"></label><small>同名文件级属性将被替换，勿输入链接或公式。</small>',
   activate:sel('名称',r.sheets||r.configurations||[])
  }[$('op').value]
  if($('op').value==='dimension'){
   $('name').onchange=()=>{let d=ds[$('name').selectedIndex];$('unit').textContent=d.unit;$('value').value=val(d.value)}
   $('name').onchange()
  }
 };$('op').onchange()
 $('commit').onclick=()=>work(async()=>{
  const type=$('op').value, edit=type==='scale'?{type,numerator:+$('n').value,denominator:+$('d').value}:{type,name:$('name').value}
  if($('value'))edit.value=type==='dimension'?+$('value').value:$('value').value
  status('正在调用 SOLIDWORKS，重建并重读副本，请勿关闭…')
  await show(await api('commit',{id:r.id,base:r.revision,edit}))
 })
}

let detach
async function standalone(r){
 const base='/native/'+encodeURIComponent(r.id)+'/'+r.revision+'/'
 const ds=r.dimensions.filter(x=>x.editable), fs=r.sheets?r.sheets.map(name=>({name})):r.records.filter(x=>x.editable),allow=!r.components
 const choices=r.translation?[['translate','移动组件或刚性组']]:allow?[...(ds.length?[['dimension','修改驱动参数']]:[]),...(fs.length?[['rename',r.sheets?'修改图页名称':'修改特征名称']]:[])]:[]
 const priorRefs=r.history.filter(x=>x!==r.revision)
 const variants=Object.keys(r.hashes).filter(n=>n!==r.file&&/\.sldprt$/i.test(n))
 const dims=(r.drawing_dimensions||[]).filter(d=>d.editable)
 const coupled=(r.drawing_links||[]).find(d=>d.driver_name)
 if(dims.length)choices.push(['drawingTolerance','编辑尺寸上下偏差'])
 if(r.drawing_linked_editable&&coupled)choices.push(['drawingDriver','修改零件并更新图纸'])
 if(r.drawing_refreshable)choices.push(['drawingRefresh','更新引用视图和尺寸'])
 if(r.cache?.status==='outdated')choices.unshift(['repair','修复旧版实体缓存'])
 if(r.sheet_formats?.length)choices.push(['sheetScale','修改图页比例'])
 if(r.sheets?.length>1)choices.push(['sheets','批量修改图页名'])
 const cards=[]
 const td=(label,count)=>'<b>'+e(count)+'<small>'+e(label)+'</small></b>'
 const stats=r.sheets?td('图页',r.sheets.length)+td('模型引用',r.references.length):r.components?td('组件实例',r.components.length)+td('模型引用',r.references.length):td('设计特征',r.records.length)+td('草图',r.sketches.length)
 const cached=({refreshed:'已更新原生实体与显示网格，并从保存后的零件回读验证。',consistent:'原生轮廓和重建结果一致，本次无需移动端面。',volume_matched:'原生实体与特征重建体积一致。',outdated:'检测到旧实体。可尝试修复缓存，生成新版本后再使用。',unverified:'此类曲面暂不支持独立实体积分，不能确认原生缓存。'})[r.cache?.status]||(r.stale?'设计记录已修改，原生实体缓存可能仍是旧版。请勿将缓存用于出图、分析或加工。':'原生记录按文件保存状态读取，未对全部特征进行求解。')
 cards.push('<small>'+e(r.id)+'　 /　'+e(r.revision)+'　 /　 本机 Rust</small><h1>'+e(r.file)+'</h1><div class="bar"><span class="badge">'+(r.verified?'写入后已回读记录':'已读取')+'</span> '+e(r.active||'')+'</div>')
 cards.push('<div class="'+(r.stale?'note':'hint')+'">'+e(cached)+'</div>')
 cards.push('<div class="types">'+stats+td('解析诊断',r.loss_count)+'</div>')
 if(r.hashes['preview.json']&&!r.sheets)cards.push('<div class="card viewcard"><canvas id="native3d" aria-label="三维预览"></canvas><small id="legend">拖动旋转 · 滚轮缩放 · 双击复位</small></div>')
 if(r.rebuildWarning||r.previewWarning)cards.push('<p class="note">'+e(r.rebuildWarning||r.previewWarning)+'</p>')
 if(r.hashes['views.svg'])cards.push(card('关联视图 · 派生投影','<img class="sheet" alt="按模型生成的派生视图" src="'+base+'views.svg"><small>投影按当前模型生成，原生图页请另行复核。</small>'))
 if(r.drawing_warning)cards.push('<p class="note">'+e(r.drawing_warning)+'</p>')
 if(r.drawing_links?.length)cards.push(card('引用关系',table(['图页','视图','模型','状态'],r.drawing_links.map(l=>[l.sheet,l.view,l.model,l.status]))))
 if(r.drawing_dimensions?.length)cards.push(card('关联尺寸 · mm',table(['视图','标识','标注值','模型值','下偏差','上偏差'],r.drawing_dimensions.map(d=>[d.view,d.name,d.nominal_mm,d.model_mm??'—',d.lower_mm,d.upper_mm]))))
 if(r.linked_part)cards.push(card('同步保存的引用零件',table(['文件','新体积 mm³','STEP 回读误差 mm³'],[[r.linked_part.file,r.linked_part.cache.native_mm3,r.linked_part.step_error_mm3]])))
 if(r.hashes['sheet.png'])cards.push('<small>原文件内嵌缩略图，可能早于名称与比例变更。</small>')
 if(r.hashes['sheet.png'])cards.push('<div class="card">'+(r.hashes['preview.json']?'<select id="sheetPick">'+r.sheets.map((t,i)=>opt(i,t)).join('')+'</select>':'')+'<img id="sheetImg" class="sheet" alt="文件内嵌图页" src="'+base+'sheet.png"></div>')
 if(r.cache&&typeof r.nativeVolume==='number'){
  const rows=[['文件内实体 mm³',val(r.nativeVolume)],['重建体积 mm³',val(r.rebuild.volume)],['体积差 mm³',Math.abs(r.nativeVolume-r.rebuild.volume).toExponential(3)],['水平面',r.horizontalFaces]]
  if(r.cache.status==='refreshed')rows.push(['实体分区',r.cache.partitions],['更新网格条带',r.cache.display_strips],['质量记录 · XML',r.cache.mass_records],['质量记录 · 二进制',r.cache.binary_mass_records??'—'])
  if(r.cache.mass_warning)cards.push('<p class="note">'+e(r.cache.mass_warning)+'</p>')
  if(r.spline_profiles)rows.push(['原生样条轮廓',r.spline_profiles])
  if(r.cache.topology)rows.push(['同源拓扑参考',r.cache.topology.source],['实体面数',r.cache.topology.from_faces+' → '+r.cache.topology.to_faces])
  if(r.configurationFlag)rows.push(['配置更新标记','保留 · 其他配置与缩略图需复核'])
  cards.push(card('原生缓存复核',table(['项目','结果'],rows)))
 }
 if(r.assembly_solver){
  const s=r.assembly_solver
  cards.push(card('配合求解',table(['项目','结果'],[['装配层数',r.assembly_depth],['零件实例',r.leaf_instances],['矩阵秩',s.rank],['自由度',s.dof],['最大残差 mm',s.residual_mm],['回路残差 mm',s.cycle_residual_mm]])))
 }
 if(r.assembly_tree?.length)cards.push(card('装配层级 · 世界坐标',table(['层级','实例路径','模型','位置 mm'],r.assembly_tree.map(t=>[t.depth,t.path,t.file,(t.world||[]).slice(0,3).map(row=>val(row[3])).join(' · ')]))))
 if(r.position_cache_verified)cards.push(card('装配缓存',table(['检查项','结果'],[['位置与显示列表','已核对'],['整体包围盒 mm',(r.assembly_box_mm||[]).map(val).join(' · ')],['缩略图','沿用嵌入图像']])) )
 if(r.drawing_views?.length)cards.push(card('图纸视图',table(['图页','视图','模型','配置'],r.drawing_views.map(d=>[d.sheet,d.view,d.model,d.configuration]))))
 if(r.sheet_formats?.length)cards.push(card('图框',table(['图页','尺寸 mm','比例'],r.sheet_formats.map(d=>[d.sheet,d.width_mm+' × '+d.height_mm,(d.scale||[]).join(' ∶ ')]))))
 if(r.placement_status)cards.push('<p class="hint">'+e(r.placement_status)+'</p>')
 if(r.mates?.length)cards.push(card('配合',table(['名称','类型','组件'],r.mates.map(m=>[m.name,m.kind,m.components.join(' · ')]))))
 if(r.nativeEquations?.length)cards.push(card('文件中的原始方程',table(['配置 ID','表达式'],r.nativeEquations.map(q=>[q.configuration,q.text]))))
 if(r.rebuild?.equations?.length)cards.push(card('方程与依赖',table(['参数','表达式','求值'],r.rebuild.equations.map(d=>[d.name,d.text,d.value]))))
 if(r.rebuild)cards.push(card('本机重建 · OCCT',table(['项目','结果'],[['实体数',r.rebuild.solids],['体积 mm³',r.rebuild.volume],['包围盒 mm',r.rebuild.size.join(' × ')]])))
 if(r.edit)cards.push(card('本次变更','<pre>'+e(JSON.stringify(r.edit,null,2))+'</pre>'))
 if(r.records.length)cards.push(card('特征顺序与依赖',table(['序号','名称','类型','父项'],r.records.map((f,i)=>[i+1,f.name,f.kind,f.parents.join(' · ')||'—']))))
 if(r.dimensions.length)cards.push(card('设计参数',table(['名称','值','单位','状态'],r.dimensions.map(d=>[d.name,d.value,d.unit,d.editable?'可尝试写入':'只读']))))
 if(r.sketches.length)cards.push(card('草图',table(['草图','几何元素','约束'],r.sketches.map(d=>[d.name,d.entities,d.constraints]))))
 if(r.components?.length)cards.push(card('组件实例',table(['名称','定义','坐标 mm','关联'],r.components.map(c=>[c.name,c.part,(c.transform||[]).map(t=>val(t[3])).join(', '),c.local?'同组文件':'内嵌或待解析']))))
 if(r.sheets?.length)cards.push(card('工程图页',table(['序号','图页'],r.sheets.map((s,i)=>[i+1,s]))))
 if(r.references?.length)cards.push(card('外部引用','<pre>'+e(r.references.join('\n'))+'</pre>'))
 if(r.configurations?.length)cards.push(card('配置','<pre>'+e(r.configurations.join('\n'))+'</pre>'))
 if(r.diagnostics.length)cards.push(card('解析诊断','<details><summary>'+e(r.loss_count)+' 项 · 完整诊断见 design.json</summary>'+table(['级别','诊断','说明'],r.diagnostics.map(d=>[d.level,d.code,d.message]))+'</details>'))
 cards.push(card('归档与校验','<details><summary>'+e(r.codec)+'</summary>'+table(['文件','SHA-256'],Object.entries(r.hashes))+'</details>'))
 $('doc').innerHTML=cards.join('')
 const links=[['primary','下载原生主文件'],['package.zip','导出完整归档'],['design.json','特征与设计数据'],['summary.json','版本与诊断']]
 for(const file of ['views.svg','views.dxf'])if(r.hashes[file])links.splice(1,0,[file,'派生投影 · '+file.split('.')[1].toUpperCase()])
 if(r.exchange)links.splice(1,0,[r.exchange,'下载重建 STEP'])
 const latest=r.history.at(-1)===r.revision
 $('editor').innerHTML=(!latest?'<p>历史版本只读。请切换至最新版本。</p>':!choices.length?'<p>当前文档只读。下载主文件保留原始字节。</p>':'<label>变更类型<select id="op">'+choices.map(x=>opt(...x)).join('')+'</select></label><div id="args"></div><button id="commit" class="primary">保存新版本并回读</button><small>仅接受保留源记录的局部写入。记录回读不一致时取消保存。未解析的依赖需另行复核。</small>')+
 '<hr><h3>下载与复核</h3>'+links.map(([n,t])=>'<a class="action" download href="'+base+n+'?download">'+e(t)+'</a>').join('')+'<button id="verify">核验归档</button><p>文件保留在本机。请勿用未核验的设计直接生产。</p>'
 $('verify').onclick=()=>work(async()=>{await api('verify',{id:r.id,revision:r.revision});status('原生归档的全部文件摘要一致')})
 if(!latest){
  const back=document.createElement('button');back.textContent='将此副本恢复为新版本';$('editor').prepend(back)
  back.onclick=()=>work(async()=>show(await api('commit',{id:r.id,base:r.history.at(-1),edit:{type:'restore',revision:r.revision}})))
 }
 if(r.rebuild?.features){
  const holder=document.createElement('div');holder.innerHTML='<hr><h3>转为 WAO 特征树</h3><label>新零件编号<input id="deriveID" value="part-'+Date.now().toString(36)+'"></label><button id="derive">重建可编辑零件</button><small>复制已支持的拉伸与切除。配置、原约束和公式留在原生项目。</small>'
  $('editor').append(holder)
  $('derive').onclick=()=>work(async()=>{const created=await api('/native-exchange',{id:r.id,revision:r.revision,target:$('deriveID').value,mode:'history'});busy=false;location.href='/studio.html?id='+encodeURIComponent(created.id)})
 }
 if(latest&&choices.length){
  $('op').onchange=()=>{
    if($('op').value==='drawingTolerance'){
        $('args').innerHTML='<label>尺寸<select id="nativeField">'+dims.map(x=>opt(x.name,x.name+' · '+x.nominal_mm+' mm')).join('')+'</select></label><label>下偏差 mm<input id="lower" step="any" type="number"></label><label>上偏差 mm<input id="upper" step="any" type="number"></label><small>填相对名义值的有符号偏差。对称公差需保持正负对称。</small>'
        $('nativeField').onchange=()=>{const d=dims[$('nativeField').selectedIndex];$('lower').value=d.lower_mm;$('upper').value=d.upper_mm}
        $('nativeField').onchange();return
    }
    if($('op').value==='drawingDriver'){
        $('args').innerHTML='<p>'+e(coupled.model)+'</p><label>'+e(coupled.driver_name)+' · mm<input id="nativeValue" type="number" min="0" step="any"></label><small>本次一并保存零件和图纸。请下载完整归档以保留关联。</small>';return
    }
    if($('op').value==='drawingRefresh'){
        $('args').innerHTML='<small>按同组零件更新支持的视图与关联尺寸。公差带沿用原值。</small>';return
    }
    if($('op').value==='repair'){
        $('args').innerHTML='<small>根据已有设计历史修复受支持的旧实体与显示网格。原始版本保留。</small>';return
    }
    if($('op').value==='sheetScale'){
        $('args').innerHTML='<label>图页<select id="nativeField">'+r.sheet_formats.map(x=>opt(x.sheet)).join('')+'</select></label><label>比例分子<input type="number" min="1" id="num"></label><label>比例分母<input type="number" min="1" id="den"></label><small>视图须随页缩放。内嵌图像保留原缩略图，请按比例字段复核。</small>'
        $('nativeField').onchange=()=>{const f=r.sheet_formats[$('nativeField').selectedIndex];$('num').value=f.scale[0];$('den').value=f.scale[1]};$('nativeField').onchange();return
    }
    if($('op').value==='sheets'){
        $('args').innerHTML=r.sheets.map((n,i)=>'<label>'+e(n)+'<input id="sheet'+i+'" maxlength="64" value="'+e(n)+'"></label>').join('');return
    }
    if($('op').value==='translate'){
        $('args').innerHTML='<label>组件<select id="nativeField">'+(r.translations||[r.translation]).map(x=>opt(x)).join('')+'</select></label>'+['X','Y','Z'].map(axis=>'<label>Δ'+axis+' · mm<input type="number" step="any" value="0" id="shift'+axis+'"></label>').join('')+'<small>移动量采用装配坐标系。<span id="movement"></span></small>'
        $('nativeField').onchange=()=>{const g=r.translation_groups?.[$('nativeField').value]||[];const axes=r.translation_axes?.[$('nativeField').value]
        $('movement').textContent=axes?'可移动轴　'+Object.keys(axes).filter(k=>axes[k].length).map(k=>k.toUpperCase()+' · '+axes[k].join('、')).join('　'):g.length>1?'随动组　'+g.join(' · '):'仅移动所选组件'
        for(const k of ['x','y','z']){const el=$('shift'+k.toUpperCase());el.disabled=!!axes&&!axes[k]?.length;if(el.disabled)el.value='0'}}
        $('nativeField').onchange()
        return
    }
    const dim=$('op').value==='dimension',items=dim?ds:fs
    $('args').innerHTML='<label>'+(dim?'参数':r.sheets?'图页':'特征')+'<select id="nativeField">'+items.map(x=>opt(x.name)).join('')+'</select></label><label>'+(dim?'设计值':'新名称')+' <span id="nativeUnit"></span><input id="nativeValue" '+(dim?'type="number" step="any" min="0"':'maxlength="64"')+'></label>'+(dim?'<p class="note">保存前将检查原生实体与重建体积。无法验证时会取消修改。</p>':r.sheets?'<small>保留图页顺序和视图引用。</small>':'<small>仅支持等宽新名称，汉字换汉字，字母换字母。原生记录会在写入后复查。</small>')
    if(dim&&(variants.length||priorRefs.length))$('args').innerHTML+='<label>跨拓扑参考<select id="variant">'+opt('','无 · 保持拓扑')+variants.map(n=>opt(n)).join('')+priorRefs.map(n=>opt('@'+n,'历史版本 '+n)).join('')+'</select></label><small>仅在盲孔与通孔切换等面数变化时，选择同一零件具备目标拓扑的另一版本。</small>'
    $('nativeField').onchange=()=>{const item=items[$('nativeField').selectedIndex];$('nativeUnit').textContent=dim?item.unit:'';$('nativeValue').value=dim?val(item.value):item.name}
    $('nativeField').onchange()
  };$('op').onchange()
  $('commit').onclick=()=>work(async()=>{
    const type=$('op').value,field=$('nativeField')?.value,value=$('nativeValue')?.value||''
    if(type==='drawingTolerance')return show(await api('commit',{id:r.id,base:r.revision,edit:{type,name:field,lower_mm:$('lower').valueAsNumber,upper_mm:$('upper').valueAsNumber}}))
    if(type==='drawingRefresh')return show(await api('commit',{id:r.id,base:r.revision,edit:{type}}))
    if(type==='drawingDriver')return show(await api('commit',{id:r.id,base:r.revision,edit:{type:'drawingRefresh',model:coupled.model,partEdit:{type:'dimension',name:coupled.driver_name,value:$('nativeValue').valueAsNumber}}}))
    if(type==='sheetScale')return show(await api('commit',{id:r.id,base:r.revision,edit:{type,name:field,numerator:$('num').valueAsNumber,denominator:$('den').valueAsNumber}}))
    if(type==='repair'||type==='sheets'){
      const edit={type}
      if(type==='sheets')edit.changes=r.sheets.map((name,i)=>({name,value:$('sheet'+i).value.trim()})).filter(x=>x.name!==x.value)
      return show(await api('commit',{id:r.id,base:r.revision,edit}))
    }
    if(type==='translate'){
      const xyz=['X','Y','Z'].map(axis=>$('shift'+axis).valueAsNumber)
      if(!xyz.every(Number.isFinite))throw Error('请逐项填写平移量')
      return show(await api('commit',{id:r.id,base:r.revision,edit:{type,name:field,value:xyz}}))
    }
    if(!value.trim())throw Error('请输入新的值')
    const change={type,name:field,value:type==='dimension'?Number(value):value.trim()}
    if(type==='dimension'&&$('variant')?.value){
       const ref=$('variant').value
       if(/^@N\d{4}$/.test(ref))change.variantRevision=ref.slice(1)
       else change.variant=ref
    }
    status('写入暂存副本并回读所有可识别记录…')
    await show(await api('commit',{id:r.id,base:r.revision,edit:change}))
  })
 }
 await refresh();status('独立模式 · '+r.file+' · '+r.revision)
 if($('sheetPick')){
  const data=await (await fetch(base+'preview.json')).json()
  $('sheetPick').onchange=()=>{const img=data.sheets[$('sheetPick').selectedIndex];$('sheetImg').src=img?'data:image/png;base64,'+img.png:base+'sheet.png'}
 }
 if($('native3d')){
   const {preview}=await import('./native-preview.js')
   const mesh=await (await fetch(base+'preview.json')).json()
   $('legend').textContent=(r.rebuild?'独立重建':'文件内显示网格')+' · '+mesh.triangles.length+' 面片 · 拖动旋转 · 双击复位'
   detach=preview($('native3d'),mesh)
 }
}

async function show(r){
 detach?.();detach=null
 active=r;$('welcome').hidden=true;$('doc').hidden=false
 $('versions').innerHTML='<hr><h3>修改历史</h3>'+r.history.slice().reverse().map(v=>'<button data-rev="'+e(v)+'" class="'+(v===r.revision?'selected':'')+'">'+e(v)+'</button>').join('')
 if(r.engine==="rust")return standalone(r)
 const ds=r.dimensions||[],cs=r.components||[]
 $('doc').innerHTML='<small>'+e(r.id)+'　 /　'+e(r.revision)+'　 /　SOLIDWORKS '+e(r.revisionNumber)+'</small><h1>'+e(r.file)+'</h1><div class="bar"><span class="badge">'+(r.verified?'已重建并重读':'已读取')+'</span> 活动'+(r.sheets?'图页':'配置')+' · '+e(r.active)+'</div>'+
 (r.openWarnings||r.saveWarnings?'<p class="note">SOLIDWORKS 警告码 · 打开 '+e(r.openWarnings)+'，保存 '+e(r.saveWarnings||0)+'。请在原软件核对。</p>':'')+
 (r.comparison?card('与 WAO 源零件的几何比对',table(['检查项','结果'],[['来源',r.sourcePart.id+' / '+r.sourcePart.revision],['多出体积 mm³',r.comparison.excess_mm3],['缺少体积 mm³',r.comparison.missing_mm3],['包围盒最大差 mm',r.comparison.max_bbox_error_mm],['体积差上限 mm³',r.comparison.volume_limit_mm3]])):'')+
 (r.edit?card('本次变更','<pre>'+e(JSON.stringify(r.edit,null,2))+'</pre>'):'')+
 (r.box_mm?'<div class="types"><b>'+r.features.length+'<small>顶层特征与目录</small></b><b>'+ds.length+'<small>显示尺寸</small></b><b>'+e(val(r.volume_mm3))+'<small>体积 · mm³</small></b></div>':'')+
 (ds.length?card('驱动与参考尺寸',table(['标识','当前值','状态'],ds.map(d=>[d.name,val(d.value)+' '+d.unit,d.editable?'可编辑':'只读']))):'')+
 (cs.length?card('顶层组件',table(['组件','文件','状态','引用'],cs.map(c=>[c.name,c.part,c.state===0?'压缩':'启用',c.local?'本机副本':'外部或未解析']))):'')+
 (r.sheets?card('图页比例　'+r.scale.join(' ∶ '),table(['视图','引用模型'],r.views.map(v=>[v.name,v.model]))):'')+
 card('文件属性',table(['名称','原始值'],Object.entries(r.properties)))+
 card('特征与目录','<details><summary>展开 '+r.features.length+' 项</summary><pre>'+e(r.features.join('\n'))+'</pre></details>')+
 card('归档文件','<pre>'+e(Object.keys(r.hashes).join('\n'))+'</pre>')
 editor();await refresh();status('已载入 '+r.file+' · '+r.revision)
}
$('new').onclick=$('select').onclick=()=>{$('files').value='';$('files').onchange();$('warn').className='';$('warn').textContent='独立模式只读取选中的文件。桌面模式需关闭 SOLIDWORKS，并可能由它解析外部引用。';$('project').value='sw-'+Date.now().toString(36);$('open').showModal()}
$('files').onchange=()=>{$('mainfile').innerHTML=[...$('files').files].map(f=>opt(f.name)).join('')}
$('cancel').onclick=()=>$('open').close()
$('open').oncancel=ev=>{if(busy)ev.preventDefault()}
$('create').onclick=()=>work(async()=>{
 const id=$('project').value.trim(),file=$('mainfile').value
 if(!file)throw Error('请选择主文档和需要的引用文件')
 for(const f of $('files').files){status('复制文件到本机项目　'+f.name);await api('/native-upload',f,{'X-File':encodeURIComponent(f.name),'X-Project':id})}
 status('正在读取原生记录、配置与引用…')
 const r=await api('/native-open',{id,file,engine:$('engine')?.value||'rust',files:[...$('files').files].map(f=>f.name)});$('open').close();$('files').value='';$('files').onchange();await show(r)
})
$('projects').onclick=ev=>{const id=ev.target.closest('button')?.dataset.project;if(id)work(async()=>show(await api('inspect',{id})))}
$('versions').onclick=ev=>{const revision=ev.target.closest('button')?.dataset.rev;if(revision)work(async()=>show(await api('inspect',{id:active.id,revision})))}
$('reload').onclick=()=>work(init)
async function init(){const data=await refresh();if(data.length)await show(await api('inspect',{id:active?.id||data[0].id}));else status('就绪')}
window.waoUnsaved=()=>busy
window.addEventListener('beforeunload',ev=>{if(busy){ev.preventDefault();ev.returnValue=''}})

async function startup(){
 if(typeof location!=='undefined'&&location.search){
  const id=new URLSearchParams(location.search).get('id')
  if(id){await refresh();return show(await api('inspect',{id}))}
 }
 await init()
 if(typeof location==='undefined'||!location.search)return
 const query=new URLSearchParams(location.search),part=query.get('part'),revision=query.get('revision')
 if(!part||!revision||!hasDesktop)return
 $('picked').textContent='WAO  ·  '+part+'   /   '+revision
 $('nativeId').value='rebuild-'+Date.now().toString(36)
 $('dismiss').onclick=()=>$('author').close()
 $('author').oncancel=ev=>{if(busy)ev.preventDefault()}
 $('generate').onclick=()=>work(async()=>{
  status('正在重建特征并比较实体，可能需要几分钟…')
  const result=await api('build',{id:$('nativeId').value,part,revision})
  $('author').close()
  history.replaceState(null,'','/native.html')
  await show(result)
 })
 $('author').showModal()
}
work(startup)
