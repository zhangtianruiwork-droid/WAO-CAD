// Project cached facets without requiring WebGL or an installed CAD viewer.
export function preview(canvas, mesh) {
 const context=canvas.getContext('2d')
 const triangles=mesh.triangles||[],points=triangles.flat()
 if(!triangles.length)return
 let yaw=-.58,pitch=.87,zoom=1,last=null,frame=0
 const mid=[0,1,2].map(k=>{
   let lo=Infinity,hi=-Infinity
   for(let i=k;i<points.length;i+=3){lo=Math.min(lo,points[i]);hi=Math.max(hi,points[i])}
   return (lo+hi)*.5
 })
 let radius=0
 for(let i=0;i<points.length;i+=3)radius=Math.max(radius,Math.hypot(...mid.map((m,k)=>points[i+k]-m)))
 const draw=()=>{
  frame=0
  const d=Math.max(1,Math.min(last?1:2,2300/Math.max(canvas.clientWidth,1))),w=canvas.width=canvas.clientWidth*d,h=canvas.height=canvas.clientHeight*d
  if(!w||!h)return
  const s=.43*Math.min(w,h)/Math.max(radius,1e-7)*zoom
  const a=Math.cos(yaw),b=Math.sin(yaw),c=Math.cos(pitch),f=Math.sin(pitch)
  const project=(x,y,z)=>{
    x-=mid[0];y-=mid[1];z-=mid[2]
    const v=b*x+a*y
    return [w*.5+s*(a*x-b*y),h*.5-s*(v*c+f*z),c*z-f*v]
  }
  // Orthographic software Z-buffer, also works on WebView2 without a GPU.
  const pixels=context.createImageData(w,h),depth=new Float32Array(w*h).fill(-Infinity)
  for(const t of triangles){
    const pt=[0,3,6].map(i=>project(...t.slice(i,i+3)))
    const [p,q,r]=pt
    const u=q.map((x,i)=>x-p[i]),v=r.map((x,i)=>x-p[i])
    const n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]
    // Screen xy in device pixels, depth in model units.
    n[0]*=s;n[1]*=s
    const den=n[2]
    if(Math.abs(den)<1e-8)continue
    const inv=1/den
    const l=Math.abs((-.3*n[0]+.48*n[1]+.823*n[2])/(Math.hypot(...n)||1))
    const x0=Math.max(0,Math.floor(Math.min(p[0],q[0],r[0]))),x1=Math.min(w-1,Math.ceil(Math.max(p[0],q[0],r[0])))
    const y0=Math.max(0,Math.floor(Math.min(p[1],q[1],r[1]))),y1=Math.min(h-1,Math.ceil(Math.max(p[1],q[1],r[1])))
    const red=66+115*l,green=91+111*l,blue=118+103*l
    for(let y=y0;y<=y1;y++){
     const dy=y+.5-p[1]
     let a=((x0+.5-p[0])*v[1]-dy*v[0])*inv,b=(dy*u[0]-(x0+.5-p[0])*u[1])*inv
     for(let x=x0;x<=x1;x++,a+=v[1]*inv,b-=u[1]*inv){
      if(a<-.0000001||b<-.0000001||a+b>1.0000001)continue
      const at=y*w+x,z=p[2]+a*u[2]+b*v[2]
      if(z<=depth[at])continue
      depth[at]=z
      const i=4*at
      pixels.data[i]=red;pixels.data[i+1]=green;pixels.data[i+2]=blue;pixels.data[i+3]=255
     }
    }
  }
  context.putImageData(pixels,0,0)
 }
 const schedule=()=>{if(!frame)frame=requestAnimationFrame(draw)}
 canvas.onpointerdown=ev=>{canvas.setPointerCapture(ev.pointerId);last=ev}
 canvas.onlostpointercapture=()=>{last=null;schedule()}
 canvas.onpointermove=ev=>{if(last){yaw+=(ev.clientX-last.clientX)/115; pitch+=(ev.clientY-last.clientY)/115;last=ev;schedule()}}
 canvas.onwheel=ev=>{ev.preventDefault();zoom=Math.max(.16,Math.min(15,zoom*Math.exp(-.001*ev.deltaY)));schedule()}
 canvas.ondblclick=()=>{zoom=1;yaw=-.58;pitch=.87;schedule()}
 draw()
 const observer=new ResizeObserver(schedule);observer.observe(canvas)
 return ()=>{observer.disconnect();cancelAnimationFrame(frame)}
}