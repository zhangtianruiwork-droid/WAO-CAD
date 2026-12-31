 // Compiled only by fixture_parts7.py, inside SwBridge's isolated instance.
 static void StartSketch(IModelDoc2 m){
  m.ClearSelection2(true);
  for(var f=(IFeature)m.FirstFeature();f!=null;f=(IFeature)f.GetNextFeature()){
   if(f.GetTypeName2()=="RefPlane"){
    Require(f.Select2(false,0),"plane");
    m.SketchManager.InsertSketch(true);
    return;
   }
  }
  throw new Exception("XY plane missing");
 }
 static void Part(string tag,Dict data){
  var m=(IModelDoc2)sw.NewDocument(Template(1),0,0,0);
  Require(m!=null,"Part template");
  var s=m.SketchManager;
  var f=m.FeatureManager;
  StartSketch(m);
  if(tag=="Turn"||tag=="Tube"){
   s.CreateCenterLine(0,0,0,0,.05,0);
   s.CreateCornerRectangle(.005,0,0,.018,.03,0);
   s.InsertSketch(true);
   var turn=f.FeatureRevolve2(true,true,false,false,false,false,0,0,tag=="Turn"?Math.PI/2:Math.PI*2,0,false,false,0,0,0,0,0,true,true,true);
   Require(turn!=null,"revolve");
   turn.Name="Spindle";
  }else{
   if(tag=="Spline"||tag=="Wave"){
    s.AddToDB=true;
    Require(s.CreateSpline2(new double[]{-.04,.010,0,-.022,.026,0,.004,.008,0,.020,.020,0,.040,.010,0},false)!=null,"spline");
    s.CreateLine(.04,.01,0,.04,-.02,0);
    s.CreateLine(.04,-.02,0,-.04,-.02,0);
    s.CreateLine(-.04,-.02,0,-.04,.01,0);
    s.AddToDB=false;
   }else if(tag=="Oval")s.CreateEllipse(0,0,0,.04,0,0,0,.025,0);
   else s.CreateCenterRectangle(0,0,0,.04,.02,0);
   s.InsertSketch(true);
   var boss=f.FeatureExtrusion2(true,false,false,tag=="Mid"?6:0,0,.012,0,false,false,false,false,0,0,false,false,false,false,true,true,true,0,0,false);
   Require(boss!=null,"extrude");
   boss.Name="AxisBase";
   m.ClearSelection2(true);
   if(tag=="Round"||tag=="Bevel"){
    Require(m.Extension.SelectByID2("","EDGE",.04,.02,.006,false,0,null,0),"select edge");
    if(tag=="Round"){
     Require(f.FeatureFillet3(2,.003,0,0,0,0,0,null,null,null,null,null,null,null)!=null,"fillet");
    }else{
     Require(f.InsertFeatureChamfer(0,1,.003,Math.PI/4,0,0,0,0)!=null,"chamfer");
    }
   }
   if(tag=="Linked"){
    var eq=(IEquationMgr)m.GetEquationMgr();
    int index=eq.Add2(-1,"\"WallA\"=7mm",true);
    if(index<0 && eq.GetCount()==0)index=eq.Add3(-1,"\"WallA\"=7mm",true,2,null);
    Require(index>=0||eq.GetCount()>0,"global "+index);
    Require(eq.Add2(-1,"\"D1@AxisBase\"=\"WallA\" * 2",true)>=0||eq.GetCount()>1,"equation");
   }
   if(tag=="Wave"||tag=="Row"||tag=="Through"||tag=="Ring"||tag=="Link2"||tag=="Independent"||tag=="Constant"){
    StartSketch(m);
    s.CreateCircleByRadius(-.024,0,0,.003);
    s.InsertSketch(true);
    var cut=f.FeatureCut3(true,false,true,tag=="Through"?1:0,0,.014,0,false,false,false,false,0,0,false,false,false,false,false,true,true,false,false,false,0,0,false);
    Require(cut!=null,"seed hole");
    if(tag=="Independent"||tag=="Constant"){
     cut.Name="Seed";
     var eq=(IEquationMgr)m.GetEquationMgr();
     if(tag=="Independent"){
      int g=eq.Add2(-1,"\"PocketA\"=3mm",true);
      if(g<0 && eq.GetCount()==0)g=eq.Add3(-1,"\"PocketA\"=3mm",true,2,null);
      Require(g>=0||eq.GetCount()>0,"global "+g);
     }
     string expr=tag=="Independent"?"\"PocketA\" * 2":"3mm + 3mm";
     int initial=eq.GetCount();
     int eid=eq.Add2(-1,"\"D1@Seed\"="+expr,true);
     Require(eid>=0||eq.GetCount()>initial,"equation "+eid);
    }
    if(tag=="Link2"){
     cut.Name="Seed";
     var eq=(IEquationMgr)m.GetEquationMgr();
     int index=eq.Add2(-1,"\"D1@Seed\" = \"D1@AxisBase\" / 2",true);
     Require(index>=0||eq.GetCount()>0,"equation "+index);
    }
    if(tag=="Ring"){
     m.ClearSelection2(true);
     Require(m.Extension.SelectByID2("","FACE",.04,0,.006,false,1,null,0),"direction");
     Require(cut.Select2(true,4),"seed");
     Require(f.FeatureCircularPattern4(6,2*Math.PI,false,"",true,true,false)!=null,"pattern");
    }
    if(tag=="Row"){
     m.ClearSelection2(true);
     Require(m.Extension.SelectByID2("","EDGE",0,-.02,.012,false,1,null,0),"direction");
     Require(cut.Select2(true,4),"seed");
     Require(f.FeatureLinearPattern3(3,.024,1,0,false,false,"","",true,false)!=null,"pattern");
    }
   }
  }
  Require(m.EditRebuild3(),"rebuild");
  string path=Dest(tag+".SLDPRT");
  SaveAs(m,path);
  var bodies=Values(((IPartDoc)m).GetBodies2(0,false));
  Require(bodies.Length==1,"single solid");
  var mass=(double[])((IBody2)bodies[0]).GetMassProperties(1);
  data[tag]=new {volume=mass[3]*1E9,area=mass[4]*1E6};
  if(tag!="Oval") {
   var d=(IDimension)m.Parameter("D1@AxisBase");
   Require(d.SetSystemValue3(.018,1,null)==0,"thickness");
   m.ForceRebuild3(false);
   SaveAs(m,Dest(tag+"Deep.SLDPRT"));
   var b=(IBody2)Values(((IPartDoc)m).GetBodies2(0,false))[0];
   var v=(double[])b.GetMassProperties(1);
   data[tag+"Deep"]=new{volume=v[3]*1E9,area=v[4]*1E6};
  }
 }
 static void Work(Dict req,Dict data){
  folder=Path.GetFullPath(Val(req,"folder"));
  Require(Directory.GetFileSystemEntries(folder).Length==0,"new folder required");
  sw.SetCurrentWorkingDirectory(folder);
  var tags=new[]{"Spline","Wave","Row","Oval"};
  foreach(string tag in tags){
   try{Part(tag,data);}catch(Exception ex){data[tag]=ex.Message;}
   finally{if(!sw.Visible)sw.CloseAllDocuments(true);}
  }
 }

