//! Topology-preserving edits to v4 prismatic part caches.
//! Never search the file for a dimension scalar. Only decoded carriers and
//! complete display strips, boxes and physical property records are eligible.
use super::{cache::*, *};
use cadmpeg_parasolid::xt::{
    layout_profile::ParasolidFixedLayout, node_kind::NodeKind as K, topology::Graph,
};
use flate2::{bufread::ZlibDecoder, write::ZlibEncoder, Compression};
use memchr::memmem;
use std::io::{Read, Write};
type Shift = (Face, f64);
fn moved([x, y, z]: [f64; 3], s: &[Shift]) -> Option<f64> {
    s.iter()
        .find(|(f, _)| f.contains(x, y) && (z - f.z).abs() < 1e-5)
        .map(|(_, v)| *v)
}
fn count(b: &[u8], i: usize) -> R<usize> {
    Ok(u32::from_le_bytes(b.get(i..i + 4).ok_or("分区头越界")?.try_into()?) as usize)
}
fn change_ps(b: &mut Vec<u8>, s: &[Shift], ir: &CadIr) -> R<usize> {
    let size = count(b, 20)?;
    let packed = count(b, 24)?;
    if size > 64 * 1024 * 1024
        || packed + 32 != count(b, 0)?
        || b.get(28 + packed..36 + packed) != Some(&[0u8; 8])
    {
        return Err("无法定位独立分区帧".into());
    }
    let mut decoder = ZlibDecoder::new(&b[28..28 + packed]);
    let mut ps = vec![];
    decoder
        .by_ref()
        .take(size as u64 + 1)
        .read_to_end(&mut ps)?;
    if ps.len() != size
        || decoder.total_in() != packed as u64
        || !ps.starts_with(b"PS\0\0")
        || memmem::find(&ps[..size.min(130)], b"(partition)").is_none()
    {
        return Err("实体分区不完整".into());
    }
    let graph = Graph::parse(&ps, &ParasolidFixedLayout);
    let mut writes = profile7::relocate(&ps, ir, s)?;
    let mut horizontal = 0;
    for n in graph.nodes() {
        let offset = match n.kind() {
            K::Point => n.point_coordinate_offset(),
            K::Line => n.end().checked_sub(48),
            K::Plane => n.end().checked_sub(72),
            K::Ellipse => n.end().checked_sub(88),
            K::Circle | K::Cylinder => n.end().checked_sub(80),
            _ => continue,
        }
        .filter(|i| *i >= n.pos() && i + 24 <= n.end() && n.end() <= ps.len())
        .ok_or("几何字段越界")?;
        let val = |i| f64::from_be_bytes(ps[offset + i..offset + i + 8].try_into().unwrap());
        if let Some(to) = moved([val(0) * 1000., val(8) * 1000., val(16) * 1000.], s) {
            if n.kind() == K::Plane && (val(40).abs() - 1.).abs() < 1e-12 {
                horizontal += 1;
            }
            writes.push((offset + 16, to));
        }
    }
    if horizontal != s.len() {
        return Err("该配置的平面记录与活动实体不一致".into());
    }
    for &(i, to) in &writes {
        ps[i..i + 8].copy_from_slice(&(to / 1000.).to_be_bytes());
    }
    let mut enc = ZlibEncoder::new(vec![], Compression::fast());
    enc.write_all(&ps)?;
    let z = enc.finish()?;
    b[0..4].copy_from_slice(&((z.len() + 32) as u32).to_le_bytes());
    b[24..28].copy_from_slice(&(z.len() as u32).to_le_bytes());
    b.splice(28..28 + packed, z);
    Ok(writes.len())
}
pub(super) fn strips(ir: &CadIr, s: &[Shift]) -> R<Vec<(Vec<u8>, Vec<u8>)>> {
    let mut ret = vec![];
    for layer in &ir.model.tessellations {
        let m = serde_json::to_value(layer)?;
        for strip in list(&m["mesh"]["strips"])? {
            let mut before = vec![];
            let mut after = vec![];
            let encode = |p: [f64; 3]| {
                p.into_iter()
                    .flat_map(|v| ((v / 1000.) as f32).to_le_bytes())
            };
            for p in list(strip)? {
                let mut a = xyz(&p["position"])?;
                before.extend(encode(a));
                if let Some(z) = moved(a, s) {
                    a[2] = z
                }
                after.extend(encode(a));
            }
            if before.len() < 36 {
                return Err("不完整的显示条带".into());
            }
            ret.push((before, after));
            if ret.len() > 30000 {
                return Err("显示条带过多".into());
            }
        }
    }
    Ok(ret)
}
fn display(b: &mut [u8], mesh: &[(Vec<u8>, Vec<u8>)]) -> R<usize> {
    let mut ranges = vec![];
    let mut budget = 1024 * 1024 * 1024usize;
    for (o, n) in mesh {
        if o == n {
            continue;
        }
        budget = budget.checked_sub(b.len()).ok_or("网格映射超限")?;
        let mut hits = memmem::find_iter(b, o);
        let i = hits.next().ok_or("未找到完整显示条带")?;
        if hits.next().is_some() {
            return Err("显示条带不唯一".into());
        }
        ranges.push((i, n));
    }
    ranges.sort_by_key(|r| r.0);
    let mut end = 0;
    for &(i, n) in &ranges {
        if i < end {
            return Err("显示条带重叠".into());
        }
        end = i + n.len();
        b[i..end].copy_from_slice(n)
    }
    Ok(ranges.len())
}
// Native display face centres and extrema are stored in SI as triplets.
// Only numeric triples at the matched end face or its bounds are eligible.
pub(super) fn bounds(b: &mut [u8], s: &[Shift], overall: &Face, display: bool) -> usize {
    let mut hits = 0;
    for (f, to) in s {
        if f.z.abs() < 1e-7 {
            continue;
        }
        let mut offsets = vec![];
        for i in memmem::find_iter(b, &(f.z / 1000.).to_le_bytes()) {
            if i < 16 {
                continue;
            }
            let get = |idx| f64::from_le_bytes(b[idx..idx + 8].try_into().unwrap()) * 1000.;
            let (x, y) = (get(i - 16), get(i - 8));
            let close = |a: f64, b: f64| (a - b).abs() < 1e-6;
            // Spline extrema in the SW broad-phase box may be conservative.
            // Anchor to the full ordered six-double box with the three
            // unaffected XY bounds fixed; only the upper Z may change.
            if close(f.z, overall.z)
                && close(x, overall.xy[2])
                && i + 32 <= b.len()
                && close(get(i + 8), overall.xy[0])
                && y > overall.xy[3] + 1e-6
                && y - overall.xy[3] < overall.xy[3] - overall.xy[1]
                && close(get(i + 24), 0.)
                && (close(get(i + 16), overall.xy[1])
                    || (display && get(i + 16) > overall.xy[1] && get(i + 16) < overall.xy[3]))
            {
                offsets.push(i);
                continue;
            }
            if !f.contains(x, y) {
                continue;
            }
            let corner = |j: usize| close(x, f.xy[j]) && close(y, f.xy[j + 1]);
            let centre = close(x, (f.xy[0] + f.xy[2]) * 0.5) && close(y, (f.xy[1] + f.xy[3]) * 0.5);
            let ext = close(f.z, overall.z)
                && close(x, overall.xy[2])
                && close(y, overall.xy[3])
                && i + 32 <= b.len()
                && close(get(i + 8), overall.xy[0])
                && close(get(i + 16), overall.xy[1]);
            if ext
                || display
                    && (centre
                        || corner(0)
                        || corner(2)
                        || close(x, f.xy[0]) && close(y, f.xy[3])
                        || close(x, f.xy[2]) && close(y, f.xy[1]))
            {
                offsets.push(i)
            }
        }
        for i in offsets {
            b[i..i + 8].copy_from_slice(&(to / 1000.).to_le_bytes());
            hits += 1
        }
    }
    hits
}
pub(super) fn properties(b: &mut Vec<u8>, model: &V, before: f64) -> R<usize> {
    let mut xml = String::from_utf8(b.clone())?;
    let mut pos = 0;
    let mut hits = 0;
    while let Some(i) = xml[pos..].find("<property name=\"SW-MassProp-Config-") {
        pos += i;
        let end = pos + xml[pos..].find("</property>").ok_or("无效质量记录")?;
        let Some(m) = xml[pos..end].find("<vt:lpstr>") else {
            pos = end;
            continue;
        };
        let start = pos + m + "<vt:lpstr>".len();
        let end = start + xml[start..end].find("</vt:lpstr>").ok_or("无效质量字段")?;
        let mut fields = xml[start..end]
            .split(',')
            .map(str::trim)
            .map(String::from)
            .collect::<Vec<_>>();
        let tolerance = if model["span_integration"] == true {
            (before * 2e-5).max(1e-4)
        } else {
            1e-4
        };
        if fields.len() != 14 || (fields[3].parse::<f64>()? * 1e9 - before).abs() > tolerance {
            return Err("存在不同实体的配置或旧质量缓存".into());
        }
        let density = fields[5].parse::<f64>()? / fields[3].parse::<f64>()?;
        if !density.is_finite() || density <= 0. {
            return Err("材料密度不可识别".into());
        }
        let center: [f64; 3] = serde_json::from_value(model["centroid_mm"].clone())?;
        let moments: [f64; 6] = serde_json::from_value(model["inertia_mm5"].clone())?;
        let vol = num(&model["volume"])? * 1e-9;
        for i in 0..3 {
            fields[i] = format!("{:.16}", center[i] * 1e-3)
        }
        fields[3] = format!("{vol:.16}");
        fields[4] = format!("{:.16}", num(&model["area"])? * 1e-6);
        fields[5] = format!("{:.16}", density * vol);
        for i in 0..6 {
            fields[i + 6] = format!(
                "{:.16}",
                moments[i] * density * 1e-15 * if i < 3 { 1. } else { -1. }
            )
        }
        let row = fields.join(", ");
        xml.replace_range(start..end, &row);
        pos = start + row.len();
        hits += 1;
    }
    *b = xml.into_bytes();
    Ok(hits)
}
// SW stores two binary copies of each configuration mass row as well
// as the XML record. Off-diagonal terms have opposite signs in XML.
// Require a contiguous match of *all twelve* SI fields before substitution.
pub(super) type MassPair = ([f64; 12], [f64; 12]);
pub(super) fn mass_pairs(raw: &[u8], model: &V, before: f64) -> R<Vec<MassPair>> {
    fn rows(bytes: &[u8]) -> R<Vec<[f64; 12]>> {
        let doc = roxmltree::Document::parse(std::str::from_utf8(bytes)?.trim_end_matches('\0'))?;
        let mut out = vec![];
        for node in doc.descendants().filter(|x| {
            x.attribute("name")
                .is_some_and(|v| v.starts_with("SW-MassProp-Config-"))
        }) {
            let Some(value) = node
                .descendants()
                .find(|x| x.has_tag_name("lpstr"))
                .and_then(|x| x.text())
            else {
                continue;
            };
            let mut fields = [0.; 12];
            let mut data = value.split(',');
            for (i, x) in fields.iter_mut().enumerate() {
                *x = data.next().ok_or("质量行不完整")?.trim().parse::<f64>()?
                    * if i >= 9 { -1. } else { 1. };
                if !x.is_finite() {
                    return Err("无效质量字段".into());
                }
            }
            out.push(fields);
        }
        Ok(out)
    }
    let mut pairs = vec![];
    labels::named(
        raw,
        |name, b| {
            if name == "docProps/ISolidWorksInformation.xml" {
                let old = rows(b)?;
                properties(b, model, before)?;
                pairs.extend(old.into_iter().zip(rows(b)?));
            }
            Ok(0)
        },
        0,
    )?;
    if pairs.is_empty() || pairs.len() > 32 {
        return Err("未核实质量属性".into());
    }
    Ok(pairs)
}
pub(super) fn physical(b: &mut [u8], pairs: &[MassPair]) -> R<usize> {
    let mut changes = vec![];
    // Compare only the leading bytes of the volume until a candidate is
    // found. Decimal XML can differ by half of its final place.
    for (old, new) in pairs {
        let hi = old[3].to_le_bytes()[7];
        for j in memmem::find_iter(b, &[hi]) {
            if j < 31 || j + 65 > b.len() {
                continue;
            }
            let pos = j - 31;
            if old.iter().enumerate().all(|(k, x)| {
                let at = pos + 8 * k;
                let y = f64::from_le_bytes(b[at..at + 8].try_into().unwrap());
                (x - y).abs() <= 1.1e-16 + 1e-14 * x.abs()
            }) {
                changes.push((pos, new))
            }
        }
    }
    changes.sort_unstable_by_key(|v| v.0);
    changes.dedup_by_key(|v| v.0);
    if changes.windows(2).any(|p| p[0].0 + 96 > p[1].0) {
        return Err("质量记录重叠".into());
    }
    for (pos, val) in &changes {
        for (i, x) in val.iter().enumerate() {
            let start = *pos + i * 8;
            b[start..start + 8].copy_from_slice(&x.to_le_bytes());
        }
    }
    Ok(changes.len())
}
pub fn sync(raw: &[u8], ir: &CadIr, model: &V) -> R<(Vec<u8>, V)> {
    let h = planes(ir)?;
    let old = volume(&h);
    let edits = match_planes(&h, model)?;
    if ir.geometry.faces.len() as u64 != model["faces"].as_u64().unwrap_or(0) {
        return Err("历史重建引起面数量变化".into());
    }
    let mut meta = json!({"status":"consistent","native_mm3":old,"before_mm3":old,"horizontal_faces":h.len(),"planes_changed":edits.len(),"display_strips":0,"partitions":0,"mass_records":0});
    if edits.is_empty() {
        return Ok((raw.to_vec(), meta));
    }
    if edits.len() > 32
        || edits.iter().any(|(a, _)| {
            edits
                .iter()
                .any(|(b, t)| (b.z - a.z).abs() > 1e-7 && (t - a.z).abs() < 1e-7)
        })
    {
        return Err("多个支承面重合，无法安全更新".into());
    }
    let mesh = strips(ir, &edits)?;
    let mut overall = h[0].clone();
    for f in &h {
        overall.z = overall.z.max(f.z);
        for i in 0..2 {
            overall.xy[i] = overall.xy[i].min(f.xy[i]);
            overall.xy[i + 2] = overall.xy[i + 2].max(f.xy[i + 2]);
        }
    }
    let (mut partitions, mut lists, mut mass) = (0, 0, 0);
    let props = mass_pairs(raw, model, old)?;
    let mut binary = 0;
    let (new, report) = labels::named(
        raw,
        |name, b| {
            let mut n = 0;
            if name.starts_with("Contents/Config-") && name.ends_with("-Partition") {
                n = change_ps(b, &edits, ir)?;
                partitions += 1;
            } else if name == "Contents/DisplayLists" {
                lists = display(b, &mesh)?;
                n = lists + bounds(b, &edits, &overall, true);
            } else if name == "Header2"
                || name.starts_with("Contents/Config-")
                    && (name.ends_with("-LWDATA")
                        || name.ends_with("-ModelHeader")
                        || name["Contents/Config-".len()..].parse::<usize>().is_ok())
            {
                n = bounds(b, &edits, &overall, false)
            } else if name == "docProps/ISolidWorksInformation.xml" {
                mass = properties(b, model, old)?;
                n = mass;
            }
            if name == "Contents/CMgr"
                || name
                    .strip_prefix("Contents/Config-")
                    .is_some_and(|v| v.parse::<u32>().is_ok())
            {
                let count = physical(b, &props)?;
                n += count;
                binary += count;
            }
            Ok(n)
        },
        2,
    )?;
    if partitions == 0
        || lists == 0
        || partitions != ir.design.configurations.len().max(1)
        || mass != partitions
    {
        return Err("未覆盖所有实体分区、质量记录或显示网格".into());
    }
    let (after, _, _) = read(&new)?.into_parts();
    records::verify(ir, &after, &V::Null)?;
    if records::formulas(raw)? != records::formulas(&new)? {
        return Err("缓存写入改变了方程".into());
    }
    let fresh = planes(&after)?;
    if !match_planes(&fresh, model)?.is_empty() {
        return Err("原生几何回读仍为旧值".into());
    }
    let check = strips(&after, &[])?;
    if check.len() != mesh.len() || check.iter().zip(&mesh).any(|(a, b)| a.0 != b.1) {
        return Err("显示条带回读不一致".into());
    }
    meta["status"] = json!("refreshed");
    meta["native_mm3"] = json!(volume(&fresh));
    meta["display_strips"] = json!(lists);
    meta["partitions"] = json!(partitions);
    meta["mass_records"] = json!(mass);
    meta["binary_mass_records"] = json!(binary);
    if binary != mass * 2 {
        meta["mass_warning"] = json!("未定位全部二进制质量副本，外部质量统计须重新计算");
    }
    meta["archive"] = report;
    Ok((new, meta))
}
