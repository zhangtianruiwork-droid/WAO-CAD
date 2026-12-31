"""One request per worker. The Rust host owns all transports and credentials."""
import json, sys
def run():
    command, args = json.load(sys.stdin.buffer)
    if command=="_native_model":
        import native_model
        return native_model.rebuild(args["folder"])
    if command=="_compare_native":
        import kernel as k, os
        from pathlib import Path
        def load(path):
            path=Path(path)
            os.chdir(path.parent)
            return k.read(path.name)
        a,b=load(args["original"]),load(args["native"])
        first,second=k.inspect(a),k.inspect(b)
        av=first["volume_mm3"]
        limit=max(0.0001,1e-6*av)
        excess=abs(k.volume(k.boolean(k.BRepAlgoAPI_Cut,b,a)))
        missing=abs(k.volume(k.boolean(k.BRepAlgoAPI_Cut,a,b)))
        error=max(abs(x-y) for x,y in zip(first["bbox"],second["bbox"]))
        return dict(ok=max(excess,missing,abs(av-second["volume_mm3"]))<=limit and error<0.0001,
                    original_mm3=av,native_mm3=second["volume_mm3"],excess_mm3=excess,missing_mm3=missing,
                    max_bbox_error_mm=error,volume_limit_mm3=limit)
    if command=="_projection":
        import projection
        return projection.evaluate(args)
    if command.startswith("asm_"):
        import assembly3
        return assembly3.dispatch(command,args)
    if command.startswith("fab_"):
        import manufacture3
        return manufacture3.dispatch(command,args)
    if command.startswith("studio_"):
        import studio
        return studio.dispatch(command, args)
    import domain
    return domain.dispatch(command, args)

try:
    result = run()
    blob = json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')
    sys.stdout.buffer.write(blob)
except Exception as exc:
    sys.stdout.buffer.write(json.dumps(dict(ok=False,code='ENGINE_ERROR',message=str(exc)[:450])).encode('utf-8'))

