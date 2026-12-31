
 static List<object> MeasureViews(IModelDoc2 dr){
  var dd=(IDrawingDoc)dr;var views=new List<object>();
  for(var v=(IView)((IView)dd.GetFirstView()).GetNextView();v!=null;v=(IView)v.GetNextView()){
   var dims=new List<object>();
   for(var d=(IDisplayDimension)v.GetFirstDisplayDimension5();d!=null;d=(IDisplayDimension)d.GetNext5()){
    var dim=(IDimension)d.GetDimension2(0);
    var t=(IDimensionTolerance)dim.Tolerance;
    double lo,hi;t.GetMinValue2(out lo);t.GetMaxValue2(out hi);
    dims.Add(new {name=dim.FullName,nominal=dim.SystemValue,type=t.Type,lo=lo,hi=hi,pos=((IAnnotation)d.GetAnnotation()).GetPosition()});
   }
   views.Add(new {name=v.Name,model=Path.GetFileName(v.GetReferencedModelName()),orientation=v.GetOrientationName(),outline=v.GetOutline(),transform=v.ModelToViewTransform.ArrayData,dims=dims});
  }
  return views;
 }
 static IDimension AddMeasure(IModelDoc2 dr,IView v,bool vertical,Dict data){
  object[] verts=(object[])v.GetVisibleEntities2(v.RootDrawingComponent.Component,2);
  Require(verts!=null,"no vertices");
  var pts=new List<object>();data[vertical?"v":"h"]=pts;
  double[] tr=(double[])v.ModelToViewTransform.ArrayData;
  object a=null,b=null;double umin=1e9,umax=-1e9;
  foreach(object obj in verts){
    var p=(double[])((IVertex)obj).GetPoint();
    double x=p[0]*tr[0]+p[1]*tr[3]+p[2]*tr[6],y=p[0]*tr[1]+p[1]*tr[4]+p[2]*tr[7];
    pts.Add(new {p=p,x=x,y=y});
    double u=vertical?y:x;
    if(u<umin){umin=u;a=obj;} if(u>umax){umax=u;b=obj;}
  }
  dr.ClearSelection2(true);
  Require(v.SelectEntity(a,false)&&v.SelectEntity(b,true),"select vertices");
  var box=(double[])v.GetOutline();
  var dd=(IDisplayDimension)(vertical?dr.AddVerticalDimension2(box[2]+.012,(box[1]+box[3])/2,0):dr.AddHorizontalDimension2((box[0]+box[2])/2,box[1]-.012,0));
  Require(dd!=null,"create dimension");
  dr.ClearSelection2(true);
  return (IDimension)dd.GetDimension2(0);
 }
 static void Work(Dict req,Dict data){
  folder=Path.GetFullPath(Val(req,"folder"));sw.SetCurrentWorkingDirectory(folder);
  string source=Val(req,"file");
  if(source.Length!=0){
   kind=1;file=Dest("Plate.SLDPRT");var part=Open("",data);
   data["loadedDepth"]=((IDimension)part.Parameter("D1@AxisBase")).SystemValue;
   kind=3;file=Dest(source);var doc=Open("",data);
   var first=(IView)((IView)((IDrawingDoc)doc).GetFirstView()).GetNextView();
   var actual=((IModelDoc2)first.ReferencedDocument).GetPathName();
   data["localModel"]=string.Equals(actual,Dest("Plate.SLDPRT"),StringComparison.OrdinalIgnoreCase);
   Require((bool)data["localModel"],"Resolved wrong part");
   data["before"]=MeasureViews(doc);
   data["rebuilt"]=doc.ForceRebuild3(false);
   data["after"]=MeasureViews(doc);return;
  }
  Require(Directory.GetFileSystemEntries(folder).Length==0,"Requires new folder");
  // fixture plate creation inserted here
  kind=3;
  var dr=(IModelDoc2)sw.NewDocument(Template(3),0,0,0);
  Require(dr!=null,"Drawing template");
  var dd=(IDrawingDoc)dr;
  string[] names=(string[])m.GetModelViewNames();data["names"]=names;
  var v=(IView)dd.CreateDrawViewFromModelView3(p,"*Front",.155,.160,0);
  if(v==null)v=(IView)dd.CreateDrawViewFromModelView3(p,names[1],.155,.160,0);
  Require(v!=null,"front");v.SetName2("FrontAxis");
  var t=(IView)dd.CreateDrawViewFromModelView3(p,"*Top",.155,.083,0);
  if(t==null)t=(IView)dd.CreateDrawViewFromModelView3(p,names[5],.155,.083,0);
  Require(t!=null,"top");t.SetName2("TopAxis");
  Sheet(dr).SetScale(1,1,true,true);v.UseSheetScale=1;t.UseSheetScale=1;
  dr.ForceRebuild3(false);
  data["plain"]=MeasureViews(dr);
  SaveAs(dr,Dest("Blank.SLDDRW"));
  var width=AddMeasure(dr,v,false,data);var thick=AddMeasure(dr,t,true,data);
  data["added"]=MeasureViews(dr);
  SaveAs(dr,Dest("Dims.SLDDRW"));
  var tol=(IDimensionTolerance)thick.Tolerance;tol.Type=2;
  Require(tol.SetValues(-.00013,.00027),"set tolerances");
  var wt=(IDimensionTolerance)width.Tolerance;wt.Type=4;wt.SetValues(-.00016,.00016);
  dr.ForceRebuild3(false);
  var real=Dest("Gauge.SLDDRW");SaveAs(dr,real);File.Copy(real,Dest("Plate.SLDDRW"));data["base"]=MeasureViews(dr);
  tol.SetValues(-.00029,.00031);dr.ForceRebuild3(false);
  SaveAs(dr,real);File.Copy(real,Dest("Other.SLDDRW"));data["other"]=MeasureViews(dr);
  tol.SetValues(-.00013,.00027);
  var depth=(IDimension)m.Parameter("D1@AxisBase");
  Require(depth!=null,"no depth");depth.SystemValue=.017;
  m.ForceRebuild3(false);dr.ForceRebuild3(false);
  SaveAs(dr,real);File.Copy(real,Dest("Deep.SLDDRW"));data["deep"]=MeasureViews(dr);
  depth.SystemValue=.022;
  m.ForceRebuild3(false);dr.ForceRebuild3(false);
  SaveAs(dr,real);File.Copy(real,Dest("High.SLDDRW"));data["high"]=MeasureViews(dr);
 }
