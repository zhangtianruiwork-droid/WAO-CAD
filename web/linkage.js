import * as Space from './spatial.js'
import {icons} from './vendor.js'
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)]
const esc=x=>String(x??'').replace(/[<>&"']/g,k=>({'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;',"'":'&#39;'}[k]))
const icon=k=>`<svg class="ico" viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${(icons[k]||icons.Box).map(([tag,o])=>'<'+tag+' '+Object.entries(o).map(([k,v])=>k+'="'+v+'"').join(' ')+'/>').join('')}</svg>`
$$('[data-icon]').forEach(e=>e.outerHTML=icon(e.dataset.icon))
const api=async(op,body={})=>{
 const res=await (await fetch('/api/'+op,{method:'POST',headers:{'Content-Type':'application/json','X-WAO':'workbench','X-WAO-Language':document.documentElement?.lang||'zh'},body:JSON.stringify(body)})).json()
 if(!res.ok)throw Error(res.message||'操作失败')
 return res
}
const line=(a,b)=>`<div class="line"><span>${a}</span><b>${b}</b></div>`
const btn=(op,label,cl='outline')=>`<button class="${cl}" data-op="${op}">${label}</button>`
const opt=(k,v,on)=>`<option value="${esc(k)}" ${on?'selected':''}>${esc(v)}</option>`
const fmt=(v,n=2)=>v==null?'—':Number(v.toFixed(n)).toLocaleString('zh-CN',{maximumFractionDigits:n})
const mag=v=>v?Math.hypot(...v):null
const clone=o=>JSON.parse(JSON.stringify(o))
const group=(label,txt,body)=>`<div class="block"><div class="sectionhead">${label}<span>${txt}</span></div>${body}</div>`
const spatial=document.body.dataset.space==='true',scene=spatial?new Space.Scene():null
const titleDefault=spatial?'空间闭环机构':'平面闭环机构'
const palette=spatial?Space.colors:['#4c6181','#1b5de2','#0b9483','#e49835','#8a68bf','#ca587a']
const roles={base:'机架',crank:'曲柄',rod:'连杆',arm:'摇杆',slide:'滑块',rocker:'摇杆',slider:'滑块'}
const reportNames={ok:'正常闭合',near:'接近奇异位置',singular:'奇异位置',unreachable:'几何不可达',unstable:'数值不稳定',indeterminate:'解不唯一'}
const dialog=$('dialog')
let saved=null,examples,params,sol,dirty=false,stale=false,busy=false,anim=0,toasting=0,at=0,trails=true,report=null,plotData,fillId='',redirect=false
if(innerWidth<=970)document.body.classList.add('noleft')
if(innerWidth<=740)document.body.classList.add('noright')
function modal(title,html){
 stop()
 $('#modalTitle').textContent=title;$('#body').innerHTML=html;$('#error').hidden=true
 if(!dialog.open)dialog.showModal()
 dialog.scrollTop=0
}
function notify(msg,bad=false){
 const e=$(bad&&dialog.open?'#error':'#msg')
 e.hidden=false;e.textContent=msg
 if(e.id=='msg'){e.classList.toggle('error',bad);clearTimeout(toasting);toasting=setTimeout(()=>e.hidden=true,bad?7500:3600)}
}
function wait(text){
 $('#busy span').textContent=text;$('#progress').textContent=text
}
async function run(label,action){
 if(busy)return
 stop();busy=true;wait(label);$('#busy').hidden=false;$('#progress').hidden=false;$('#error').hidden=true
 const old=dialog.open?[...dialog.querySelectorAll('button,input,select,textarea')].filter(e=>!e.disabled):[]
 old.forEach(e=>e.disabled=true)
 try{await action()}catch(e){notify(e.message||String(e),true)}
 finally{busy=false;$('#busy').hidden=true;$('#progress').hidden=true;old.forEach(e=>e.disabled=false)}
}
const canLeave=()=>!dirty||confirm('放弃尚未保存的修改？')
window.waoUnsaved=()=>busy||dirty
window.addEventListener('beforeunload',e=>{if(!redirect&&window.waoUnsaved()){e.preventDefault();e.returnValue=''}})
dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault()})
function form(){
 const d=params.drive
 const input=(label,path,val)=>`<label class="field">${label}<input type="number" step="any" data-path="${path}" value="${val}"></label>`
 const name=i=>String(i).toUpperCase()
 const title=saved?.name||titleDefault
 $('#title').textContent=title;$('#title').title=title
 $('#revision').textContent=saved?.revision||'草稿'
 if(spatial){$('#form').innerHTML=Space.parameters(params,input,group);return}
 $('#form').innerHTML=group('曲柄驱动',name(d.a+' → '+d.key),[
  ['length','长度 mm'],['start','起点 °'],['end','终点 °'],['rpm','转速 rpm'],['steps','轨迹采样数']].map(([k,l])=>input(l,'drive.'+k,d[k])).join('')+input('干涉采样数','checks',params.checks??10))+
 params.joints.map((j,i)=>{
  let rr=j.type=='rr',marker=j.type=='marker'
  return group(name(j.key)+' · '+(rr?'双转动闭合':marker?'示踪点':'滑块闭合'),name(j.a+' / '+j.b),
  (marker?[['u','轴向偏距'],['v','法向偏距']]:[['r',name(j.a+'–'+j.key)+' 长度'],rr?['s',name(j.b+'–'+j.key)+' 长度']:['angle','导轨方向 °']]).map(([k,l])=>input(l,'joints.'+i+'.'+k,j[k])).join('')+
  (marker?'':`<label class="field">装配分支<select data-path="joints.${i}.branch">${opt(1,'正向 +',j.branch==1)+opt(-1,'反向 −',j.branch==-1)}</select></label>`))
 }).join('')+group('机架基准','mm',params.grounds.map((g,i)=>['x','y'].map(k=>input(name(g.key+' · '+k),'grounds.'+i+'.'+k,g[k])).join('')).join('')+
 '<p>通过设计 JSON 增减支链和基准。杆长指两铰点中心距。示踪点使用连杆局部坐标。</p>')
}
function status(){
 $('#dirty').textContent=stale?'修改后请重新求解':dirty?'有未保存的修改':saved?'已保存 · '+saved.id:'可编辑草稿'
 $('#dirty').classList.toggle('warn',stale||dirty)
 $('#view').style.opacity=stale?.4:1
 $('#position').disabled=stale;$('#play').disabled=stale
 $('#status').textContent=stale?'当前仍显示上次结果，请重新求解':sol?(spatial?'空间闭环 · ':'平面闭环 · ')+sol.summary.loops+' 个闭合节点 · '+sol.summary.reachable+'/'+sol.frames.length+' 可达 · '+fmt(sol.summary.duration,3)+' s':'等待求解'
}
function collect(){
 const p=clone(params)
 for(const e of $$('[data-path]')){
  if(!e.value.trim()||!isFinite(Number(e.value)))throw Error('请填写所有参数')
  const keys=e.dataset.path.split('.'),key=keys.pop()
  keys.reduce((o,k)=>o[k],p)[key]=Number(e.value)
 }
 p.pose=Math.min(at,p.drive.steps-1)
 return p
}
$('#form').oninput=()=>{stop();dirty=stale=true;status()}
async function solve(p,base=saved,modified=true){
 if(!!p.spatial!==spatial)throw Error('请在对应机构页面打开参数')
 const data=await api('asm_linkage',{params:p})
 openResult(p,base,data,null,modified)
}
function openResult(p,base,data,checks,modified=false){
 saved=base;params=p;sol=data;dirty=modified;stale=false;report=checks
 at=p.pose??0
 const select=$('#observe'),last=select.value
 select.innerHTML=sol.labels.map((v,i)=>opt(i,v.toUpperCase(),i===sol.labels.length-1)).join('')
 select.value=modified&&last!==''&&Number(last)<sol.labels.length?last:String(sol.labels.length-1)
 $('#position').max=sol.frames.length-1
 if(spatial)scene.reset(sol,params)
 form();status();staticPanel();graph();seek(at,false)
 if(dialog.open)dialog.close()
}
function staticPanel(){
 const s=sol.summary,warning=sol.frames.findIndex(f=>!(f.xy||f.xyz)||f.status!='ok'||f.reversals.length)
 $('#quality').innerHTML=`<div class="notice ${s.missing?'bad':s.singular||s.near?'warn':'ok'}">${s.missing?'存在不可达或退化姿态':'所有采样姿态均闭合'}</div>`+
 line('可达姿态',s.reachable+' / '+sol.frames.length)+line('最大残差',s.max_error==null?'—':s.max_error.toExponential(1)+' mm')+
 line('最小传动角',s.min_angle==null?'—':fmt(s.min_angle)+'°')+line('奇异 / 近奇异',s.singular+' / '+s.near)+line('采样换向点',s.reversals)
 if(spatial)$('#quality').innerHTML+=line('无约束自旋数',s.passive_spins)+line('峰值力矩 · N·m',fmt(s.peak_torque,5))+line('当前力矩 · N·m','<span id="tau"></span>')
 $('#alerts').innerHTML='<div id="diagnosis"></div>'+(warning>=0?btn('issues','定位异常或换向采样'):'')
 $('#parts').innerHTML=sol.members.map((m,i)=>{
  const p=params.bindings?.[m.key]
  return line(`<span class="partchip" style="background:${palette[i%6]}"></span> ${roles[m.role]} ${sol.labels[m.b].toUpperCase()}`,p?.part?(matches(m)?esc(p.part)+' · '+esc(p.revision):'孔距已变'):'未绑定')
 }).join('')
 let hits=report?[report,...report.frames].filter(f=>f.collisions.length).length:0
 $('#collision').innerHTML='<div class="sectionhead">干涉检查</div>'+
 (report?`<div class="notice ${hits?'bad':'ok'}">${hits?hits+' 个姿态检出干涉':'所查姿态未检出干涉'}</div>`+btn('collisions','查看检查明细'):'<p>尚未检查。先绑定本机实体，再检查当前姿态和独立采样位置。</p>')
}
function fresh(){
 if(stale)throw Error('参数已变化，请先重新求解')
 if(!sol)throw Error('请先求解机构')
}
function seek(i,edit=true){
 if(!sol)return
 at=Math.max(0,Math.min(i,sol.frames.length-1));const f=sol.frames[at]
 $('#position').value=at;$('#deg').textContent=fmt(f.theta,1)+'°'
 $('#stamp').textContent=`${spatial?'XYZ':'XY'} · ${at+1} / ${sol.frames.length}　${fmt(f.time,3)} s`
 const lbl=i=>sol.labels[i]?.toUpperCase()
 const node=Number($('#observe').value)
 if(spatial){
  $('#tau').textContent=fmt(f.torque,5)
  $('#readout').innerHTML=Space.readout(f,node,line)
  $('#diagnosis').innerHTML=Space.diagnostic(f,reportNames)
 }else{
 const coord=v=>v?fmt(v[0])+' / '+fmt(v[1]):'—'
 $('#readout').innerHTML=line('X / Y · mm',coord(f.xy?.[node]))+
 line('速度 · mm/s',fmt(mag(f.v?.[node])))+line('加速度 · mm/s²',fmt(mag(f.acc?.[node])))
 $('#diagnosis').innerHTML=!f.xy?`<div class="notice bad">${lbl(f.joint)} · ${reportNames[f.status]}　${fmt(f.gap,4)} mm</div>`:
 (f.status!='ok'?`<div class="notice warn">${lbl(f.critical)} · ${reportNames[f.status]}　${fmt(f.angle,3)}°</div>`:'')+
 (f.reversals.length?`<div class="notice warn">${f.reversals.map(lbl).join(' / ')} · 瞬时静止，速度换向</div>`:'')
 }
 if(edit&&at!==(params.pose??0)&&report){report=null;staticPanel();seek(i,false);return}
 const cur=$('#cursor');if(cur&&plotData)cur.setAttribute('x1',plotData.x(i)),cur.setAttribute('x2',plotData.x(i))
 draw()
}
function stop(){if(anim)cancelAnimationFrame(anim);anim=0;$('#play').textContent='播放'}
function play(){
 if(anim)return stop()
 fresh()
 if(at===sol.frames.length-1)seek(0)
 const first=performance.now(),offset=sol.frames[at].time,speed=+$('#rate').value
 let last=at
 $('#play').textContent='暂停'
 function tick(){
  const time=offset+(performance.now()-first)*speed/1000
  let i=last
  while(i+1<sol.frames.length&&sol.frames[i+1].time<=time)i++
  for(let k=last;k<=i;k++)if(!(sol.frames[k].xy||sol.frames[k].xyz)||sol.frames[k].status=='singular'){seek(k);stop();return}
  if(i!==last)seek(i)
  last=i
  if(i===sol.frames.length-1)stop();else anim=requestAnimationFrame(tick)
 }
 anim=requestAnimationFrame(tick)
}
function draw(){
 if(!sol)return
 if(spatial)return scene.show(sol.frames[at],+$('#observe').value,trails)
 const svg=$('#diagram'),w=svg.clientWidth,h=svg.clientHeight
 if(!w||!h)return
 const f=sol.frames[at],focus=+$('#observe').value
 if(!f.xy){svg.innerHTML=`<text x="50%" y="50%" text-anchor="middle" fill="#b44324">${reportNames[f.status]} · ${fmt(f.theta)}°</text>`;return}
 const pts=sol.frames.flatMap(s=>s.xy||[]),xs=pts.map(x=>x[0]),ys=pts.map(x=>x[1])
 const l=Math.min(...xs),r=Math.max(...xs),t=Math.max(...ys),b=Math.min(...ys)
 const scale=Math.max(.01,Math.min((w-130)/Math.max(1,r-l),(h-225)/Math.max(1,t-b)))
 const pt=([x,y])=>[w/2+(x-(r+l)/2)*scale,h/2-8-(y-(b+t)/2)*scale]
 const p=f.xy.map(pt)
 const path=(points,color,width,extra='')=>`<polyline stroke="${color}" stroke-width="${width}" fill="none" stroke-linejoin="round" stroke-linecap="round" points="${points.map(v=>v.join(',')).join(' ')}" ${extra}/>`
 let g=''
 const grid=Math.pow(10,Math.round(Math.log10(77/scale)))
 g+=path([[22,h-96],[22+grid*scale,h-96]],'#657e99',2)+`<text x="22" y="${h-103}" fill="#617894">${grid} mm</text>`
 for(const j of params.joints){
  const idx=k=>sol.labels.indexOf(k),a=p[idx(j.a)],b=p[idx(j.b)],c=p[idx(j.key)]
  if(j.type=='slider'){
   const ang=j.angle*Math.PI/180
   g+=path([-1,1].map(z=>[b[0]+w*z*Math.cos(ang),b[1]-w*z*Math.sin(ang)]),'#93a5ba',2,'stroke-dasharray="9 4"')
   g+=`<rect x="${c[0]-22}" y="${c[1]-15}" width="44" height="30" rx="4" fill="#d6e7fa" stroke="#1d6bd7" stroke-width="2" transform="rotate(${-j.angle} ${c.join(' ')})"/>`
  }else if(j.type=='marker'){
   g+=`<polygon points="${a} ${b} ${c}" fill="#1b5de216" stroke="#1b5de28c" stroke-dasharray="4 3"/>`
  }
 }
 if(trails){
  let pen=false
  const trace=sol.frames.map(x=>{if(!x.xy){pen=false;return ''}const cmd=pen?'L':'M';pen=true;return cmd+pt(x.xy[focus])}).join(' ')
  g+=`<path d="${trace}" fill="none" stroke="#1377ee" stroke-width="2.5" stroke-dasharray="5 4"/>`
 }
 sol.members.forEach((m,i)=>{
  if(m.a==m.b)return
  const ends=[p[m.a],p[m.b]]
  const wide=Math.min(24,Math.max(11,12*scale))
  g+=path(ends,'#20355025',wide+3)+path(ends,palette[i%6],wide)+path(ends,'#ffffff66',1.2,'stroke-dasharray="6 5"')
 })
 p.forEach(([x,y],i)=>{
  if(i<params.grounds.length)g+=`<path d="M${x} ${y}l-15 22h30z" fill="#d2ddeb" stroke="#455e7d" stroke-width="1.5"/>`+path([[x-19,y+23],[x+19,y+23]],'#455e7d',2)
  g+=`<g data-point="${i}"><circle cx="${x}" cy="${y}" r="${i==focus?9:7}" fill="${i==focus?'#1b5de2':'#fff'}" stroke="${i==focus?'#fff':'#344d69'}" stroke-width="2"/><circle cx="${x}" cy="${y}" r="2.5" fill="${i==focus?'#fff':'#647b96'}"/><text x="${x+10}" y="${y-13}" fill="${i==focus?'#165dd6':'#364e6b'}">${sol.labels[i].toUpperCase()}</text></g>`
 })
 svg.innerHTML=g
}
function graph(){
 const mode=$('#metric').value,i=+$('#observe').value
 const data=sol.frames.map(x=>mode=='s'?mag(x.v?.[i]):mode=='a'?mag(x.acc?.[i]):mode=='power'||mode=='torque'?x[mode]:(x.xyz||x.xy)?.[i]['xyz'.indexOf(mode)])
 const ok=data.filter(Number.isFinite)
 if(!ok.length){$('#plot').innerHTML='';$('#range').textContent='本区间没有可用数据';return}
 const lo=Math.min(...ok),hi=Math.max(...ok)
 const x=k=>10+230*k/(data.length-1),y=v=>hi===lo?55:98-84*(v-lo)/(hi-lo)
 plotData={x}
 let pen=false
 const d=data.map((v,k)=>{if(v==null){pen=false;return ''}const c=pen?'L':'M';pen=true;return c+x(k)+','+y(v)}).join(' ')
 $('#plot').innerHTML=`<path d="M10 14H240M10 56H240M10 98H240" fill="none" stroke="#d6dfed"/><path d="${d}" stroke="#1468d7" stroke-width="2" fill="none"/><line id="cursor" x1="${x(at)}" x2="${x(at)}" y1="6" y2="104" stroke="#e18f35" stroke-width="2"/>`
 $('#range').textContent='范围　'+fmt(lo)+' – '+fmt(hi)+' '+({s:'mm/s',a:'mm/s²',x:'mm',y:'mm',z:'mm',torque:'N·m',power:'W'})[mode]
}
const tied=m=>params.bindings?.[m.key]
const matches=m=>!!tied(m)?.part&&(tied(m).span==null||Math.abs(tied(m).span-m.span)<1e-6)
async function bindings(){
 fresh()
 const list=(await api('studio_list')).projects
 const rows=sol.members.map((m,i)=>{
  const pin=tied(m)
  const items=list.map(p=>[p.id,p.revision,p.name])
  if(pin?.part&&!items.some(x=>x[0]===pin.part&&x[1]===pin.revision))items.unshift([pin.part,pin.revision,pin.part])
  return `<div class="pin"><span>${roles[m.role]} · ${m.key}<small>${fmt(m.span)} mm</small></span><select id="pin${i}">${opt('','自动建新件',!matches(m))+items.map(([id,rev,name])=>opt(id+'/'+rev,id+' · '+rev+' · '+name,matches(m)&&pin.part===id&&pin.revision===rev)).join('')}</select><input id="z${i}" aria-label="${spatial?'滚转':'Z 高度'}" type="number" step="any" value="${esc(spatial?pin?.roll??0:pin?.z??m.z)}"></div>`
 }).join('')
 modal('实体绑定',`<p>${spatial?'自选件以原点为首铰点，+X 沿杆轴或导轨，偏置可在设计 JSON 设置 pivot。滚转仅应用于已选零件。保存时自动创建的杆略去两端球铰。':'可使用已保存的零件，或在保存时自动创建标准杆。自选件默认以原点为首孔中心，第二孔沿 +X。偏置基准请改设计 JSON 的 pivot、angle。自选件的实际孔距需自行确认。'}</p>
 <div class="pin"><b>构件 / 孔距</b><b>零件版本</b><span>${spatial?'滚转 °':'Z / mm'}</span></div>${rows}
 <p>同一零件重新选择时保留其原有基准。改过孔距的连杆将默认生成新件。</p><div class="row">${btn('accept','应用绑定','primary')}</div>`)
}
function applyBindings(){
 const bind={}
 sol.members.forEach((m,i)=>{
  const v=$('#pin'+i).value,raw=$('#z'+i).value,z=Number(raw)
  if(!raw.trim()||!Number.isFinite(z)||Math.abs(z)>(spatial?3600:5000))throw Error(spatial?'滚转角限 ±3600°':'Z 高度限 ±5000 mm')
  if(v){
   const [part,revision]=v.split('/'),old=tied(m)
   bind[m.key]={...(old?.part===part?old:{}),part,revision,[spatial?'roll':'z']:z,span:m.span}
  }else if(!spatial)bind[m.key]={z,span:m.span}
 })
 params.bindings=bind;report=null;dirty=true
 dialog.close();status();staticPanel();seek(at,false)
}
function requirePossible(){
 fresh()
 if(sol.summary.missing)throw Error('当前区间含不可达采样，请调整尺寸或驱动角后求解')
}
function saveDialog(){
 requirePossible()
 const pending=sol.members.filter(m=>!matches(m)||!tied(m).part)
 if(pending.some(m=>!m.features.length))throw Error(spatial?'杆长不足 2 mm，请手动绑定零件':'孔距不足 8 mm，无法生成标准杆，请手动绑定合适的零件')
 fillId=saved?.id||'loop'+Date.now().toString(36)
 modal('保存闭环机构',`<label>装配名称<input id="name" maxlength="64" value="${esc(saved?.name||titleDefault)}"></label>
 <label>项目编号<input id="id" maxlength="24" value="${fillId}"></label>
 <p>${saved?'沿用编号会追加新版本，更换编号可另存新装配。':''}保存当前第 ${at+1} 帧（${fmt(sol.frames[at].theta)}°）和全量设计参数。</p>
 <label>修改说明<input id="note" maxlength="240" value="保存闭环机构"></label>
 <div class="notice">自动新建 ${pending.length} 个零件，并将其保存在本机零件库。已建零件即使装配失败也会保留。${spatial?'自动生成简化杆体和滑块，两端预留铰接空间，未生成球铰、轴承和导轨。':'各杆分层布置，厚 4 mm，孔径 6 mm，不含销轴。'}保存时检查干涉并记录结果。</div>
 <div class="row">${btn('close','取消')+btn('commit','生成并保存','primary')}</div>`)
}
async function commit(){
 const id=$('#id').value.trim(),name=$('#name').value.trim(),note=$('#note').value.trim()
 if(!/^[a-z][a-z0-9_-]{0,23}$/.test(id)||/^(con|prn|aux|nul|com\d|lpt\d)$/.test(id)||!name)throw Error('请填写名称，编号限 1–24 个小写字母、数字、下划线或短横线，以字母开头')
 const base=saved?.id===id?saved.revision:undefined
 const prior=(await api('asm_list')).projects.find(x=>x.id===id)
 if(base!==prior?.revision)throw Error('该编号已存在或版本变化，请更换编号或重新打开')
 const prefix='ln'+Date.now().toString(36)+'-'
 params.bindings??={}
 for(const [i,m] of sol.members.entries()){
  if(matches(m)&&tied(m).part)continue
  wait('生成实体 · '+m.key+'　'+(i+1)+' / '+sol.members.length)
  const item=await api('studio_commit',{id:prefix+i,name:roles[m.role]+' · '+fmt(m.span)+' mm',features:m.features,note:'机构 '+id+' / '+m.key})
  params.bindings[m.key]={part:item.id,revision:item.revision,span:m.span,z:tied(m)?.z??m.z}
  dirty=true;report=null;staticPanel();status()
 }
 wait('重建装配、计算干涉并回读 STEP…')
 const result=await api('asm_linkage_commit',{id,name,base,note,params:{...params,pose:at}})
 reopen(result)
 notify('已保存 '+result.id+' · '+result.revision+'，STEP 回读通过')
}
function reopen(r){
 if(!r.linkage||!!r.spatial!==spatial||!r.plan?.mechanism)throw Error('请选择闭环机构项目')
 openResult(r.params,r,r.plan.mechanism,r.report)
}
function boot(j){return solve(clone(examples[j]),null,false)}
function collisions(){
 if(!report)throw Error('请先检查干涉')
 const d=params.drive,n=report.frames.length
 modal('干涉检查 · 已绑定实体','<p>基于 OCCT 检查所列姿态的实体相交体积。间隔内的干涉仍可能遗漏。</p>'+[report,...report.frames].map((r,i)=>{
  let angle=i?d.start+(d.end-d.start)*(i-1)/(n-1):sol.frames[at].theta
  return line((i?'采样 '+i:'当前')+' · '+fmt(angle)+'°',r.collisions.length?r.collisions.map(h=>`<span class="bad">${esc(h.a)} / ${esc(h.b)} · ${fmt(h.volume_mm3,5)} mm³</span>`).join('<br>'):'未检出干涉')
 }).join(''))
}
function download(name,data,type){
 const url=URL.createObjectURL(new Blob([data],{type})),a=document.createElement('a')
 a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),30000)
}
function csv(){
 if(spatial)return download('spatial-trace.csv','\ufeff'+Space.trace(sol),'text/csv;charset=utf-8')
 const data=['frame,time_s,deg,node,x_mm,y_mm,vx,vy,ax,ay,angle_deg,error_mm,status,reversal']
 sol.frames.forEach((f,i)=>sol.labels.forEach((k,j)=>data.push([i,f.time,f.theta,k,...(f.xy?.[j]??['','']),...(f.v?.[j]??['','']),...(f.acc?.[j]??['','']),f.angle,f.error,f.status,Number(f.reversals?.includes(j)||false)].join(','))))
 download('trace.csv','\ufeff'+data.join('\r\n'),'text/csv;charset=utf-8')
}
const action={
 left(){document.body.classList.toggle('noleft')},right(){document.body.classList.toggle('noright')},
 close(){dialog.close()},trails(){trails=!trails;draw();$('[data-op=trails]').classList.toggle('on',trails)},
 next(){stop();fresh();seek(at+1)},prev(){stop();fresh();seek(at-1)},play,
 issues(){fresh();modal('需关注的离散位置','<p>传动角低于 5° 标记为近奇异。奇异姿态不提供导数，瞬时换向只在采样命中时记入。未采样的位置可能另有死点。</p>'+sol.frames.map((f,i)=>f.status=='ok'&&!f.reversals.length?'':`<button class="outline choice" data-goto="${i}"><b>${fmt(f.theta)}°</b><span>${f.reversals?.length?'换向 · ':''}${reportNames[f.status]}</span></button>`).join(''))},
 new(){modal('新建机构',Object.entries(spatial?{rssr:'偏轴双球铰摇杆',rssp:'空间曲柄滑块',compound:'空间复合双闭环'}:{four:'曲柄摇杆 · 四杆',six:'双闭环 · 六杆',slider:'曲柄滑块'}).map(([k,v])=>`<button class="outline choice" data-example="${k}"><b>${v}</b><span>${spatial?({rssr:'RSSR · 球面与圆相交',rssp:'RSSP · 球面与导轨相交',compound:'摇杆驱动第二级滑块'})[k]:k==='four'?'连杆上的示踪点':k==='six'?'两组圆交点约束':'直线导轨与换向点'}</span></button>`).join(''))},
 open(){return run('读取机构列表…',async()=>{
  let items=(await api('asm_list')).projects.filter(v=>v.linkage&&!!v.spatial===spatial)
  modal('打开机构',items.length?items.map(v=>`<button class="outline choice" data-open="${v.id}"><b>${esc(v.name)}</b><span>${v.id} / ${v.revision}</span></button>`).join(''):'<p>尚无已保存的闭环机构。</p>')
 })},
 history(){if(!saved)throw Error('请先保存机构')
  modal('版本历史 · '+saved.id,saved.history.map(v=>`<button class="outline choice" data-rev="${v.revision}"><b>${v.revision} · ${esc(v.note)}</b><span>${esc(v.time)} · 加载为草稿</span></button>`).join('')+'<p>历史参数将载入当前编号的草稿。保存时会新增版本。</p>')},
 json(){
  const p=collect()
  modal('设计 JSON',`<p>编辑 params 对象。${spatial?'stages 允许 1–6 节。from 为 0 表示连接曲柄，1 表示第一个输出，依此类推。rocker 为摇杆，slider 为滑块。':'节点依次引用已有点，rr 表示双圆闭合，slider 表示直线导轨，marker 表示连杆上的示踪点。'}更改拓扑时请清理不适用的 bindings 项。</p><textarea spellcheck="false" id="code">${esc(JSON.stringify(p,null,2))}</textarea>
  <div class="row">${btn('close','取消')+btn('parse','应用并求解','primary')}</div>`)
 },
 parse(){const p=JSON.parse($('#code').value);return run('检查拓扑…',()=>solve(p))},
 solve(){return run('计算闭环轨迹…',()=>solve(collect()))},
 bind(){return run('读取零件库…',bindings)},accept:applyBindings,save:saveDialog,
 check(){requirePossible()
  if(sol.members.some(m=>!matches(m)||!tied(m).part))throw Error('请绑定全部零件，或通过「保存机构」自动生成并检查')
  return run('检查实体干涉…',async()=>{const r=await api('asm_linkage_preview',{params:{...params,pose:at}});report=r.report;staticPanel();seek(at,false);collisions()})
 },
 commit(){return run('检查保存条件…',commit)},collisions,
 export(){
  fresh()
  const files={'project.zip':'整套工程 ZIP','assembly.step':'装配 STEP','spec.json':'设计参数','report.json':'干涉报告','motion.csv':'姿态矩阵 CSV','bom.csv':'物料清单'}
  modal('导出结果',`<div class="sectionhead">当前草稿</div><div class="row">${btn('csv','节点轨迹 CSV')+btn('params','机构参数 JSON')}</div>`+
   (saved?`<p>下列文件来自 ${saved.id} / ${saved.revision}。未保存的修改与播放位置不在其中。</p><div class="filelist">${Object.entries(files).map(([f,title])=>`<a class="btn" href="/assembly-file/${saved.id}/${saved.revision}/${f}" download>${title}</a>`).join('')}</div><div class="row">${btn('verify','复核 STEP')}</div>`:'<p>保存机构后可导出 STEP、BOM、干涉报告和完整工程。</p>'))
 },
 csv,params(){download('linkage.json',JSON.stringify({...params,pose:at},null,2),'application/json')},
 verify(){return run('回读 STEP…',async()=>{const r=await api('asm_verify',{id:saved.id,revision:saved.revision});dialog.close();notify('回读一致 · '+r.step.solids+' 个实体')})}
}
document.addEventListener('click',async e=>{
 const a=e.target.closest('a')
 if(a&&!a.hasAttribute('download')){if(busy||!canLeave())e.preventDefault();else redirect=true;return}
 if(busy)return
 const b=e.target.closest('button,[data-point]');if(!b)return
 const {op,example,open,rev,point,goto}=b.dataset
 try{
  if(op&&action[op])await action[op]()
  else if(example&&canLeave())await run('载入示例…',()=>boot(example))
  else if(open&&canLeave())await run('读取保存版本…',async()=>reopen(await api('asm_inspect',{id:open})))
  else if(rev&&canLeave())await run('载入历史参数…',async()=>solve((await api('asm_inspect',{id:saved.id,revision:rev})).params))
  else if(point!=null){$('#observe').value=point;graph();seek(at,false)}
  else if(goto!=null){dialog.close();seek(+goto)}
 }catch(err){notify(err.message,true)}
})
$('#position').oninput=e=>{stop();seek(+e.target.value)}
$('#observe').onchange=()=>{graph();seek(at,false)}
$('#metric').onchange=graph
$('#rate').onchange=()=>{if(anim){stop();play()}}
$('#plot').onclick=e=>{
 if(!sol||stale)return
 stop()
 const r=$('#plot').getBoundingClientRect()
 seek(Math.round(((e.clientX-r.left)/r.width*250-10)/230*(sol.frames.length-1)))
}
new ResizeObserver(draw).observe($('#diagram'))
run('准备闭环求解器…',async()=>{const d=await api('asm_describe');examples=(spatial?d.spatial:d.linkage).examples;await boot(spatial?'compound':'six')})

