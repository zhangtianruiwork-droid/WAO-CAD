/** Node 22+, from the project directory. Simulated DOM and Canvas2D, real
 * THREE math/orbit controller, bridge, B-Rep writes and STEP readback. */
import fs from 'node:fs'
import path from 'node:path'
import os from 'node:os'
import cp from 'node:child_process'
import assert from 'node:assert/strict'
import * as Space from '../web/spatial.js'
import {icons} from '../web/vendor.js'
const home=fs.mkdtempSync(path.join(os.tmpdir(),'axis-space-ui-'))
const style={add(){},toggle(){}},listeners={addEventListener(){},removeEventListener(){}}
const ctx={beginPath(){},clearRect(){},moveTo(){},lineTo(){},stroke(){}}
const el=()=>({...listeners,getRootNode(){return document},getContext(kind){return kind==='2d'?ctx:null},
 style:{},value:'',dataset:{},classList:style,showModal(){this.open=true},close(){this.open=false},
 clientWidth:850,clientHeight:470,disabled:false,setAttribute(){},querySelectorAll(){return []}})
let elements={}
const innerWidth=1200
globalThis.document={...listeners,body:el(),querySelector:k=>elements[k]??=el(),querySelectorAll:()=>[]}
globalThis.window={...listeners}
globalThis.ResizeObserver=class{observe(){}}
const fetch=async (url,options)=>{
 const r=cp.spawnSync('runtime/python.exe',['-B','-X','utf8','engine/bridge.py'],{input:JSON.stringify([url.slice(5),JSON.parse(options.body)]),env:{...process.env,WAO_DATA:home},maxBuffer:8000000,encoding:'utf8'})
 if(r.status)throw Error(r.stderr)
 return {json:async()=>JSON.parse(r.stdout)}
}
const code=fs.readFileSync('web/linkage.js','utf8').replace(/^import .+$/gm,'').replace("run('准备闭环求解器","await run('准备闭环求解器")
try{
 for(const space of [true,false]){
  elements={}
  const html=fs.readFileSync(space?'web/spatial.html':'web/linkage.html','utf8')
  const ids=new Set([...html.matchAll(/\bid="([\w-]+)"/g)].map(m=>m[1]))
  for(const [,id] of code.matchAll(/\$\('#(\w+)'\)/g)){
   if(!['code','pin','z','tau','diagnosis','name','id','note','cursor'].includes(id))assert(ids.has(id),id)
  }
  document.body.dataset.space=String(space)
  document.querySelector('#metric').value=space?'torque':'s'
  await eval('(async()=>{'+code+String.raw`
assert(sol&&sol.summary.loops===2,$('#msg').textContent)
$('#observe').value=String(sol.labels.length-1)
for(const metric of spatial?['torque','power','x','y','z','s','a']:['x','y','s','a']){
 $('#metric').value=metric;graph();seek(35)
 assert($('#diagram').innerHTML.includes('data-point')&&!$('#diagram').innerHTML.includes('NaN'));assert($('#plot').innerHTML.length>1000)
}
if(spatial){
 assert($('#readout').innerHTML.includes('惯性力矩'))
 assert($('#tau').textContent)
 assert(Space.trace(sol).split('\n').length===181*6+1)
 for(const k of ['iso','xy','xz','yz'])scene.snap(k)
 assert(scene.objects.children.length>=14)
}
await action.bind()
sol.members.forEach((m,i)=>$('#z'+i).value=String(m.z??0))
action.accept()
await action.bind()
assert(!$('#body').innerHTML.includes('undefined'))
action.close()
action.save()
const id=spatial?'spatialui':'planarui'
$('#id').value=id;$('#name').value=id;$('#note').value='UI test'
await action.commit()
assert(saved?.revision==='A0001',$('#error').textContent||$('#msg').textContent)
assert(report.status=='clear_at_samples')
await action.check();assert($('#body').innerHTML.includes('未检出干涉'))
action.close();action.export();assert($('#body').innerHTML.includes(id+'/A0001/assembly.step'))
await action.verify();assert($('#msg').textContent.includes('回读一致'))
await action.open();assert($('#body').innerHTML.includes(id));assert(!$('#body').innerHTML.includes(spatial?'planarui':'spatialui'))
action.close()
if(spatial){
 await boot('rssp')
 const wrong=clone(params);wrong.stages[0].length=.1
 await solve(wrong);seek(1)
 assert($('#diagnosis').innerHTML.includes('不可达'));assert($('#diagram').innerHTML.includes('无有效解'))
 await boot('rssr')
}else{
 await boot('slider');$('#observe').value='3';seek(0);action.issues()
 assert($('#body').innerHTML.includes('换向'));assert($('#diagram').innerHTML.includes('<rect'))
}
console.log('PASS '+id+' DOM, numerical scene, save, OCCT check, verify, export, events')
clearTimeout(toasting)
})()`)
 }
}finally{
 fs.rmSync(home,{recursive:true,force:true})
}
