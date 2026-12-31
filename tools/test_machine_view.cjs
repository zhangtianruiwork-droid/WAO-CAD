// Test the actual browser-side kinematics and material removal functions against
// the independent Rust replay.json. No DOM, WebGL, controller or network.
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),assert=require('node:assert/strict')
const data=JSON.parse(fs.readFileSync(process.argv[2],'utf8'))
const js=fs.readFileSync(path.join(__dirname,'..','web','machine.js'),'utf8')
const body=js.slice(js.indexOf('function sample('),js.indexOf('function viewport('))
const {sample,raster}=vm.runInNewContext(body+'\n;({sample,raster})',{clamp:(x,a,b)=>Math.max(a,Math.min(b,x))})
const trace=data.trace,grid=raster(data),end=data.summary.seconds
const near=(a,b,tol=1e-6)=>assert(Math.abs(a-b)<tol,JSON.stringify({a,b}))
for(const fraction of [0,.5,.7,1,.2,.4,.1,1]){
 const t=end*fraction,frame=sample(trace,t)
 const v=grid.update(frame,t)
 assert(Number.isFinite(v)&&v>=0)
 if(fraction===1){
   near(v,data.summary.estimated_removed_mm3,.0001)
   assert.equal(grid.values.length,data.final_heights.length)
   grid.values.forEach((z,j)=>near(z,data.final_heights[j]))
 }
}
for(let i=1;i<trace.length;i++){
 const row=trace[i],prev=trace[i-1]
 const mid=sample(trace,.5*(prev[11]+row[11]))
 const tip=sample(trace,row[11])
 assert.equal(mid.i,i)
 for(let j=2;j<=4;j++){
   near((row[j]+prev[j])*.5,mid.position[j-2])
   near(row[j],tip.position[j-2])
 }
 near(mid.v,row[12])
 near(tip.v,0)
}
console.log('PASS NC playback, reverse seeking, stock heights and midpoint kinematics',trace.length)

