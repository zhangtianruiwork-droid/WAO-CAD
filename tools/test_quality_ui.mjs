// Reproducible quality.js contract test. Synthetic records, in-memory DOM only.
// Node 20+. No browser, files from users, local services, NC output or network calls.
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
const read=ext=>readFileSync(new URL('../web/quality.'+ext,import.meta.url),'utf8')
const html=read('html'),js=read('js')
assert.match(html,/<script [^>]*src="quality\.js"/)
assert.match(html,/href="quality\.css"/)
const decode=s=>s.replace(/&#(\d+);/g,(_,n)=>String.fromCharCode(+n)).replaceAll('&amp;','&')
const attrs=s=>Object.fromEntries(Array.from(s.matchAll(/([\w-]+)(?:="([^"]*)")?/g),m=>[m[1],decode(m[2]??'')]))
const set=()=>{const list=new Set();list.toggle=(k,v=!list.has(k))=>v?list.add(k):list.delete(k);list.remove=k=>list.delete(k);return list}
function dom(){
 const store=new Map()
 class Element {
  constructor(tag,a={}){
   this.tag=tag;this.attrs=a;this.id=a.id;this.children=[];this.style={};this.classList=set()
   this.dataset=Object.fromEntries(Object.entries(a).filter(([k])=>k.startsWith('data-')).map(([k,v])=>[k.slice(5),v]))
   this.hidden='hidden' in a;this.disabled='disabled' in a;this._value=a.value??'';this.textContent=''
   if(this.id){assert(!store.has(this.id),'duplicate id '+this.id);store.set(this.id,this)}
  }
  append(child){child.parent=this;this.children.push(child)}
  remove(){
   this.children.slice().forEach(c=>c.remove())
   if(this.parent)this.parent.children=this.parent.children.filter(x=>x!==this)
   if(this.id)store.delete(this.id)
  }
  set innerHTML(s){this.children.slice().forEach(c=>c.remove());if(this.tag==='select')this._value='';this._html=s;parse(s,this)}
  get innerHTML(){return this._html||''}
  get value(){return this.tag==='select'?(this.children.find(c=>c._value===this._value)||this.children.find(c=>'selected' in c.attrs)||this.children[0])?._value??'':this._value}
  set value(v){this._value=String(v)}
  querySelectorAll(s){
   const pred=o=>s.startsWith('.')?o.className===s.slice(1):s.slice(1,-1) in o.attrs
   return this.children.flatMap(c=>[...(pred(c)?[c]:[]),...c.querySelectorAll(s)])
  }
  focus(){this.focused=true}
  scrollIntoView(){this.scrolled=true}
  getBoundingClientRect(){return {left:5,top:10,width:840,height:594}}
 }
 function parse(s,root){
  const stack=[root]
  for (const m of s.matchAll(/<(\/?)(\w+)([^>]*?)>/g)){
   const [,close,tag,tail]=m
   if(close){
    const popped=stack.pop();assert.equal(popped?.tag,tag,'unbalanced '+tag)
    if(tag==='textarea')popped.value=decode(s.slice(popped.start,m.index))
    continue
   }
   const obj=new Element(tag,attrs(tail));stack.at(-1).append(obj)
   obj.start=m.index+m[0].length
   if(!['br','img','hr','input','link','meta'].includes(tag))stack.push(obj)
  }
  assert.equal(stack.length,1)
 }
 const root=new Element('root')
 parse(html,root)
 const document={getElementById:k=>store.get(k)??null,querySelectorAll:s=>root.querySelectorAll(s),
   body:{classList:set()},createElement:tag=>new Element(tag)}
 const get=id=>{const node=document.getElementById(id);assert(node,'missing #'+id);return node}
 return {get,document}
}
const info={ok:true,kinds:{flatness:'平面度',position:'位置度',straightness:'直线度'},rules:{help:'mock'},
 example:{standard:'ISO',datums:[{id:'A',feature:'基准 A'},{id:'B',feature:'基准 B'}],
 frames:[{feature:'底面 <测试>',kind:'flatness',tol:.04},{feature:'孔轴',kind:'position',tol:.1,refs:['A','B'],modifier:'MMC',size:{type:'hole',min:10,max:10.2},basic:[40,20]}]},
 machine:{speed:[3600,3600,1800],acceleration:[600,600,350],flute:40,shank:6},
 post:{controller:'linuxcnc',tool:{number:1,diameter:6,stickout:50,holder:25},rpm:6000,maxrpm:12000,maxfeed:3000,limits:[-300,-250,-120,300,250,120],offset:[0,0,0],clamp:1,boxes:[]}}
const date=Date.UTC(2026,10,2)
const a={id:'part1',revision:'P0001'},b={id:'part1',revision:'P0002'}
let count=0
const jobs=new Map()
const create=(mode,key,summary,files=[],options={})=>{
 const job='J'+String(++count).padStart(16,'0')
 const r={...key,mode,options,ok:true,summary,job,files,time_ms:date+count}
 jobs.set(job,r);return r
}
const drawing=create('drawing',a,{scale:'1:2',projection:'third-angle'})
const drawing2=create('drawing',a,{scale:'1:4',projection:'third-angle'})
const cam=create('cam',a,{points:180,diameter_mm:8})
const cam2=create('cam',a,{points:200,diameter_mm:12})
const calls=[],failed=new Set(),location={search:''}
const respond=v=>({ok:true,json:async()=>structuredClone(v)})
const fail=message=>respond({ok:false,message})
const projects=[{id:'part2',name:'第二件'},{id:'part1',name:'底板 <span> & 1'}]
let noProjects=false,noProgram=false
async function fetch(url,opts){
 if(url.startsWith('/study/')){
  assert.match(url,/^\/study\/part[12]\/P000[12]\/J\d{16}\/program\.nc(?:\?.+)?$/)
  calls.push(['read-preview',url]);return {ok:!noProgram,text:async()=>'<INERT PREVIEW>'}
 }
 assert.equal(opts.method,'POST');assert.equal(opts.headers['X-WAO'],'workbench')
 const args=JSON.parse(opts.body),op=url.slice('/api/'.length)
 const {id,revision,options,job}=args
 calls.push([op,args])
 if(op==='quality_describe')return respond(info)
 if(op==='studio_list')return respond({ok:true,projects:noProjects?[]:projects})
 if(op==='studio_inspect')return respond({ok:true,id,revision:revision||'P0002',history:['P0002','P0001'].map(revision=>({revision,note:'测试'}))})
 const source=k=>jobs.get(k)
 const same=r=>r.id===id&&r.revision===revision
 if(op==='eng_runs')return respond({ok:true,runs:[...jobs.values()].filter(same).reverse()})
 if(op==='eng_inspect'||op==='eng_verify'){
  assert(same(source(job)),op+' mismatched scope')
  if(op==='eng_verify')return failed.has(job)?fail('校验失败'):respond({ok:true})
  assert.deepEqual(calls.at(-2),['eng_verify',args],'unverified read')
  return respond(source(job))
 }
 if(op==='eng_drawing')return respond(create('drawing',{id,revision},drawing.summary))
 if(op==='eng_cam')return respond(create('cam',{id,revision},cam.summary))
 if(op==='eng_post'){
  assert(same(source(options.cam))&&source(options.cam).mode==='cam')
  return respond(create('post',{id,revision},{controller:options.controller,rpm:options.rpm,moves:4,lines:9,first:[0,0,0],warnings:['synthetic preview']},['program.nc','post.json','study.zip'],options))
 }
 if(op==='eng_gdt'){
  assert(same(source(options.drawing))&&source(options.drawing).mode==='drawing')
  const rows=options.frames.map(f=>({...f,label:f.kind,allowed:f.tol,status:f.measured===undefined?'PENDING':'SYNTHETIC'}))
  return respond(create('gdt',{id,revision},{count:rows.length,pass:0,fail:0,pending:1,review:1,warnings:[],rows},['tolerance.svg','inspection.csv','controls.json','study.zip'],options))
 }
 throw Error('unexpected call '+op)
}
async function boot(search){
 let approve=true
 const {get,document}=dom()
 const guard={},window={addEventListener:(k,f)=>guard[k]=f}
 location.search=search
 runInNewContext(js,{document,window,location,fetch,URLSearchParams,structuredClone,confirm:()=>approve})
 const idle=async(err='')=>{
  for(let n=0;n<100&&document.body.classList.has('busy');n++)await new Promise(r=>setImmediate(r))
  assert(!document.body.classList.has('busy'),'workbench stayed busy')
  if(err){assert.equal(get('status').className,'bad');assert(get('status').textContent.includes(err),get('status').textContent)}
  else assert.notEqual(get('status').className,'bad',get('status').textContent)
 }
 const click=async (id,err='',ev={})=>{
  const node=get(id);assert(!node.disabled,'unexpected disabled #'+id)
  await node.onclick(ev);await idle(err)
 }
 const value=(id,val)=>{get(id).value=String(val);assert.equal(get(id).value,String(val))}
 const change=async(id,val)=>{get(id).onfocus?.();value(id,val);get(id).onchange();await idle()}
 await idle()
 return {get,window,guard,document,idle,click,value,change,approve:v=>approve=v}
}
const url=(key,params={})=>'?'+new URLSearchParams({...key,...params})
noProjects=true
const blank=await boot('')
assert(!blank.get('blank').hidden&&blank.get('design').hidden&&blank.get('make').disabled)
noProjects=false
const empty=await boot(url(b))
assert(empty.get('run').disabled&&empty.get('form').innerHTML.includes('先准备来源'))
await empty.click('make')
assert(!empty.get('run').disabled&&empty.get('rev').value==='P0002')
const ui=await boot(url(a,{mode:'gdt',src:drawing.job}))
const {get,document,click,idle,value,change}=ui
assert.equal(get('part').value,'part1')
assert.equal(get('rev').value,'P0001')
assert(!get('part').innerHTML.includes('<span>'))
const srcSupported=js.includes("qp.get('src')")||js.includes('qp.get("src")')
assert.equal(get('src').value,drawing.job)
assert(get('form').innerHTML.includes('/'+drawing.job+'/drawing.svg'))
assert.equal(get('k1').value,'position');assert.equal(get('m1').value,'MMC')
assert.equal(get('f0').value,'底面 <测试>')
await click('append');assert(get('f2').focused)
await document.querySelectorAll('[data-drop]')[2].onclick();await idle()
assert(!document.getElementById('f2'))
document.querySelectorAll('[data-anchor]')[1].onclick()
get('paper').onclick({clientX:425,clientY:307})
assert.equal(get('a1').value,'210.00,148.50')
assert.equal(get('paper').querySelectorAll('.mark').length,1)
assert(ui.window.waoUnsaved())
let prevented=false
ui.guard.beforeunload({preventDefault(){prevented=true}})
assert(prevented)
ui.approve(false);await change('part','part2');assert.equal(get('part').value,'part1')
await click('post');assert(get('form').innerHTML.includes('受控要素'))
ui.approve(true)
const raw=get('datums').value;value('datums','[')
const prior=calls.length;await click('run','JSON');assert.equal(calls.length,prior)
value('datums',raw);value('standard','ASME');value('r1','a，b');value('x0','.03')
await click('run')
const gdt=[...jobs.values()].at(-1)
assert.equal(gdt.mode,'gdt')
assert.equal(gdt.options.drawing,drawing.job)
assert.equal(gdt.options.standard,'ASME');assert.equal(gdt.options.frames[0].measured,.03)
assert(!('measured' in gdt.options.frames[1]))
assert.deepEqual(gdt.options.frames[1].size,info.example.frames[1].size)
assert.deepEqual(gdt.options.frames[1].refs,['A','B']);assert.deepEqual(gdt.options.frames[1].anchor,[210,148.5])
assert.equal(get('result').hidden,false);assert(get('result').innerHTML.includes('PENDING'))
assert(!get('result').innerHTML.includes('<测试>'));assert(!ui.window.waoUnsaved())
const files=r=>r.files.forEach(f=>assert(get('links').innerHTML.includes('/study/'+r.id+'/'+r.revision+'/'+r.job+'/'+f+'?download')))
files(gdt);await click('check')
failed.add(gdt.job);await click('check','校验失败');failed.clear();await click('check')
await click('edit');assert(!get('form').hidden&&get('result').hidden)
await click('view');assert(!get('result').hidden&&get('form').hidden)
await click('post')
assert.equal(get('dia').value,'12')
await change('src',cam.job);assert.equal(get('dia').value,'8')
value('controller','grbl');value('boxes','not json')
await click('run','JSON')
value('boxes','[]');value('offset','1 2')
await click('run','偏置')
for(const v of ['1,2,','1,,2,3',',0,0']){value('offset',v);await click('run','偏置')}
value('offset','1，2，3')
value('rpm','');await click('run','缺少参数')
value('rpm','2800');await click('run')
const post=[...jobs.values()].at(-1)
assert.equal(post.mode,'post');assert.equal(post.options.cam,cam.job)
assert.deepEqual(post.options.offset,[1,2,3]);assert.equal(post.options.controller,'grbl')
assert.equal(post.options.rpm,2800);assert.equal(post.options.tool.diameter,8)
assert(get('result').innerHTML.includes('INERT PREVIEW'));assert(!get('result').innerHTML.includes('<INERT PREVIEW>'))
files(post)
await click('check')
noProgram=true;await click('runs','无法读取',{target:{dataset:{job:post.job}}});noProgram=false
await click('runs','',{target:{dataset:{job:post.job}}})
assert.equal(get('src').value,cam.job)
await change('rev','P0002');assert(get('run').disabled)
await click('make');assert(!get('run').disabled)
const opened=await boot(url(a,{job:gdt.job,mode:'gdt'}))
assert(!opened.get('result').hidden);assert.equal(opened.get('src').value,drawing.job)
assert.equal((await boot(url(a,{mode:'post',src:cam.job}))).get('src').value,cam.job)
const fresh=create('drawing',{id:'part2',revision:'P0002'},drawing.summary)
await opened.change('part','part2')
assert.equal(opened.get('src').value,fresh.job)
await click('gdt')
await change('part','part2')
assert.equal(get('src').value,fresh.job)
console.log('PASS quality.js simulated DOM. Empty cases, scoped source/part/revision, anchors, pending data, dirty guard, invalid JSON and numbers, controller settings, archive links, verification and history. Calls:',calls.length,'src parameter:',srcSupported?'tested':'not present')

