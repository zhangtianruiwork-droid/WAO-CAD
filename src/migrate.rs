//! Explicit, offline V2/V3/V4/V5/V6 → V7 import. Run before App::open creates projects.
//! The source is never opened for writing. New projects are published in one no-replace rename.
use crate::Result;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs::{self, File, OpenOptions},
    io::{self, Read, Write},
    os::windows::{
        ffi::OsStrExt,
        fs::{MetadataExt, OpenOptionsExt},
    },
    path::{Path, PathBuf},
};

const FLANGE: &[&str] = &[
    "assembly.step",
    "flange.step",
    "sleeve.step",
    "shaft.step",
    "bom.csv",
    "motion.csv",
    "drawing.svg",
    "flange.dxf",
    "report.json",
    "record.json",
    "plan.json",
    "spec.json",
    "mesh.json",
    "project.zip",
];
const PART: &[&str] = &[
    "part.step",
    "part.stl",
    "mesh.json",
    "spec.json",
    "plan.json",
    "report.json",
    "project.zip",
];
const ASSEMBLY: &[&str] = &[
    "assembly.step",
    "spec.json",
    "plan.json",
    "report.json",
    "bom.csv",
    "motion.csv",
    "project.zip",
];
const STUDY: &[&str] = &["input.json", "result.json", "manifest.json", "study.zip"];
const STUDY_OUTPUT: &[&str] = &[
    "tolerance.svg",
    "inspection.csv",
    "controls.json",
    "program.nc",
    "post.json",
    "nodes.csv",
    "history.csv",
    "drawing.svg",
    "drawing.dxf",
    "elements.csv",
    "field.json",
    "process.csv",
    "toolpath.csv",
    "simulation.nc",
];
const REPARSE: u32 = 0x400;
const OPEN_REPARSE: u32 = 0x00200000;

// PROCESSENTRY32W, for a local in-memory check of the default WAO executable names only.
#[repr(C)]
struct Process {
    size: u32,
    usage: u32,
    pid: u32,
    heap: usize,
    module: u32,
    threads: u32,
    parent: u32,
    priority: i32,
    flags: u32,
    name: [u16; 260],
}
#[link(name = "kernel32")]
extern "system" {
    fn CreateToolhelp32Snapshot(flags: u32, pid: u32) -> isize;
    fn Process32FirstW(h: isize, entry: *mut Process) -> i32;
    fn Process32NextW(h: isize, entry: *mut Process) -> i32;
    fn CloseHandle(h: isize) -> i32;
    fn MoveFileExW(src: *const u16, dst: *const u16, flags: u32) -> i32;
}
fn ensure_closed() -> Result<()> {
    // SAFETY: zero is a valid bit pattern for every field, size is initialized before use.
    unsafe {
        let h = CreateToolhelp32Snapshot(2, 0);
        if h == -1 {
            return Err(io::Error::last_os_error().into());
        }
        let mut e: Process = std::mem::zeroed();
        e.size = std::mem::size_of::<Process>() as u32;
        let mut more = Process32FirstW(h, &mut e);
        let mut running = false;
        while more != 0 {
            let len = e.name.iter().position(|v| *v == 0).unwrap_or(e.name.len());
            let name = String::from_utf16_lossy(&e.name[..len]).to_ascii_lowercase();
            if e.pid != std::process::id()
                && (name == "axis-cad.exe" || name == "wao-cad.exe" || (name.starts_with("axis-cad-") && name.ends_with(".exe"))
                    || (name.starts_with("wao-cad-") && name.ends_with(".exe")))
            {
                running = true;
                break;
            }
            more = Process32NextW(h, &mut e);
        }
        let err = io::Error::last_os_error();
        CloseHandle(h);
        if running {
            return Err("请先关闭所有 WAO CAD 窗口、后台服务和 MCP 进程".into());
        }
        if err.raw_os_error() != Some(18) {
            return Err(err.into());
        }
    }
    Ok(())
}
fn publish(stage: &Path, dest: &Path) -> Result<()> {
    let utf16 = |p: &Path| p.as_os_str().encode_wide().chain([0]).collect::<Vec<_>>();
    let (a, b) = (utf16(stage), utf16(dest));
    // MOVEFILE_WRITE_THROUGH, deliberately WITHOUT REPLACE_EXISTING or COPY_ALLOWED.
    if unsafe { MoveFileExW(a.as_ptr(), b.as_ptr(), 8) } == 0 {
        return Err(io::Error::last_os_error().into());
    }
    Ok(())
}
fn ordinary(m: &fs::Metadata) -> bool {
    (m.is_dir() || m.is_file()) && !m.is_symlink() && m.file_attributes() & REPARSE == 0
}
fn check_dirs(path: &Path, missing: bool) -> Result<()> {
    for p in path.ancestors() {
        match fs::symlink_metadata(p) {
            Ok(m) if ordinary(&m) && m.is_dir() => {}
            Err(e) if missing && e.kind() == io::ErrorKind::NotFound => {}
            _ => return Err(format!("目录无效或包含重解析点 · {}", p.display()).into()),
        }
    }
    Ok(())
}
fn local(path: &Path) -> Result<PathBuf> {
    if path.as_os_str().is_empty() {
        return Err("请提供明确的 WAO CAD 主目录".into());
    }
    let p = std::path::absolute(path)?;
    if !matches!(p.components().next(),Some(std::path::Component::Prefix(q))
        if matches!(q.kind(),std::path::Prefix::Disk(_)|std::path::Prefix::VerbatimDisk(_)))
    {
        return Err("仅支持本机盘符路径".into());
    }
    Ok(p)
}
fn separate(home: &Path, prior: &Path) -> Result<()> {
    let lower = |p: &Path| PathBuf::from(p.to_string_lossy().to_lowercase());
    let (a, b) = (lower(home), lower(prior));
    if a.starts_with(&b) || b.starts_with(&a) {
        return Err("新旧主目录必须独立，不能相同或相互包含".into());
    }
    Ok(())
}
fn rev(s: &str, k: char) -> bool {
    s.starts_with(k)
        && (5..=12).contains(&s.len())
        && s.as_bytes()[1..].iter().all(u8::is_ascii_digit)
        && s[1..]
            .parse::<u64>()
            .is_ok_and(|n| n > 0 && format!("{n:04}") == s[1..])
}
fn id(s: &str) -> bool {
    s.len() <= 24
        && s.starts_with(|c: char| c.is_ascii_lowercase())
        && s.bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || matches!(b, b'-' | b'_'))
        && !matches!(s, "con" | "aux" | "nul" | "prn")
        && !(s.len() == 4
            && (s.starts_with("com") || s.starts_with("lpt"))
            && s.as_bytes()[3].is_ascii_digit())
}
fn job(n: &str) -> bool {
    n.len() == 17 && n.starts_with('J') && n.as_bytes()[1..].iter().all(u8::is_ascii_hexdigit)
}
const NATIVE_INDEX: &[&str] = &["manifest.json", "summary.json", "package.zip"];
fn native_file(name: &str) -> bool {
    crate::swrules::filename(name)
        || matches!(
            name,
            "AXIS.step" | "AXIS.pdf" | "WAO.step"
                | "WAO.pdf"
                | "preview.json"
                | "design.json"
                | "sheet.png"
                | "views.svg"
                | "views.dxf"
                | "part.step"
        )
}
fn allowed(path: &Path, dir: bool) -> bool {
    let Some(name) = path.to_str() else {
        return false;
    };
    let parts: Vec<_> = name.split(['\\', '/']).collect();
    match (dir, parts.as_slice()) {
        (true, ["studio" | "imports" | "assemblies" | "studies" | "native"]) => true,
        (true, ["native", p]) => id(p),
        (true, ["native", p, r]) => id(p) && crate::swrules::valid_rev(r),
        (false, ["native", p, r, f]) => {
            id(p) && crate::swrules::valid_rev(r) && (native_file(f) || NATIVE_INDEX.contains(f))
        }
        (true, [r]) => rev(r, 'R'),
        (true, ["studio" | "assemblies" | "studies", p]) => id(p),
        (true, ["studio" | "studies", p, r]) => id(p) && rev(r, 'P'),
        (true, ["assemblies", p, r]) => id(p) && rev(r, 'A'),
        (true, ["studies", p, r, j]) => id(p) && rev(r, 'P') && job(j),
        (false, ["index.sqlite"] | ["studio" | "assemblies", "history.sqlite"]) => true,
        (false, ["assemblies", p, r, f]) => {
            id(p) && rev(r, 'A') && (ASSEMBLY.contains(f) || *f == "trace.csv")
        }
        (false, ["studies", p, r, j, f]) => {
            id(p) && rev(r, 'P') && job(j) && (STUDY.contains(f) || STUDY_OUTPUT.contains(f))
        }
        (false, [r, f]) if rev(r, 'R') => FLANGE.contains(f),
        (false, ["studio", p, r, f]) => {
            id(p) && rev(r, 'P') && (PART.contains(f) || *f == "source.step")
        }
        (false, ["imports", n]) => n.strip_suffix(".step").is_some_and(|s| {
            s.len() == 64
                && s.bytes()
                    .all(|c| c.is_ascii_digit() || matches!(c, b'a'..=b'f'))
        }),
        _ => false,
    }
}
type Tree = BTreeSet<(PathBuf, bool)>;
fn inventory(root: &Path) -> Result<Tree> {
    fn walk(root: &Path, sub: &Path, list: &mut Tree) -> Result<()> {
        let files = if sub.as_os_str().is_empty() {
            &["index.sqlite", "R0001"][..]
        } else if sub == Path::new("studio") || sub == Path::new("assemblies") {
            &["history.sqlite"][..]
        } else if sub.starts_with("native") && sub.components().count() == 3 {
            NATIVE_INDEX
        } else if sub.starts_with("assemblies") && sub.components().count() == 3 {
            ASSEMBLY
        } else if sub.starts_with("studies") && sub.components().count() == 4 {
            STUDY
        } else if sub.starts_with("studio") && sub.components().count() == 3 {
            PART
        } else if sub.components().count() == 1
            && sub.file_name().unwrap().to_string_lossy().starts_with('R')
        {
            FLANGE
        } else {
            &[]
        };
        for entry in fs::read_dir(root.join(sub))? {
            let p = sub.join(entry?.file_name());
            let metadata = fs::symlink_metadata(root.join(&p))?;
            // Incomplete browser uploads are temporary, never part of a committed version.
            if p == Path::new("native-stage") && ordinary(&metadata) && metadata.is_dir() {
                continue;
            }
            if !ordinary(&metadata) || !allowed(&p, metadata.is_dir()) {
                return Err(format!(
                    "发现未知文件、事务残留或重解析点 · {}。请关闭软件并检查旧项目",
                    p.display()
                )
                .into());
            }
            list.insert((p.clone(), metadata.is_dir()));
            if metadata.is_dir() {
                walk(root, &p, list)?
            }
        }
        // AXIS 6 --open-native can create a native-only home without
        // initializing the separate studio or flange databases. Each
        // native revision must still pass the manifest and ZIP checks.
        if sub.as_os_str().is_empty()
            && list.iter().all(|(p, _)| p.starts_with("native"))
            && list
                .iter()
                .any(|(p, d)| *d && p.components().count() == 3 && p.ends_with("N0001"))
        {
            return Ok(());
        }
        for f in files {
            if !list.contains(&(sub.join(f), *f == "R0001")) {
                return Err(format!("旧项目缺少 {}", sub.join(f).display()).into());
            }
        }
        Ok(())
    }
    let mut list = Tree::new();
    walk(root, Path::new(""), &mut list)?;
    Ok(list)
}
fn transfer(src: &Path, dst: &Path, rel: &Path) -> Result<(File, u64, [u8; 32])> {
    // Exclusive read locks are held until publication, including both SQLite indexes.
    let mut input = OpenOptions::new()
        .read(true)
        .share_mode(0)
        .custom_flags(OPEN_REPARSE)
        .open(src)
        .map_err(|e| {
            format!(
                "无法独占读取 {}，请关闭两个版本的程序及 MCP · {e}",
                rel.display()
            )
        })?;
    let m = input.metadata()?;
    if !ordinary(&m) || !m.is_file() || m.len() == 0 {
        return Err(format!("无效文件 {}", rel.display()).into());
    }
    let mut output = File::create_new(dst)?;
    let mut sha = Sha256::new();
    let mut buf = vec![0u8; 128 * 1024];
    let mut total = 0u64;
    loop {
        let n = input.read(&mut buf)?;
        if n == 0 {
            break;
        }
        if total == 0 {
            let prefix = &buf[..n];
            if prefix.starts_with(b"MZ")
                || (rel.extension().is_some_and(|x| x == "sqlite")
                    && !prefix.starts_with(b"SQLite format 3\0"))
            {
                return Err(format!("文件类型异常 · {}", rel.display()).into());
            }
        }
        sha.update(&buf[..n]);
        output.write_all(&buf[..n])?;
        total += n as u64;
    }
    output.sync_all()?;
    drop(output);
    let hash: [u8; 32] = sha.finalize().into();
    let mut verify = Sha256::new();
    let bytes = io::copy(&mut File::open(dst)?, &mut verify)?;
    if bytes != total || total != m.len() || verify.finalize()[..] != hash[..] {
        return Err("迁移副本校验失败".into());
    }
    if rel.starts_with("imports") {
        let name = hash.iter().map(|x| format!("{x:02x}")).collect::<String>();
        if rel.file_stem() != Some(name.as_ref()) {
            return Err("导入的 STEP 文件摘要异常".into());
        }
    }
    let name = rel.file_name().and_then(|x| x.to_str()).unwrap_or("");
    if name == "record.json"
        || (name == "spec.json" && (rel.starts_with("studio") || rel.starts_with("assemblies")))
    {
        if total > 4 * 1024 * 1024 {
            return Err("版本记录过大".into());
        }
        let item: Value = serde_json::from_slice(&fs::read(dst)?)?;
        let r = rel.parent().unwrap();
        if item["revision"].as_str() != r.file_name().and_then(|s| s.to_str())
            || (name == "spec.json"
                && item["id"].as_str()
                    != r.parent()
                        .and_then(|p| p.file_name())
                        .and_then(|s| s.to_str()))
        {
            return Err(format!("版本信息不匹配 · {}", rel.display()).into());
        }
    }
    Ok((input, total, hash))
}

// Check only stage-relative, allowlisted paths. Never use a path embedded in old JSON as a source.
type Hashes = BTreeMap<PathBuf, String>;
fn check_record(stage: &Path, dir: &Path, file: &str) -> Result<Value> {
    let path = stage.join(dir).join(file);
    if fs::metadata(&path)?.len() > 16 * 1024 * 1024 {
        return Err("工程记录过大".into());
    }
    Ok(serde_json::from_slice(&fs::read(path)?)?)
}
fn expect_hash(hashes: &Hashes, path: &Path, expected: &Value) -> Result<()> {
    if !hashes
        .get(path)
        .is_some_and(|actual| Some(actual.as_str()) == expected.as_str())
    {
        return Err(format!("旧项目源文件或摘要不匹配 · {}", path.display()).into());
    }
    Ok(())
}
fn check_native(
    stage: &Path,
    dir: &Path,
    hashes: &Hashes,
    project: &str,
    version: &str,
) -> Result<()> {
    let summary = check_record(stage, dir, "summary.json")?;
    let manifest = check_record(stage, dir, "manifest.json")?;
    let index = manifest.as_object().ok_or("原生清单无效")?;
    let files = summary["hashes"]
        .as_object()
        .ok_or("原生归档缺少数据摘要")?;
    let main = summary["file"]
        .as_str()
        .filter(|n| crate::swrules::filename(n))
        .ok_or("原生主文档名称无效")?;
    if summary["id"] != project
        || summary["revision"] != version
        || !files.contains_key(main)
        || !index.contains_key("package.zip")
        || !index.contains_key("summary.json")
        || index.len() != files.len() + 2
        || fs::read_dir(stage.join(dir))?.count() != index.len() + 1
    {
        return Err(format!("原生项目版本或文件清单不一致 · {}", dir.display()).into());
    }
    // Validate paths before lookups. No original authoring program is instantiated.
    for (name, value) in index {
        if !(native_file(name) || matches!(name.as_str(), "summary.json" | "package.zip")) {
            return Err("原生清单含未知文件".into());
        }
        expect_hash(hashes, &dir.join(name), value)?;
    }
    for (name, value) in files {
        if !native_file(name) || index.get(name) != Some(value) {
            return Err("原生文件摘要记录不一致".into());
        }
    }
    Ok(())
}
fn verify_legacy(stage: &Path, tree: &Tree, hashes: &Hashes) -> Result<()> {
    for (dir, folder) in tree {
        if !*folder {
            continue;
        }
        let parts: Vec<&str> = dir.iter().map(|x| x.to_str().unwrap_or("")).collect();
        match parts.as_slice() {
            ["native", project, version] => check_native(stage, dir, hashes, project, version)?,
            ["assemblies", _, _] => {
                let report = check_record(stage, dir, "report.json")?;
                expect_hash(
                    hashes,
                    &dir.join("assembly.step"),
                    &report["step"]["sha256"],
                )?;
                let plan = check_record(stage, dir, "plan.json")?;
                let bom = plan["bom"].as_array().ok_or("装配缺少 BOM")?;
                let mut entries = BTreeSet::new();
                for ref_ in bom {
                    let name = ref_["part"].as_str().ok_or("装配物料缺少零件编号")?;
                    let ver = ref_["revision"].as_str().ok_or("装配物料缺少零件版本")?;
                    let path = match name {
                        "$flange" | "$sleeve" | "$shaft" if ver == "R0001" => {
                            Path::new("R0001").join(format!("{}.step", &name[1..]))
                        }
                        _ if id(name) && rev(ver, 'P') => {
                            Path::new("studio").join(name).join(ver).join("part.step")
                        }
                        _ => return Err("装配物料的零件版本无效".into()),
                    };
                    if !entries.insert((name, ver)) {
                        return Err("重复的装配物料".into());
                    }
                    expect_hash(hashes, &path, &ref_["sha256"])?;
                }
                let spec = check_record(stage, dir, "spec.json")?;
                if (spec["linkage"] == true) != hashes.contains_key(&dir.join("trace.csv")) {
                    return Err("闭环轨迹与装配记录不一致".into());
                }
                let instances = spec["instances"].as_array().ok_or("装配缺少组件")?;
                let mut used = BTreeSet::new();
                for item in instances {
                    used.insert((
                        item["part"].as_str().ok_or("组件缺少零件编号")?,
                        item["revision"].as_str().ok_or("组件缺少零件版本")?,
                    ));
                }
                if used.is_empty() || entries != used {
                    return Err("装配组件清单与物料表不一致".into());
                }
            }
            ["studies", part, version, job] => {
                let result = check_record(stage, dir, "result.json")?;
                let manifest = check_record(stage, dir, "manifest.json")?;
                if result["id"] != *part || result["revision"] != *version || result["job"] != *job
                {
                    return Err(format!("任务号或来源版本不匹配 · {}", dir.display()).into());
                }
                let output: &[&str] = match result["mode"].as_str() {
                    Some("drawing") => &["drawing.svg", "drawing.dxf", "elements.csv"],
                    Some("process") => &["process.csv"],
                    Some("fea") => &["field.json", "elements.csv"],
                    Some("cam") => &["field.json", "toolpath.csv", "simulation.nc"],
                    Some("gdt") => &["tolerance.svg", "inspection.csv", "controls.json"],
                    Some("post") => &["program.nc", "post.json"],
                    Some("multi") => &["field.json", "elements.csv", "nodes.csv", "history.csv"],
                    _ => return Err("不支持的历史工程任务类型".into()),
                };
                let kind = match result["mode"].as_str() {
                    Some("gdt") => Some("drawing"),
                    Some("post") => Some("cam"),
                    _ => None,
                };
                if let Some(kind) = kind {
                    let parent = result["options"][kind]
                        .as_str()
                        .filter(|s| self::job(s))
                        .ok_or("工程任务缺少上游记录")?;
                    let upstream = dir.parent().ok_or("工程任务目录异常")?.join(parent);
                    expect_hash(
                        hashes,
                        &upstream.join("manifest.json"),
                        &result["summary"]["source_manifest"],
                    )?;
                    if result["summary"]["parent"] != parent
                        || check_record(stage, &upstream, "result.json")?["mode"] != kind
                    {
                        return Err("工程任务上游类型或编号不匹配".into());
                    }
                }
                let actual = fs::read_dir(stage.join(dir))?.count();
                if actual != output.len() + 4
                    || manifest.as_object().map(|m| m.len()) != Some(output.len() + 3)
                {
                    return Err(format!("归档文件数与任务不符 · {}", dir.display()).into());
                }
                for name in output
                    .iter()
                    .copied()
                    .chain(["input.json", "result.json", "study.zip"])
                {
                    expect_hash(hashes, &dir.join(name), &manifest[name])?;
                }
                let source = Path::new("studio").join(part).join(version);
                for name in [
                    "spec.json",
                    "plan.json",
                    "report.json",
                    "part.step",
                    "mesh.json",
                ] {
                    expect_hash(hashes, &source.join(name), &result["source"][name])?;
                }
            }
            _ => {}
        }
    }
    Ok(())
}

pub fn import(home: &Path, prior: &Path) -> Result<Value> {
    ensure_closed()?;
    migrate(home, prior, true)
}
fn migrate(home: &Path, prior: &Path, check_apps: bool) -> Result<Value> {
    let (home, prior) = (local(home)?, local(prior)?);
    separate(&home, &prior)?;
    let src = prior.join("projects");
    check_dirs(&src, false)?;
    check_dirs(&home, true)?;
    let destination = home.join("projects");
    if !matches!(fs::symlink_metadata(&destination),Err(e) if e.kind()==io::ErrorKind::NotFound) {
        return Err("V7 projects 已存在，禁止合并或覆盖。请选择新的 WAO_HOME".into());
    }
    let tree = inventory(&src)?;
    // Expand short aliases on the deepest existing parent before creating any new directory.
    let existing = home
        .ancestors()
        .find(|p| p.exists())
        .ok_or("找不到目标盘符")?;
    let prior = fs::canonicalize(prior)?;
    separate(
        &fs::canonicalize(existing)?.join(home.strip_prefix(existing)?),
        &prior,
    )?;
    fs::create_dir_all(&home)?;
    check_dirs(&home, false)?;
    separate(&fs::canonicalize(&home)?, &prior)?;
    let stage = home.join(format!(
        ".axis-import-{}-{}",
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)?
            .as_nanos()
    ));
    fs::create_dir(&stage)?;
    let result = (|| -> Result<Value> {
        let mut held = Vec::new();
        let mut receipt = Sha256::new();
        let mut hashes = Hashes::new();
        let mut bytes = 0u64;
        for (p, dir) in &tree {
            if *dir {
                fs::create_dir(stage.join(p))?;
                continue;
            }
            let (handle, n, hash) = transfer(&src.join(p), &stage.join(p), p)?;
            held.push(handle);
            receipt.update(p.to_string_lossy().as_bytes());
            receipt.update([0]);
            receipt.update(hash);
            hashes.insert(p.clone(), hash.iter().map(|b| format!("{b:02x}")).collect());
            bytes += n;
        }
        if inventory(&src)? != tree || inventory(&stage)? != tree {
            return Err("迁移过程中项目清单发生变化".into());
        }
        verify_legacy(&stage, &tree, &hashes)?;
        if check_apps {
            ensure_closed()?
        }
        let native_archives = tree
            .iter()
            .filter(|(p, d)| *d && p.starts_with("native") && p.components().count() == 3)
            .count();
        let outcome = json!({"ok":true,"destination":destination,"files":held.len(),"bytes":bytes,
            "native_archives":native_archives,"skipped_upload_cache":src.join("native-stage").is_dir(),
            "inventory_sha256":format!("{:x}",receipt.finalize()),"copied_only":true});
        publish(&stage, &destination)?;
        Ok(outcome)
    })();
    if result.is_err() {
        // Only this invocation's newly created staging tree may be cleaned up.
        if check_dirs(&stage, false).is_ok() {
            let _ = fs::remove_dir_all(&stage);
        }
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    fn fixture(test: impl FnOnce(&Path, &Path)) {
        let dir = std::env::temp_dir().join(format!(
            "axis-migrate-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        fs::create_dir(&dir).unwrap();
        let old = dir.join("old");
        let new = dir.join("new");
        let base = old.join("projects");
        let part = base.join("studio/hub/P0001");
        fs::create_dir_all(base.join("R0001")).unwrap();
        fs::create_dir_all(&part).unwrap();
        for f in ["index.sqlite", "studio/history.sqlite"] {
            fs::write(base.join(f), b"SQLite format 3\0").unwrap();
        }
        for f in FLANGE {
            fs::write(base.join("R0001").join(f), br#"{"revision":"R0001"}"#).unwrap();
        }
        for f in PART {
            fs::write(part.join(f), br#"{"id":"hub","revision":"P0001"}"#).unwrap();
        }
        fs::write(old.join("ignored.exe"), b"MZ").unwrap();
        test(&old, &new);
        fs::remove_dir_all(dir).unwrap();
    }
    #[test]
    fn copy_and_refuse_overwrite() {
        fixture(|old, new| {
            let imports = old.join("projects/imports");
            fs::create_dir(&imports).unwrap();
            let digest = format!("{:x}", Sha256::digest(b"ISO-10303-21;"));
            fs::write(imports.join(format!("{digest}.step")), b"ISO-10303-21;").unwrap();
            let result = migrate(new, old, false).unwrap();
            assert_eq!(result["files"], FLANGE.len() + PART.len() + 3);
            assert!(!new.join("ignored.exe").exists());
            let file = "projects/studio/hub/P0001/part.step";
            assert_eq!(
                fs::read(old.join(file)).unwrap(),
                fs::read(new.join(file)).unwrap()
            );
            fs::write(new.join(file), b"untouched").unwrap();
            assert!(migrate(new, old, false).is_err());
            assert_eq!(fs::read(new.join(file)).unwrap(), b"untouched");
        })
    }
    #[test]
    fn fail_closed() {
        fixture(|old, new| {
            assert!(migrate(&old.join("other"), old, false).is_err());
            assert!(migrate(old, new, false).is_err());
            let lock = OpenOptions::new()
                .read(true)
                .share_mode(0)
                .open(old.join("projects/index.sqlite"))
                .unwrap();
            assert!(migrate(new, old, false).is_err());
            drop(lock);
            for path in [
                "projects/index.sqlite-wal",
                "projects/studio/history.sqlite-shm",
                "projects/R0001/bad.exe",
            ] {
                let p = old.join(path);
                fs::write(&p, b"x").unwrap();
                assert!(migrate(new, old, false).is_err());
                fs::remove_file(p).unwrap();
            }
            fs::write(old.join("projects/R0001/flange.step"), b"MZ...").unwrap();
            assert!(migrate(new, old, false).is_err());
            assert!(!new.join("projects").exists());
        })
    }
    #[test]
    fn v3_assembly_and_study() {
        fixture(|old, new| {
            let root = old.join("projects");
            let a = root.join("assemblies/demo/A0001");
            fs::create_dir_all(&a).unwrap();
            fs::write(root.join("assemblies/history.sqlite"), b"SQLite format 3\0").unwrap();
            for f in ASSEMBLY {
                fs::write(a.join(f), b"model").unwrap();
            }
            let hash = |f: &Path| format!("{:x}", Sha256::digest(fs::read(f).unwrap()));
            let part = root.join("studio/hub/P0001");
            let save =
                |p: PathBuf, v: Value| fs::write(p, serde_json::to_vec(&v).unwrap()).unwrap();
            save(
                a.join("spec.json"),
                json!({"id":"demo","revision":"A0001","instances":[{"part":"hub","revision":"P0001"}]}),
            );
            save(
                a.join("plan.json"),
                json!({"bom":[{"part":"hub","revision":"P0001","sha256":hash(&part.join("part.step"))}]}),
            );
            save(
                a.join("report.json"),
                json!({"step":{"sha256":hash(&a.join("assembly.step"))}}),
            );
            let study = root.join("studies/hub/P0001/J000000000000000a");
            fs::create_dir_all(&study).unwrap();
            let mut source = json!({});
            for f in [
                "spec.json",
                "plan.json",
                "report.json",
                "part.step",
                "mesh.json",
            ] {
                source[f] = json!(hash(&part.join(f)));
            }
            save(
                study.join("result.json"),
                json!({"id":"hub","revision":"P0001","job":"J000000000000000a",
                "mode":"process","source":source}),
            );
            let mut manifest = json!({});
            for f in ["input.json", "result.json", "process.csv", "study.zip"] {
                if f != "result.json" {
                    fs::write(study.join(f), f.as_bytes()).unwrap();
                }
                manifest[f] = json!(hash(&study.join(f)));
            }
            save(study.join("manifest.json"), manifest);
            for p in [
                study.join("process.csv"),
                a.join("assembly.step"),
                part.join("part.step"),
                part.join("plan.json"),
            ] {
                let prior = fs::read(&p).unwrap();
                fs::write(&p, b"changed").unwrap();
                assert!(migrate(new, old, false).is_err());
                assert!(!new.join("projects").exists());
                fs::write(&p, prior).unwrap();
            }
            migrate(new, old, false).unwrap();
            assert_eq!(
                inventory(&new.join("projects")).unwrap(),
                inventory(&root).unwrap()
            );
            assert!(!allowed(
                Path::new("studies/hub/P0001/J000000000000000a/unknown.exe"),
                false
            ));
            assert!(!allowed(
                Path::new("assemblies/demo/A0001/part.step"),
                false
            ));
            assert!(!allowed(
                Path::new("studies/hub/P0001/J000000000000000g"),
                true
            ));
        })
    }
    #[test]
    fn v4_offline_native_and_linked_gdt() {
        fixture(|old, new| {
            let root = old.join("projects");
            let archive = root.join("native/test/N0001");
            let stage = root.join("native-stage/unfinished");
            fs::create_dir_all(&archive).unwrap();
            fs::create_dir_all(&stage).unwrap();
            fs::write(stage.join("待导入.SLDPRT"), b"ignored").unwrap();
            let hash = |f: &Path| format!("{:x}", Sha256::digest(fs::read(f).unwrap()));
            let save =
                |p: PathBuf, v: &Value| fs::write(p, serde_json::to_vec(v).unwrap()).unwrap();
            fs::write(archive.join("零件.SLDPRT"), b"synthetic opaque fixture").unwrap();
            let mut manifest = json!({"零件.SLDPRT":hash(&archive.join("零件.SLDPRT"))});
            save(
                archive.join("summary.json"),
                &json!({"id":"test","revision":"N0001","file":"零件.SLDPRT","hashes":manifest}),
            );
            fs::write(archive.join("package.zip"), b"opaque fixture").unwrap();
            for f in ["summary.json", "package.zip"] {
                manifest[f] = json!(hash(&archive.join(f)));
            }
            save(archive.join("manifest.json"), &manifest);
            let source = root.join("studio/hub/P0001");
            let mut refs = json!({});
            for f in [
                "spec.json",
                "plan.json",
                "report.json",
                "part.step",
                "mesh.json",
            ] {
                refs[f] = json!(hash(&source.join(f)));
            }
            let base = root.join("studies/hub/P0001");
            let parent = "J0000000000000001";
            let derived = "J0000000000000002";
            for job in [parent, derived] {
                let f = base.join(job);
                fs::create_dir_all(&f).unwrap();
                let mut record =
                    json!({"id":"hub","revision":"P0001","job":job,"mode":"drawing","source":refs});
                let files = if job == parent {
                    ["drawing.svg", "drawing.dxf", "elements.csv"]
                } else {
                    record["mode"] = json!("gdt");
                    record["options"] = json!({"drawing":parent});
                    record["summary"] = json!({"parent":parent,"source_manifest":hash(&base.join(parent).join("manifest.json"))});
                    ["tolerance.svg", "controls.json", "inspection.csv"]
                };
                save(f.join("result.json"), &record);
                let mut manifest = json!({});
                for name in files
                    .into_iter()
                    .chain(["input.json", "result.json", "study.zip"])
                {
                    if name != "result.json" {
                        fs::write(f.join(name), b"sample").unwrap();
                    }
                    manifest[name] = json!(hash(&f.join(name)));
                }
                save(f.join("manifest.json"), &manifest);
            }
            for p in [
                archive.join("零件.SLDPRT"),
                archive.join("package.zip"),
                base.join(derived).join("inspection.csv"),
                base.join(parent).join("manifest.json"),
            ] {
                let bytes = fs::read(&p).unwrap();
                let mut changed = bytes.clone();
                changed.push(b' ');
                fs::write(&p, changed).unwrap();
                assert!(migrate(new, old, false).is_err());
                assert!(!new.join("projects").exists());
                fs::write(&p, bytes).unwrap();
            }
            let receipt = migrate(new, old, false).unwrap();
            assert_eq!(receipt["native_archives"], 1);
            assert!(!new.join("projects/native-stage").exists());
            assert!(new.join("projects/native/test/N0001/零件.SLDPRT").exists());
            assert!(!allowed(Path::new("native/test/N0001/script.exe"), false));
            assert!(!allowed(Path::new("native/test/N0001/CON.SLDPRT"), false));
        })
    }

    #[test]
    fn bad_import_hash() {
        fixture(|old, new| {
            let imports = old.join("projects/imports");
            fs::create_dir(&imports).unwrap();
            fs::write(
                imports.join(format!("{}.step", "0".repeat(64))),
                b"ISO-10303-21;",
            )
            .unwrap();
            assert!(migrate(new, old, false).is_err());
            assert!(!new.join("projects").exists());
        })
    }
}
