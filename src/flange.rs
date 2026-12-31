//! Read-only flange validation, engineering preflight and constrained local intent.
//! Writable revisions still pass through the transactional commit worker. This module
//! never writes project data. Its optimistic snapshot must be confirmed again on commit.
use crate::{App, Result};
use serde_json::{json, Value as V};
use std::{
    env, fs,
    io::Read,
    os::windows::process::CommandExt,
    path::Path,
    process::{Command, Stdio},
    thread,
    time::{Duration, Instant},
};

const FIELDS: [&str; 16] = [
    "outer",
    "thickness",
    "pcd",
    "count",
    "hole",
    "bore",
    "boss",
    "rise",
    "fillet",
    "bush",
    "journal",
    "offset",
    "rpm",
    "tol",
    "position",
    "runout",
];
const ALLOYS: [&str; 3] = ["steel", "aluminum", "stainless"];
const ARTIFACTS: [&str; 14] = [
    "spec.json",
    "plan.json",
    "record.json",
    "report.json",
    "mesh.json",
    "assembly.step",
    "flange.step",
    "sleeve.step",
    "shaft.step",
    "drawing.svg",
    "flange.dxf",
    "bom.csv",
    "motion.csv",
    "project.zip",
];
fn invalid(s: impl AsRef<str>) -> V {
    json!({"ok":false,"code":"INVALID_INPUT","message":s.as_ref()})
}
fn latest(data: &Path) -> Result<Option<V>> {
    let mut revisions = vec![];
    for entry in fs::read_dir(data)? {
        let item = entry?;
        if !item.file_type()?.is_dir() {
            continue;
        }
        let Some(name) = item.file_name().to_str().map(str::to_owned) else {
            continue;
        };
        let Some(digits) = name.strip_prefix('R') else {
            continue;
        };
        if !(4..=11).contains(&digits.len()) || !digits.bytes().all(|s| s.is_ascii_digit()) {
            continue;
        }
        let n = digits.parse::<u64>()?;
        if n != 0 && name == format!("R{n:04}") {
            revisions.push((n, name));
        }
    }
    revisions.sort_unstable();
    for (_, revision) in revisions.into_iter().rev() {
        let dir = data.join(&revision);
        if ARTIFACTS.iter().any(|file| !dir.join(file).is_file()) {
            continue;
        }
        let file = fs::File::open(dir.join("record.json"))?;
        if file.metadata()?.len() > 1024 * 1024 {
            return Err("版本记录过大".into());
        }
        let record: V = serde_json::from_reader(file)?;
        if record["revision"] != revision || !record["spec"].is_object() {
            return Err("版本记录与目录不一致，请检查项目".into());
        }
        return Ok(Some(record));
    }
    Ok(None)
}

// Avoid waiting on a full stdout pipe or a stuck worker. Names are compile-time
// constants; even untrusted natural-language input is passed as one process argument.
fn run(app: &App, name: &str, args: &[String], timeout: u64) -> Result<(bool, Vec<u8>)> {
    let engine = app.root.join("engine");
    let path = env::join_paths([
        app.root.join("runtime"),
        std::path::PathBuf::from(env::var("SystemRoot")?).join("System32"),
    ])?;
    let mut child = Command::new(engine.join(name))
        .args(args)
        .env("PATH", path)
        .current_dir(&engine)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .creation_flags(0x08000000)
        .spawn()?;
    fn collect(reader: impl Read + Send + 'static) -> thread::JoinHandle<std::io::Result<Vec<u8>>> {
        thread::spawn(move || {
            let mut bytes = Vec::new();
            reader.take(262_144).read_to_end(&mut bytes)?;
            Ok(bytes)
        })
    }
    let out = collect(child.stdout.take().ok_or("缺少外部程序输出")?);
    let err = collect(child.stderr.take().ok_or("缺少外部程序诊断")?);
    let until = Instant::now() + Duration::from_secs(timeout);
    let status = loop {
        if let Some(status) = child.try_wait()? {
            break status;
        }
        if Instant::now() >= until {
            let _ = child.kill();
            let _ = child.wait();
            return Err(format!("预检进程 {name} 超时").into());
        }
        thread::sleep(Duration::from_millis(3));
    };
    let read = if status.success() { out } else { err };
    Ok((
        status.success(),
        read.join().map_err(|_| "读取预检进程失败")??,
    ))
}
fn worker(app: &App, name: &str, args: &[String], timeout: u64) -> Result<V> {
    let (ok, output) = run(app, name, args, timeout)?;
    if !ok {
        return Err(format!("预检执行失败 · {name}").into());
    }
    let v: V = serde_json::from_slice(&output)?;
    if !v.is_object() {
        return Err("预检结果格式无效".into());
    }
    Ok(v)
}

struct Spec {
    value: V,
    microns: [i64; 16],
    plan_args: Vec<String>,
}
fn validate(desc: &V, old: &V, changes: &V) -> std::result::Result<Spec, String> {
    let patch = changes.as_object().ok_or("操作只接受参数表中的字段")?;
    let mut p = old.as_object().cloned().ok_or("项目参数无效")?;
    for (k, v) in patch {
        if k != "material" && !FIELDS.contains(&k.as_str()) {
            return Err("操作只接受参数表中的字段".to_string());
        }
        p.insert(k.clone(), v.clone());
    }
    let mut microns = [0i64; 16];
    let mut plan_args = Vec::with_capacity(20);
    for (i, &k) in FIELDS.iter().enumerate() {
        let field = &desc["schema"][k];
        let title = field["label"].as_str().unwrap_or(k);
        let lo = field["min"].as_f64().ok_or("字段范围缺失")?;
        let hi = field["max"].as_f64().ok_or("字段范围缺失")?;
        let integer = k == "count" || k == "rpm";
        let v = p.get(k).and_then(V::as_f64).unwrap_or(f64::NAN);
        if !(lo..=hi).contains(&v) || (integer && v.fract() != 0.0) {
            let suffix = if integer { "，取整数" } else { "" };
            return Err(format!("{title}须在 {lo} 到 {hi} 之间{suffix}"));
        }
        let um = (v * 1000.0).round();
        // Division rounds the exact integer micrometres back onto the closest
        // representable millimetre value; comparing the raw product is unsafe.
        if um / 1000.0 != v {
            return Err(format!("{title}最多保留 3 位小数"));
        }
        if integer {
            p.insert(k.to_owned(), json!(v as i64));
        }
        microns[i] = if integer { v as i64 } else { um as i64 };
        plan_args.push(v.to_string());
    }
    let material = p.get("material").and_then(V::as_str).ok_or("未知材料")?;
    let code = ALLOYS
        .iter()
        .position(|&k| material == k)
        .ok_or("未知材料")?;
    plan_args.extend([code.to_string(), "0".into(), "0".into(), "0".into()]);
    Ok(Spec {
        value: V::Object(p),
        microns,
        plan_args,
    })
}

// Independent expression of the reference checks, in the same units as the
// .rt command. A disagreement is an execution error, never an accepted design.
fn reference(p: [i64; 16]) -> V {
    let [outer, thickness, pcd, count, hole, bore, boss, _, fillet, bush, journal, _, _, tol, position, _] =
        p;
    let gap = bush - journal;
    let ratio = if count == 6 {
        0.5
    } else {
        (std::f64::consts::PI / count as f64).sin()
    };
    let chord = pcd as f64 * ratio;
    let outer_web = (outer - pcd - hole) as f64 / 2.0 - fillet as f64;
    let inner_web = (pcd - hole - boss) as f64 / 2.0;
    let between = chord - hole as f64;
    let collar = (boss - bore - 8000) as f64 / 2.0;
    let sleeve = (bore - bush) as f64 / 2.0;
    let flat = thickness - 2 * fillet;
    let mut fail = vec![];
    for (key, actual, minimum) in [
        ("OUTER_WEB", outer_web, 3000.),
        ("INNER_WEB", inner_web, 3000.),
        ("HOLE_SPACING", between, 3000.),
        ("COLLAR_SEAT", collar, 1000.),
        ("FILLET_LIMIT", flat as f64, 1000.),
        ("SLEEVE_WALL", sleeve, 2000.),
    ] {
        if actual < minimum {
            fail.push(key);
        }
    }
    let mut warnings = vec![];
    if gap < 0 {
        warnings.push("INTERFERENCE");
    } else if gap < 2 * tol {
        warnings.push("FIT_RISK");
    } else if gap == 2 * tol {
        warnings.push("LINE_FIT");
    }
    if sleeve - (tol as f64) < 2000. {
        warnings.push("THIN_SLEEVE");
    }
    if outer_web.min(inner_web) - (position as f64) / 2.0 < 3000. {
        warnings.push("POSITION_RISK");
    }
    let upper = outer - 2 * fillet - 6000 - position;
    let lower = boss + 6000 + position;
    json!({
        "outer_web_um":outer_web,"inner_web_um":inner_web,"between_um":between,
        "min_clearance_um":gap-2*tol,"max_clearance_um":gap+2*tol,
        "nominal_clearance_um":gap,"collar_web_um":collar,
        "sleeve_wall_um":sleeve,"flat_um":flat,
        "fail":fail,"warnings":warnings,
        "limits":{
            "max_hole_um":(upper-pcd).min(pcd-lower).min((chord-3000.).floor() as i64),
            "max_journal_um":bush-2*tol,
            "min_pcd_um":(lower+hole).max(((hole+3000) as f64/ratio).ceil() as i64),
            "max_pcd_um":upper-hole
        }
    })
}
fn evaluate(app: &App, p: [i64; 16]) -> Result<V> {
    let args = p.map(|v| v.to_string());
    let raw = worker(app, "check/wao-check.exe", &args, 5)?;
    let mut checked = reference(p);
    let fields = checked.as_object().ok_or("规则表无效")?;
    if raw.as_object().map(|a| a.len()) != Some(fields.len()) {
        return Err("预检规则字段不一致".into());
    }
    for (name, expected) in fields {
        let actual = &raw[name];
        let same = if expected.is_number() {
            let tolerance = if name == "between_um" { 1.0e-8 } else { 0.0 };
            actual
                .as_f64()
                .zip(expected.as_f64())
                .is_some_and(|(a, b)| (a - b).abs() <= tolerance)
        } else {
            expected == actual
        };
        if !same {
            return Err(format!("尺寸复核不一致 · {name}").into());
        }
    }
    checked["between_um"] = raw["between_um"].clone();
    checked["engine"] = json!("rustc-compat");
    Ok(checked)
}

pub fn preflight(app: &App, op: &str, args: &V) -> Result<V> {
    if !args.is_object() {
        return Ok(invalid("应传入 JSON 对象"));
    }
    let mut parsed = None;
    let patch = match op {
        "intent" => {
            let text = args["text"].as_str().unwrap_or("");
            if text.trim().is_empty() || text.chars().count() > 500 {
                return Ok(invalid("请输入 1–500 字的更改指令"));
            }
            if text.chars().any(|c| c < ' ') {
                return Ok(invalid("请用一行输入指令，限 500 个字符。"));
            }
            let (ok, bytes) = run(app, "intent.exe", &[text.to_owned()], 5)?;
            if !ok {
                let message = String::from_utf8_lossy(&bytes);
                let short: String = message.trim().chars().take(240).collect();
                return Ok(invalid(if short.is_empty() {
                    "无法解析指令。"
                } else {
                    short.as_str()
                }));
            }
            let changes: V = serde_json::from_slice(&bytes)?;
            if !changes.is_object() {
                return Err("指令结果格式无效".into());
            }
            parsed = Some(json!({"changes":changes,"engine":"rustc-compat"}));
            changes
        }
        "preview" => args.get("changes").cloned().unwrap_or_else(|| json!({})),
        _ => return Ok(invalid("命令无效")),
    };
    let wrap = |mut response: V| {
        if let Some(extra) = parsed {
            response["parsed"] = extra;
        }
        response
    };
    let latest = latest(&app.data)?;
    let old = if let Some(m) = &latest {
        if !args["base"].is_null() && args["base"] != m["revision"] {
            return Ok(wrap(
                json!({"ok":false,"code":"REVISION_CONFLICT","message":"版本已更新。请重新读取最新版本后再提交。","latest":m["revision"]}),
            ));
        }
        &m["spec"]
    } else {
        &app.desc["default"]
    };
    let data = match validate(&app.desc, old, &patch) {
        Ok(p) => p,
        Err(message) => return Ok(invalid(message)),
    };
    let p = data.value;
    let checks = evaluate(app, data.microns)?;
    let failed = checks["fail"].as_array().ok_or("预检缺少失败原因")?;
    if !failed.is_empty() {
        let message = failed
            .iter()
            .filter_map(V::as_str)
            .map(|code| app.desc["labels"][code].as_str().unwrap_or(code))
            .collect::<Vec<_>>()
            .join(" ");
        return Ok(wrap(
            json!({"ok":false,"code":"DESIGN_RULE","message":message,"checks":checks,"spec":p}),
        ));
    }
    let d = worker(app, "design.exe", &data.plan_args, 6)?;
    if !d["features"].is_array() || !d["mates"].is_object() || !d["manufacturing"].is_object() {
        return Err("特征规划结果格式无效".into());
    }
    let mut diff = json!({});
    for k in FIELDS.into_iter().chain(["material"]) {
        let same = if k == "material" {
            old[k] == p[k]
        } else {
            old[k].as_f64() == p[k].as_f64()
        };
        if !same {
            diff[k] = p[k].clone();
        }
    }
    Ok(wrap(
        json!({"ok":true,"checks":checks,"spec":p,"changes":diff,
                    "features":d["features"],"mates":d["mates"],"manufacturing":d["manufacturing"],"saved":false}),
    ))
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn limits() {
        let mut p = [
            110000, 14000, 86000, 8, 9000, 40000, 54000, 12000, 2000, 28000, 27900, 0, 60, 20, 100,
            50,
        ];
        let r = reference(p);
        assert_eq!(r["fail"], json!([]));
        assert_eq!(r["outer_web_um"], 5500.0);
        assert_eq!(r["limits"]["max_journal_um"], 27960);
        p[3] = 6;
        p[10] = 28001;
        let risk = reference(p);
        assert_eq!(risk["between_um"], 34000.0);
        assert_eq!(risk["warnings"], json!(["INTERFERENCE"]));
    }
}
