use crate::{ai, catalog, err, policy, App, Result};
use serde_json::{json, Value as V};
use sha2::{Digest, Sha256};
use std::{
    env, fs,
    io::{Read, Write},
    process::Command,
    sync::{Arc, Mutex},
    thread,
    time::{Duration, Instant},
};
use tiny_http::{Header, Method, Request, Response, Server};

fn send(r: Request, status: u16, mime: &str, body: Vec<u8>, download: Option<String>) {
    let mut res = Response::from_data(body).with_status_code(status);
    for (key,value) in [
        ("Content-Type",mime),("Cache-Control","no-store"),("X-Content-Type-Options","nosniff"),
        ("Referrer-Policy","no-referrer"),("Cross-Origin-Resource-Policy","same-origin"),
        ("Content-Security-Policy","default-src 'self'; img-src 'self' data: blob:; script-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'"),
    ]{res.add_header(Header::from_bytes(key,value).unwrap());}
    if let Some(name) = download {
        res.add_header(
            Header::from_bytes(
                "Content-Disposition",
                format!("attachment; filename=\"{name}\""),
            )
            .unwrap(),
        );
    }
    let _ = r.respond(res);
}
fn reply(r: Request, status: u16, mut obj: V) {
    if header(&r, "X-WAO") == Some("workbench") && header(&r, "X-WAO-Language") == Some("en") {
        crate::language::present(r.url().split('?').next().unwrap_or(""), &mut obj);
    }
    send(
        r,
        status,
        "application/json; charset=utf-8",
        obj.to_string().into_bytes(),
        None,
    );
}
fn header<'a>(r: &'a Request, field: &'static str) -> Option<&'a str> {
    r.headers()
        .iter()
        .find(|x| x.field.equiv(field))
        .map(|x| x.value.as_str())
}
fn import_step(r: &mut Request, app: &App) -> Result<V> {
    const MAX: usize = 12 * 1024 * 1024;
    let len = r
        .body_length()
        .filter(|n| (64..=MAX).contains(n))
        .ok_or("STEP 文件大小需为 64 字节至 12 MiB")?;
    let mut bytes = Vec::with_capacity(len);
    r.as_reader().take(MAX as u64 + 1).read_to_end(&mut bytes)?;
    let prefix = String::from_utf8_lossy(&bytes[..bytes.len().min(256)]);
    if bytes.len() != len
        || !prefix
            .trim_start_matches('\u{feff}')
            .trim_start()
            .starts_with("ISO-10303-21;")
        || !bytes.windows(17).any(|v| v == b"END-ISO-10303-21;")
        || bytes.contains(&0)
    {
        return Err("文件不符合 STEP Part 21 格式".into());
    }
    let asset = format!("{:x}", Sha256::digest(&bytes));
    let folder = app.data.join("imports");
    fs::create_dir_all(&folder)?;
    let output = folder.join(format!("{asset}.step"));
    if !output.exists() {
        let tag = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)?
            .as_nanos();
        let stage = folder.join(format!(".{asset}-{tag}.tmp"));
        let mut f = fs::File::create_new(&stage)?;
        f.write_all(&bytes)?;
        f.sync_all()?;
        drop(f);
        if let Err(e) = fs::rename(&stage, &output) {
            let _ = fs::remove_file(&stage);
            if !output.exists() {
                return Err(e.into());
            }
        }
    }
    Ok(json!({"ok":true,"asset":asset,"bytes":len}))
}
fn handle(mut r: Request, app: &App, port: u16) {
    let host = header(&r, "Host").unwrap_or_default();
    if (host != format!("127.0.0.1:{port}") && host != format!("localhost:{port}"))
        || header(&r, "Origin").is_some_and(|v| v != format!("http://{host}"))
        || header(&r, "Sec-Fetch-Site").is_some_and(|s| s == "cross-site")
    {
        return reply(r, 403, err("FORBIDDEN", "仅接受本机请求"));
    }
    let raw = r.url().to_owned();
    let (path, query) = raw.split_once('?').unwrap_or((&raw, ""));
    if r.method() == &Method::Post {
        if path == "/ui-language" {
            if header(&r, "Origin").is_none() || header(&r, "X-WAO") != Some("workbench") {
                return reply(r, 403, err("FORBIDDEN", "Local workbench only"));
            }
            let lang = match header(&r, "X-WAO-Language") {
                Some("zh") => "zh",
                Some("en") => "en",
                _ => return reply(r, 400, err("LANGUAGE", "Expected en or zh")),
            };
            if fs::write(app.home.join("ui-language"), lang).is_err() {
                return reply(r, 500, err("LANGUAGE", "Unable to save preference"));
            }
            return reply(r, 200, json!({"language":lang}));
        }
        if matches!(path, "/native-upload" | "/native-open" | "/native-exchange") {
            if header(&r, "X-WAO") != Some("workbench") || header(&r, "Origin").is_none() {
                return reply(r, 403, err("FORBIDDEN", "仅限本机工作台"));
            }
            let result = crate::native::request(app, path, &mut r)
                .unwrap_or_else(|e| err("NATIVE_ERROR", &e.to_string()));
            return reply(r, 200, result);
        }
        if path == "/import-step" {
            if header(&r, "X-WAO") != Some("workbench")
                || header(&r, "Origin").is_none()
                || header(&r, "Content-Type") != Some("application/octet-stream")
            {
                return reply(r, 403, err("FORBIDDEN", "请从本机工作台导入 STEP"));
            }
            let data =
                import_step(&mut r, app).unwrap_or_else(|e| err("IMPORT_ERROR", &e.to_string()));
            return reply(r, 200, data);
        }
        let Some(op) = path.strip_prefix("/api/") else {
            return reply(r, 404, json!({"ok":false}));
        };
        if !header(&r, "Content-Type").is_some_and(|t| {
            t.split(';')
                .next()
                .unwrap_or("")
                .trim()
                .eq_ignore_ascii_case("application/json")
        }) || !matches!(r.body_length(), Some(2..=1048576))
        {
            return reply(r, 400, err("BAD_JSON", "请使用最大 1 MiB 的 JSON 对象"));
        }
        let mut payload = Vec::new();
        if r.as_reader()
            .take(1048577)
            .read_to_end(&mut payload)
            .is_err()
        {
            return;
        }
        let Ok(body) = serde_json::from_slice::<V>(&payload) else {
            return reply(r, 400, err("BAD_JSON", "无效 JSON"));
        };
        let ui = header(&r, "X-WAO") == Some("workbench");
        if op == "assist" {
            if !ui || header(&r, "Origin").is_none() {
                return reply(r, 403, err("FORBIDDEN", "仅允许工作台发起模型请求"));
            }
            let v = ai::generate(app, &body, header(&r, "X-WAO-Language") == Some("en")).unwrap_or_else(|e| err("MODEL_ERROR", &e.to_string()));
            return reply(r, 200, v);
        }
        if !policy::OPS.iter().any(|a| a.0 == op) {
            return reply(r, 404, err("UNKNOWN", "未知命令"));
        }
        let v = app.call(op, body, if ui { "工作台" } else { "HTTP" });
        return reply(r, 200, v);
    }
    if r.method() != &Method::Get {
        return reply(r, 405, json!({"ok":false}));
    }
    match path {
        "/ping" => return reply(r, 200, json!({"app":"wao-7","version":env!("CARGO_PKG_VERSION")})),
        "/local.json" => {
            return reply(
                r,
                200,
                json!({"command":env::current_exe().ok(),"data":app.data,"tools":policy::OPS.len(),"desktopAdapter":app.root.join("engine/SwBridge.exe").is_file()}),
            )
        }
        "/openapi.json" => {
            return send(
                r,
                200,
                "application/json",
                catalog::openapi(app, port).to_string().into_bytes(),
                (query == "download").then(|| "WAO-openapi.json".to_owned()),
            )
        }
        "/samples.json" => {
            return reply(
                r,
                200,
                V::Array(
                    [
                        include_str!("../examples/pulley.json"),
                        include_str!("../examples/heat-sink.json"),
                        include_str!("../examples/split-clamp.json"),
                    ]
                    .iter()
                    .map(|v| serde_json::from_str(v).unwrap())
                    .collect(),
                ),
            )
        }
        _ => {}
    }
    let split: Vec<_> = path.split('/').collect();
    let (file, label) = match split.as_slice() {
        ["", ""] => (app.root.join("web/index.html"), "wao".to_string()),
        ["", name]
            if matches!(
                *name,
                "index.html"
                    | "language.css"
                    | "language.js"
                    | "style.css"
                    | "app.js"
                    | "viewer.js"
                    | "vendor.js"
                    | "favicon.svg"
                    | "studio.html"
                    | "studio.js"
                    | "showcase.js"
                    | "surface.html"
                    | "surface.js"
                    | "surface.css"
                    | "linkage.html"
                    | "linkage.js"
                    | "linkage.css"
                    | "machine.html"
                    | "machine.js"
                    | "machine.css"
                    | "spatial.html"
                    | "spatial.js"
                    | "spatial.css"
                    | "native.html"
                    | "native.js"
                    | "native-preview.js"
                    | "native.css"
                    | "quality.html"
                    | "quality.js"
                    | "quality.css"
                    | "studio.css"
                    | "studio-viewer.js"
                    | "assist.js"
                    | "assist.css"
                    | "assembly.html"
                    | "assembly.js"
                    | "assembly.css"
                    | "manufacture.html"
                    | "manufacture.js"
                    | "manufacture.css"
                    | "sketch.js"
                    | "sketch.css"
                    | "engineering.html"
                    | "engineering.js"
                    | "engineering.css"
                    | "field.js"
            ) =>
        {
            (app.root.join("web").join(name), "wao".to_owned())
        }
        ["", "assembly-file", key, rev, name]
            if policy::valid_id(key)
                && rev.len() >= 5
                && rev.len() <= 12
                && rev.starts_with('A')
                && rev[1..].bytes().all(|c| c.is_ascii_digit())
                && matches!(
                    *name,
                    "assembly.step"
                        | "motion.csv"
                        | "bom.csv"
                        | "spec.json"
                        | "plan.json"
                        | "report.json"
                        | "project.zip"
                ) =>
        {
            (
                app.data.join("assemblies").join(key).join(rev).join(name),
                format!("{key}-{rev}-{name}"),
            )
        }
        ["", "native", key, rev, "primary"]
            if policy::valid_id(key) && crate::native::valid_rev(rev) =>
        {
            match crate::native::primary(app, key, rev) {
                Ok(f) => f,
                Err(_) => return reply(r, 404, json!({"ok":false})),
            }
        }
        ["", "native", key, rev, name]
            if policy::valid_id(key)
                && crate::native::valid_rev(rev)
                && matches!(
                    *name,
                    "package.zip"
                        | "AXIS.step"
                    | "AXIS.pdf"
                    | "WAO.step"
                        | "WAO.pdf"
                        | "summary.json"
                        | "preview.json"
                        | "sheet.png"
                        | "views.svg"
                        | "views.dxf"
                        | "design.json"
                ) =>
        {
            (
                app.data.join("native").join(key).join(rev).join(name),
                format!("{key}-{rev}-{name}"),
            )
        }
        ["", "study", key, rev, job, name]
            if policy::valid_id(key)
                && policy::valid_revision(rev, true)
                && crate::studies::valid_job(job)
                && matches!(
                    *name,
                    "drawing.svg"
                        | "drawing.dxf"
                        | "toolpath.csv"
                        | "process.csv"
                        | "result.json"
                        | "field.json"
                        | "elements.csv"
                        | "input.json"
                        | "study.zip"
                        | "simulation.nc"
                        | "nodes.csv"
                        | "history.csv"
                        | "program.nc"
                        | "post.json"
                        | "trajectory.csv"
                        | "replay.json"
                        | "controls.json"
                        | "tolerance.svg"
                        | "inspection.csv"
                ) =>
        {
            (
                app.data
                    .join("studies")
                    .join(key)
                    .join(rev)
                    .join(job)
                    .join(name),
                format!("{key}-{rev}-{job}-{name}"),
            )
        }
        ["", "file", rev, name]
            if policy::valid_revision(rev, false) && policy::valid_file(name, false) =>
        {
            (app.data.join(rev).join(name), format!("AX-{rev}-{name}"))
        }
        ["", "studio-file", key, rev, name]
            if policy::valid_id(key)
                && policy::valid_revision(rev, true)
                && policy::valid_file(name, true) =>
        {
            (
                app.data.join("studio").join(key).join(rev).join(name),
                format!("{key}-{rev}-{name}"),
            )
        }
        _ => return reply(r, 404, json!({"ok":false})),
    };
    let mime = match file.extension().and_then(|x| x.to_str()).unwrap_or("") {
        "js" => "text/javascript; charset=utf-8",
        "css" => "text/css; charset=utf-8",
        "html" => "text/html; charset=utf-8",
        "svg" => "image/svg+xml",
        "png" => "image/png",
        "json" => "application/json",
        "step" => "application/step",
        "stl" => "model/stl",
        "zip" => "application/zip",
        "csv" => "text/csv; charset=utf-8",
        _ => "application/octet-stream",
    };
    // Restrict generated resources to the existing public workbench allowlist.
    if label == "wao" {
        let name = file.file_name().and_then(|f| f.to_str()).unwrap_or_default();
        let en = if name.ends_with(".html") {
            crate::language::use_english(&app.home, query, header(&r, "Accept-Language"))
        } else {
            query == "ui=en" && name.ends_with(".js")
        };
        if en {
            if let Some(bytes) = crate::language::english_asset(name) {
                return send(r, 200, mime, bytes.to_vec(), None);
            }
        }
    }
    match fs::read(file) {
        Ok(bytes) => send(r, 200, mime, bytes, (query == "download").then_some(label)),
        Err(_) => reply(r, 404, json!({"ok":false})),
    }
}
pub fn serve(app: Arc<App>, port: u16, mode: &str) -> Result<()> {
    let srv = Arc::new(Server::http(("127.0.0.1", port)).or_else(|e| {
        if mode == "--serve" {
            Err(e)
        } else {
            Server::http(("127.0.0.1", 0))
        }
    })?);
    let port = srv.server_addr().to_ip().ok_or("本机服务未启动")?.port();
    let url = format!(
        "http://127.0.0.1:{port}/{}",
        if mode.starts_with("native.html?id=sw-") {
            mode
        } else if mode != "--serve" {
            "studio.html"
        } else {
            ""
        }
    );
    let last = Arc::new(Mutex::new(Instant::now()));
    for _ in 0..4 {
        let (server, ctx, stamp) = (srv.clone(), app.clone(), last.clone());
        thread::spawn(move || {
            for req in server.incoming_requests() {
                *stamp.lock().unwrap() = Instant::now();
                handle(req, &ctx, port);
            }
        });
    }
    if mode == "--serve" {
        println!("{url}");
        loop {
            thread::park();
        }
    }
    if let Err(e) = wao_desktop::run(&url, &app.home) {
        let cmd = std::path::PathBuf::from(env::var("SystemRoot")?).join("System32/rundll32.exe");
        Command::new(cmd)
            .args(["url.dll,FileProtocolHandler", &url])
            .spawn()
            .map_err(|io| format!("{e} / {io}"))?;
        while last.lock().unwrap().elapsed() < Duration::from_secs(300) {
            thread::sleep(Duration::from_secs(5));
        }
    }
    Ok(())
}
