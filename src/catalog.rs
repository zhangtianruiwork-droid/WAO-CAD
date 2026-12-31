use crate::{
    err,
    policy::*,
    recipes::{self, Feature},
    App, Result,
};
use serde_json::{json, Map, Value as V};
use std::io::{self, BufRead, Write};

pub fn recipe(body: &V) -> Result<V> {
    let kind = body["kind"].as_str().ok_or("请选择模板")?;
    let dim = |key: &str, default: f64| -> Result<f64> {
        match body.get(key) {
            None => Ok(default),
            Some(v) => v
                .as_f64()
                .ok_or_else(|| format!("字段 {key} 需为数字").into()),
        }
    };
    let n = dim("count", if kind == "gear" { 22.0 } else { 6.0 })?;
    if n.fract() != 0.0 || !(1.0..=32.0).contains(&n) {
        return Err("数量必须是整数且在 1–32 之间".into());
    }
    let design = recipes::generate(
        kind,
        dim("w", 100.)?,
        dim("d", 64.)?,
        dim("h", if kind == "gear" { 12. } else { 24. })?,
        dim("t", if kind == "hub" { 8. } else { 3. })?,
        dim(
            "bore",
            match kind {
                "tray" => 4.,
                "hub" => 26.,
                _ => 12.,
            },
        )?,
        dim("module", 2.)?,
        n as usize,
    )?;
    let mut features = Vec::new();
    let op = |add| if add { "add" } else { "cut" };
    for f in design.features {
        features.push(match f {
            Feature::Disc(name,add,x,y,z,diam,h,n)=>{
                let mut v=json!({"name":name,"op":op(add),"shape":"cylinder","x":x,"y":y,"z":z,"diameter":diam,"h":h});
                if n>1 { v["pattern"]=json!({"type":"polar","cx":0,"cy":0,"count":n}); }
                v
            },
            Feature::Block(name,add,x,y,z,w,d,h)=>json!({"name":name,"op":op(add),"shape":"box","x":x,"y":y,"z":z,"w":w,"d":d,"h":h}),
            Feature::Profile(name,points,h)=>json!({"name":name,"op":"add","shape":"polygon","points":points,"h":h}),
            Feature::Round(radius)=>json!({"name":"外角","op":"fillet","edges":"vertical","radius":radius}),
        });
    }
    Ok(
        json!({"ok":true,"name":design.name,"features":features,"note":design.note,"saved":false,"source":"recipes.rt"}),
    )
}
fn fields(app: &App, op: &str, keys: &str, required: &str) -> V {
    let mut props = Map::new();
    for field in keys.split_whitespace() {
        let prop = match field {
            "changes" => {
                let mut p = Map::new();
                for (k, v) in app.desc["schema"].as_object().unwrap() {
                    p.insert(k.clone(),json!({"description":v["label"],"type":if v["integer"]==true{"integer"}else{"number"},"minimum":v["min"],"maximum":v["max"]}));
                }
                p.insert(
                    "material".into(),
                    json!({"type":"string","enum":["steel","stainless","aluminum"]}),
                );
                json!({"type":"object","properties":p,"additionalProperties":false})
            }
            "params" | "options" | "sketch" | "surface" | "edit" => {
                json!({"type":"object","additionalProperties":true})
            }
            "refine" | "probe" => json!({"type":"array","minItems":2,"maxItems":2}),
            "instances" => {
                json!({"type":"array","minItems":1,"maxItems":256,"items":{"type":"object","additionalProperties":true}})
            }
            "kind" if op == "fab_plan" => {
                json!({"type":"string","enum":["sheet","weldment","surface","fastener"]})
            }
            "features" => {
                json!({"type":"array","items":{"type":"object","additionalProperties":true},"minItems":1,"maxItems":32,"description":"Full ordered operations. Get shape-specific fields and examples from cad_studio_describe."})
            }
            "kind" => json!({"type":"string","enum":["gear","tray","hub"]}),
            "id" => json!({"type":"string","pattern":"^[a-z][a-z0-9_-]{0,23}$"}),
            "count" => json!({"type":"integer"}),
            "dx" | "dy" | "reading_min" | "reading_max" | "w" | "d" | "h" | "t" | "bore"
            | "module" => json!({"type":"number"}),
            _ => json!({"type":"string"}),
        };
        props.insert(field.into(), prop);
    }
    json!({"type":"object","properties":props,"required":required.split_whitespace().collect::<Vec<_>>(),"additionalProperties":false})
}
pub fn tools(app: &App, ro: bool) -> Vec<V> {
    OPS.iter().filter(|(name,..)|!ro || (!changes_design(name) && *name!="measure")).map(|(name,keys,req,doc)|{
        json!({"name":format!("cad_{name}"),"description":doc,"inputSchema":fields(app,name,keys,req),
           "annotations":{"readOnlyHint":!changes_design(name)&&*name!="measure","destructiveHint":false,"openWorldHint":false}})
    }).collect()
}
pub fn openapi(app: &App, port: u16) -> V {
    let mut paths = Map::new();
    for (op, fieldspec, req, doc) in OPS {
        paths.insert(format!("/api/{op}"),json!({"post":{"operationId":format!("cad_{op}"),"description":doc,
            "requestBody":{"required":true,"content":{"application/json":{"schema":fields(app,op,fieldspec,req)}}},
            "responses":{"200":{"description":"Check ok, warnings and revision before proceeding.","content":{"application/json":{"schema":{"type":"object","additionalProperties":true}}}}}}}));
    }
    json!({"openapi":"3.1.0","info":{"title":"WAO CAD local","version":env!("CARGO_PKG_VERSION")},"servers":[{"url":format!("http://127.0.0.1:{port}")}],"paths":paths})
}
fn answer(app: &App, r: &V, ro: bool) -> V {
    let id = &r["id"];
    let p = &r["params"];
    let error =
        |code: i32, msg: &str| json!({"jsonrpc":"2.0","id":id,"error":{"code":code,"message":msg}});
    let res = match r["method"].as_str().unwrap_or("") {
        "initialize" => {
            let ver = match p["protocolVersion"].as_str() {
                Some(v @ ("2024-11-05" | "2025-03-26" | "2025-06-18" | "2025-11-25")) => v,
                _ => "2025-11-25",
            };
            json!({"protocolVersion":ver,"serverInfo":{"name":"WAO CAD","version":env!("CARGO_PKG_VERSION")},"capabilities":{"tools":{"listChanged":false}},
                "instructions":"Local parametric CAD. Use cad_eng_describe for saved-part engineering studies, cad_asm_describe for assemblies, cad_fab_describe for fabrication. Use cad_studio_describe for arbitrary parts, cad_describe for the flange assembly. Units mm. Inspect and preview, request approval for writes, commit with current base, then verify STEP. Never invent inspection data."})
        }
        "ping" => json!({}),
        "tools/list" => json!({"tools":tools(app,ro)}),
        "tools/call" => {
            let Some(name) = p["name"].as_str().and_then(|s| s.strip_prefix("cad_")) else {
                return error(-32602, "Invalid tool name");
            };
            let Some((_, keys, req, _)) = OPS.iter().find(|x| x.0 == name) else {
                return error(-32602, "Unknown tool");
            };
            if ro && (changes_design(name) || name == "measure") {
                return error(-32602, "Read-only mode");
            }
            let args = p.get("arguments").cloned().unwrap_or_else(|| json!({}));
            let Some(obj) = args.as_object() else {
                return error(-32602, "Expected arguments object");
            };
            let ans = if req.split_whitespace().any(|f| !obj.contains_key(f))
                || obj.keys().any(|k| !keys.split_whitespace().any(|s| s == k))
            {
                err("INVALID_INPUT", "参数与工具定义不符")
            } else {
                app.call(name, args, "MCP")
            };
            json!({"content":[{"type":"text","text":ans.to_string()}],"structuredContent":ans,"isError":ans["ok"]!=true})
        }
        _ => return error(-32601, "Method not found"),
    };
    json!({"jsonrpc":"2.0","id":id,"result":res})
}
pub fn mcp(app: &App, ro: bool) -> Result<()> {
    let mut input = io::stdin().lock();
    let mut out = io::stdout().lock();
    loop {
        let mut line = String::new();
        if input.read_line(&mut line)? == 0 {
            break;
        }
        let response = match serde_json::from_str::<V>(&line) {
            Ok(r) if r.get("id").is_none() => continue,
            Ok(r) => answer(app, &r, ro),
            Err(_) => {
                json!({"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"Parse error"}})
            }
        };
        writeln!(out, "{response}")?;
        out.flush()?;
    }
    Ok(())
}
