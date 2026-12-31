// Included by fixture_nest7.py with the shared, isolated SwBridge COM lifecycle.
// Tests only. Do not use on operator documents.
static IComponent2 Insert(IAssemblyDoc a,string fname,double x,double y,double z){
 var c=(IComponent2)a.AddComponent5(Dest(fname),0,"",false,"",x,y,z);
 Require(c!=null,"Insert "+fname);return c;
}
static void Lock(IModelDoc2 m,IComponent2 first,IComponent2 second){
 var ad=(IAssemblyDoc)m;
 m.ClearSelection2(true);
 Require(first.Select4(false,null,false)&&second.Select4(true,null,false),"select lock pair");
 int err=0;
 var mk=ad.AddMate5(16,0,false,0,0,0,0,0,0,0,0,false,false,0,out err);
 Require(mk!=null,"lock mate "+err);
 Require(m.EditRebuild3(),"mate rebuild");
}
static IModelDoc2 Asm(){
 var a=(IModelDoc2)sw.NewDocument(Template(2),0,0,0); Require(a!=null,"assembly template");return a;
}
static void BuildNest(Dict data){
 var chain=Asm();var ch=(IAssemblyDoc)chain;
 var anchor=Insert(ch,"Plate.SLDPRT",0,0,0);
 var c1=Insert(ch,"Plate.SLDPRT",.1,0,0);
 var c2=Insert(ch,"Plate.SLDPRT",.22,0,.02);
 var c3=Insert(ch,"Plate.SLDPRT",.34,.01,.04);
 var c4=Insert(ch,"Plate.SLDPRT",.46,.03,.08);
 Lock(chain,c1,c2);Lock(chain,c2,c3);
 SaveAs(chain,Dest("Chain.SLDASM"));
 var block=Asm();var b=(IAssemblyDoc)block;
 var b1=Insert(b,"Plate.SLDPRT",0,0,0);
 var b2=Insert(b,"Plate.SLDPRT",.13,.02,.02);
 Lock(block,b1,b2);
 SaveAs(block,Dest("Block.SLDASM"));
 var unit=Asm();var a=(IAssemblyDoc)unit;
 Insert(a,"Plate.SLDPRT",0,0,0);
 var u1=Insert(a,"Block.SLDASM",.22,.09,.1);
 var u2=Insert(a,"Block.SLDASM",.54,.06,.16);
 var u3=Insert(a,"Plate.SLDPRT",.82,.1,.12);
 SaveAs(unit,Dest("Unit.SLDASM"));
 var tray=Asm();var t=(IAssemblyDoc)tray;
 Insert(t,"Plate.SLDPRT",0,0,0);
 var t1=Insert(t,"Unit.SLDASM",.75,.2,.1);
 var t2=Insert(t,"Unit.SLDASM",1.84,.24,.17);
 var t3=Insert(t,"Block.SLDASM",2.55,.20,.11);
 SaveAs(tray,Dest("Tray.SLDASM"));
 var nest=Asm();var n=(IAssemblyDoc)nest;
 Insert(n,"Block.SLDASM",0,0,0);
 var n1=Insert(n,"Unit.SLDASM",.75,.2,.1);
 var n2=Insert(n,"Block.SLDASM",1.54,.24,.17);
 var n3=Insert(n,"Block.SLDASM",1.85,.23,.15);
 Lock(nest,n1,n2);Lock(nest,n2,n3);
 SaveAs(nest,Dest("Nest.SLDASM"));
}
static IFeature PlaneOf(IComponent2 c,int index){
 int i=0;
 for(var f=(IFeature)c.FirstFeature();f!=null;f=(IFeature)f.GetNextFeature()){
   if(f.GetTypeName2()=="RefPlane"&&i++==index)return f;
 }
 throw new Exception("plane "+index+" missing from "+c.Name2);
}
static void JoinPlanes(IModelDoc2 m,IComponent2 first,IComponent2 second,int index,int kind,double value){
 var f=PlaneOf(first,index);var s=PlaneOf(second,index);
 m.ClearSelection2(true);
 Require(f.Select2(false,1)&&s.Select2(true,1),"select pair "+index);
 int err=0;
 var mk=((IAssemblyDoc)m).AddMate5(kind,0,false,value,value,value,0,0,0,0,0,false,false,0,out err);
 Require(mk!=null,"plane mate "+kind+" index "+index+" error "+err);
 Require(m.EditRebuild3(),"plane rebuild");
}
static void BuildCoupled(){
 var row=Asm();var ad=(IAssemblyDoc)row;
 var c1=Insert(ad,"Plate.SLDPRT",0,0,0);
 var c2=Insert(ad,"Plate.SLDPRT",.13,.02,.03);
 var c3=Insert(ad,"Plate.SLDPRT",.31,.04,.05);
 JoinPlanes(row,c1,c2,0,0,0);
 JoinPlanes(row,c2,c3,2,5,.18);
 SaveAs(row,Dest("Coupled.SLDASM"));
}
static void BuildPlanes(){
 var row=Asm();var ad=(IAssemblyDoc)row;
 var c1=Insert(ad,"Plate.SLDPRT",0,0,0);
 var c2=Insert(ad,"Plate.SLDPRT",.13,.02,.03);
 var c3=Insert(ad,"Plate.SLDPRT",.31,.04,.05);
 JoinPlanes(row,c1,c2,0,0,0);
 SaveAs(row,Dest("Flush.SLDASM"));
 JoinPlanes(row,c2,c3,0,5,.06);
 SaveAs(row,Dest("Spacing.SLDASM"));
 JoinPlanes(row,c1,c2,1,0,0);
 JoinPlanes(row,c2,c3,1,0,0);
 SaveAs(row,Dest("Slide.SLDASM"));
}
static object[] Values(object v){return v as object[]??new object[0];}
static object Audit(IModelDoc2 a){
 var items=new List<object>();
 var model=(IAssemblyDoc)a;
 var box=(double[])model.GetBox(0);
 foreach(IComponent2 c in Values(model.GetComponents(false))){
   var m=c.Transform2;
   var folder1=Path.GetDirectoryName(c.GetPathName());
   items.Add(new{name=c.Name2,part=Path.GetFileName(c.GetPathName()),local=string.Equals(folder1,folder,StringComparison.OrdinalIgnoreCase),config=c.ReferencedConfiguration,pose=m==null?null:m.ArrayData,mates=Values(c.GetMates()).Length,fixedPosition=c.IsFixed(),state=c.GetSuppression()});
 }
 return new {components=items,bounds=box};
}
static void Work(Dict req,Dict data){
 folder=Path.GetFullPath(Val(req,"folder"));
 sw.SetCurrentWorkingDirectory(folder);
 if(Val(req,"action")=="create"||Val(req,"action")=="planes"||Val(req,"action")=="coupled"){
   Require(Directory.GetFileSystemEntries(folder).Length==0,"New directory required");
   MakePlate();if(Val(req,"action")=="planes")BuildPlanes();else if(Val(req,"action")=="coupled")BuildCoupled();else BuildNest(data);
 }
 sw.CloseAllDocuments(true);
 foreach(var name in Val(req,"files").Split(',')){
    string f=Dest(name);int e=0,w=0;Require(File.Exists(f)&&Kind(name)==2,"missing assembly");
    var model=(IModelDoc2)sw.OpenDoc6(f,2,3,"",ref e,ref w);
    Require(model!=null&&e==0,"OpenDoc6 failed "+name+" "+e);
    var before=Audit(model);
    bool rebuilt=model.ForceRebuild3(false);
    var after=Audit(model);
    data[name]=new{before,after,rebuilt,warnings=w};
    sw.CloseAllDocuments(true);
 }
}
