//! Separate process for bounded, local native interoperability. No automation or network.
use cadmpeg_codec_sldprt::SldprtCodec;
use cadmpeg_ir::codec::write::{EncodeInput, Encoder};
use cadmpeg_ir::{CadIr, Codec, DecodeOptions};
use serde_json::{json, Value as V};
use std::{
    fs,
    io::{self, Cursor},
    path::Path,
};
type R<T> = Result<T, Box<dyn std::error::Error>>;
mod labels;
mod partition;
mod scalar;
mod cache {
    include!(concat!(env!("WAO_RT"), "/cache.rs"));
}
mod drawing7 {
    include!(concat!(env!("WAO_RT"), "/drawing7.rs"));
}
mod profile7 {
    include!(concat!(env!("WAO_RT"), "/profile7.rs"));
}
mod topology {
    include!(concat!(env!("WAO_RT"), "/topology.rs"));
}
mod placement;
mod records {
    include!(concat!(env!("WAO_RT"), "/records.rs"));
}
fn text<'a>(v: &'a V, k: &str) -> R<&'a str> {
    Ok(v[k]
        .as_str()
        .filter(|q| !q.trim().is_empty() && q.len() < 1000)
        .ok_or("缺少文档标识")?)
}
fn read(b: &[u8]) -> R<cadmpeg_ir::codec::DecodeResult> {
    Ok(SldprtCodec
        .decode(&mut Cursor::new(b), &DecodeOptions::default())
        .map_err(|_| "无法解析此原生文件，可能不支持其版本或文档结构")?)
}
fn run() -> R<V> {
    let req: V = serde_json::from_reader(io::stdin().lock())?;
    let dir = Path::new(text(&req, "folder")?);
    let name = text(&req, "file")?;
    if Path::new(name).file_name().and_then(|x| x.to_str()) != Some(name)
        || name.contains(['/', '\\', ':'])
    {
        return Err("无效文件名".into());
    }
    let p = dir.join(name);
    let raw = fs::read(&p)?;
    let (mut ir, mut report, source) = read(&raw)?.into_parts();
    if req["action"] == "synchronize" && name.to_ascii_lowercase().ends_with(".sldprt") {
        let (out, meta) = if !req["variant"].is_null() {
            topology::change(dir, &raw, &ir, &req)?
        } else {
            partition::sync(&raw, &ir, &req["target"])?
        };
        if out != raw {
            fs::write(&p, out)?;
        }
        return Ok(json!({"ok":true,"cache":meta}));
    }
    let is_part = name.to_ascii_lowercase().ends_with(".sldprt");
    let formulas = if is_part {
        records::formulas(&raw).ok()
    } else {
        None
    };
    if is_part && !req["edit"].is_null() {
        let eq = formulas
            .as_ref()
            .and_then(V::as_array)
            .ok_or("未能核对原生方程，已禁止写入")?;
        let op = &req["edit"];
        if eq.iter().any(|q| {
            (op["type"] == "dimension" && q["target"] == op["name"])
                || (op["type"] == "rename"
                    && q["text"].as_str().is_some_and(|x| {
                        x.contains(&format!("@{}\"", op["name"].as_str().unwrap_or("")))
                    }))
        }) {
            return Err("该记录受原生方程约束，禁止直接改写".into());
        }
    }
    let mut export = json!(null);
    let edit = &req["edit"];
    let mut stale = req["stale"] == true;
    let mut saved = None;
    stale |= labels::dirty(&raw);
    if edit["type"] == "repair" && name.to_ascii_lowercase().ends_with(".sldprt") {
        saved = Some(raw.clone());
    } else if edit["type"] == "translate" {
        if !name.to_lowercase().ends_with(".sldasm") {
            return Err("只能移动装配组件".into());
        }
        let shift: [f64; 3] = serde_json::from_value(edit["value"].clone())?;
        let (out, info) = placement::translate(&raw, text(edit, "name")?, shift)?;
        let (after, rep2, _) = read(&out)?.into_parts();
        records::verify(&ir, &after, edit)?;
        ir = after;
        report = rep2;
        saved = Some(out);
        export = info;
        stale = true;
    } else if name.to_ascii_lowercase().ends_with(".slddrw")
        && (matches!(
            edit["type"].as_str(),
            Some("drawingTolerance" | "drawingRefresh")
        ) || edit["type"] == "sheetScale"
            || edit["type"] == "sheets"
            || edit["type"] == "rename")
    {
        let (out, info) = if matches!(
            edit["type"].as_str(),
            Some("drawingTolerance" | "drawingRefresh")
        ) {
            drawing7::apply(dir, &raw, &req)?
        } else {
            placement::sheets(&raw, edit)?
        };
        let (after, rep2, _) = read(&out)?.into_parts();
        ir = after;
        report = rep2;
        saved = Some(out);
        export = info;
    } else if edit["type"] == "rename" {
        let old = text(edit, "name")?;
        let new = text(edit, "value")?;
        records::validate_label(&ir, name, old, new)?;
        let (out, info) = labels::rename(&raw, old, new)?;
        let (after, rep2, _) = read(&out)?.into_parts();
        records::verify(&ir, &after, edit)?;
        ir = after;
        report = rep2;
        saved = Some(out);
        export = info;
    } else if !edit.is_null() {
        if !name.to_ascii_lowercase().ends_with(".sldprt") {
            return Err("该格式暂不支持写回设计记录".into());
        }
        stale |= records::apply(&mut ir, edit)?;
        let plan = SldprtCodec.plan(EncodeInput::new(&ir, Some(&source)))?;
        let mut out = Vec::new();
        let rep = plan.write_to(&mut out)?;
        let method = format!("{:?}", rep.write_path());
        if !method.starts_with("Patched")
            || out == raw
            || rep.losses.iter().any(|x| {
                x.code.local_code().contains("dropped") || format!("{:?}", x.severity) == "Error"
            })
        {
            (out, export) = scalar::retained(&raw, &ir, edit)?;
        } else {
            export = json!({"path":method,"losses":rep.losses,"notes":rep.notes});
        }
        let (after, rep2, _) = read(&out)?.into_parts();
        records::verify(&ir, &after, edit)?;
        ir = after;
        report = rep2;
        saved = Some(out);
    }
    let mut v = records::summarize(dir, &req, &ir, stale, saved.as_deref().unwrap_or(&raw))?;
    if name.to_ascii_lowercase().ends_with(".sldasm") {
        placement::describe(saved.as_deref().unwrap_or(&raw), &ir, &mut v);
        if edit["type"] == "translate" && v["position_cache_verified"] == true {
            stale = false;
            v["thumbnail_unchanged"] = json!(true);
        }
    }
    if name.to_ascii_lowercase().ends_with(".sldprt") {
        if let Some(ref eq) = formulas {
            if let Some(ref out) = saved {
                if records::formulas(out)? != *eq {
                    return Err("方程原文或配置发生变化".into());
                }
            }
            records::lock_formulas(&mut v, eq)
        }
        match cache::planes(&ir) {
            Ok(h) => {
                v["nativeVolume"] = json!(cache::volume(&h));
                v["horizontalFaces"] = json!(h.len());
            }
            Err(e) => v["cacheDiagnostic"] = json!(e.to_string()),
        }
    }
    if name.to_ascii_lowercase().ends_with(".slddrw") {
        placement::drawing(saved.as_deref().unwrap_or(&raw), &mut v);
        if let Err(e) = drawing7::describe(dir, saved.as_deref().unwrap_or(&raw), &req, &mut v) {
            v["drawing_warning"] = json!(e.to_string());
        }
    }
    v["ok"] = json!(true);
    v["stale"] = json!(stale);
    v["verified"] = json!(saved.is_some());
    v["codec"] = json!("cadmpeg-codec-sldprt 0.7.19");
    v["diagnostics"]=json!(report.losses.iter().take(200).map(|l|json!({"level":format!("{:?}",l.severity),"code":l.code.local_code(),"message":l.message})).collect::<Vec<_>>());
    v["loss_count"] = json!(report.losses.len());
    v["writeReport"] = json!({"path":export["path"],"members":export["members"],"changes":export["changes"],"lossCount":export["losses"].as_array().map(Vec::len)});
    let profiles = if is_part {
        profile7::sweeps(&serde_json::to_value(&ir.geometry)?).unwrap_or_default()
    } else {
        vec![]
    };
    v["spline_profiles"] = json!(profiles.len());
    let model = json!({"native_splines":profiles,"design":ir.design,"diagnostics":report.losses,"writeReport":export});
    fs::write(dir.join("design.json"), serde_json::to_vec(&model)?)?;
    if let Some(out) = saved {
        fs::write(p, out)?;
    }
    Ok(v)
}
fn main() {
    let v = run().unwrap_or_else(|e| json!({"ok":false,"message":e.to_string()}));
    println!("{v}")
}
