// User-initiated model requests only. API keys live in the active dialog, never in browser storage.
const link=document.createElement('link')
link.rel='stylesheet';link.href='/assist.css';document.head.append(link)
const dialog=document.createElement('dialog')
dialog.id='assistant';document.body.append(dialog)
const $=s=>dialog.querySelector(s)
const el=(s,v)=>{$(s).textContent=v}
const call=async(op,obj)=>{
 const res=await fetch('/api/'+op,{method:'POST',headers:{'Content-Type':'application/json','X-WAO':'workbench','X-WAO-Language':document.documentElement?.lang||'zh'},body:JSON.stringify(obj)})
 const data=await res.json()
 if(!data.ok)throw Error(data.message||'请求失败')
 return data
}
const presets=[
 ['本机 · Ollama','chat','http://127.0.0.1:11434/v1/chat/completions','qwen3:8b'],
 ['本机 · LM Studio','chat','http://127.0.0.1:1234/v1/chat/completions','local-model'],
 ['OpenAI 兼容','chat','https://api.openai.com/v1/chat/completions',''],
 ['DeepSeek','chat','https://api.deepseek.com/chat/completions',''],
 ['Claude · Messages','anthropic','https://api.anthropic.com/v1/messages',''],
 ['Gemini · generateContent','gemini','https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent','']
]
const recipes={
 tray:['开口仪表壳',{w:100,d:64,h:24,t:3,bore:4}],
 hub:['阶梯轮毂',{w:100,h:24,t:8,bore:26,count:6}],
 gear:['直齿轮 · 布局样件',{module:2,count:22,h:12,bore:12}],
}
const labels={module:'模数',count:'数量',w:'外宽 / 外径',d:'深度',h:'总高',t:'厚度',bore:'孔径'}
const names=['槽轮与键槽','双列散热器','开口夹座']
export function setupStudioAI(read,apply){
 document.getElementById('studio-ai').onclick=()=>openAI('studio',read,apply,'library')
}
export function openAI(scope,read,apply,first='model') {
 const part=scope==='studio',eng=scope==='engineering'
 let generation=0,chosen
 dialog.innerHTML=`<div class="head">设计助手 <button id="ai-x" aria-label="关闭">✕</button></div>
 <div class="ai-tabs">${part?'<button data-tab="library">参数模板</button>':''}<button data-tab="model">连接模型</button><button data-tab="tools">MCP 与接口</button></div><div class="ai-body"></div>`
 const box=$('.ai-body')
 function show(tab) {
  generation++;chosen=null;box.oninput=null
  dialog.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('on',b.dataset.tab===tab))
  if(tab==='tools')return tools()
  if(tab==='library')return library()
  model()
 }
 dialog.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>show(b.dataset.tab))
 $('#ai-x').onclick=()=>dialog.close()
 dialog.onclose=()=>{generation++;dialog.innerHTML=''}
 const footer=()=>`<div id="ai-status" role="status"></div><pre id="ai-preview" hidden></pre><div class="ai-bottom"><button id="ai-generate" class="outline"></button><button class="primary" id="ai-use" disabled>${part?'替换草稿并预览':eng?'填入工程草稿':'填入参数草稿'}</button></div>`
 dialog.showModal();show(first)
 function hook(title,get) {
  const button=$('#ai-generate'),use=$('#ai-use'),status=$('#ai-status'),pre=$('#ai-preview')
  box.oninput=()=>{generation++;chosen=null;pre.hidden=true;status.textContent='';use.disabled=true;button.disabled=false;button.textContent=title}
  button.textContent=title
  button.onclick=async()=>{
   const current=++generation
   button.disabled=true;use.disabled=true;pre.hidden=true
   status.className='';status.textContent='生成设计草案中…'
   try{
    const spec=await get()
    if(current!==generation)return
    if(!part&&!eng&&!Object.keys(spec.changes).length)throw Error('模型没有给出参数更改')
    chosen=spec
    status.textContent=eng?'核对图纸设置与工艺建议，填入后仍须生成和审核。':part?(spec.note||'即将替换当前草稿，预览成功后可自行保存。'):'本地预检通过，请核对更改后再手动保存。'
    if(part&&spec.features.length>32)throw Error('特征超过 32 个，请精简设计')
    if(!part&&spec.checks?.warnings?.length)status.textContent='请复核风险项 · '+spec.checks.warnings.join(' / ')
    pre.hidden=false
    pre.textContent=eng?JSON.stringify({drawing:spec.drawing,process:spec.process},null,2):part?spec.name+'   /   '+spec.features.length+' 个特征\n'+spec.features.map((f,i)=>String(i+1).padStart(2,'0')+'  '+(f.name||f.shape||'')+'   '+f.op+(f.pattern?' × '+f.pattern.count:'')+(f.points?' · '+f.points.length+' 点':'')).join('\n'):Object.entries(spec.changes).map(([k,v])=>k+'   '+read().design[k]+' → '+v).join('\n')
    use.disabled=false
   }catch(e){if(current===generation){status.className='bad';status.textContent=e.message}}
   finally{if(current===generation)button.disabled=false}
  }
  use.onclick=async()=>{
   if(!chosen)return
   const current=generation
   button.disabled=use.disabled=true;status.textContent='正在检查草稿…'
   try{await apply(chosen);if(current===generation)dialog.close()}
   catch(e){status.className='bad';status.textContent=e.message;button.disabled=use.disabled=false}
  }
 }
 function library(){
  box.innerHTML=`<p>通过 Rattle 参数模板生成特征树，或载入已通过 STEP 回读的示例。长度单位为 mm。</p>
   <label>零件类型<select id="ai-kind">${Object.entries(recipes).map(([k,[name]])=>'<option value="'+k+'">'+name+'</option>').join('')}${names.map((n,i)=>'<option value="'+i+'">'+n+'</option>').join('')}</select></label>
   <div id="ai-fields" class="ai-grid"></div>${footer()}`
  const select=$('#ai-kind')
  select.onchange=()=>{
   const r=recipes[select.value]
   $('#ai-fields').innerHTML=r?Object.entries(r[1]).map(([k,v])=>`<label>${labels[k]}<input data-dim="${k}" type="number" step="any" value="${v}"></label>`).join(''):''
   if(box.oninput)box.oninput()
  }
  select.onchange()
  hook('生成特征树',async()=>{
   const kind=select.value
   if(!recipes[kind])return {...(await (await fetch('/samples.json',{headers:{'X-WAO':'workbench','X-WAO-Language':document.documentElement?.lang||'zh'}})).json())[Number(kind)],note:'从内置示例派生 · '+names[kind]}
   const data={kind}
   for(const i of box.querySelectorAll('[data-dim]')){if(!Number.isFinite(i.valueAsNumber))throw Error('请输入尺寸');data[i.dataset.dim]=i.valueAsNumber}
   const result=await call('studio_recipe',data)
   result.note+=' '+Object.entries(data).slice(1).map(([k,v])=>labels[k]+' '+v).join('，')
   return result
  })
 }
 function model(){
  box.innerHTML=`<p>选择已部署的模型，或填入兼容的完整接口地址。仅在点击生成时发送指令和设计参数，不上传图纸文件。</p>
  <div class="ai-grid"><label>服务类型<select id="ai-service">${presets.map(([n],i)=>'<option value="'+i+'">'+n+'</option>').join('')}</select></label><label>模型名称<input id="ai-model" autocomplete="off" placeholder="输入实际模型 ID"></label></div>
  <label>请求地址<input id="ai-url" autocomplete="off" spellcheck="false"></label>
  <label>API 密钥 · 仅本次窗口内使用<input type="password" autocomplete="new-password" id="ai-key" placeholder="本机无鉴权服务可留空"></label>
  <label>设计要求<textarea id="ai-prompt" maxlength="2400" rows="3" placeholder="${eng?'例如，生成三视图，标注外形公差 ±0.1 mm，列出加工和检验顺序':part?'例如，保留底座外形，把四个孔改成直径 8 mm':'例如，把孔数改成 10，底板厚度加 2 mm'}"></textarea></label>${footer()}`
  const service=$('#ai-service'),url=$('#ai-url'),key=$('#ai-key')
  service.onchange=()=>{const row=presets[+service.value];url.value=row[2];$('#ai-model').value=row[3];key.value=''}
  service.onchange()
  url.oninput=()=>{key.value=''}
  hook('生成草案',async()=>{
   const model=$('#ai-model').value.trim(),prompt=$('#ai-prompt').value.trim()
   if(!prompt||!model)throw Error('请填写模型名称与设计要求')
   const endpoint=new URL(url.value.trim().replace('{model}',encodeURIComponent(model)))
   const remote=!['127.0.0.1','localhost','[::1]'].includes(endpoint.hostname)
   if(remote&&(endpoint.protocol!=='https:'||!confirm('将当前指令、参数和特征定义发送到 '+endpoint.origin+'。外部服务需使用 HTTPS，可能产生费用。确认本次发送？')))throw Error('未发送外部请求')
   const content=part?{design:read()}:read()
   const result=await call('assist',{scope,...content,url:endpoint.href,model,key:key.value,protocol:presets[+service.value][1],prompt,allowRemote:remote})
   result.note='AI 草案 · '+model.replace(/[\r\n]/g,' ').slice(0,65)
   return result
  })
 }
 async function tools(){
  const current=generation
  box.innerHTML=`<p>让 AI 客户端直接调用本机程序。先选择权限，再将配置合并到支持 MCP stdio 的客户端。</p>
  <label>工具权限<select id="ai-access"><option value="--mcp-readonly">只读与预览 · 禁止修改设计</option><option value="--mcp">可保存新版本、恢复和记录测量</option></select></label>
  <pre id="ai-config"></pre><div class="ai-bottom"><button class="outline" id="ai-copy">复制 MCP 配置</button><a class="btn outline" download href="/openapi.json?download">下载 OpenAPI</a></div>
  <p>本机 HTTP 服务随窗口开启。第三方 AI 客户端可能向其模型传送工具输入与输出。</p><pre id="ai-local"></pre>
  <p>程序使用 Rust 主机和 Rattle 的 Rust 方言源码，Windows 由 rustc 兼容编译。几何内核为 Open CASCADE。</p>`
  const local=await(await fetch('/local.json')).json()
  if(current!==generation)return
  el('#ai-local',location.origin+'  ·  '+local.tools+' 个工具\n'+local.data)
  const refresh=()=>el('#ai-config',JSON.stringify({mcpServers:{wao:{command:local.command,args:[$('#ai-access').value]}}},null,2))
  $('#ai-access').onchange=refresh;refresh()
  $('#ai-copy').onclick=async e=>{
   try{await navigator.clipboard.writeText($('#ai-config').textContent);e.target.textContent='已复制'}
   catch{const r=document.createRange();r.selectNodeContents($('#ai-config'));getSelection().removeAllRanges();getSelection().addRange(r);e.target.textContent='请按 Ctrl+C'}
  }
 }
}
setInterval(()=>fetch('/ping').catch(()=>{}),60000)
