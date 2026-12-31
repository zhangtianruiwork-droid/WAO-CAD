use crate::{elastic, grid::Grid, milling, policy, sheet, App, Result};
use serde_json::{json, Value as V};
use sha2::{Digest, Sha256};
use std::{
    fmt::Write as _,
    fs,
    path::Path,
    time::{SystemTime, UNIX_EPOCH},
};
pub fn valid_job(j: &str) -> bool {
    j.len() == 17 && j.starts_with('J') && j.as_bytes()[1..].iter().all(u8::is_ascii_hexdigit)
}
fn hash(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}
fn read(file: &Path) -> Result<V> {
    Ok(serde_json::from_slice(&fs::read(file)?)?)
}
pub fn number(o: &V, k: &str, d: f64, lo: f64, hi: f64) -> Result<f64> {
    let v = if let Some(val) = o.get(k) {
        val.as_f64().ok_or_else(|| format!("{k} 必须为数值"))?
    } else {
        d
    };
    if !v.is_finite() || v < lo || v > hi {
        return Err(format!("{k} 超出允许范围 {lo} 至 {hi}").into());
    }
    Ok(v)
}
pub fn material(o: &V) -> Result<(&'static str, f64, f64, f64)> {
    Ok(
        match o.get("material").and_then(V::as_str).unwrap_or("steel") {
            "steel" => ("结构钢", 7850., 205000., 0.30),
            "aluminum" => ("铝合金", 2700., 69000., 0.33),
            "stainless" => ("不锈钢", 7930., 193000., 0.29),
            "abs" => ("ABS", 1040., 2100., 0.35),
            _ => return Err("未知材料".into()),
        },
    )
}
pub fn info() -> V {
    json!({
 "ok":true,"length":"mm","force":"N","stress":"MPa","scope":"Saved studio part. Pass id, explicit P revision and options object. No machine control.",
 "common":{"material":["steel","aluminum","stainless","abs"],"note":"optional short review note"},
 "eng_drawing":{"tolerance":"0.001..5 mm bilateral, omitted means no tolerance","hidden":"boolean","title":"optional 30 characters","finish":"optional 24 characters"},
 "eng_process":{"allowance":"0..50 stock per side","suggestions":"optional review notes, array up to 8 strings; these remain unapproved"},
 "eng_multi":{"thermoelastic":"boolean, linearized reversible feedback, 1-30 transient steps <=5000 cells","rho_tc":"resistivity slope per K, -0.05..0.05","k_tc":"thermal conductivity slope per K","young_tc":"Young modulus slope per K","emissivity":"0..1 surface radiation","volts":"fixed voltage instead of current","restrained":"boolean, clamp both ends, no extra forces","refine_time":"boolean, compare 2x transient step count, max 30 input steps","resolution":"8..64 integer, <=18500 active Hex8","compare":"boolean: repeat on coarser mesh","fixed":"-X +X -Y +Y -Z +Z (fixed, grounded, thermostatted)","force":"[Fx,Fy,Fz] N total on opposite tip","young":"MPa","poisson":"-0.7..0.48","k":"W/m/K","alpha":"micrometres/m/K","density":"kg/m³","cp":"J/kg/K","sigma":"S/m","amps":"A DC setpoint entering opposite tip, 0 disables","watts":"W input at opposite tip; omit or 0 with prescribed tip temperature","tip":"optional prescribed opposite-end °C","root":"fixed end °C","ambient":"ambient °C","reference":"initial stress-free °C","h":"W/m²/K on all non-thermostatted faces","duration":"0 steady or 0.001..86400 seconds","steps":"1..60; only for transient","scope":"Isotropic DC, Joule heating, thermal conduction and final small-strain static elasticity. Nonlinear electrothermal feedback and temperature-dependent stiffness, screening only."},
 "eng_fea":{"resolution":"8..64 cells on longest axis, shorter axes may align to prominent planes; <=18500 active bricks","compare":"boolean: also solve a coarser grid for mesh sensitivity","fixed":["-X","+X","-Y","+Y","-Z","+Z"],"force":"[Fx,Fy,Fz] total N uniformly distributed across opposite end","young":"MPa","poisson":"-0.7..0.48","method":"Hex8 full integration, small displacement, isotropic. Screen only."},
 "eng_cam":{"resolution":"40..300 height map along longer XY axis","diameter":"flat end tool diameter","stepdown":"Z depth","pitch":"stepover <=90% diameter","margin":"stock XY per side","clearance":"Z above stock","leave":"material allowance","feed":"mm/min","plunge":"mm/min","rapid":"mm/min simulation","scope":"3-axis raster roughing on upper envelope. No fixtures, toolholder or machine-specific post."},
 "followup":"Use eng_inspect and eng_verify with id, revision, job returned by study. Results immutable."})
}
fn files(mode: &str) -> &'static [&'static str] {
    match mode {
        "gdt" => &["tolerance.svg", "inspection.csv", "controls.json"],
        "post" => &["program.nc", "post.json", "replay.json", "trajectory.csv"],
        "multi" => &["field.json", "elements.csv", "nodes.csv", "history.csv"],
        "drawing" => &["drawing.svg", "drawing.dxf", "elements.csv"],
        "process" => &["process.csv"],
        "fea" => &["field.json", "elements.csv"],
        "cam" => &["field.json", "toolpath.csv", "simulation.nc"],
        _ => &[],
    }
}
pub fn ensure_inputs(o: &V, mode: &str) -> Result<()> {
    let fields = match mode {
        "gdt" => "drawing frames datums standard",
        "post" => "cam controller rpm tool limits offset maxfeed maxrpm clamp boxes machine",
        "multi" => "resolution fixed force young poisson compare alpha k density cp sigma amps watts h ambient root tip reference duration steps rho_tc k_tc young_tc emissivity volts restrained refine_time thermoelastic",
        "drawing" => "title tolerance hidden finish",
        "fea" => "resolution fixed force young poisson compare",
        "process" => "allowance suggestions",
        "cam" => "resolution diameter stepdown pitch margin clearance leave feed plunge rapid",
        _ => return Err("未知任务".into()),
    };
    for k in o.as_object().ok_or("options 必须是对象")?.keys() {
        if !matches!(k.as_str(), "material" | "note") && !fields.split_whitespace().any(|s| s == k)
        {
            return Err(format!("该任务不接受字段 {k}").into());
        }
    }
    for (k, n) in [
        ("title", 30),
        ("note", 160),
        ("finish", 24),
        ("material", 20),
        ("fixed", 2),
    ] {
        if let Some(t) = o.get(k) {
            let t = t.as_str().ok_or("文本字段格式错误")?;
            if t.chars().count() > n || t.chars().any(char::is_control) {
                return Err(format!("{k} 长度或格式错误").into());
            }
        }
    }
    if o.get("hidden").is_some_and(|v| !v.is_boolean()) {
        return Err("hidden 应为布尔值".into());
    }
    material(o)?;
    Ok(())
}
pub(crate) fn scan(folder: &Path, b: [f64; 6], res: usize, cam: bool) -> Result<Grid> {
    let mesh = read(&folder.join("mesh.json"))?;
    let xyz = mesh["flange"]["positions"]
        .as_array()
        .ok_or("缺少实体面数据")?
        .iter()
        .map(V::as_f64)
        .collect::<Option<Vec<_>>>()
        .ok_or("无效几何坐标")?;
    Ok(Grid::scan(&xyz, b, res, cam)?)
}
fn fea(tmp: &Path, folder: &Path, b: [f64; 6], vol: f64, o: &V) -> Result<V> {
    let (mat, _, ev, nuv) = material(o)?;
    let e = number(o, "young", ev, 0.001, 1e7)?;
    let nu = number(o, "poisson", nuv, -0.7, 0.48)?;
    let res = number(o, "resolution", 24., 8., 64.)?;
    if res.fract() != 0.0 {
        return Err("网格密度需为整数".into());
    }
    let fix = o["fixed"].as_str().unwrap_or("-X");
    let i = ["-X", "+X", "-Y", "+Y", "-Z", "+Z"]
        .iter()
        .position(|&s| s == fix)
        .ok_or("固定面无效")?;
    let force = if let Some(v) = o.get("force") {
        serde_json::from_value::<[f64; 3]>(v.clone())?
    } else {
        [0., 0., -100.]
    };
    let g = scan(folder, b, res as usize, false)?;
    let s = elastic::solve(&g, e, nu, i / 2, i % 2 == 1, force)?;
    let vmax = s.mises.iter().copied().fold(0., f64::max);
    let umax = s
        .displacement
        .iter()
        .map(|a| a[0].hypot(a[1]).hypot(a[2]))
        .fold(0., f64::max);
    let error = (g.step.iter().product::<f64>() * s.nodes.len() as f64 / vol - 1.) * 100.;
    let mut csv = String::from(
        "element,x_mm,y_mm,z_mm,sx_MPa,sy_MPa,sz_MPa,txy_MPa,tyz_MPa,tzx_MPa,von_Mises_MPa\n",
    );
    for (i, n) in s.nodes.iter().enumerate() {
        let a = s.coords[n[0]];
        let h = g.step;
        let [x, y, z, xy, yz, zx] = s.stress[i];
        writeln!(
            csv,
            "{},{},{},{},{x},{y},{z},{xy},{yz},{zx},{}",
            i + 1,
            a[0] + h[0] * 0.5,
            a[1] + h[1] * 0.5,
            a[2] + h[2] * 0.5,
            s.mises[i]
        )?;
    }
    fs::write(tmp.join("elements.csv"), csv)?;
    fs::write(
        tmp.join("field.json"),
        serde_json::to_vec(
            &json!({"coords":s.coords,"displacement":s.displacement,"cells":s.nodes,"stress":s.mises,"fixed":s.fixed,"loaded":s.loaded}),
        )?,
    )?;
    let mut warnings = vec![
        "线弹性静力筛查。实体按体素近似，极值面夹紧，对侧均布合力。局部峰值与薄壁需细化验证。",
    ];
    let compare = o
        .get("compare")
        .map(|v| v.as_bool().ok_or("compare 应为布尔值"))
        .transpose()?
        .unwrap_or(false);
    let mut sensitivity = V::Null;
    if compare {
        let coarse = (res as usize * 2 / 3).max(6);
        let check = (|| -> Result<(usize, f64, f64)> {
            let smaller = scan(folder, b, coarse, false)?;
            let coarse_s = elastic::solve(&smaller, e, nu, i / 2, i % 2 == 1, force)?;
            let stress = coarse_s.mises.iter().copied().fold(0., f64::max);
            let disp = coarse_s
                .displacement
                .iter()
                .map(|a| a[0].hypot(a[1]).hypot(a[2]))
                .fold(0., f64::max);
            Ok((coarse_s.nodes.len(), stress, disp))
        })();
        match check {
            Ok((cells, stress, disp)) => {
                let pc = |(a, b): (f64, f64)| 100. * (a - b).abs() / b.abs().max(1e-30);
                let sd = pc((stress, vmax));
                let ud = pc((disp, umax));
                sensitivity = json!({"resolution":coarse,"coarse_cells":cells,"coarse_von_mises_MPa":stress,"coarse_displacement_mm":disp,"displacement_change_pct":ud,"stress_change_pct":sd});
                if ud > 5. || sd > 10. {
                    warnings.push("两档网格位移差超过 5% 或应力差超过 10%，未确认网格收敛，请勿作为定型依据。");
                }
            }
            Err(_) => warnings.push("较粗网格无法求解，未完成网格敏感性对照。"),
        }
    }
    if error.abs() > 5. {
        warnings.push("离散体积偏差超过 5%，网格未充分表示实体。");
    }
    if umax > 0.03 * (b[3] - b[0]).min(b[4] - b[1]).min(b[5] - b[2]) {
        warnings.push("位移相对尺寸较大，应使用非线性分析。");
    }
    Ok(
        json!({"method":"Hex8 · 2×2×2 Gauss · PCG","material":mat,"young_MPa":e,"poisson":nu,"fixed":fix,"force_N":force,
        "cells":s.nodes.len(),"nodes":s.coords.len(),"grid":g.n,"mesh_check":sensitivity,"step_mm":g.step,"volume_error_pct":error,"iterations":s.iter,"relative_residual":s.residual,
        "max_displacement_mm":umax,"tip_mm":s.mean_tip,"max_von_mises_MPa":vmax,"strain_energy_Nmm":s.energy,"reaction_N":s.reaction,"warnings":warnings}),
    )
}
fn cam(tmp: &Path, folder: &Path, b: [f64; 6], o: &V) -> Result<V> {
    let tool = number(o, "diameter", 6., 0.1, 500.)?;
    let res = number(o, "resolution", 140., 40., 300.)?;
    if res.fract() != 0. {
        return Err("分辨率应为整数".into());
    }
    let z = number(o, "stepdown", 3., 0.01, 500.)?;
    let pitch = number(o, "pitch", tool * 0.5, 0.01, 500.)?;
    let margin = number(o, "margin", tool + 1., 0.1, 500.)?;
    let clear = number(o, "clearance", 8., 0.1, 1000.)?;
    let leave = number(o, "leave", 0.3, 0., 100.)?;
    let feed = number(o, "feed", 500., 1., 100000.)?;
    let plunge = number(o, "plunge", 120., 1., 100000.)?;
    let rapid = number(o, "rapid", 2400., 1., 100000.)?;
    let g = scan(folder, b, res as usize, true)?;
    let path = milling::plan(&g, tool, z, pitch, margin, clear, leave)?;
    let mut csv = String::from("i,motion,x_mm,y_mm,z_mm,mm_min\n");
    let mut nc=String::from("(WAO OFFLINE SIMULATION ONLY - NO MACHINE POST)\n(ALL MOTIONS COMMENTED - VERIFY STOCK, CLAMPS AND TOOL ACCESS)\n(G21 G90 G17)\n");
    for (j, &(k, [x, y, z])) in path.moves.iter().enumerate() {
        let speed = [rapid, plunge, feed, rapid][k as usize];
        writeln!(
            csv,
            "{},{},{x:.5},{y:.5},{z:.5},{speed:.2}",
            j + 1,
            ["rapid", "plunge", "feed", "retract"][k as usize]
        )?;
        let g = if k == 0 || k == 3 { "G0" } else { "G1" };
        writeln!(nc, "({g} X{x:.4} Y{y:.4} Z{z:.4} F{speed:.2})")?;
    }
    fs::write(tmp.join("toolpath.csv"), csv)?;
    fs::write(tmp.join("simulation.nc"), nc)?;
    fs::write(
        tmp.join("field.json"),
        serde_json::to_vec(
            &json!({"moves":path.moves,"tool":tool,"stock":path.stock,"safe":path.safe}),
        )?,
    )?;
    let mut warnings=vec!["仅为平底刀从 +Z 方向粗加工的模拟，未计算夹具、刀柄、实际机床行程及反面加工。NC 只包含注释。"];
    if g.step[0].max(g.step[1]) > tool / 4. {
        warnings.push("采样间距相对刀径较大，刀路可能遗漏细节。");
    }
    Ok(
        json!({"method":"3-axis Z raster","diameter_mm":tool,"stock":path.stock,"safe_z_mm":path.safe,"passes":path.passes,"layers":path.layers,"points":path.moves.len(),
       "pitch_mm":path.pitch,"sample_mm":[g.step[0],g.step[1]],"length_mm":path.cutting+path.plunge+path.rapid,"feed_length_mm":path.cutting,"travel_mm":path.rapid,
       "minutes":path.rapid/rapid+path.cutting/feed+path.plunge/plunge,"warnings":warnings}),
    )
}
fn digest(folder: &Path) -> Result<V> {
    let mut out = json!({});
    for name in [
        "spec.json",
        "plan.json",
        "report.json",
        "part.step",
        "mesh.json",
    ] {
        out[name] = json!(hash(&fs::read(folder.join(name))?));
    }
    Ok(out)
}
pub fn dispatch(app: &App, op: &str, body: &V) -> Result<V> {
    let mode = op.strip_prefix("eng_").ok_or("命令错误")?;
    if mode == "describe" {
        return Ok(info());
    }
    let id = body["id"]
        .as_str()
        .filter(|s| policy::valid_id(s))
        .ok_or("无效零件 ID")?;
    let rev = body["revision"]
        .as_str()
        .filter(|s| policy::valid_revision(s, true))
        .ok_or("请指定已保存的零件版本")?;
    let folder = app.data.join("studio").join(id).join(rev);
    let root = app.data.join("studies").join(id).join(rev);
    if !folder.join("part.step").is_file() {
        return Err("找不到已保存的零件版本".into());
    }
    if mode == "runs" {
        let mut all = vec![];
        if root.is_dir() {
            for e in fs::read_dir(root)?.flatten() {
                let key = e.file_name().to_string_lossy().to_string();
                if !valid_job(&key) {
                    continue;
                }
                if let Ok(v) = read(&e.path().join("result.json")) {
                    all.push(json!({"job":key,"mode":v["mode"],"time_ms":v["time_ms"]}));
                }
            }
        }
        all.sort_by_key(|v| std::cmp::Reverse(v["time_ms"].as_u64()));
        return Ok(json!({"ok":true,"runs":all}));
    }
    if matches!(mode, "inspect" | "verify") {
        let job = body["job"]
            .as_str()
            .filter(|s| valid_job(s))
            .ok_or("无效任务号")?;
        let dir = root.join(job);
        let mut v = read(&dir.join("result.json"))?;
        if mode == "inspect" {
            v["folder"] = json!(dir);
            return Ok(v);
        }
        let mut bad = Vec::new();
        let recorded = read(&dir.join("manifest.json"))?;
        let outputs = if v["mode"] == "post"
            && v["engine"]
                .as_str()
                .is_some_and(|s| s.starts_with("AXIS 4."))
        {
            &["program.nc", "post.json"][..]
        } else {
            files(v["mode"].as_str().ok_or("任务类型错误")?)
        };
        for name in outputs
            .iter()
            .copied()
            .chain(["result.json", "input.json", "study.zip"])
        {
            if fs::read(dir.join(name))
                .map(|raw| recorded[name] != hash(&raw))
                .unwrap_or(true)
            {
                bad.push(name);
            }
        }
        let same = digest(&folder)? == v["source"];
        // A controller program and a tolerance study depend on a specific
        // immutable CAM/drawing job, including all of its original outputs.
        let upstream = match v["mode"].as_str() {
            Some("post") => Some("cam"),
            Some("gdt") => Some("drawing"),
            _ => None,
        };
        let linked = upstream.is_none_or(|kind| {
            v["summary"]["parent"] == v["options"][kind]
                && crate::quality::validate(&root, &folder, &v["options"], id, rev, kind)
                    .ok()
                    .and_then(|dir| fs::read(dir.join("manifest.json")).ok())
                    .is_some_and(|raw| v["summary"]["source_manifest"] == hash(&raw))
        });
        if !linked {
            bad.push("parent");
        }
        return Ok(
            json!({"ok":same&&bad.is_empty(),"source_match":same,"parent_match":linked,"changed":bad,"job":job,
                "message":if !linked{"上游 CAM 或图纸归档已变动、缺失或不再匹配源模型"}else if same&&bad.is_empty(){"源模型与归档校验一致"}else{"输入或输出已变化"}}),
        );
    }
    let options = body.get("options").cloned().unwrap_or_else(|| json!({}));
    ensure_inputs(&options, mode)?;
    let now = SystemTime::now().duration_since(UNIX_EPOCH)?;
    let job = format!("J{:016x}", now.as_nanos() as u64);
    let spec = read(&folder.join("spec.json"))?;
    let report = read(&folder.join("report.json"))?;
    let bbox: [f64; 6] = serde_json::from_value(report["bbox"].clone())?;
    let vol = report["volume_mm3"]
        .as_f64()
        .filter(|v| *v > 0.)
        .ok_or("无法读取体积")?;
    if report["valid"] != true || spec["id"] != id || spec["revision"] != rev {
        return Err("设计记录不一致".into());
    }
    let d = digest(&folder)?;
    let tmp = root.join(format!(".{job}"));
    fs::create_dir_all(&root)?;
    fs::create_dir(&tmp)?;
    let result = (|| -> Result<V> {
        let summary = match mode {
            "gdt" | "post" => crate::quality::run(mode, &tmp, &root, &folder, &options, id, rev)?,
            "multi" => coupled(&tmp, &folder, bbox, vol, &options)?,
            "fea" => fea(&tmp, &folder, bbox, vol, &options)?,
            "cam" => cam(&tmp, &folder, bbox, &options)?,
            "drawing" | "process" => {
                let projection =
                    app.worker("_projection", &json!({"id":id,"revision":rev,"view":mode}))?;
                if projection["ok"] != true {
                    return Err(projection["message"]
                        .as_str()
                        .unwrap_or("无法计算投影")
                        .to_owned()
                        .into());
                }
                if (projection["stats"]["volume_mm3"]
                    .as_f64()
                    .ok_or("STEP 体积读取失败")?
                    / vol
                    - 1.)
                    .abs()
                    > 0.00001
                {
                    return Err("STEP 和版本体积不一致".into());
                }
                sheet::generate(mode, &tmp, &options, &spec, &projection, bbox, vol)?
            }
            _ => return Err("未知工程操作".into()),
        };
        let target = root.join(&job);
        let names = files(mode)
            .iter()
            .copied()
            .chain(["input.json", "result.json", "study.zip"])
            .collect::<Vec<_>>();
        let mut out = json!({"ok":true,"revision":rev,"id":id,"name":spec["name"],"job":job,"mode":mode,"time_ms":now.as_millis() as u64,"actor":body["actor"],"options":options,
         "bbox":bbox,"volume_mm3":vol,"summary":summary,"files":names,"source":d,"engine":"WAO 7.0 / Rust + rustc-compat"});
        fs::write(tmp.join("input.json"), serde_json::to_vec_pretty(body)?)?;
        fs::write(tmp.join("result.json"), serde_json::to_vec_pretty(&out)?)?;
        let mut manifest = json!({});
        let mut zip = crate::archive::Archive::new();
        for name in names {
            if name == "study.zip" {
                continue;
            }
            let bytes = fs::read(tmp.join(name))?;
            manifest[name] = json!(hash(&bytes));
            zip.add(name, &bytes);
        }
        let bundle = zip.finish();
        manifest["study.zip"] = json!(hash(&bundle));
        fs::write(tmp.join("study.zip"), bundle)?;
        fs::write(tmp.join("manifest.json"), serde_json::to_vec(&manifest)?)?;
        if digest(&folder)? != d {
            return Err("源文件在运算期间已变化，结果已作废".into());
        }
        fs::rename(&tmp, &target)?;
        // Storage paths belong only in local API responses, never in portable dossiers.
        out["folder"] = json!(target);
        Ok(out)
    })();
    if result.is_err() {
        let _ = fs::remove_dir_all(&tmp);
    }
    result
}

fn coupled(tmp: &Path, folder: &Path, b: [f64; 6], vol: f64, o: &V) -> Result<V> {
    use crate::multi::{solve, Case, Field};
    let (mat, rho, ev, nuv) = material(o)?;
    let tag = o["material"].as_str().unwrap_or("steel");
    let [alpha, k, cp, sigma] = match tag {
        "aluminum" => [23., 167., 896., 2.5e7],
        "stainless" => [17., 16., 500., 1.4e6],
        "abs" => [85., 0.2, 1400., 0.],
        _ => [12., 50., 470., 6e6],
    };
    let res = number(o, "resolution", 20., 8., 64.)?;
    let duration = number(o, "duration", 0., 0., 86400.)?;
    let steps = number(o, "steps", if duration > 0. { 12. } else { 1. }, 1., 60.)?;
    if res.fract() != 0. || steps.fract() != 0. {
        return Err("网格和步数应为整数".into());
    }
    if duration > 0. && duration < 0.001 {
        return Err("瞬态分析的总时长至少为 0.001 秒".into());
    }
    if duration == 0. && steps != 1. {
        return Err("稳态分析请省略步数，或设为 1".into());
    }
    let fix = o["fixed"].as_str().unwrap_or("-X");
    let i = ["-X", "+X", "-Y", "+Y", "-Z", "+Z"]
        .iter()
        .position(|&v| v == fix)
        .ok_or("固定面无效")?;
    let force = if let Some(v) = o.get("force") {
        serde_json::from_value::<[f64; 3]>(v.clone())?
    } else {
        [0.; 3]
    };
    let temperature = |key| number(o, key, 20., -273.15, 3500.);
    let tip = if o.get("tip").is_some() {
        Some(temperature("tip")?)
    } else {
        None
    };
    let watts = number(
        o,
        "watts",
        if tip.is_some() {
            0.
        } else if tag == "abs" {
            0.01
        } else {
            5.
        },
        -1e6,
        1e6,
    )?;
    if tip.is_some() && watts != 0. {
        return Err("对侧温度和加热功率只能指定一项".into());
    }
    let flag = |name| {
        o.get(name)
            .map(|v| v.as_bool().ok_or("选项必须为布尔值"))
            .transpose()
            .map(|v| v.unwrap_or(false))
    };
    let refine_time = flag("refine_time")?;
    if refine_time && (steps > 30. || duration == 0.) {
        return Err("时间步对照需要瞬态分析和不超过 30 步的初始设置".into());
    }
    let volts = if o.get("volts").is_some() {
        Some(number(o, "volts", 0., -10000., 10000.)?)
    } else {
        None
    };
    if volts.is_some() && number(o, "amps", 0., -1e5, 1e5)? != 0. {
        return Err("请指定电压或电流中的一个".into());
    }
    let c = Case {
        rho_tc: number(o, "rho_tc", 0., -0.05, 0.05)?,
        k_tc: number(o, "k_tc", 0., -0.05, 0.05)?,
        young_tc: number(o, "young_tc", 0., -0.05, 0.05)?,
        emissivity: number(o, "emissivity", 0., 0., 1.)?,
        volts,
        restrained: flag("restrained")?,
        thermoelastic: flag("thermoelastic")?,
        e: number(o, "young", ev, 0.001, 1e7)?,
        nu: number(o, "poisson", nuv, -0.7, 0.48)?,
        alpha: number(o, "alpha", alpha, -200., 1000.)?,
        k: number(o, "k", k, 0.001, 5000.)?,
        density: number(o, "density", rho, 0.01, 1e5)?,
        cp: number(o, "cp", cp, 0.1, 1e5)?,
        sigma: number(o, "sigma", sigma, 0., 1e9)?,
        amps: number(o, "amps", 0., -1e5, 1e5)?,
        watts,
        h: number(o, "h", 10., 0., 1e6)?,
        ambient: temperature("ambient")?,
        root: temperature("root")?,
        tip,
        reference: temperature("reference")?,
        axis: i / 2,
        reverse: i % 2 == 1,
        total: force,
        duration,
        steps: steps as usize,
    };
    let compare = o
        .get("compare")
        .map(|v| v.as_bool().ok_or("compare 应为布尔值"))
        .transpose()?
        .unwrap_or(false);
    let g = scan(folder, b, res as usize, false)?;
    let r = solve(&g, &c)?;
    let s = &r.mechanics;
    let nrm = |a: &[f64; 3]| a[0].hypot(a[1]).hypot(a[2]);
    let peaks = |p: &Field| {
        let vm = p.mechanics.mises.iter().copied().fold(0., f64::max);
        let disp = p.mechanics.displacement.iter().map(nrm).fold(0., f64::max);
        let dt = p
            .temperature
            .iter()
            .map(|t| (t - c.reference).abs())
            .fold(0., f64::max);
        (vm, disp, dt)
    };
    let (vmax, umax, dt) = peaks(&r);
    let t = r.history.last().ok_or("无热分析结果")?;
    let error = 100. * (s.nodes.len() as f64 * g.step.iter().product::<f64>() / vol - 1.);
    let mut warnings=vec!["温变材料按单元平均温度估算。采用小变形准静力，未考虑几何更新、相变、接触、遮挡和材料失效。"];
    if c.thermoelastic {
        warnings.push("启用线性化热弹性反馈，初始位移假定为零，机械载荷首步施加，热容按定应变值。");
    }
    if duration > 0. {
        warnings.push("后向欧拉法。请减小时间步并对照结果，网格比较不检查时间离散误差。");
    }
    if error.abs() > 5. {
        warnings.push("体素体积偏差超过 5%，请加密网格。");
    }
    if umax > 0.03 * (b[3] - b[0]).min(b[4] - b[1]).min(b[5] - b[2]) {
        warnings.push("变形量较大，小变形假设可能不适用。");
    }
    if dt > 100. || (tag == "abs" && t.max > 65.) {
        warnings.push("温度变化或材料温度较高。需核对物性随温度变化及适用温度范围。");
    }
    let mut timecheck = V::Null;
    if refine_time {
        let fine = solve(
            &g,
            &Case {
                steps: c.steps * 2,
                ..c.clone()
            },
        )?;
        let (vm, u, dt2) = peaks(&fine);
        let tempdiff = fine
            .temperature
            .iter()
            .zip(&r.temperature)
            .map(|(x, y)| (x - y).abs())
            .fold(0., f64::max);
        let diff = |a: f64, b: f64| 100. * (a - b).abs() / b.abs().max(1e-10);
        let (sd, ud, td) = (
            diff(vmax, vm),
            diff(umax, u),
            100. * tempdiff / dt2.max(1e-10),
        );
        timecheck = json!({"fine_steps":2*c.steps,"temperature_change_K":tempdiff,"stress_change_pct":sd,"displacement_change_pct":ud,"temperature_change_pct":td});
        if sd > 10. || ud > 5. || td > 5. {
            warnings.push("两档时间步差异较大，请进一步缩小时间步。");
        }
    }
    let mut check = V::Null;
    if compare {
        let coarse = (res as usize * 2 / 3).max(6);
        let second = scan(folder, b, coarse, false).and_then(|sm| Ok(solve(&sm, &c)?));
        match second {
            Ok(low) => {
                let (vm, u, d) = peaks(&low);
                let diff = |x: f64, y: f64| 100. * (x - y).abs() / y.abs().max(1e-10);
                let (sd, ud, td) = (diff(vm, vmax), diff(u, umax), diff(d, dt));
                check = json!({"resolution":coarse,"coarse_cells":low.mechanics.nodes.len(),"coarse_von_mises_MPa":vm,
                    "coarse_displacement_mm":u,"coarse_delta_K":d,"stress_change_pct":sd,"displacement_change_pct":ud,"temperature_change_pct":td});
                if sd > 10. || ud > 5. || td > 5. {
                    warnings.push("两档网格差异较大，尚未确认收敛。请复核温度、位移与应力变化。");
                }
            }
            Err(_) => warnings.push("较粗网格无法求解，未完成网格敏感性对照。"),
        }
    }
    let mut csv = String::from("node,x_mm,y_mm,z_mm,voltage_V,temperature_C,ux_mm,uy_mm,uz_mm\n");
    for (i, &[x, y, z]) in s.coords.iter().enumerate() {
        let [u, v, w] = s.displacement[i];
        writeln!(
            csv,
            "{},{x},{y},{z},{},{},{u},{v},{w}",
            i + 1,
            r.voltage[i],
            r.temperature[i]
        )?;
    }
    fs::write(tmp.join("nodes.csv"), csv)?;
    let mut csv=String::from("element,x_mm,y_mm,z_mm,Jx_A_mm2,Jy_A_mm2,Jz_A_mm2,joule_W_mm3,qx_W_mm2,qy_W_mm2,qz_W_mm2,sx_MPa,sy_MPa,sz_MPa,txy_MPa,tyz_MPa,tzx_MPa,von_Mises_MPa\n");
    for (i, el) in s.nodes.iter().enumerate() {
        let [x, y, z] = [0, 1, 2].map(|j| s.coords[el[0]][j] + g.step[j] / 2.);
        let [jx, jy, jz] = r.current[i];
        let [qx, qy, qz] = r.heatflux[i];
        let [sx, sy, sz, xy, yz, zx] = s.stress[i];
        writeln!(
            csv,
            "{},{x},{y},{z},{jx},{jy},{jz},{},{qx},{qy},{qz},{sx},{sy},{sz},{xy},{yz},{zx},{}",
            i + 1,
            r.source[i],
            s.mises[i]
        )?;
    }
    fs::write(tmp.join("elements.csv"), csv)?;
    let mut csv=String::from("seconds,Tmin_C,Tmax_C,Tmean_C,input_W,root_out_W,tip_out_W,convective_out_W,storage_W,balance_W,radiation_W,joule_W,amps,iterations,delta_K,thermoelastic_W\n");
    for a in &r.history {
        writeln!(
            csv,
            "{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}",
            a.time,
            a.min,
            a.max,
            a.mean,
            a.applied,
            a.root_out,
            a.tip_out,
            a.convection,
            a.storage,
            a.balance,
            a.radiant,
            a.joule,
            a.amps,
            a.sweep,
            a.change,
            a.thermo
        )?;
    }
    fs::write(tmp.join("history.csv"), csv)?;
    let current: Vec<_> = r.current.iter().map(nrm).collect();
    let flux: Vec<_> = r.heatflux.iter().map(nrm).collect();
    fs::write(
        tmp.join("field.json"),
        serde_json::to_vec(
            &json!({"coords":s.coords,"displacement":s.displacement,"cells":s.nodes,
        "stress":s.mises,"fixed":s.fixed,"loaded":s.loaded,"temperature":r.temperature,"voltage":r.voltage,"flux":flux,"current":current,"joule":r.source,"thermal_frames":r.frames}),
        )?,
    )?;
    let electric = json!({"amps":r.amps,"ohm":r.ohm,"volts":r.amps*r.ohm.unwrap_or(0.),"joule_W":r.joule,
            "current_balance_A":r.amp_error,"max_current_A_mm2":current.iter().copied().fold(0.,f64::max),
            "iterations":r.electric_iterations,"relative_residual":r.electric_residual});
    let coupling = json!({"thermoelastic":c.thermoelastic,"thermoelastic_W":t.thermo,"rho_tc":c.rho_tc,"k_tc":c.k_tc,"young_tc":c.young_tc,"emissivity":c.emissivity,
        "restrained":c.restrained,"voltage_controlled":c.volts.is_some(),"iterations":r.iterations,
        "max_update_K":r.history.iter().map(|h|h.change).fold(0.,f64::max),"refinement":timecheck,
        "max_iterations_per_step":r.history.iter().map(|h|h.sweep).max(),"radiation_W":t.radiant});
    let heat = json!({"time_s":duration,"steps":c.steps,"root_C":c.root,"tip_C":c.tip,"initial_C":c.reference,"ambient_C":c.ambient,
            "h_W_m2K":c.h,"heater_W":c.watts,"max_C":t.max,"min_C":t.min,"mean_C":t.mean,
            "input_W":r.applied,"root_out_W":t.root_out,"tip_out_W":t.tip_out,"convection_W":t.convection,"storage_W":t.storage,
            "max_balance_error_W":r.max_imbalance,"peak_flux_W_mm2":flux.iter().copied().fold(0.,f64::max),
            "iterations":r.thermal_iterations,"relative_residual":r.thermal_residual,
            "history":r.history.iter().map(|a|[a.time,a.min,a.mean,a.max]).collect::<Vec<_>>()});
    Ok(json!({
        "method":"DC / Hex8 thermal / static elasticity","material":mat,"young_MPa":c.e,"poisson":c.nu,"alpha_um_mK":c.alpha,
        "conductivity_W_mK":c.k,"specific_heat_J_kgK":c.cp,"density_kg_m3":c.density,"conductivity_S_m":c.sigma,
        "fixed":fix,"force_N":force,"reaction_N":s.reaction,"max_von_mises_MPa":vmax,"max_displacement_mm":umax,"tip_mm":s.mean_tip,
        "strain_energy_Nmm":s.energy,"relative_residual":s.residual,"iterations":s.iter,"cells":s.nodes.len(),"nodes":s.coords.len(),
        "grid":g.n,"step_mm":g.step,"volume_error_pct":error,"mesh_check":check,
        "electrical":electric,"thermal":heat,"coupling":coupling,"warnings":warnings
    }))
}
