//! Nested single-configuration translation editor.
//! Use the XML occurrence and matching straight, unit-scale placement
//! in moAssembly_c. See cadmpeg-codec-sldprt 0.7.19 assembly.rs,
//! assembly/listed/components.rs and layout.rs. The 19000 record variant is
//! enabled only with an explicit component ID, stamp, and position match.
//! Synchronizes the mate, display, instance and bounds caches. Thumbnail raster is retained.
use super::{json, labels, read, CadIr, R, V};
use std::collections::{BTreeMap, BTreeSet};
#[path = "assembly_cache.rs"]
mod cache;
#[path = "nest_solver.rs"]
mod solver;
pub(crate) mod nest {
    include!(concat!(env!("WAO_RT"), "/nest.rs"));
}
mod sheet_data {
    include!(concat!(env!("WAO_RT"), "/sheets.rs"));
}
pub fn sheets(raw: &[u8], edit: &V) -> R<(Vec<u8>, V)> {
    sheet_data::apply(raw, edit)
}
pub fn drawing(raw: &[u8], v: &mut V) {
    match sheet_data::index(raw) {
        Ok(info) => {
            let mut refs = array(&v["references"])
                .iter()
                .filter_map(V::as_str)
                .map(str::to_string)
                .collect::<BTreeSet<_>>();
            for view in array(&info["drawing_views"]) {
                if let Some(model) = view["model"].as_str().filter(|m| !m.is_empty()) {
                    refs.insert(model.to_owned());
                }
            }
            v["references"] = json!(refs);
            v["drawing_views"] = info["drawing_views"].clone();
            v["sheet_formats"] = info["sheet_formats"].clone();
        }
        Err(e) => v["drawing_status"] = json!(e.to_string()),
    }
}

#[derive(Default, PartialEq, Debug)]
pub(super) struct Pose {
    id: u32,
    stamp: u32,
    fixed: bool,
    limits: [f64; 6],
    metres: [f64; 3],
}
fn same(a: [f64; 3], b: [f64; 3]) -> bool {
    (0..3).all(|j| a[j].is_finite() && b[j].is_finite() && (a[j] - b[j]).abs() < 1e-12)
}
fn number(b: &[u8], i: usize) -> Option<u32> {
    Some(u32::from_le_bytes(b.get(i..i + 4)?.try_into().ok()?))
}
fn record(r: &[u8]) -> Option<Pose> {
    // The profile uses empty MFC text fields, no rotation, the stored component
    // box, a short document reference and a single relative configuration name.
    if r.get(4..8)? != [0, 0, 0, 64]
        || r.get(16..20)? != [255, 254, 255, 0]
        || r.get(75..79)? != [255, 254, 255, 0]
        || r.get(141..145)? != [0, 0, 1, 0]
        || r.get(169..177)? != 1f64.to_le_bytes()
        || r.get(177..179)? != [0, 1]
        || r.get(269..272)? != [255, 254, 255]
        || *r.get(272)? == 255
        || !matches!(r.get(263..265)?, [0, 0] | [1, 0])
    {
        return None;
    }
    let stamp = number(r, 273 + 2 * (*r.get(272)? as usize) + 10)?;
    let mut metres = [0.; 3];
    for (j, m) in metres.iter_mut().enumerate() {
        let i = 145 + j * 8;
        *m = f64::from_le_bytes(r.get(i..i + 8)?.try_into().ok()?);
    }
    Some(Pose {
        id: number(r, 8)?,
        stamp,
        fixed: r[263] != 0,
        limits: cache::limits(r)?,
        metres,
    })
}
fn configuration(b: &mut [u8], name: &str, shift: [f64; 3]) -> Option<Pose> {
    let marker: Vec<u8> = [255, 254, 255, name.encode_utf16().count() as u8]
        .into_iter()
        .chain(name.encode_utf16().flat_map(u16::to_le_bytes))
        .collect();
    let mut found = None;
    for (i, chunk) in b.windows(marker.len()).enumerate() {
        if chunk != marker {
            continue;
        }
        let end = i + marker.len();
        if let Some(pose) = record(&b[end..]) {
            if found.replace((pose, end + 145)).is_some() {
                return None;
            }
        }
    }
    let (pose, at) = found?;
    if shift != [0.; 3] {
        for (j, d) in shift.into_iter().enumerate() {
            b[at + 8 * j..at + 8 * j + 8].copy_from_slice(&(pose.metres[j] + d).to_le_bytes());
        }
    }
    Some(pose)
}

type Groups = BTreeMap<String, Vec<String>>;
fn array(v: &V) -> &[V] {
    v.as_array().map(Vec::as_slice).unwrap_or_default()
}

// Resolve only literal unsuppressed Lock mates with two distinct, named,
// top-level occurrences. Never infer constraints from tessellation or boxes.
fn lock_pair(occ: &V, feature: &V) -> R<Vec<String>> {
    let op = &feature["definition"]["operation"];
    let connectors = array(&op["value"]["connectors"]);
    if feature["suppressed"]["value"] != false
        || op["kind"] != "joint"
        || op["value"]["kind"]["value"] != "sldprt:moMateLock_c"
        || connectors.len() != 2
    {
        return Err("存在未支持的配合或装配特征，仅可读取".into());
    }
    let mut group = vec![];
    for c in connectors {
        let picks = array(&c["picks"]["value"]);
        if picks.len() != 1 || array(&picks[0]["context"]["value"]).len() != 1 {
            return Err("配合端点不唯一".into());
        }
        let id = &picks[0]["context"]["value"][0]["occurrence"]["value"];
        let item = array(occ)
            .iter()
            .find(|t| t["id"] == *id && id.is_string())
            .ok_or("未匹配配合组件")?;
        let name = super::text(item, "name")?;
        if !super::text(&picks[0]["native"]["value"], "value")?.starts_with(&format!("{name}@")) {
            return Err("配合名称未匹配".into());
        }
        group.push(name.to_owned());
    }
    if group[0] == group[1] {
        return Err("配合组件重复".into());
    }
    Ok(group)
}
type Moves = BTreeMap<String, [f64; 3]>;
struct Plan {
    moves: Moves,
    tree: nest::Tree,
    cache: cache::Cache,
    equations: solver::Equations,
    binary: BTreeMap<String, Pose>,
}
fn validate(
    raw: &[u8],
    ir: &CadIr,
    summary: &mut V,
    edit: Option<(&str, [f64; 3])>,
) -> R<(Groups, Plan)> {
    if raw.len() > 64 << 20 {
        return Err("装配超过 64 MiB".into());
    }
    let mut tree = None;
    let mut cfg = None;
    let mut mates = None;
    labels::named(
        raw,
        |stream, b| {
            for i in memchr::memmem::find_iter(b, b"moMate") {
                if !b[i..].starts_with(b"moMateGroup_c")
                    && !b[i..].starts_with(b"moMateLock_c")
                    && !b[i..].starts_with(b"moMateCoincident")
                    && !b[i..].starts_with(b"moMateDistanceDim_c")
                {
                    return Err("存在未识别的配合，仅可读取".into());
                }
            }
            match stream {
                "swXmlContents/COMPINSTANCETREE" => {
                    if tree.replace(nest::parse(b)?).is_some() {
                        return Err("装配树不唯一".into());
                    }
                }
                "Contents/Config-0" => {
                    if b.len() > 8 << 20
                        || !b.starts_with(b"\xff\xff\x01\x00\x0c\x00moAssembly_c")
                        || cfg.replace(std::mem::take(b)).is_some()
                    {
                        return Err("未知装配位姿格式".into());
                    }
                }
                solver::STREAM => {
                    if mates.replace(std::mem::take(b)).is_some() {
                        return Err("配合表不唯一".into());
                    }
                }
                _ if stream.ends_with("-MatesList")
                    || b.starts_with(b"\xff\xff\x01\x00\x0c\x00moAssembly_c") =>
                {
                    return Err("多配置装配仅支持读取".into())
                }
                _ => {}
            }
            Ok(0)
        },
        0,
    )?;
    let tree = tree.ok_or("无组件树")?;
    if !tree.writable || !(2..=128).contains(&tree.roots().count()) || tree.items.len() > 512 {
        return Err(
            "平移限单配置、无旋转、可见、未抑制的刚性组件，顶层 2–128 个、展开最多 512 个".into(),
        );
    }
    let mut cfg = cfg.ok_or("无配置")?;
    let occ = serde_json::to_value(&ir.model.occurrences)?;
    let mut binary = BTreeMap::new();
    let mut ids = BTreeSet::new();
    for node in tree.roots() {
        let decoded = array(&occ)
            .iter()
            .find(|c| c["id"] == node.key && c["name"] == node.name)
            .ok_or("装配树标识与设计记录不符")?;
        let b = configuration(&mut cfg, &node.name, [0.; 3]).ok_or("未识别的配置位姿")?;
        let local: [[f64; 4]; 3] = serde_json::from_value(decoded["transform"].clone())?;
        if b.stamp != node.stamp
            || !same(b.metres, node.metres())
            || b.id != node.id
            || !ids.insert(node.id)
            || decoded["visible"] != true
            || decoded["suppressed"] != false
            || local
                .iter()
                .flatten()
                .zip(node.local.iter().flatten())
                .any(|(a, b)| (a - b).abs() > 1e-8)
        {
            return Err("组件编号、位姿或配置校验失败".into());
        }
        binary.insert(node.name.as_str(), b);
    }
    let features = serde_json::to_value(&ir.design.features)?;
    let equations =
        solver::Equations::decode(&mates.ok_or("缺少配合表")?, &tree, &features, &occ, &binary)?;
    let mut moves = Moves::new();
    let result = equations.solve(&binary, summary, edit, &mut moves)?;
    let mut cache = cache::Cache::build(raw, &binary, &tree)?;
    summary["assembly_box_mm"] = cache.box_mm();
    if let Some((name, _)) = edit {
        result
            .get(name)
            .ok_or("组件固定、锁定到固定组件，或并非顶层刚体")?;
        if moves.is_empty() {
            return Err("未求出组件位移".into());
        }
        cache.set_box(&binary, &moves);
    }
    summary["position_cache_verified"] = json!(true);
    let binary = binary.into_iter().map(|(k, v)| (k.to_owned(), v)).collect();
    Ok((
        result,
        Plan {
            moves,
            tree,
            binary,
            cache,
            equations,
        },
    ))
}
pub fn describe(raw: &[u8], ir: &CadIr, v: &mut V) {
    match validate(raw, ir, v, None) {
        Ok((groups, _)) => {
            if v["assembly_depth"].as_u64().unwrap_or(0) > 1
                && !array(&v["assembly_errors"]).is_empty()
            {
                v["placement_status"] = json!("嵌套装配引用不完整或缓存已失配，拒绝平移");
                return;
            }
            v["translation"] = json!(groups.keys().next());
            v["translations"] = json!(groups.keys().collect::<Vec<_>>());
            v["translation_groups"] = json!(groups);
            v["placement_status"] = json!(if groups.is_empty() {
                "全部刚体已固定"
            } else if v["translation_axes"].is_object() {
                "已核对重合、距离与基准面缓存，请沿未固定轴移动"
            } else {
                "已核对装配树、锁定链、位姿与显示缓存，可平移整个刚体组"
            });
        }
        Err(e) => v["placement_status"] = json!(e.to_string()),
    }
}
pub fn translate(raw: &[u8], name: &str, xyz: [f64; 3]) -> R<(Vec<u8>, V)> {
    if xyz.iter().any(|x| !x.is_finite() || x.abs() > 10000.) || xyz.iter().all(|x| x.abs() < 1e-6)
    {
        return Err("单轴平移限 ±10000 mm 且不可全零".into());
    }
    let (before, _, _) = read(raw)?.into_parts();
    let mut detail = json!({});
    let shift = xyz.map(|x| x / 1000.);
    let (
        groups,
        Plan {
            moves,
            tree,
            cache,
            equations,
            binary,
        },
    ) = validate(raw, &before, &mut detail, Some((name, shift)))?;
    let targets = moves.keys().collect::<Vec<_>>();
    let mut expected = serde_json::to_value(&before.model.occurrences)?;
    let mut log = vec![];
    let mut ends = 0;
    let (out, mut meta) = labels::named(
        raw,
        |stream, b| {
            let edits = cache.apply(stream, b, &moves);
            match stream {
                "swXmlContents/COMPINSTANCETREE" => {
                    let refs = binary.iter().map(|(k, v)| (k.as_str(), v)).collect();
                    tree.write(b, &moves, &refs, &cache.box_mm())?;
                    Ok(targets.len() + edits + 1)
                }
                "Contents/Config-0" => {
                    for (n, &shift) in &moves {
                        let p = configuration(b, n, shift).ok_or("无法定位唯一位姿")?;
                        let end: [f64; 3] =
                            std::array::from_fn(|i| (p.metres[i] + shift[i]) * 1000.);
                        log.push(json!({"name":n,"from_mm":p.metres.map(|x|x*1000.),"to_mm":end}));
                    }
                    Ok(targets.len() + edits)
                }
                solver::STREAM => {
                    ends = equations.write(b, &moves);
                    Ok(edits + ends)
                }
                _ => Ok(edits),
            }
        },
        2,
    )?;
    let (after, _, _) = read(&out)?.into_parts();
    let current = serde_json::to_value(&after.model.occurrences)?;
    for entry in &log {
        let id = &tree
            .roots()
            .find(|t| entry["name"] == t.name)
            .ok_or("缺少路径")?
            .key;
        let i = array(&expected)
            .iter()
            .position(|t| t["name"] == entry["name"] && t["id"] == *id)
            .ok_or("缺少原始组件")?;
        for j in 0..3 {
            let old = expected[i]["transform"][j][3]
                .as_f64()
                .ok_or("缺少原始坐标")?;
            let new = current[i]["transform"][j][3]
                .as_f64()
                .ok_or("缺少回读坐标")?;
            let expected_delta = moves[entry["name"].as_str().ok_or("组件名无效")?][j] * 1000.;
            if (old - entry["from_mm"][j].as_f64().ok_or("缺少原始位姿")?).abs() > 1e-7
                || (new - old - expected_delta).abs() > 1e-7
            {
                return Err("位姿与目标不符".into());
            }
            expected[i]["transform"][j][3] = json!(new);
        }
    }
    if expected != current
        || serde_json::to_value(&before.design)? != serde_json::to_value(&after.design)?
        || serde_json::to_value(&before.model.product_definitions)?
            != serde_json::to_value(&after.model.product_definitions)?
        || validate(&out, &after, &mut json!({}), None)?.0 != groups
    {
        return Err("装配、引用或配合出现请求范围外的变化，未保存".into());
    }
    meta["path"] = json!("WAO SLDASM / occurrence tree + configuration + display + bounds");
    meta["assembly_box_mm"] = cache.box_mm();
    meta["position_cache_verified"] = json!(true);
    meta["xml_bounds_updated"] = json!(true);
    meta["mate_endpoints_updated"] = json!(equations.endpoints(ends));
    meta["mate_transforms_updated"] = json!(ends);
    meta["assembly_solver"] = detail["assembly_solver"].clone();
    meta["moved_paths"] = json!(tree
        .items
        .iter()
        .filter(|t| moves.contains_key(&t.top))
        .map(|t| t.path.as_str())
        .collect::<Vec<_>>());
    meta["bounds_updated"] = json!(7);
    meta["thumbnail_unchanged"] = json!(true);
    meta["delta_mm"] = json!(xyz);
    meta["placements"] = json!(log);
    let driver = log
        .iter()
        .find(|x| x["name"] == name)
        .ok_or("驱动组件丢失")?;
    meta["from_mm"] = driver["from_mm"].clone();
    meta["to_mm"] = driver["to_mm"].clone();
    meta["mates"] = detail["mates"].clone();
    meta["graphics_refresh_required"] = json!(true);
    Ok((out, meta))
}
