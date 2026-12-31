pub use crate::swrules::valid_rev;
use crate::{archive::Archive, policy, swrules, App, Result};
use serde_json::{json, Value as V};
use sha2::{Digest, Sha256};
use std::{
    fs,
    io::{Read, Write},
    os::windows::process::CommandExt,
    path::Path,
    process::{Command, Stdio},
    sync::Mutex,
    time::{Duration, Instant},
};
use tiny_http::Request;
static LOCK: Mutex<()> = Mutex::new(());
fn key(v: &V) -> Result<&str> {
    v["id"]
        .as_str()
        .filter(|s| policy::valid_id(s))
        .ok_or("请使用 1–24 位小写字母、数字、短横线或下划线，以字母开头".into())
}
fn read(p: &Path) -> Result<V> {
    Ok(serde_json::from_slice(&fs::read(p)?)?)
}
fn hash(p: &Path) -> Result<String> {
    Ok(format!("{:x}", Sha256::digest(fs::read(p)?)))
}
fn versions(dir: &Path) -> Result<Vec<String>> {
    let mut a = vec![];
    if dir.exists() {
        for e in fs::read_dir(dir)? {
            let e = e?;
            let k = e.file_name().to_string_lossy().into_owned();
            if valid_rev(&k) && e.path().join("manifest.json").exists() {
                a.push(k)
            }
        }
    }
    a.sort();
    Ok(a)
}
fn check(dir: &Path) -> Result<()> {
    let manifest = read(&dir.join("manifest.json"))?;
    let files = manifest.as_object().ok_or("无效索引")?;
    if !files.contains_key("summary.json") || !files.contains_key("package.zip") {
        return Err("索引不完整".into());
    }
    for (k, v) in files {
        if !(swrules::filename(k)
            || matches!(
                k.as_str(),
                "package.zip"
                    | "summary.json"
                    | "AXIS.step"
                    | "AXIS.pdf"
                    | "WAO.step"
                    | "WAO.pdf"
                    | "design.json"
                    | "preview.json"
                    | "sheet.png"
                    | "views.svg"
                    | "views.dxf"
            ))
            || hash(&dir.join(k))? != *v
        {
            return Err("原生归档校验失败，请检查版本文件".into());
        }
    }
    Ok(())
}
fn bridge(app: &App, req: V, independent: bool) -> Result<V> {
    let path = app.root.join(if independent {
        "engine/wao-io.exe"
    } else {
        "engine/SwBridge.exe"
    });
    if !path.is_file() {
        return Err("该独立版未附带桌面适配器，请使用独立模式。".into());
    }
    let mut p = Command::new(path)
        .current_dir(app.root.join("engine"))
        .creation_flags(0x08000000)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()?;
    p.stdin
        .take()
        .unwrap()
        .write_all(&serde_json::to_vec(&req)?)?;
    let mut stdout = p.stdout.take().unwrap();
    let thread = std::thread::spawn(move || {
        let mut out = vec![];
        (&mut stdout)
            .take(8 * 1024 * 1024)
            .read_to_end(&mut out)
            .map(|_| out)
    });
    let start = Instant::now();
    while p.try_wait()?.is_none() {
        if start.elapsed().as_secs() > 200 {
            let _ = p.kill();
            let _ = p.wait();
            return Err("原生文档处理超时，未提交此版本。".into());
        }
        std::thread::sleep(Duration::from_millis(120));
    }
    let r: V = serde_json::from_slice(&thread.join().map_err(|_| "桥进程通信失败")??)
        .map_err(|_| "无法读取文档进程结果，文件可能不兼容、数据过大或适配器不可用")?;
    if r["ok"] != true {
        return Err(r["message"]
            .as_str()
            .unwrap_or("文档处理失败")
            .to_string()
            .into());
    }
    Ok(r)
}
fn files(p: &Path) -> Result<Vec<String>> {
    let mut f = vec![];
    for e in fs::read_dir(p)? {
        let e = e?;
        let k = e.file_name().into_string().map_err(|_| "无法识别文件名")?;
        if swrules::filename(&k) && e.file_type()?.is_file() {
            f.push(k)
        }
    }
    f.sort();
    Ok(f)
}
// Both documents remain in a private staging directory until all checks pass.
fn linked_edit(app: &App, stage: &Path, model: &str, edit: &V) -> Result<V> {
    let work = stage.join("linked-rebuild");
    fs::create_dir(&work)?;
    let filename = work.join(model);
    fs::copy(stage.join(model), &filename)?;
    let part = bridge(app, json!({"file":model,"folder":work,"edit":edit}), true)?;
    let solid = app.worker("_native_model", &json!({"folder":work}))?;
    if part["verified"] != true
        || solid["ok"] != true
        || solid["solids"] != 1
        || !work.join("WAO.step").is_file()
        || solid["equations"]
            .as_array()
            .is_some_and(|xs| xs.iter().any(|x| x["changed"] == true))
    {
        return Err("关联模型无法独立重建或有方程联动，未提交图纸".into());
    }
    let synced = bridge(
        app,
        json!({"file":model,"folder":work,"action":"synchronize","target":solid}),
        true,
    )?;
    let check = bridge(app, json!({"file":model,"folder":work,"stale":true}), true)?;
    if synced["cache"]["status"] != "refreshed"
        || check["nativeVolume"] != synced["cache"]["native_mm3"]
        || check["records"] != part["records"]
        || check["dimensions"] != part["dimensions"]
    {
        return Err("关联零件重开校验失败".into());
    }
    let digest = hash(&filename)?;
    fs::copy(&filename, stage.join(model))?;
    fs::remove_dir_all(work)?;
    Ok(
        json!({"file":model,"sha256":digest,"cache":synced["cache"],"step_error_mm3":solid["step_error_mm3"],"dimensions":part["dimensions"]}),
    )
}
fn publish(app: &App, args: &V, first: bool, build: bool) -> Result<V> {
    let _guard = LOCK.try_lock().map_err(|_| "原生桥正忙，请稍后重试")?;
    let id = key(args)?;
    let root = app.data.join("native").join(id);
    let mut hist = versions(&root)?;
    let base = hist.last().cloned().unwrap_or_default();
    if (first && !base.is_empty()) || (!first && (base.is_empty() || args["base"] != base)) {
        return Err("原生版本冲突，请重新打开最新版本".into());
    }
    let idx = hist.len() + 1;
    if idx > 9999 {
        return Err("版本已满".into());
    }
    let rev = format!("N{idx:04}");
    let restore = !first && args["edit"]["type"] == "restore";
    let origin = if restore {
        check(&root.join(&base))?;
        let from = args["edit"]["revision"]
            .as_str()
            .filter(|x| valid_rev(x) && *x != base && hist.iter().any(|q| q == x))
            .ok_or("请选择已保存的历史版本")?;
        root.join(from)
    } else if first {
        app.data.join("native-stage").join(id)
    } else {
        root.join(&base)
    };
    let independent = !build
        && if first {
            match args["engine"].as_str() {
                None | Some("rust") => true,
                Some("desktop") => false,
                _ => return Err("未知原生引擎".into()),
            }
        } else {
            read(&origin.join("summary.json"))?["engine"] == "rust"
        };
    let main = if build {
        format!("{id}.SLDPRT")
    } else if first {
        args["file"].as_str().ok_or("请指定主文件")?.to_owned()
    } else {
        check(&origin)?;
        let r = read(&origin.join("summary.json"))?;
        if !independent {
            swrules::validate(&args["edit"], &r)?;
        } else if !args["edit"].is_object() {
            return Err("请选择可编辑记录".into());
        }
        r["file"].as_str().ok_or("主文件记录损坏")?.to_owned()
    };
    let available = if build { vec![] } else { files(&origin)? };
    let names = if build {
        vec![main.clone()]
    } else if first {
        let requested = args["files"]
            .as_array()
            .ok_or("请提供本次选中的文件名列表")?;
        let mut chosen = vec![];
        for file in requested {
            let name = file.as_str().ok_or("文件名错误")?.to_owned();
            if !available.contains(&name) || chosen.contains(&name) {
                return Err("关联文件不存在或重复".into());
            }
            chosen.push(name)
        }
        chosen
    } else {
        let prior = read(&origin.join("summary.json"))?;
        let expected = prior["hashes"].as_object().ok_or("原生索引不完整")?;
        if available.iter().any(|x| !expected.contains_key(x)) {
            return Err("关联文件清单已变化".into());
        }
        available
    };
    if !names.contains(&main) || names.len() > 128 {
        return Err("缺少主文件或关联文件过多".into());
    }
    let new = root.join(&rev);
    fs::create_dir_all(&root)?;
    let tmp = root.join(format!(".{}-{}", rev, std::process::id()));
    fs::create_dir(&tmp)?;
    let result = (|| -> Result<V> {
        let mut before = json!({});
        for n in &names {
            if build {
                continue;
            }
            let src = origin.join(n);
            before[n] = json!(hash(&src)?);
            fs::copy(src, tmp.join(n))?;
        }
        let mut req = json!({"folder":tmp,"file":main,"export":"yes"});
        if !first && !restore {
            req["edit"] = args["edit"].clone();
        }
        let mut source = None;
        if build {
            let part = args["part"]
                .as_str()
                .filter(|s| policy::valid_id(s))
                .ok_or("需要有效的零件编号")?;
            let rev = args["revision"]
                .as_str()
                .filter(|s| policy::valid_revision(s, true))
                .ok_or("请选择明确的零件版本")?;
            let dir = app.data.join("studio").join(part).join(rev);
            let result = app.worker("studio_verify", &json!({"id":part,"revision":rev}))?;
            if result["ok"] != true || result["step"]["valid"] != true {
                return Err("源零件 STEP 核验未通过".into());
            }
            let plan = read(&dir.join("plan.json"))?;
            req["ops"] = swrules::reconstruct(&plan)?;
            req["action"] = json!("build");
            let step = dir.join("part.step");
            before["part.step"] = json!(hash(&step)?);
            before["plan.json"] = json!(hash(&dir.join("plan.json"))?);
            source = Some(step);
        }
        if independent {
            req["files"] = json!(names);
            req["stale"] = json!(!first && read(&origin.join("summary.json"))?["stale"] == true);
        }
        let op = &args["edit"];
        let linked =
            if !first && independent && op["type"] == "drawingRefresh" && !op["partEdit"].is_null()
            {
                let name = op["model"].as_str().ok_or("缺少关联零件名")?;
                let prior = read(&origin.join("summary.json"))?;
                if !main.to_ascii_lowercase().ends_with(".slddrw")
                    || !name.to_ascii_lowercase().ends_with(".sldprt")
                    || !names.iter().any(|n| n == name)
                    || op["partEdit"]["type"] != "dimension"
                    || !prior["drawing_links"].as_array().is_some_and(|v| {
                        v.iter().any(|x| {
                            x["model"]
                                .as_str()
                                .is_some_and(|s| s.eq_ignore_ascii_case(name))
                        })
                    })
                {
                    return Err("只允许修改本图引用的已归档零件驱动尺寸".into());
                }
                linked_edit(app, &tmp, name, &op["partEdit"])?
            } else {
                V::Null
            };
        let mut r = bridge(app, req, independent)?;
        if !linked.is_null() {
            r["linked_part"] = linked.clone();
        }
        if restore {
            if !independent {
                return Err("仅独立项目可恢复历史版本".into());
            }
            r["verified"] = json!(true);
        }
        r["engine"] = json!(if independent { "rust" } else { "desktop" });
        if independent && main.to_ascii_lowercase().ends_with(".sldprt") {
            let model = app.worker("_native_model", &json!({"folder":tmp}))?;
            if model["ok"] == true && model["solids"] == 1 && tmp.join("WAO.step").is_file() {
                r["configurationFlag"] = r["stale"].clone();
                let changing = !first
                    && !restore
                    && matches!(args["edit"]["type"].as_str(), Some("dimension" | "repair"));
                let driven = model["equations"]
                    .as_array()
                    .is_some_and(|eqs| eqs.iter().any(|eq| eq["changed"] == true));
                if changing && driven {
                    return Err("方程从属值需要联动写回，已中止本次修改".into());
                }
                if changing {
                    let mut request = json!({"folder":tmp,"file":main,"files":names,"edit":args["edit"],"variant":args["edit"]["variant"],"action":"synchronize","target":model});
                    let state = &args["edit"]["variantRevision"];
                    let mut history_source = None;
                    if !state.is_null() {
                        let rev = state
                            .as_str()
                            .filter(|s| valid_rev(s) && hist.iter().any(|v| v == s) && *s != base)
                            .ok_or("请选择本项目已存的不同版本")?;
                        if !request["variant"].is_null() || args["edit"]["type"] != "dimension" {
                            return Err("只能选择一种跨拓扑参考".into());
                        }
                        let dir = root.join(rev);
                        check(&dir)?;
                        let past = read(&dir.join("summary.json"))?;
                        let sha = hash(&dir.join(&main))?;
                        if past["file"] != main
                            || past["hashes"][&main] != sha
                            || past["engine"] != "rust"
                        {
                            return Err("历史主文件校验失败".into());
                        }
                        let alias = format!("axis-reference-{rev}.SLDPRT");
                        let path = tmp.join(&alias);
                        fs::OpenOptions::new()
                            .create_new(true)
                            .write(true)
                            .open(&path)?
                            .write_all(&fs::read(dir.join(&main))?)?;
                        if hash(&path)? != sha {
                            return Err("历史副本校验失败".into());
                        }
                        request["files"].as_array_mut().unwrap().push(json!(alias));
                        request["variant"] = json!(alias);
                        history_source = Some((path, rev, sha));
                    }
                    let synced = bridge(app, request, true)
                        .map_err(|e| format!("无法验证原生实体缓存，未保存。{e}"))?;
                    r["cache"] = synced["cache"].clone();
                    if let Some((path, rev, sha)) = history_source {
                        fs::remove_file(path)?;
                        r["cache"]["topology"]["source"] = json!(rev);
                        r["cache"]["topology"]["reference_sha256"] = json!(sha);
                    }
                    r["nativeVolume"] = r["cache"]["native_mm3"].clone();
                    r["stale"] = json!(false);
                    if args["edit"]["type"] == "repair" && r["cache"]["status"] != "refreshed" {
                        return Err("原生实体已经一致，无需修复".into());
                    }
                    if r["cache"]["status"] == "refreshed" {
                        let final_read = bridge(
                            app,
                            json!({"folder":tmp,"file":main,"files":names,"stale":true}),
                            true,
                        )?;
                        if final_read["nativeVolume"] != r["nativeVolume"]
                            || final_read["records"] != r["records"]
                            || final_read["dimensions"] != r["dimensions"]
                        {
                            return Err("保存后重开实体或设计记录变化，已中止".into());
                        }
                        for k in [
                            "diagnostics",
                            "loss_count",
                            "sketches",
                            "horizontalFaces",
                            "faces",
                            "edges",
                            "vertices",
                            "bodies",
                            "spline_profiles",
                        ] {
                            r[k] = final_read[k].clone();
                        }
                    }
                } else if let Some(native) = r["nativeVolume"].as_f64() {
                    let target = model["volume"].as_f64().ok_or("缺少实体体积")?;
                    let stale = (native - target).abs() > 0.0001;
                    r["stale"] = json!(stale);
                    r["cache"] = json!({"status":if stale{"outdated"}else{"volume_matched"},"native_mm3":native,"error_mm3":(native-target).abs()});
                } else {
                    r["cache"] = json!({"status":"unverified","reason":r["cacheDiagnostic"]});
                }
                r["rebuild"] = model;
                r["exchange"] = json!("WAO.step")
            } else if matches!(args["edit"]["type"].as_str(), Some("dimension" | "repair")) {
                return Err(format!(
                    "修改后无法重建单实体，已撤销。{}",
                    model["message"].as_str().unwrap_or("请检查尺寸与特征")
                )
                .into());
            } else {
                r["rebuildWarning"] = model["message"].clone();
                if let Some(dims) = r["dimensions"].as_array_mut() {
                    for d in dims {
                        d["editable"] = json!(false)
                    }
                }
            }
        }
        if let Some(step) = source {
            let cmp = app.worker(
                "_compare_native",
                &json!({"original":step,"native":tmp.join("WAO.step")}),
            )?;
            if cmp["ok"] != true
                || before["part.step"] != hash(&step)?
                || before["plan.json"] != hash(&step.with_file_name("plan.json"))?
            {
                return Err(format!("原生重建几何核对失败，未入库。{}", cmp).into());
            }
            r["comparison"] = cmp;
            r["verified"] = json!(true);
            r["sourcePart"] = json!({"id":args["part"],"revision":args["revision"]});
        }
        if !first && r["verified"] != true {
            return Err("重开校验未完成".into());
        }
        r["id"] = json!(id);
        r["revision"] = json!(rev);
        r["base"] = json!(base);
        r["file"] = json!(main);
        r["sourceHashes"] = before.clone();
        r["edit"] = args["edit"].clone();
        r["actor"] = args["actor"].clone();
        r["time_ms"] = json!(std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)?
            .as_millis() as u64);
        let mut manifest = json!({});
        let mut zip = Archive::new();
        for n in &names {
            if !build && before[n] != hash(&origin.join(n))? {
                return Err("源文件已变化，停止发布".into());
            }
            let p = tmp.join(n);
            manifest[n] = json!(hash(&p)?);
            if !build
                && (first || restore || *n != main)
                && manifest[n] != before[n]
                && !(linked["file"] == *n && linked["sha256"] == manifest[n])
            {
                return Err("关联文件发生非预期修改，已取消".into());
            }
            zip.add(n, &fs::read(p)?)
        }
        for n in [
            "WAO.step",
            "WAO.pdf",
            "AXIS.step",
            "AXIS.pdf",
            "design.json",
            "preview.json",
            "sheet.png",
            "views.svg",
            "views.dxf",
        ] {
            let p = tmp.join(n);
            if p.exists() {
                manifest[n] = json!(hash(&p)?);
                zip.add(n, &fs::read(p)?)
            }
        }
        r["hashes"] = manifest.clone();
        let raw = serde_json::to_vec_pretty(&r)?;
        zip.add("summary.json", &raw);
        fs::write(tmp.join("summary.json"), raw)?;
        fs::write(tmp.join("package.zip"), zip.finish())?;
        for n in ["summary.json", "package.zip"] {
            manifest[n] = json!(hash(&tmp.join(n))?)
        }
        fs::write(
            tmp.join("manifest.json"),
            serde_json::to_vec_pretty(&manifest)?,
        )?;
        check(&tmp)?;
        for attempt in 0..=80 {
            match fs::rename(&tmp, &new) {
                Ok(()) => break,
                Err(e) if attempt < 80 && matches!(e.raw_os_error(), Some(5 | 32)) => {
                    std::thread::sleep(Duration::from_millis(150))
                }
                Err(e) => return Err(e.into()),
            }
        }
        hist.push(rev);
        r["history"] = json!(hist);
        Ok(r)
    })();
    if result.is_err() {
        let _ = fs::remove_dir_all(tmp);
    }
    if first && !build && result.is_ok() {
        let _ = fs::remove_dir_all(origin);
    }
    result
}
pub fn dispatch(app: &App, op: &str, args: &V) -> Result<V> {
    let dir = app.data.join("native");
    if op == "native_list" {
        let mut projects = vec![];
        if dir.exists() {
            for e in fs::read_dir(&dir)? {
                let e = e?;
                let id = e.file_name().to_string_lossy().into_owned();
                if !policy::valid_id(&id) {
                    continue;
                }
                if let Some(latest) = versions(&e.path())?.last() {
                    let r = read(&e.path().join(latest).join("summary.json"))?;
                    projects.push(json!({"id":id,"revision":latest,"file":r["file"]}));
                }
            }
        }
        return Ok(
            json!({"ok":true,"projects":projects,"desktopAdapter":app.root.join("engine/SwBridge.exe").is_file()}),
        );
    }
    if op == "native_build" {
        return publish(app, args, true, true);
    }
    if op == "native_commit" {
        return publish(app, args, false, false);
    }
    let id = key(args)?;
    let root = dir.join(id);
    let hist = versions(&root)?;
    let rev = args["revision"]
        .as_str()
        .or_else(|| hist.last().map(String::as_str))
        .filter(|x| valid_rev(x))
        .ok_or("无有效原生版本")?;
    let p = root.join(rev);
    check(&p)?;
    if op == "native_verify" {
        return Ok(json!({"ok":true,"id":id,"revision":rev,"hashes":true}));
    }
    let mut r = read(&p.join("summary.json"))?;
    r["history"] = json!(hist);
    Ok(r)
}
pub fn open_files(app: &App, params: &[String]) -> Result<V> {
    let id = params
        .first()
        .filter(|k| policy::valid_id(k))
        .ok_or("需要新项目编号和原生文件路径")?;
    if !(2..=129).contains(&params.len()) {
        return Err("选择 1 至 128 个本地文件".into());
    }
    let base = app.data.join("native-stage");
    fs::create_dir_all(&base)?;
    let folder = base.join(id);
    fs::create_dir(&folder)?;
    let result = (|| -> Result<V> {
        let mut names = vec![];
        let mut used = 0;
        for arg in &params[1..] {
            let p = Path::new(arg);
            let name = p
                .file_name()
                .and_then(|x| x.to_str())
                .filter(|x| swrules::filename(x))
                .ok_or("不支持的原生文件名")?;
            let size = fs::metadata(p)?.len();
            used += size;
            if !(512..=96 * 1024 * 1024).contains(&size) || used > 256 * 1024 * 1024 {
                return Err("原生文件过大或不完整".into());
            }
            let data = fs::read(p)?;
            if data.len() as u64 != size {
                return Err("读取期间源文件变化".into());
            }
            fs::File::create_new(folder.join(name))?.write_all(&data)?;
            names.push(name);
        }
        publish(
            app,
            &json!({"engine":"rust","actor":"CLI","id":id,"files":names,"file":names[0]}),
            true,
            false,
        )
    })();
    if result.is_err() {
        let _ = fs::remove_dir_all(folder);
    }
    result
}
pub fn primary(app: &App, k: &str, rev: &str) -> Result<(std::path::PathBuf, String)> {
    let dir = app.data.join("native").join(k).join(rev);
    check(&dir)?;
    let record = read(&dir.join("summary.json"))?;
    let name = record["file"]
        .as_str()
        .filter(|q| swrules::filename(q))
        .ok_or("主文档记录损坏")?;
    let file = dir.join(name);
    if record["hashes"][name] != hash(&file)? {
        return Err("主文档已变化".into());
    }
    Ok((
        file,
        format!(
            "{}-{}.{}",
            k,
            rev,
            name.rsplit('.').next().unwrap().to_ascii_uppercase()
        ),
    ))
}
pub fn request(app: &App, path: &str, req: &mut Request) -> Result<V> {
    if path == "/native-upload" {
        let _guard = LOCK.try_lock().map_err(|_| "正在操作原生文档")?;
        let header = |k: &'static str| {
            req.headers()
                .iter()
                .find(|x| x.field.equiv(k))
                .map(|x| x.value.as_str().to_owned())
                .unwrap_or_default()
        };
        let id = header("X-Project");
        let raw = header("X-File");
        let filename = url::form_urlencoded::parse(format!("file={raw}").as_bytes())
            .next()
            .ok_or("文件名错误")?
            .1
            .into_owned();
        if !swrules::filename(&filename)
            || !policy::valid_id(&id)
            || !versions(&app.data.join("native").join(&id))?.is_empty()
        {
            return Err("不支持的文件名或项目编号已使用".into());
        }
        let folder = app.data.join("native-stage").join(id);
        fs::create_dir_all(&folder)?;
        let n = req
            .body_length()
            .filter(|s| (512..=96 * 1024 * 1024).contains(s))
            .ok_or("仅支持 512 B 至 96 MiB 的原生文件")?;
        let f = files(&folder)?;
        let used = f.iter().try_fold(0u64, |v, k| {
            fs::metadata(folder.join(k)).map(|m| v + m.len())
        })?;
        if f.len() >= 128 || used + n as u64 > 256 * 1024 * 1024 {
            return Err("每组最多 128 个文件、256 MiB".into());
        }
        let mut bytes = vec![];
        req.as_reader()
            .take((n + 1) as u64)
            .read_to_end(&mut bytes)?;
        if bytes.len() != n
            || (!bytes.starts_with(&[0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1])
                && bytes[4..8] != [0, 0, 0, 4])
        {
            return Err("文件不完整或不是受支持的 SOLIDWORKS 复合文档".into());
        }
        let p = folder.join(&filename);
        if p.exists() {
            if fs::read(&p)? != bytes {
                return Err("文件名冲突，请使用新项目编号".into());
            }
        } else {
            fs::File::create_new(&p)?.write_all(&bytes)?;
        }
        return Ok(json!({"ok":true,"file":filename,"bytes":n}));
    }
    if req.body_length().is_none_or(|n| n > 65536) {
        return Err("请求过大".into());
    }
    let mut v: V = serde_json::from_reader(req.as_reader().take(65537))?;
    if !v.is_object() {
        return Err("无效请求".into());
    }
    v["actor"] = json!("工作台");
    if path == "/native-open" {
        return publish(app, &v, true, false);
    }
    let a = dispatch(app, "native_inspect", &v)?;
    if !a["file"]
        .as_str()
        .is_some_and(|q| q.to_lowercase().ends_with(".sldprt"))
    {
        return Err("仅可转换单实体零件".into());
    }
    if a["engine"] == "rust" && v["mode"] == "history" {
        let dest = v["target"]
            .as_str()
            .filter(|q| policy::valid_id(q))
            .ok_or("请指定新的零件编号")?;
        if !a["rebuild"]["features"].is_array() {
            return Err("未能转换为可编辑设计".into());
        }
        return Ok(app.call("studio_commit",json!({"id":dest,"name":a["file"],"features":a["rebuild"]["features"],"note":format!("{} / {} 从原生草图和拉伸重建，约束、配置与原始记录请查阅原生归档",key(&a)?,a["revision"])}),"工作台"));
    }
    if !matches!(a["exchange"].as_str(),Some("WAO.step" | "AXIS.step")) || (a["stale"] == true && a["rebuild"]["ok"] != true) {
        return Err("没有通过核验的最新 STEP，不能将缓存几何转成新模型。".into());
    }
    let p = app
        .data
        .join("native")
        .join(key(&a)?)
        .join(a["revision"].as_str().unwrap_or_default())
        .join(a["exchange"].as_str().ok_or("缺少 STEP 文件")?);
    if fs::metadata(&p)?.len() > 12 * 1024 * 1024 {
        return Err("STEP 超过 12 MiB".into());
    }
    let asset = hash(&p)?;
    let home = app.data.join("imports");
    fs::create_dir_all(&home)?;
    let out = home.join(format!("{asset}.step"));
    if !out.exists() {
        fs::copy(p, &out)?;
    }
    let dest = v["target"]
        .as_str()
        .filter(|q| policy::valid_id(q))
        .ok_or("请输入新的零件编号")?;
    Ok(app.call("studio_commit",json!({"id":dest,"name":a["file"],"features":[{"op":"add","shape":"step","asset":asset,"name":"SOLIDWORKS 基体"}],"note":format!("{} / {} 原生文档派生",key(&a)?,a["revision"])}),"工作台"))
}
