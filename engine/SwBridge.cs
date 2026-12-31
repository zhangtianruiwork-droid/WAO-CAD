// Tiny strongly-typed COM adapter. Build with /link against the installed SOLIDWORKS PIA.
// No documents are opened in the operator's session. All writes target the staged file.
using System;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Globalization;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;
using Dict=System.Collections.Generic.Dictionary<string,object>;
class SwBridge {
 static ISldWorks sw;
 static string folder, file;
 static int kind;
 static JavaScriptSerializer js=new JavaScriptSerializer {MaxJsonLength=8192000};
 static void Require(bool test,string msg){if(!test)throw new InvalidOperationException(msg);}
 static string Val(Dict d,string name,string def=""){return d.ContainsKey(name)?Convert.ToString(d[name],CultureInfo.InvariantCulture):def;}
 static string Dest(string name){Require(Path.GetFileName(name)==name && !name.Contains(":") && name.Length>0,"Invalid file name");return Path.Combine(folder,name);}
 static int Kind(string name){switch(Path.GetExtension(name).ToLowerInvariant()){case ".sldprt":return 1;case ".sldasm":return 2;case ".slddrw":return 3;default:throw new Exception("Unsupported file");}}
 static string Template(int i){
  string t=sw.GetUserPreferenceStringValue(7+i);
  if(!string.IsNullOrEmpty(t)&&File.Exists(t))return t;
  string root=Path.Combine(System.Environment.GetFolderPath(System.Environment.SpecialFolder.CommonApplicationData),"SOLIDWORKS","SOLIDWORKS "+(1992+int.Parse(sw.RevisionNumber().Split('.')[0])),"templates");
  return Directory.GetFiles(root,new[]{"","*.prtdot","*.asmdot","*.drwdot"}[i])[0];
 }
 static void SaveAs(IModelDoc2 m,string path){
  int e=0,w=0;m.ClearSelection2(true);
  Require(m.Extension.SaveAs(path,0,1,null,ref e,ref w)&&e==0&&File.Exists(path),"SaveAs "+Path.GetFileName(path)+" error "+e+" warning "+w);
 }
 static void Fixture(bool extended){
  if(extended)Require(Directory.GetFileSystemEntries(folder).Length==0,"Empty fixture directory required");
  var m=(IModelDoc2)sw.NewDocument(Template(1),0,0,0);
  Require(m!=null,"Part template");
  for(var f=(IFeature)m.FirstFeature();f!=null;f=(IFeature)f.GetNextFeature()){
   if(f.GetTypeName2()=="RefPlane"){Require(f.Select2(false,0),"plane");break;}
  }
  m.SketchManager.InsertSketch(true);
  m.SketchManager.CreateCenterRectangle(0,0,0,.04,.02,0);
  m.SketchManager.InsertSketch(true);
  var boss=m.FeatureManager.FeatureExtrusion2(true,false,false,0,0,.012,0,false,false,false,false,0,0,false,false,false,false,true,true,true,0,0,false);
  Require(boss!=null,"Extrusion");boss.Name="AxisBase";
  string p=Dest("Plate.SLDPRT");SaveAs(m,p);
  var a=(IModelDoc2)sw.NewDocument(Template(2),0,0,0);
  Require(a!=null,"Assembly template");
  var ad=(IAssemblyDoc)a;
  Require(ad.AddComponent5(p,0,"",false,"",0,0,0)!=null,"insert first");
  Require(ad.AddComponent5(p,0,"",false,"",.12,0,0)!=null,"insert second");
  if(extended){
   var third=(IComponent2)ad.AddComponent5(p,0,"",false,"",.20,.06,.03);
   var fourth=(IComponent2)ad.AddComponent5(p,0,"",false,"",.32,.04,.05);
   Require(third!=null&&fourth!=null,"extra components");
   SaveAs(a,Dest("Line.SLDASM"));
   Require(third.Select4(false,null,false)&&fourth.Select4(true,null,false),"select lock pair");
   int err=0;
   var mk=ad.AddMate5(16,0,false,0,0,0,0,0,0,0,0,false,false,0,out err);
   Require(mk!=null,"lock mate "+err);
   Require(a.EditRebuild3(),"mate rebuild");
   SaveAs(a,Dest("Lock.SLDASM"));
  }else SaveAs(a,Dest("Pair.SLDASM"));
  var dr=(IModelDoc2)sw.NewDocument(Template(3),0,0,0);
  Require(dr!=null,"Drawing template");
  var dd=(IDrawingDoc)dr;
  var v=dd.CreateDrawViewFromModelView3(p,"",.09,.1,0);
  if(v==null)v=dd.CreateDrawViewFromModelView3(p,"*Front",.09,.1,0);
  Require(v!=null,"drawing view");
  if(extended){
   string original=Sheet(dr).GetName();
   foreach(string title in new[]{"QA-sheet","QA-other"}){
    Require(dd.NewSheet3(title,12,13,1,1,true,"",.42,.297,""),"add sheet");
    Require(dd.CreateDrawViewFromModelView3(p,"",.14,.1,0)!=null,"another view");
   }
   Require(dd.ActivateSheet(original),"first sheet");
  }
  SaveAs(dr,Dest("Plate.SLDDRW"));
 }
 static object[] Values(object v){return v as object[]??new object[0];}
 static List<IDimension> Dims(IModelDoc2 m,List<string> names){
  var list=new List<IDimension>();var seen=new HashSet<string>();
  for(var f=(IFeature)m.FirstFeature();f!=null&&names.Count<3000;f=(IFeature)f.GetNextFeature()){
   names.Add(f.Name+" / "+f.GetTypeName2());
   if(kind==3)continue;
   IDisplayDimension x=(IDisplayDimension)f.GetFirstDisplayDimension();
   for(int j=0;x!=null&&j<300;j++){
    var d=(IDimension)x.GetDimension2(0);
    if(d!=null&&seen.Add(d.FullName))list.Add(d);
    x=(IDisplayDimension)f.GetNextDisplayDimension(x);
   }
  }
  return list;
 }
 static object DimInfo(IDimension d){
  int ty=d.GetType();double factor=ty==1?180/Math.PI:ty==0?1000:1;
  return new {name=d.FullName,unit=ty==1?"deg":ty==0?"mm":ty==2?"count":"?",value=d.SystemValue*factor,editable=ty>=0&&ty<=2&&!d.ReadOnly&&d.DrivenState!=1};
 }
 static IModelDoc2 Open(string config,Dict data){
  int e=0,w=0;
  var m=(IModelDoc2)sw.OpenDoc6(file,kind,1,config,ref e,ref w);
  Require(m!=null && e==0,"OpenDoc6 error "+e+" warning "+w);
  Require(string.Equals(m.GetPathName(),file,StringComparison.OrdinalIgnoreCase),"Unexpected document path");
  data["openWarnings"]=w;
  return m;
 }
 static string Active(IModelDoc2 m){return kind==3?Sheet(m).GetName():m.ConfigurationManager.ActiveConfiguration.Name;}
 static ISheet Sheet(IModelDoc2 m){return (ISheet)((IDrawingDoc)m).GetCurrentSheet();}
 static double[] Scale(IModelDoc2 m){var a=(double[])Sheet(m).GetProperties2();return new[]{a[2],a[3]};}
 static void Describe(IModelDoc2 m,Dict data){
  data["active"]=Active(m);
  var fs=new List<string>();var dims=new List<object>();
  foreach(var d in Dims(m,fs)) dims.Add(DimInfo(d));
  data["features"]=fs;data["dimensions"]=dims;
  var pm=m.Extension.CustomPropertyManager[""];var props=new Dict();
  foreach(string k in Values(pm.GetNames())){
   string value,res;bool was,linked;
   pm.Get6(k,false,out value,out res,out was,out linked);
   props[k]=value;
  }
  data["properties"]=props;
  if(kind==3){
   var dd=(IDrawingDoc)m;
   data["sheets"]=dd.GetSheetNames();data["scale"]=Scale(m);
   var views=new List<object>();
   for(var v=(IView)dd.GetFirstView();v!=null&&views.Count<512;v=(IView)v.GetNextView())views.Add(new {name=v.Name,model=Path.GetFileName(v.GetReferencedModelName())});
   data["views"]=views;
  }else{
   data["configurations"]=m.GetConfigurationNames();
   if(kind==1){
    var eq=(IEquationMgr)m.GetEquationMgr();
    var formulas=new List<string>();
    if(eq!=null)for(int i=0;i<eq.GetCount();++i)formulas.Add(eq.Equation[i]);
    data["equations"]=formulas;
    var b=(double[])((IPartDoc)m).GetPartBox(true);
    if(b!=null)data["box_mm"]=Array.ConvertAll(b,x=>x*1000);
    var mass=m.Extension.CreateMassProperty();
    if(mass!=null){mass.UseSystemUnits=true;data["volume_mm3"]=mass.Volume*1e9;}
   }else{
    var items=new List<object>();
    var box=(double[])((IAssemblyDoc)m).GetBox(0);
    if(box!=null)data["assembly_box_mm"]=Array.ConvertAll(box,x=>x*1000);
    foreach(IComponent2 c in Values(((IAssemblyDoc)m).GetComponents(true))){
     string s=c.GetPathName();
     var t=c.Transform2;
     double[] matrix=t==null?null:(double[])t.ArrayData;
     items.Add(new {name=c.Name2,matrix=matrix,part=Path.GetFileName(s),state=c.GetSuppression(),config=c.ReferencedConfiguration,local=string.Equals(Path.GetDirectoryName(s),folder,StringComparison.OrdinalIgnoreCase),fixedPosition=c.IsFixed(),mateCount=Values(c.GetMates()).Length});
    }
    data["components"]=items;
   }
  }
 }
 static void Edit(IModelDoc2 m,Dict op,bool verify){
  string action=Val(op,"type"),name=Val(op,"name"),value=Val(op,"value");
  if(action=="property"){
   var pm=m.Extension.CustomPropertyManager[""];
   if(!verify)Require(pm.Add3(name,30,value,2)==0,"Cannot write text property");
   else {string a,b;bool c,d;pm.Get6(name,false,out a,out b,out c,out d);Require(a==value,"Property readback mismatch");}
  }else if(action=="dimension"&&kind!=3){
   var dim=Dims(m,new List<string>()).Find(d=>d.FullName==name);
   Require(dim!=null && dim.GetType()>=0 && dim.GetType()<=2,"Unknown dimension");
   double num=double.Parse(value,CultureInfo.InvariantCulture);
   int ty=dim.GetType();double target=num/(ty==1?180/Math.PI:ty==0?1000:1);
   if(verify)Require(Math.Abs(dim.SystemValue-target)<1e-8,"Dimension readback mismatch");
   else {Require(!dim.ReadOnly&&dim.DrivenState!=1,"Driven or read-only dimension");int code=dim.SetSystemValue3(target,1,null);Require(code==0,"SetSystemValue3 error "+code);}
  }else if(action=="suppression"&&kind==2){
   var c=(IComponent2)((IAssemblyDoc)m).GetComponentByName(name);
   Require(c!=null,"Unknown assembly component");
   if(!verify)c.SetSuppression2(value=="suppress"?0:2);
   Require((c.GetSuppression()==0)==(value=="suppress"),"Suppression mismatch");
  }else if(action=="scale"&&kind==3){
   double n=Convert.ToDouble(op["numerator"]),d=Convert.ToDouble(op["denominator"]);
   if(!verify)Require(Sheet(m).SetScale(n,d,true,false),"SetScale failed");
   else {var s=Scale(m);Require(Math.Abs(s[0]/s[1]-n/d)<1e-8,"Sheet scale mismatch");}
  }else if(action=="activate"){
   if(!verify)Require(kind==3?((IDrawingDoc)m).ActivateSheet(name):m.ShowConfiguration2(name),"Switch configuration/sheet failed");
   Require(Active(m)==name,"Active configuration or sheet changed");
  }else throw new Exception("Operation does not apply to this document");
 }
 static double Met(object v){return Convert.ToDouble(v,CultureInfo.InvariantCulture)/1000;}
 static void Generate(Dict req){
  var m=(IModelDoc2)sw.NewDocument(Template(1),0,0,0);
  Require(m!=null,"Missing part template");
  IFeature plane=(IFeature)m.FirstFeature();
  while(plane!=null && plane.GetTypeName2()!="RefPlane")plane=(IFeature)plane.GetNextFeature();
  var sm=m.SketchManager;
  int i=0;
  foreach(Dict o in (System.Collections.IEnumerable)req["ops"]){
   ++i;m.ClearSelection2(true);
   Require(plane!=null&&plane.Select2(false,0),"Cannot select XY datum");
   sm.InsertSketch(true);sm.AddToDB=true;
   try{
    if(Val(o,"shape")=="cylinder")sm.CreateCircleByRadius(Met(o["x"]),Met(o["y"]),0,Met(o["diameter"])/2);
    else if(Val(o,"shape")=="rounded"){
     double x=Met(o["left"]),y=Met(o["bottom"]),a=Met(o["right"]),b=Met(o["top"]),r=Met(o["radius"]);
     sm.CreateLine(x+r,y,0,a-r,y,0);sm.CreateArc(a-r,y+r,0,a-r,y,0,a,y+r,0,1);
     sm.CreateLine(a,y+r,0,a,b-r,0);sm.CreateArc(a-r,b-r,0,a,b-r,0,a-r,b,0,1);
     sm.CreateLine(a-r,b,0,x+r,b,0);sm.CreateArc(x+r,b-r,0,x+r,b,0,x,b-r,0,1);
     sm.CreateLine(x,b-r,0,x,y+r,0);sm.CreateArc(x+r,y+r,0,x,y+r,0,x+r,y,0,1);
    }else{
     var p=js.ConvertToType<double[][]>(o["points"]);
     for(int j=0;j<p.Length;j++){var a=p[j];var b=p[(j+1)%p.Length];sm.CreateLine(a[0]/1000,a[1]/1000,0,b[0]/1000,b[1]/1000,0);}
    }
   }finally{sm.AddToDB=false;}
   sm.InsertSketch(true);
   double z=Met(o["z"]),h=Met(o["h"]);int start=z==0?0:3;
   bool cut=Val(o,"op")=="cut";
   var f=cut?
    m.FeatureManager.FeatureCut3(true,false,true,0,0,h,0,false,false,false,false,0,0,false,false,false,false,false,true,true,false,false,false,start,Math.Abs(z),z<0):
    m.FeatureManager.FeatureExtrusion2(true,false,false,0,0,h,0,false,false,false,false,0,0,false,false,false,false,true,true,true,start,Math.Abs(z),z<0);
   Require(f!=null,"Feature failed at index "+i);f.Name="WAO_"+i.ToString("D2")+(cut?"_Cut":"_Boss");
  }
  Require(m.EditRebuild3(),"Rebuild failed");
  Require(Values(((IPartDoc)m).GetBodies2(0,false)).Length==1,"Expected one solid");
  SaveAs(m,file);sw.CloseAllDocuments(true);
 }
 static void Work(Dict req,Dict data){
  folder=Path.GetFullPath(Val(req,"folder"));sw.SetCurrentWorkingDirectory(folder);
  if(Val(req,"action")=="fixture"||Val(req,"action")=="fixture6"){Fixture(Val(req,"action")=="fixture6");return;}
  file=Dest(Val(req,"file"));kind=Kind(file);
  if(Val(req,"action")=="build")Generate(req);
  var m=Open("",data);
  if(req.ContainsKey("edit")){
   var edit=(Dict)req["edit"];
   Edit(m,edit,false);
   Require(m.EditRebuild3(),"Rebuild failed");
   m.SetSaveFlag();int e=0,w=0;Require(m.Save3(1,ref e,ref w)&&e==0,"Save3 error "+e);
   data["saveWarnings"]=w;sw.CloseAllDocuments(true);
   m=Open("",data);Edit(m,edit,true);data["verified"]=true;
  }
  if(Val(req,"action")=="audit"){
   var initial=new Dict();
   Describe(m,initial);
   data["initial"]=initial;
   Require(m.ForceRebuild3(false),"ForceRebuild3 failed");
   data["fullRebuild"]=true;
   if(kind==3){
    string original=Active(m);
    var dd=(IDrawingDoc)m;var all=new List<object>();
    foreach(string title in Values(dd.GetSheetNames())){
     Require(dd.ActivateSheet(title),"switch sheet for audit");
     var refs=new List<object>();
     var first=(IView)dd.GetFirstView();
     if(first!=null)for(var v=(IView)first.GetNextView();v!=null&&refs.Count<512;v=(IView)v.GetNextView()){
       var model=v.GetReferencedModelName();
       refs.Add(new {name=v.Name,model=Path.GetFileName(model),scale=v.ScaleDecimal,position=v.Position});
     }
     all.Add(new {name=title,scale=Scale(m),views=refs});
    }
    Require(dd.ActivateSheet(original),"restore sheet after audit");
    data["sheetAudit"]=all;
   }
  }
  Describe(m,data);
  if(Val(req,"export")=="yes"){
   string p=Dest(kind==3?"WAO.pdf":"WAO.step");
   SaveAs(m,p);data["exchange"]=Path.GetFileName(p);
  }
 }
 static void MarshalRelease(){System.Runtime.InteropServices.Marshal.FinalReleaseComObject(sw);}
 [STAThread] static int Main(){
  Console.OutputEncoding=new UTF8Encoding(false);Console.InputEncoding=new UTF8Encoding(false);
  var data=new Dict();bool owned=false;
  try{
   var req=js.Deserialize<Dict>(Console.In.ReadToEnd());
   for(int i=0;i<20&&Process.GetProcessesByName("SLDWORKS").Length!=0;i++)System.Threading.Thread.Sleep(250);
   Require(Process.GetProcessesByName("SLDWORKS").Length==0,"SOLIDWORKS is already running. Close it before starting the isolated bridge.");
   Type t=Type.GetTypeFromProgID("SldWorks.Application");
   Require(t!=null,"SOLIDWORKS COM is not installed");
   sw=(ISldWorks)Activator.CreateInstance(t);
   Require(!sw.Visible&&sw.GetDocumentCount()==0,"Not an isolated SOLIDWORKS instance");
   owned=true;data["revisionNumber"]=sw.RevisionNumber();
   sw.CommandInProgress=true;Work(req,data);data["ok"]=true;
  } catch(Exception ex){data["ok"]=false;data["message"]=ex.Message+" ("+ex.HResult.ToString("X")+")";}
  finally{
   if(owned){
    try{sw.CommandInProgress=false;}catch{}
    try{if(!sw.Visible)sw.CloseAllDocuments(true);}catch{}
    try{if(!sw.Visible)sw.SetCurrentWorkingDirectory(Path.GetTempPath());}catch{}
    GC.Collect();GC.WaitForPendingFinalizers();
    try{if(!sw.Visible&&sw.GetDocumentCount()==0)sw.ExitApp();}catch{}
    try{MarshalRelease();}catch{}
   }
  }
  Console.WriteLine(js.Serialize(data));return 0;
 }
}

