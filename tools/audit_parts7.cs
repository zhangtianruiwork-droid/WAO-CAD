
 static Dict Inspect7(IModelDoc2 m){
    var d=new Dict();Describe(m,d);
    var b=(IBody2)Values(((IPartDoc)m).GetBodies2(0,false))[0];
    d["faceCount"]=b.GetFaceCount();
    var volumes=new List<double>();
    var statuses=new List<int>();
    for(int level=0;level<3;level++){
      int status=0;
      double[] props=(double[])m.Extension.GetMassProperties2(level,out status,false);
      volumes.Add(props==null?-1:props[3]*1e9);statuses.Add(status);
    }
    d["precisionVolumes"]=volumes;d["massStatus"]=statuses;
    return d;
 }
 static void Work(Dict req,Dict data){
    folder=Path.GetFullPath(Val(req,"folder"));
    sw.SetCurrentWorkingDirectory(folder);kind=1;
    foreach(string path in Directory.GetFiles(folder,"*.SLDPRT")){
       var row=new Dict();
       file=path;
       try{
         var m=Open("",row);
         row["initial"]=Inspect7(m);
         row["rebuilt"]=m.ForceRebuild3(false);
         row["forced"]=Inspect7(m);
       }catch(Exception ex){row["message"]=ex.Message;}
       finally{if(!sw.Visible)sw.CloseAllDocuments(true);}
       data[Path.GetFileName(path)]=row;
    }
 }
