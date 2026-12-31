use crate::{gdt, post, studies, Result};
use serde_json::{json, Value as V};
use sha2::{Digest, Sha256};
use std::{fs, path::Path};
fn digest(p: &Path) -> Result<String> {
    Ok(format!("{:x}", Sha256::digest(fs::read(p)?)))
}
pub fn info() -> V {
    let mut v = gdt::info();
    v["post"] = json!({"cam":"job ID of verified eng_cam for same part and revision","controller":"linuxcnc","rpm":6000,"tool":{"number":1,"diameter":6,"stickout":50,"holder":25},"limits":[-300,-250,-120,300,250,120],"offset":[0,0,0],"maxfeed":3000,"maxrpm":12000,"clamp":1,"boxes":[]});
    v["machine"] =
        json!({"speed":[3000,3000,3000],"acceleration":[300,300,120],"flute":40,"shank":6});
    v["post_info"] = json!({"controllers":["grbl","linuxcnc"],"limits":"tool tip XYZ machine min then max","offset":"G54 origin in machine frame","boxes":"G54 fixture AABBs","notice":"Replace example values with real setup. Requires expert and independent controller review. No direct machine interface."});
    v
}
pub(crate) fn validate(
    root: &Path,
    part: &Path,
    o: &V,
    id: &str,
    rev: &str,
    kind: &str,
) -> Result<std::path::PathBuf> {
    let job = o[kind]
        .as_str()
        .filter(|j| studies::valid_job(j))
        .ok_or("请先选择相同版本的图纸或刀路")?;
    let path = root.join(job);
    let manifest: V = serde_json::from_slice(&fs::read(path.join("manifest.json"))?)?;
    for n in ["result.json", "input.json", "study.zip"]
        .into_iter()
        .chain(
            if kind == "drawing" {
                &["drawing.svg", "drawing.dxf", "elements.csv"]
            } else {
                &["toolpath.csv", "field.json", "simulation.nc"]
            }
            .iter()
            .copied(),
        )
    {
        if manifest[n] != digest(&path.join(n))? {
            return Err(format!("来源归档 {n} 已变化").into());
        }
    }
    let r: V = serde_json::from_slice(&fs::read(path.join("result.json"))?)?;
    if r["mode"] != kind
        || r["job"] != job
        || r["revision"] != rev
        || r["id"] != id
        || r["ok"] != true
    {
        return Err("来源归档与任务不匹配".into());
    }
    for n in [
        "part.step",
        "report.json",
        "spec.json",
        "mesh.json",
        "plan.json",
    ] {
        if r["source"][n] != digest(&part.join(n))? {
            return Err("来源模型已变化".into());
        }
    }
    Ok(path)
}
pub fn run(
    mode: &str,
    tmp: &Path,
    root: &Path,
    part: &Path,
    o: &V,
    id: &str,
    rev: &str,
) -> Result<V> {
    let kind = if mode == "gdt" { "drawing" } else { "cam" };
    let src = validate(root, part, o, id, rev, kind)?;
    let before = digest(&src.join("manifest.json"))?;
    let mut r = if mode == "gdt" {
        gdt::run(tmp, &src, o)?
    } else {
        post::run(tmp, &src, part, o)?
    };
    validate(root, part, o, id, rev, kind)?;
    if digest(&src.join("manifest.json"))? != before {
        return Err("来源在计算时发生变化".into());
    }
    r["source_manifest"] = json!(before);
    r["parent"] = o[kind].clone();
    Ok(r)
}
