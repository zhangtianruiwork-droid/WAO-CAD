import {Field} from './field.js'
import {openAI} from './assist.js'
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)]
const esc=s=>String(s??'').replace(/[<>"'&]/g,k=>({'<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;','&':'&amp;'}[k]))
const f=(n,d=3)=>Number(n).toLocaleString('zh-CN',{maximumFractionDigits:d})
const vec=a=>a.map(n=>f(n,5)).join(' × ')
const list=(o,v)=>Object.entries(o).map(([id,k])=>`<option value="${esc(id)}" ${id==v?'selected':''}>${esc(k)}</option>`).join('')
const modes={drawing:'工程图',process:'工艺路线',fea:'静力分析',multi:'多物理场',cam:'CAM 刀路'}
const materials={steel:'结构钢',aluminum:'铝合金',stainless:'不锈钢',abs:'ABS'}
const elastic={steel:[205000,.3],aluminum:[69000,.33],stainless:[193000,.29],abs:[2100,.35]}
const line=(k,v)=>`<div class="line"><span>${esc(k)}</span><b>${esc(v)}</b></div>`
const note=(s,c='')=>`<p class="caution ${c}">${esc(s)}</p>`
const field=(key,name,v,extra='')=>`<label>${name}<input name="${key}" type="number" step="any" value="${esc(v)}" ${extra}></label>`
const text=(key,name,v,n)=>`<label>${name}<input type="text" name="${key}" maxlength="${n}" value="${esc(v)}"></label>`
const form=$('#settings')
const qs=new URLSearchParams(location.search)
let mode=Object.hasOwn(modes,qs.get('mode'))?qs.get('mode'):'drawing',part,mesh,run,renderer,fieldData,working=false,zoom=1
let settings={drawing:{},process:{},fea:{},multi:{},cam:{}}
const status=(s,bad=false)=>{$('#message').textContent=s;$('#message').classList.toggle('bad',bad)}
const key=()=>({id:part.id,revision:part.revision})
const url=name=>'/study/'+part.id+'/'+part.revision+'/'+run.job+'/'+name
async function api(cmd,data={}){
 const result=await (await fetch('/api/'+cmd,{method:'POST',headers:{'Content-Type':'application/json','X-WAO':'workbench','X-WAO-Language':document.documentElement?.lang||'zh'},body:JSON.stringify(data)})).json()
 if(!result.ok)throw Error(result.message||'无法完成操作')
 return result
}
async function work(label,task){
 if(working)return
 working=true;$('#busy span').textContent=label;$('#busy').hidden=false
 try{await task()}catch(e){
  status(e.message,true)
  $('#report').innerHTML=note(e.message)+$('#report').innerHTML
 }finally{working=false;$('#busy').hidden=true}
}
function draft(){
 const a=new FormData(form),v=Object.fromEntries(a.entries())
 for(const input of form.querySelectorAll('input[type=number]')){
  if(input.disabled)continue
  if(input.value===''){if(input.name==='tolerance')delete v.tolerance;else throw Error('请输入全部计算参数')}
  else v[input.name]=input.valueAsNumber
 }
 if(mode==='multi'){delete v.boundary;delete v.clock;delete v.excitation;v.restrained=!!v.restrained;v.refine_time=!!v.refine_time;v.thermoelastic=!!v.thermoelastic}
 if(mode==='fea'||mode==='multi'){v.compare=!!v.compare;v.force=[v.fx,v.fy,v.fz];delete v.fx;delete v.fy;delete v.fz}
 if(mode==='drawing')v.hidden=!!v.hidden
 if(mode==='process')v.suggestions=v.suggestions.split('\n').map(t=>t.trim()).filter(Boolean)
 return v
}

const multiprops={steel:[12,50,7850,470,6e6],aluminum:[23,167,2700,896,2.5e7],stainless:[17,16,7930,500,1.4e6],abs:[85,.2,1040,1400,0]}
const multiparam={alpha:'膨胀 µm/(m·K)',k:'热导 W/(m·K)',density:'密度 kg/m³',cp:'比热 J/(kg·K)',sigma:'电导 S/m'}
function coupledFields(v,m,el,force){
 const hot=v.tip!=null,time=v.duration>0
 const root=list(Object.fromEntries(['-X','+X','-Y','+Y','-Z','+Z'].map(n=>[n,n+' 极值面'])),v.fixed||'-X')
 return `<div class="multi-flow">直流导电　⇄　传热　›　热应力</div>
 <label>固支与接地<select name="fixed">${root}</select></label>
 ${field('root','固支端 °C',v.root??20)}
 ${field('reference','初始 / 零应变 °C',v.reference??20)}
 <h3>对侧电极与热边界</h3>
 <label>电极控制<select name="excitation">${list({amps:'恒定电流',volts:'恒定电压'},v.volts!=null?'volts':'amps')}</select></label>
 ${field('volts','电压差 V',v.volts??0)}
 ${field('amps','直流电流 A',v.amps??0)}
 <label>热边界<select name="boundary">${list({watts:'输入热功率',tip:'恒定温度'},hot?'tip':'watts')}</select></label>
 ${field('watts','加热功率 W',v.watts??(m==='abs'?.01:5))}
 ${field('tip','对侧温度 °C',v.tip??60)}
 ${field('ambient','环境 °C',v.ambient??20)}
 ${field('h','对流 W/(m²·K)',v.h??10)}
 <label>时间模式<select name="clock">${list({steady:'稳态',transient:'瞬态 · 末步应力'},time?'transient':'steady')}</select></label>
 ${field('duration','总时间 s',time?v.duration:60)}
 ${field('steps','时间步数',time?(v.steps??12):12)}
 <label>热弹性反馈<input name="thermoelastic" type="checkbox" ${v.thermoelastic?'checked':''}></label>
 <label>对照双倍步数<input name="refine_time" type="checkbox" ${v.refine_time?'checked':''}></label>
 <details open><summary>温变与电热反馈</summary>
 ${field('rho_tc','电阻率斜率 /K',v.rho_tc??0)}
 ${field('k_tc','热导率斜率 /K',v.k_tc??0)}
 ${field('young_tc','E 斜率 /K',v.young_tc??0)}
 ${field('emissivity','发射率 0–1',v.emissivity??0)}
 <small>相对斜率按初始温度计算，0 表示常数。按实际材料填写。</small>
 </details>
 <label>双端夹紧<input name="restrained" type="checkbox" ${v.restrained?'checked':''}></label>
 <details><summary>材料参数 · 可修改</summary>
 ${Object.entries(multiparam).map(([key,label],i)=>field(key,label,v[key]??multiprops[m][i])).join('')}
 ${field('young','E · MPa',v.young??el[0])}${field('poisson','泊松比',v.poisson??el[1])}
 </details><details ${force.some(x=>x!==0)?'open':''}><summary>附加对侧合力 · N</summary>
 ${force.map((n,i)=>field('f'+'xyz'[i],'F'+'xyz'[i],n)).join('')}</details>
 ${field('resolution','最长边网格',v.resolution??20)}
 <label>对照较粗网格<input name="compare" type="checkbox" ${v.compare===false?'':'checked'}></label>
 ${note('双端夹紧时额外机械力须为零。恒温面外与环境对流、辐射。使用末态温度计算热变形。瞬态 1–60 步。热弹性反馈逐步解力场，限定 30 步和 5000 单元。双倍步数对照时上述步数上限减半。','info')}`
}
function syncThermal(){
 const items=form.elements
 for(const k of ['tip','watts','duration','steps','refine_time','thermoelastic','amps','volts']){
   const hide=['amps','volts'].includes(k)?items.excitation.value!==k:['tip','watts'].includes(k)?items.boundary.value!==k:items.clock.value!=='transient'
   items[k].disabled=items[k].parentElement.hidden=hide
 }
}
function thermalPlot(t){
 if(t.history.length<2)return ''
 const max=Math.max(...t.history.map(a=>a[3])),min=Math.min(...t.history.map(a=>a[1]))
 const curves=['#1973d2','#138074','#c45321'].map((color,i)=>{
  const p=t.history.map((a,j)=>`${6+224*j/(t.history.length-1)},${8+74*(max-a[i+1])/(max-min||1)}`).join(' ')
  return `<polyline fill="none" points="${p}" stroke="${color}" stroke-width="2"/>`
 }).join('')
 const button=`<button id="temperatures" type="button" class="outline full">逐步温度与时间</button>`
 return `<h3>温度历程 · °C</h3><div class="thermo-label">${f(max,2)}</div>
 <svg viewBox="0 0 236 90" role="img" aria-label="最低、平均及最高温度随时间变化"><path d="M6 8H230 M6 45H230 M6 82H230" stroke="#dbe4ec"/>${curves}</svg>
 <div class="thermo-label">${f(min,2)}<span>${f(t.history[0][0],4)} – ${f(t.time_s,4)} s</span></div>
 <div class="thermo-key"><span>最低</span><span>平均</span><span>最高</span></div>${button}`
}
function coupledReport(o){
 const a=o.electrical,t=o.thermal,c=o.coupling,r=c?.refinement
 const watts=n=>f(n,6)+' W'
 return `<div class="metric">${f(t.max)} <span>°C</span></div><span class="subtle">${t.time_s?f(t.time_s)+' s 末步':'稳态'} · 节点最高温度</span>`+
 line('最低 / 平均 °C',f(t.min)+' / '+f(t.mean))+thermalPlot(t)+
 (a.amps?'<h3>直流与焦耳热</h3>'+line('电流',a.amps+' A')+line('电极电压',a.volts.toPrecision(5)+' V')+line('等效电阻',a.ohm.toPrecision(5)+' Ω')+line('焦耳功率',a.joule_W.toPrecision(5)+' W')+line('电流不平衡',a.current_balance_A.toExponential(2)+' A'):'')+
 '<h3>热功率平衡</h3>'+line('总输入',watts(t.input_W))+line('固支端流出',watts(t.root_out_W))+
 (t.tip_C!=null?line('对侧流出',watts(t.tip_out_W)):'')+line('表面对流流出',watts(t.convection_W))+
 (c?.thermoelastic?line('可逆热源（计入总输入）',watts(c.thermoelastic_W)):'')+
 (c?line('表面辐射流出',watts(c.radiation_W))+line('电热迭代总数',c.iterations)+line('每步最多迭代',c.max_iterations_per_step)+line('最终温度更新上限',c.max_update_K.toExponential(2)+' K'):'')+
 (r?'<h3>时间离散敏感性</h3>'+line('时间步数',t.steps+' / '+r.fine_steps)+line('最大节点温差',f(r.temperature_change_K,6)+' K')+line('位移相对差',f(r.displacement_change_pct,2)+'%')+line('应力相对差',f(r.stress_change_pct,2)+'%'):'')+
 (t.time_s?line('储热速率',watts(t.storage_W)):'')+
 line('最大平衡误差',t.max_balance_error_W.toExponential(2)+' W')+line('传热迭代残差',t.relative_residual.toExponential(2))+
 '<h3>热弹性响应</h3>'
}


function fields(){
 const v=settings[mode],m=v.material||'steel',el=elastic[m],force=v.force||(mode==='multi'?[0,0,0]:[0,0,-100])
 let extra=''
 if(mode==='drawing'){
  extra=text('title','图纸名称',v.title??part.name.slice(0,30),30)+field('tolerance','外形公差 ±',v.tolerance??'','placeholder="待指定"')+text('finish','表面要求',v.finish||'',24)+`<label>显示隐藏线<input name="hidden" type="checkbox" ${v.hidden===false?'':'checked'}></label>`
 }else if(mode==='process'){
  extra=field('allowance','单侧余量 mm',v.allowance??2)+`<label class="stack">待审建议 · 每行一条<textarea name="suggestions" placeholder="可由 AI 拟定，最多八行" rows="5">${esc(v.suggestions?.join('\n'))}</textarea></label>`
 }else if(mode==='multi'){
  extra=coupledFields(v,m,el,force)
 }else if(mode==='fea'){
  extra=field('young','E · MPa',v.young??el[0])+field('poisson','泊松比',v.poisson??el[1])+`<label>固支面<select name="fixed">${list(Object.fromEntries(['-X','+X','-Y','+Y','-Z','+Z'].map(n=>[n,n+' 极值面'])),v.fixed||'-X')}</select></label>`+
  '<h3>对侧合力 · N</h3>'+force.map((n,i)=>field('f'+'xyz'[i],'F'+'xyz'[i],n)).join('')+field('resolution','最长边网格',v.resolution??24)+`<label>对照较粗网格<input name="compare" type="checkbox" ${v.compare===false?'':'checked'}></label>`+note('最长边分 8–64 份，最多 18,500 个单元。极值面固定，对侧均布合力。','info')
 }else{
  const input=[['diameter','平底刀直径',6],['stepdown','分层深度',3],['pitch','横向行距',3],['margin','毛坯侧边距',7],['clearance','抬刀高度',8],['leave','预留量',.3],['resolution','采样密度',140],['feed','进给 mm/min',500],['plunge','下刀 mm/min',120],['rapid','快移 mm/min',2400]]
  extra=input.map(([k,t,x])=>field(k,t,v[k]??x)).join('')+note('仅供 +Z 顶面粗加工模拟。参数为演示值，不含机床、夹具和刀柄校核。')
 }
 form.innerHTML=`<h3>${modes[mode]}设置</h3><label>材料<select name="material">${list(materials,m)}</select></label>${extra}
 <label class="stack">${mode==='drawing'?'图纸备注':'计算备注'}<textarea maxlength="${mode==='drawing'?96:160}" name="note">${esc(v.note)}</textarea></label>
 <button type="submit" class="primary full">${({drawing:'生成工程图',process:'编制工艺路线',fea:'运行静力分析',multi:'运行多物理场',cam:'计算刀路'})[mode]}</button>`
 if(mode==='multi'){
   form.elements.excitation.onchange=form.elements.boundary.onchange=form.elements.clock.onchange=syncThermal
   syncThermal()
 }
 form.elements.material.onchange=e=>{
  if(mode==='multi'){
   const props=multiprops[e.target.value]
   Object.keys(multiparam).forEach((key,i)=>form.elements[key].value=props[i])
   if(e.target.value==='abs'&&form.elements.amps.valueAsNumber!==0)status('ABS 默认不导电，请复核电流和电导率。',true)
  }
  if(mode==='fea'||mode==='multi'){const [E,nu]=elastic[e.target.value];form.elements.young.value=E;form.elements.poisson.value=nu}
 }
}
function fitPaper(){
 const el=$('#sheet img'),parent=$('#sheet')
 if(el)el.style.width=Math.max(200,Math.min(parent.clientWidth-34,(parent.clientHeight-96)*420/297)*zoom)+'px'
}
function paintStress(keep=false){
 if(!renderer||!fieldData||!run)return
 const series=fieldData.thermal_frames,component=$('#component').value
 const frame=series?.length>1&&component==='temperature'?series[+$('#thermal-index').value]:null
 $('#thermal-clock').hidden=!frame
 const early=frame && frame[0]<run.summary.thermal.time_s-1e-10
 $('#deform').disabled=!!early
 if(frame)$('#thermal-time').textContent=f(frame[0],5)+' s'
 const data=early?{...fieldData,temperature:frame[1],intermediate:true}:fieldData
 const {peak,scale,floor}=renderer.elasticity(run,data,component,!early&&$('#deform').checked,keep)
 $('#min').textContent=floor?floor.toPrecision(5):'0';$('#max').textContent=peak.toPrecision(5);$('#scale').textContent=scale?'× '+scale.toPrecision(3):''
}
function reset(){
 run=null;fieldData=null;renderer?.pause()
 $('#sheet').innerHTML='';$('#sheet').hidden=$('#timeline').hidden=$('#legend').hidden=$('#paperTools').hidden=$('#print').hidden=true
 $('#viewport').hidden=false;$('#modeltools').hidden=!renderer;$('#probe').hidden=true
 $('#export').disabled=$('#verify').disabled=true
 $('#job').textContent=''
 if(!part)return
 if(!renderer)try{renderer=new Field($('#viewport'))}catch{status('WebGL 不可用，仍可计算并下载结果',true)}
 $('#modeltools').hidden=!renderer
 renderer?.model(mesh,part.report.bbox)
 $('#report').innerHTML='<h3>当前模型</h3>'+line('零件',part.name)+line('版本',part.revision)+line('实体面',part.report.faces)+line('体积',f(part.report.volume_mm3)+' mm³')+line('表面积',f(part.report.area_mm2)+' mm²')+note('左侧设置参数后运行。每次生成独立记录，保留工程输入及输出文件的校验值。','info')
}
function select(m){
 mode=m;$$('[data-mode]').forEach(b=>b.classList.toggle('active',b.dataset.mode===mode))
 if(part){fields();reset();status(part.name+' · '+part.revision+'　/　'+modes[m])}
}
async function display(result){
 const o=result.summary
 settings[result.mode]=result.options
 select(result.mode);run=result
 $('#export').disabled=$('#verify').disabled=false;$('#job').textContent=run.job.slice(-8)
 let body=''
 if(['drawing','process'].includes(mode)){
  $('#viewport').hidden=$('#modeltools').hidden=true;$('#sheet').hidden=false
  if(mode==='drawing'){
   $('#sheet').innerHTML=`<img alt="${esc(run.name)}的第三角工程投影图" src="${url('drawing.svg')}">`
   zoom=1;fitPaper();$('#paperTools').hidden=$('#print').hidden=false
   body=line('投影方式','第三角 · A3')+line('主比例',o.scale)+line('轮廓线段',o.curves)+line('内圆柱面',o.hole_faces)+line('外形尺寸 mm',vec(o.dimensions_mm))+line('外形公差',o.tolerance)+line('表面要求',o.finish)
  }else{
   $('#sheet').innerHTML=`<article><small>WAO　 /　 ${esc(run.id)}　 ·　 ${run.revision}</small><h2>${esc(run.name)} · 工艺路线</h2><p>审阅稿　/　${esc(o.material)}　/　${esc(result.options.note||'请确认工序与检验要求')}</p>${o.steps.map(([k,t,c],i)=>`<div class="route"><span>${10*i+10}</span><div><h3>${esc(k)}</h3><p>${esc(t)}</p><em>${esc(c)}</em></div></div>`).join('')}</article>`
   body=line('工序与意见',o.steps.length)+line('毛坯外形 mm',vec(o.stock_mm))+line('包络利用率',f(o.utilization_pct)+'%')+line('毛坯估重',f(o.stock_mass_g)+' g')+line('内圆柱面',o.hole_faces)
  }
  body+=line('材料',o.material)+line('零件估重',f(o.mass_g)+' g')
 }else{
  fieldData=await(await fetch(url('field.json'))).json()
  if(mode==='fea'||mode==='multi'){
   const types={stress:'等效应力 · MPa',displacement:'位移模 · mm'}
   if(mode==='multi'){
    Object.assign(types,{temperature:'温度 · °C',flux:'热流密度 · W/mm²'})
    if(o.electrical.amps)Object.assign(types,{voltage:'电位 · V',current:'电流密度 · A/mm²',joule:'焦耳热 · W/mm³'})
   }
   $('#component').innerHTML=list(types,mode==='multi'?'temperature':'stress')
   const last=Math.max(0,(fieldData.thermal_frames?.length||0)-1)
   $('#thermal-index').max=last;$('#thermal-index').value=last
   $('#legend').hidden=!renderer;paintStress()
   body=(mode==='multi'?coupledReport(o):'')+`<div class="metric">${o.max_von_mises_MPa.toPrecision(5)} <span>MPa</span></div><span class="subtle">单元中心最大等效应力</span>`+
    line('最大位移',o.max_displacement_mm.toPrecision(5)+' mm')+line('固定面',o.fixed)+line('合力 N',vec(o.force_N))+line('反力 N',vec(o.reaction_N))+line('单元数',o.cells)+line('节点数',o.nodes)+line('体积偏差',f(o.volume_error_pct)+'%')+line('迭代次数',o.iterations)+line('相对残差',o.relative_residual.toExponential(2))+(o.mesh_check?'<h3>网格敏感性</h3>'+line('粗 / 细网格单元',o.mesh_check.coarse_cells+' / '+o.cells)+line('位移相对差',f(o.mesh_check.displacement_change_pct,2)+'%')+line('应力相对差',f(o.mesh_check.stress_change_pct,2)+'%')+(mode==='multi'?line('最大温变相对差',f(o.mesh_check.temperature_change_pct,2)+'%'):''):'')+note(o.coupling?.restrained?'双端夹紧，橙点标记对侧电极。':'蓝点为固定节点，橙点为对侧。温度历程中的非末态只显示温度，不叠加末态变形。','info')
  }else{
   $('#timeline').hidden=!renderer;renderer?.milling(fieldData,mesh)
   body=`<div class="metric">${f(o.minutes,1)} <span>min</span></div><span class="subtle">理想运动时长 · 未计加减速</span>`+line('Z 分层数',o.layers)+line('进给段',o.passes)+line('路径点',o.points)+line('总长度',f(o.length_mm)+' mm')+line('刀径',f(o.diameter_mm)+' mm')+line('安全平面 Z',f(o.safe_z_mm)+' mm')+line('采样间距 mm',vec(o.sample_mm))+note('绿线进给，橙线下刀，灰线快移。播放按运动段序号推进。','info')
  }
 }
 if(mode==='drawing'||mode==='cam'){
  const next=mode==='drawing'?'gdt':'post'
  const params=new URLSearchParams({...key(),mode:next,src:run.job})
  body=`<a class="btn outline" style="width:100%;margin:8px 0" href="/quality.html?${params}">${next==='gdt'?'继续形位公差标注':'继续 CAM 后处理'} →</a>`+body
 }
 $('#report').innerHTML='<h3>'+modes[mode]+'结果</h3>'+body+o.warnings.map(w=>note(w)).join('')+line('源版本',run.revision)+line('生成时间',new Date(run.time_ms).toLocaleString())
 $('#output').scrollTop=0
 if($('#temperatures'))$('#temperatures').onclick=()=>dialog('瞬态历程 · 温度 °C',`<table class="temperature-table"><thead><tr><th>时间 s</th><th>最低</th><th>平均</th><th>最高</th></tr></thead><tbody>${o.thermal.history.map(a=>'<tr>'+a.map(v=>'<td>'+f(v,5)+'</td>').join('')+'</tr>').join('')}</tbody></table>`)
 status('已归档 · '+run.job)
}
async function load(id,rev){
 const v=await api('studio_inspect',{id,revision:rev})
 const path='/studio-file/'+id+'/'+v.revision+'/mesh.json'
 const data=await (await fetch(path)).json()
 mesh=data.flange;part=v
 $('#back').href='/studio.html?id='+id
 $('#source').textContent=vec(v.report.bbox.slice(3).map((x,i)=>x-v.report.bbox[i]))+' mm'
 $('#revision').innerHTML=list(Object.fromEntries(v.history.map(h=>[h.revision,h.revision+' · '+h.note])),v.revision)
 settings={drawing:{},process:{},fea:{},multi:{},cam:{}}
 select(mode)
}
async function start(id){
 const {projects}=await api('studio_list')
 $('#part').innerHTML=list(Object.fromEntries(projects.map(p=>[p.id,p.name+' / '+p.id])),id)
 $('#empty').hidden=!!projects.length
 $('#assist').disabled=$('#history').disabled=!projects.length
 if(projects.length)await load($('#part').value)
 else{status('请先保存零件');$('#report').innerHTML=note('可以从零件建模或制造设计中保存模型。也可以创建一个本地演示安装板。','info')}
}
function dialog(title,content){
 $('#dialogTitle').textContent=title;$('#records .content').innerHTML=content;$('#records').showModal()
}
$('#close').onclick=()=>$('#records').close()
$('#export').onclick=()=>dialog('导出 · '+modes[mode],run.files.slice().reverse().map(n=>`<a class="btn" href="${url(n)}?download" download>${esc(({'study.zip':'完整结果包','process.csv':'工艺清单','drawing.svg':'A3 工程图','drawing.dxf':'三视图轮廓','result.json':'计算报告','input.json':'原始输入','elements.csv':mode==='multi'?'单元应力与热流':mode==='fea'?'单元应力':'圆柱面表','nodes.csv':'节点温度与位移','history.csv':'热功率与时间历程','field.json':'可视化数据','toolpath.csv':'刀位点','simulation.nc':'模拟指令 · 全注释'})[n])}<small>${esc(n)}</small></a>`).join(''))
$('#history').onclick=()=>work('加载历史…',async()=>{
 const v=await api('eng_runs',key())
 dialog('计算记录 · '+part.revision,v.runs.map(r=>['post','gdt'].includes(r.mode)?`<a class="btn" href="/quality.html?${new URLSearchParams({...key(),mode:r.mode,job:r.job})}">${r.mode==='post'?'CAM 后处理':'形位公差'} · ${esc(r.job.slice(-8))}</a>`:`<button class="outline" data-job="${esc(r.job)}">${modes[r.mode]} · ${r.job.slice(-8)} <small>${new Date(r.time_ms).toLocaleString()}</small></button>`).join('')||'当前版本暂无计算记录')
 $$('[data-job]').forEach(b=>b.onclick=()=>{$('#records').close();work('读取已保存的结果…',async()=>{const args={...key(),job:b.dataset.job};await api('eng_verify',args);await display(await api('eng_inspect',args))})})
})
$('#verify').onclick=()=>work('重新计算文件校验值…',async()=>status((await api('eng_verify',{...key(),job:run.job})).message))
$('#demo').onclick=()=>work('保存演示安装板…',async()=>{
 const v=await api('studio_commit',{id:'demo-'+Date.now().toString(36),name:'四孔安装板',features:[{op:'add',shape:'box',w:100,d:64,h:12},{op:'fillet',edges:'vertical',radius:5},...[-22,22].map(y=>({op:'cut',shape:'cylinder',diameter:8,h:12,x:-40,y,pattern:{type:'linear',count:2,dx:80,dy:0}}))]})
 await start(v.id)
})
$('#part').onchange=e=>work('加载零件…',()=>load(e.target.value))
$('#revision').onchange=e=>work('加载版本…',()=>load(part.id,e.target.value))
$('#refresh').onclick=()=>work('刷新零件列表…',()=>start(part?.id))
$$('[data-mode]').forEach(b=>b.onclick=()=>{
 if(part){try{settings[mode]=draft()}catch{}}
 select(b.dataset.mode)
})
form.oninput=()=>{if(run){reset();status('参数有变动，请重新生成结果')}}
form.onsubmit=e=>{e.preventDefault();work('正在计算并归档 · '+modes[mode]+'…',async()=>{
 const options=draft()
 await display(await api('eng_'+mode,{...key(),options}))
})}
$('#assist').onclick=()=>openAI('engineering',()=>({design:{name:part.name,material:form.elements.material.value,dimensions:part.report.bbox,features:part.features}}),v=>{
 settings.process=v.process;settings.drawing=v.drawing;select(mode==='process'?'process':'drawing')
 status('已填入图纸与工艺草案，请核对两个工作页的参数并分别生成')
})
$('#print').onclick=()=>window.print()
$('#plus').onclick=()=>{zoom=Math.min(6,zoom*1.35);fitPaper()}
$('#minus').onclick=()=>{zoom=Math.max(.4,zoom/1.35);fitPaper()}
$('#zoom').onclick=()=>{zoom=1;fitPaper()}
$('#thermal-index').oninput=$('#component').onchange=$('#deform').onchange=()=>paintStress(true)
$('#play').onclick=()=>renderer.play()
$('#step').oninput=e=>{renderer.pause();renderer.seek(e.target.value/10000)}
$('#fit').onclick=()=>renderer.fit();$('#top').onclick=()=>renderer.fit(true)
window.addEventListener('resize',fitPaper)
work('加载零件…',()=>start(qs.get('id')))

window.waoUnsaved=()=>Boolean(working)
