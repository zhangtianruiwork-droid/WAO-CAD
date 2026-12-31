// Isolated native workbench contract test. There is no browser, network, COM or actual document.
// Run: node tools/test_native_ui.mjs    (Node 20+, no dependencies)
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import {File} from 'node:buffer'
import assert from 'node:assert/strict'
const text = n=>readFileSync(new URL('../web/native.'+n,import.meta.url),'utf8')
const html=text('html'),js=text('js')
assert.match(html,/<script[^>]*src="native\.js"/)
assert.match(html,/href="native\.css"/)
const decode=s=>String(s).replace(/&#(\d+);/g,(_,n)=>String.fromCharCode(+n)).replaceAll('&amp;','&')
const attrs=s=>Object.fromEntries(Array.from(s.matchAll(/([\w-]+)(?:="([^"]*)")?/g),m=>[m[1],decode(m[2]??'')]))
const store=new Map(),listeners={},classes=new Set()
function discard(el){
 for(const child of el.children){
  discard(child)
  if(child.id) store.delete(child.id)
 }
 el.children=[]
}
class Element{
 constructor(tag,a={}){
  this.tag=tag;this.id=a.id;this.children=[];this.dataset={};this.hidden='hidden' in a
  this.open=false;this._value=a.value||'';this.files=[];this.className=a.class||'';this.textContent=''
  if(this.id){assert(!store.has(this.id),'duplicate id '+this.id);store.set(this.id,this)}
 }
 set innerHTML(s){discard(this);this._html=s;parse(s,this)}
 get innerHTML(){return this._html||''}
 get value(){return this.tag==='select'?(this.children.find(o=>o._value===this._value)||this.children[0])?._value??'':this._value}
 set value(v){this._value=String(v);if(this.id==='files'&&!v)this.files=[]}
 get valueAsNumber(){return this.value===''?NaN:Number(this.value)}
 get selectedIndex(){return this.children.findIndex(o=>o._value===this.value)}
 showModal(){this.open=true}
 close(){this.open=false}
}
function parse(s,root){
 const stack=[root]
 for(const m of s.matchAll(/<(\/?)(\w+)([^>]*?)>/g)){
  const [,close,tag,tail]=m
  if(close){assert.equal(stack.pop()?.tag,tag,'unbalanced tag '+tag);continue}
  const obj=new Element(tag,attrs(tail));stack.at(-1).children.push(obj)
  if(!['hr','img','br','meta','link','input'].includes(tag))stack.push(obj)
 }
 assert.equal(stack.length,1)
}
parse(html,new Element('root'))
const get=id=>store.get(id)??null
const required=id=>{const x=get(id);assert(x,'missing selector #'+id);return x}
const document={getElementById:get,body:{classList:{add:k=>classes.add(k),remove:k=>classes.delete(k)}}}
const window={addEventListener:(k,fn)=>listeners[k]=fn},location={href:''}
const records=new Map(),uploads=[],edits=[],audits=[],opens=[],calls=[],conversions=[]
let failUpload=false,failCommit=false
function fresh({id,file}){
 const r={id,file,ok:true,features:['基准面','拉伸 <测试>'],properties:{'批次':'A&B <img onerror="x">'},
  dimensions:[],revisionNumber:'34.0.0',hashes:{[file]:'fixture'},revision:'N0001',active:'默认',exchange:'WAO.step'}
 if(file.endsWith('.SLDPRT'))Object.assign(r,{volume_mm3:38400,box_mm:[0,0,0,80,40,12],configurations:['默认','第二配置'],
  dimensions:[{name:'只读',unit:'mm',value:80,editable:false},{name:'D1@拉伸',value:12,unit:'mm',editable:true},{name:'D2@草图',value:16,unit:'deg',editable:true}]})
 if(file.endsWith('.SLDASM'))Object.assign(r,{configurations:['默认','展开'],components:[
  {name:'外部-1',part:'外部.SLDPRT',state:1,local:false},{name:'副本-1',part:'副本.SLDPRT',state:1,local:true}]})
 if(file.endsWith('.SLDDRW'))Object.assign(r,{sheets:['图纸1','图纸2'],scale:[1,1],active:'图纸1',views:[{name:'正视图',model:'底板.SLDPRT'}],exchange:'WAO.pdf'})
 return r
}
const history=id=>records.get(id).map(r=>r.revision)
const inspect=(id,revision)=>({...structuredClone(revision?records.get(id).find(r=>r.revision===revision):records.get(id).at(-1)),history:history(id)})
const json=o=>({json:async()=>o,ok:o.ok})
async function fetch(path,opts){
 calls.push(path)
 assert.equal(opts.method,'POST');assert.equal(opts.headers['X-WAO'],'workbench')
 if(path==='/native-upload'){
  assert.equal(opts.headers['Content-Type'],'application/octet-stream')
  assert(opts.body instanceof File);assert.equal(decodeURIComponent(opts.headers['X-File']),opts.body.name)
  if(failUpload)return json({ok:false,message:'模拟拒绝无效文件'})
  uploads.push([opts.headers['X-Project'],opts.body.name]);return json({ok:true})
 }
 assert.equal(opts.headers['Content-Type'],'application/json')
 const arg=JSON.parse(opts.body),{id,revision}=arg
 if(path==='/api/native_list') return json({ok:true,projects:[...records.keys()].map(key=>inspect(key))})
 if(path==='/native-open'){
  opens.push(arg);assert(uploads.some(([p,f])=>p===id&&f===arg.file))
  records.set(id,[fresh(arg)]);return json(inspect(id))
 }
 if(path==='/api/native_inspect')return json(inspect(id,revision))
 if(path==='/api/native_commit'){
  if(failCommit)return json({ok:false,message:'原生版本冲突'})
  const r=structuredClone(records.get(id).at(-1))
  assert.equal(arg.base,r.revision)
  const edit=arg.edit
  if(edit.type==='dimension')r.dimensions.find(x=>x.name===edit.name).value=edit.value
  if(edit.type==='suppression')r.components.find(x=>x.name===edit.name).state=edit.value==='suppress'?0:1
  if(edit.type==='property')r.properties[edit.name]=edit.value
  if(edit.type==='activate')r.active=edit.name
  if(edit.type==='scale')r.scale=[edit.numerator,edit.denominator]
  edits.push(edit);Object.assign(r,{edit,verified:true,revision:'N'+String(history(id).length+1).padStart(4,'0')})
  records.get(id).push(r);return json(inspect(id))
 }
 if(path==='/api/native_verify'){audits.push(arg);return json({ok:true,hashes:true})}
 if(path==='/native-exchange'){conversions.push(arg);return json({ok:true,id:arg.target})}
 throw Error('unexpected endpoint '+path)
}
async function idle(){
 for(let i=0;i<100&&window.waoUnsaved();i++)await new Promise(resolve=>setImmediate(resolve))
 assert(!window.waoUnsaved()&&!classes.has('busy'),'workbench stayed busy')
}
async function click(id,ev={}){
 await required(id).onclick(ev);await idle()
 const f=get('open').open?get('warn'):get('status')
 if(f.className==='bad')throw Error(id+': '+f.textContent)
}
async function delegate(id,dataset){
 const ev={target:{closest:sel=>{assert.equal(sel,'button');return {dataset}}}}
 await click(id,ev)
}
function choose(id,v){
 const node=required(id);node.value=v
 assert.equal(node.value,v,'unavailable option '+id+' = '+v)
 node.onchange?.()
}
const options=id=>required(id).children.map(node=>node.value)
function selectFiles(names){
 required('files').files=names.map(n=>new File([new Uint8Array(2048)],n))
 get('files').onchange()
 assert.deepEqual(options('mainfile'),names)
}
async function open(id,names,main){
 required('new').onclick()
 assert.equal(get('files').files.length,0,'previous selection persisted')
 assert.equal(get('mainfile').value,'')
 assert.notEqual(get('warn').className,'bad','stale warning persisted')
 required('project').value=id;selectFiles(names);choose('mainfile',main)
 const before=uploads.length,p=get('create').onclick()
 assert(window.waoUnsaved())
 let guard=false;listeners.beforeunload({preventDefault(){guard=true}});assert(guard)
 await get('create').onclick() // a second click must not start another request
 await p;await idle()
 assert(!get('open').open,get('warn').textContent);assert(!get('doc').hidden&&get('welcome').hidden)
 assert.deepEqual(uploads.slice(before),names.map(n=>[id,n]))
 assert.equal(opens.at(-1).file,main)
 assert.deepEqual(opens.at(-1).files,names,'open must use exactly the current file selection')
 assert(!get('doc').innerHTML.includes('<img onerror='))
 assert(!get('doc').innerHTML.includes('<测试>'))
}
function downloads(id,rev,exchange){
 const html=get('editor').innerHTML
 const links=[...html.matchAll(/<a [^>]*download[^>]*href="([^"]+)"[^>]*>/g)].map(m=>m[1].split('?')[0])
 assert.deepEqual(links,['package.zip',exchange,'summary.json'].map(f=>'/native/'+id+'/'+rev+'/'+f))
}
async function edit(type,values,expected){
 choose('op',type)
 for(const [id,value] of Object.entries(values))choose(id,value)
 await click('commit')
 assert.deepEqual(edits.at(-1),{type,...expected})
 assert(get('doc').innerHTML.includes('已重建并重读'))
}
runInNewContext(js,{document,window,location,fetch,File,encodeURIComponent,console})
await idle()
assert.match(get('projects').innerHTML,/尚无/)
required('select').onclick();await get('create').onclick()
assert(get('open').open&&get('warn').className==='bad'&&!uploads.length)
get('project').value='bad';selectFiles(['无效.SLDPRT']);failUpload=true;await get('create').onclick();failUpload=false
assert(!opens.length&&get('open').open&&get('warn').textContent.includes('模拟拒绝'))
get('cancel').onclick()
const plate='底板 + 甲 & 乙.SLDPRT'
await open('plate',[plate],plate)
assert.deepEqual(options('op'),['dimension','property','activate'])
assert.deepEqual(options('name'),['D1@拉伸','D2@草图'])
assert.equal(required('unit').textContent,'mm');assert.equal(required('value').value,'12')
choose('name','D2@草图');assert.equal(get('unit').textContent,'deg')
failCommit=true;await get('commit').onclick();failCommit=false
assert.equal(history('plate').length,1);assert(get('status').textContent.includes('冲突'))
await edit('dimension',{name:'D1@拉伸',value:'18'},{name:'D1@拉伸',value:18})
downloads('plate','N0002','WAO.step')
await edit('property',{name:'项目编号',value:'测试 001'},{name:'项目编号',value:'测试 001'})
await edit('activate',{name:'第二配置'},{name:'第二配置'})
await delegate('versions',{rev:'N0001'})
assert(!get('commit')&&!get('op'));downloads('plate','N0001','WAO.step')
await click('verify');assert.deepEqual(audits.at(-1),{id:'plate',revision:'N0001'})
await delegate('versions',{rev:'N0004'})
required('target').value='part-42';await click('convert')
assert.deepEqual(conversions[0],{id:'plate',revision:'N0004',target:'part-42'})
assert.equal(location.href,'/studio.html?id=part-42')
await open('pair',[plate,'装配.SLDASM'],'装配.SLDASM')
assert(!get('convert'));assert.deepEqual(options('name'),['副本-1'])
await edit('suppression',{value:'suppress'},{name:'副本-1',value:'suppress'})
await edit('suppression',{value:'resolve'},{name:'副本-1',value:'resolve'})
downloads('pair','N0003','WAO.step')
await open('sheet',['工程图.SLDDRW',plate],'工程图.SLDDRW')
assert(!get('convert'));assert.deepEqual(options('op'),['scale','property','activate'])
await edit('scale',{n:'1',d:'2'},{numerator:1,denominator:2})
downloads('sheet','N0002','WAO.pdf')
await edit('activate',{name:'图纸2'},{name:'图纸2'})
await delegate('projects',{project:'plate'});await click('reload')
assert(get('convert'));assert.equal(options('op')[0],'dimension')
assert.equal(opens.length,3)
console.log('PASS native.js simulated DOM and in-memory API: uploads, validation, history, downloads, verification, conversion, configuration and sheet switches, dimensions, properties, suppression and drawing scale.',calls.length,'mock requests')


// Exercise the independent mode controls and the exact payload reaching each tool.
async function nativeFixture(id,file,fields){
  records.set(id,[{id,file,engine:'rust',ok:true,dimensions:[],records:[],sketches:[],references:[],diagnostics:[],loss_count:0,hashes:{[file]:'h'},revision:'N0001',...fields}])
  await delegate('projects',{project:id})
}
await nativeFixture('v7row','Row.SLDPRT',{dimensions:[{name:'D1@Base',unit:'mm',value:12,editable:true}],hashes:{'Row.SLDPRT':'r','RowDeep.SLDPRT':'d'}})
choose('op','dimension');choose('variant','RowDeep.SLDPRT');get('nativeValue').value=16;await click('commit')
assert.deepEqual(edits.at(-1),{type:'dimension',name:'D1@Base',value:16,variant:'RowDeep.SLDPRT'})
choose('op','dimension');choose('variant','@N0001');get('nativeValue').value=11;await click('commit')
assert.deepEqual(edits.at(-1),{type:'dimension',name:'D1@Base',value:11,variantRevision:'N0001'})
await nativeFixture('v7drawing','Plate.SLDDRW',{sheets:['A'],drawing_dimensions:[{view:'Top',name:'RD1@Top',editable:true,nominal_mm:12,lower_mm:-0.13,upper_mm:0.27}],drawing_links:[{model:'Plate.SLDPRT',driver_name:'D1@Base',view:'Top',driver_mm:12,sheet:'A'}],drawing_linked_editable:true,drawing_refreshable:true,hashes:{'Plate.SLDDRW':'h','views.svg':'svg','views.dxf':'dxf'}})
assert(get('editor').innerHTML.includes('views.dxf?download'))
choose('op','drawingTolerance');get('lower').value=-.29;get('upper').value=.31;await click('commit')
assert.deepEqual(edits.at(-1),{type:'drawingTolerance',name:'RD1@Top',lower_mm:-.29,upper_mm:.31})
choose('op','drawingDriver');get('nativeValue').value=17;await click('commit')
assert.deepEqual(edits.at(-1),{type:'drawingRefresh',model:'Plate.SLDPRT',partEdit:{type:'dimension',name:'D1@Base',value:17}})
choose('op','drawingRefresh');await click('commit');assert.deepEqual(edits.at(-1),{type:'drawingRefresh'})
await nativeFixture('v7assembly','Assembly.SLDASM',{components:[],translation:'Slide',translation_axes:{Slide:{x:['Slide'],y:[],z:[]}},assembly_solver:{dof:2,rank:4,residual_mm:0}})
choose('op','translate')
assert(get('shiftY').disabled&&get('shiftZ').disabled&&!get('shiftX').disabled)
get('shiftX').value=24;await click('commit')
assert.deepEqual(edits.at(-1),{type:'translate',name:'Slide',value:[24,0,0]})
console.log('PASS WAO 7 independent native UI payloads')
