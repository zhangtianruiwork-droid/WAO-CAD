//! Project v19000 aligned, orthogonal, origin-based datum mates onto independent
//! translation and angular coordinates at the saved identity orientation.
//! This supports plane coincidence and literal offsets. Angular coordinates
//! are used for local mobility analysis only, never for a rotation write.
use super::*;
use crate::text;
pub(super) struct Plane {
    name: String,
    a: String,
    b: String,
    axis: usize,
    distance: Option<f64>,
}
fn axis_of(connector: &V) -> R<usize> {
    let p = &connector["resolved"];
    let mut unit = None;
    for (k, a) in ["x", "y", "z"].into_iter().enumerate() {
        if !p["origin"][a].as_f64().is_some_and(|x| x.abs() < 1e-10) {
            return Err("仅支持经过组件原点的基准面".into());
        }
        match p["normal"][a].as_f64() {
            Some(0.) => {}
            Some(1.) if unit.is_none() => unit = Some(k),
            _ => return Err("仅支持沿坐标轴的正向基准面".into()),
        }
    }
    unit.ok_or("缺少基准面法向".into())
}
fn point(b: &[u8], at: usize) -> R<Delta> {
    let mut x = [0.; 3];
    for (j, v) in x.iter_mut().enumerate() {
        let i = at + 8 * j;
        *v = f64::from_le_bytes(b.get(i..i + 8).ok_or("基准面坐标截断")?.try_into()?);
    }
    Ok(x)
}
pub(super) fn decode(
    sys: &mut Equations,
    bytes: &[u8],
    tree: &Tree,
    features: &[V],
    binary: &BTreeMap<&str, Pose>,
) -> R<()> {
    let frames = unframe(bytes)?;
    let mut i = 0;
    let mut seen = BTreeSet::new();
    for _ in features {
        let row = frames.get(i..i + 5).ok_or("平面配合字段不足")?;
        let name = &row[0].1;
        if !seen.insert(name) {
            return Err("配合名重复".into());
        }
        let f = features
            .iter()
            .find(|f| f["name"] == *name)
            .ok_or("缺少平面配合")?;
        let op = &f["definition"]["operation"];
        let joint = &op["value"];
        let kind = &joint["kind"];
        let pair = array(&joint["connectors"]);
        if pair.len() != 2
            || f["suppressed"]["value"] != false
            || op["kind"] != "joint"
            || joint["alignment"]["kind"] != "aligned"
        {
            return Err("仅支持两个已对齐且未抑制的基准面".into());
        }
        let mut members = vec![];
        let axis = axis_of(&pair[0])?;
        for (side, connector) in pair.iter().enumerate() {
            let reference = &connector["inputs"][0]["reference"]["value"]["picks"]["value"];
            let context = &reference[0]["context"]["value"];
            if connector["kind"] != "plane"
                || axis_of(connector)? != axis
                || array(reference).len() != 1
                || array(context).len() != 1
            {
                return Err("基准面端点不唯一".into());
            }
            let key = &context[0]["occurrence"]["value"];
            let node = tree
                .roots()
                .find(|t| key == &t.key)
                .ok_or("端点不是直接组件")?;
            let component = &row[1 + side * 2];
            let named = &row[2 + side * 2];
            if component.1.split_once('@').map(|x| x.0) != Some(node.name.as_str())
                || named.1.split_once('@').map(|x| x.1) != Some(component.1.as_str())
                || named.0 != component.2 + 46
                || bytes.get(component.2..component.2 + 9) != Some(&[0, 0, 0, 0, 1, 0, 0, 0, 0])
            {
                return Err("基准面名称或引用校验失败".into());
            }
            let at = component.2 + 9;
            let p = read_delta(bytes, at)?;
            let loc = named.2 + 313;
            let abs = if bytes
                .get(loc..)
                .is_some_and(|s| s.starts_with(b"\xff\xff\x01\x00\x16\x00moAbsoluteRefPlnData_c"))
            {
                loc + 28
            } else if bytes.get(loc + 1) == Some(&128) {
                loc + 2
            } else {
                return Err("不是已识别的绝对基准面".into());
            };
            let q = point(bytes, abs)?;
            if !same(p, binary[node.name.as_str()].metres) || !same(p, q) {
                return Err("组件和基准面缓存不一致".into());
            }
            // Selection-time witnesses and the previous solver iterate are
            // historical records. Only these two current transforms move.
            sys.poses.push((node.name.clone(), at, p));
            sys.poses.push((node.name.clone(), abs, q));
            members.push(node.name.clone());
        }
        if members[0] == members[1] {
            return Err("配合组件重复".into());
        }
        let distance = match text(kind, "kind")? {
            "coincident" => None,
            "distance" => {
                let d = &kind["value"]["distance"];
                if d["kind"] != "literal" || frames.get(i + 5).map(|r| r.1.as_str()) != Some("D1") {
                    return Err("距离不是独立字面值".into());
                }
                let x = d["value"]
                    .as_f64()
                    .filter(|x| *x > 0. && *x <= 100000.)
                    .ok_or("距离超限")?;
                let at = frames[i + 5].2 + 22;
                let cached =
                    f64::from_le_bytes(bytes.get(at..at + 8).ok_or("截断距离")?.try_into()?);
                if !cached.is_finite() || (cached * 1000. - x).abs() > 1e-8 {
                    return Err("距离字段不一致".into());
                }
                i += 1;
                Some(x)
            }
            _ => return Err("未支持的配合类型".into()),
        };
        i += 5;
        sys.planes.push(Plane {
            name: name.clone(),
            a: members[0].clone(),
            b: members[1].clone(),
            axis,
            distance,
        });
    }
    if i != frames.len() {
        return Err("存在其他未识别配合".into());
    }
    Ok(())
}
pub(super) fn solve(
    planes: &[Plane],
    binary: &BTreeMap<&str, Pose>,
    summary: &mut V,
    edit: Option<(&str, Delta)>,
    moves: &mut Moves,
) -> R<Groups> {
    let mut free = 0usize;
    let mut max: f64 = 0.;
    let mut closure: f64 = 0.;
    let mut groups = vec![];
    let mut axis_groups = Groups::new();
    let mut map = json!({});
    let mut mates = vec![];
    let mut translational = 0;
    let mut cycles = 0;
    for (d, channel) in ["x", "y", "z", "rx", "ry", "rz"].into_iter().enumerate() {
        let mut graph = binary
            .keys()
            .map(|&s| (s, Vec::<(&str, f64)>::new()))
            .collect::<BTreeMap<_, _>>();
        let mut edges = 0;
        for p in planes {
            let axis = p.axis;
            if d < 3 && d != axis || d >= 3 && d - 3 == axis {
                continue;
            }
            let av = binary[p.a.as_str()].metres[axis];
            let bv = binary[p.b.as_str()].metres[axis];
            let mut gap = 0.;
            if d < 3 {
                let length = p.distance.unwrap_or(0.);
                gap = (length / 1000.).copysign(bv - av);
                max = max.max((bv - av - gap).abs() * 1000.);
                mates.push(json!({"name":p.name,"components":[p.a,p.b],"axis":channel,"kind":if p.distance.is_some(){"distance"}else{"coincident"},"distance_mm":length}));
            }
            graph.get_mut(p.a.as_str()).ok_or("缺 A")?.push((&p.b, gap));
            graph
                .get_mut(p.b.as_str())
                .ok_or("缺 B")?
                .push((&p.a, -gap));
            edges += 1;
        }
        let mut seen = BTreeSet::new();
        let mut cc = 0;
        for &first in graph.keys() {
            if !seen.insert(first) {
                continue;
            }
            cc += 1;
            let mut todo = vec![first];
            let mut offsets = BTreeMap::from([(first, 0.)]);
            while let Some(a) = todo.pop() {
                for &(b, gap) in &graph[a] {
                    let next = offsets[a] + gap;
                    if seen.insert(b) {
                        offsets.insert(b, next);
                        todo.push(b)
                    } else {
                        closure = closure.max((offsets[b] - next).abs() * 1000.)
                    }
                }
            }
            let names = offsets.keys().copied().collect::<Vec<_>>();
            let fixed = names
                .iter()
                .copied()
                .filter(|n| binary[n].fixed)
                .collect::<Vec<_>>();
            let open = fixed.is_empty();
            groups.push(
                json!({"channel":channel,"components":names,"fixed":fixed,"dof":usize::from(open)}),
            );
            if open {
                free += 1;
            }
            if d >= 3 {
                continue;
            }
            if open {
                translational += 1;
            }
            for &n in &names {
                if map.get(n).is_none() {
                    map[n] = json!({})
                }
                map[n][channel] = if open { json!(names) } else { json!([]) };
                if open {
                    let group = axis_groups.entry(n.to_owned()).or_default();
                    group.extend(names.iter().map(|n| n.to_string()));
                }
            }
            let Some((target, delta)) = edit else {
                continue;
            };
            if !offsets.contains_key(target) || delta[d] == 0. {
                continue;
            }
            if !open {
                return Err(format!("{channel} 方向被固定基准面约束，已拒绝平移").into());
            }
            let driven = binary[target].metres[d] + delta[d];
            for &n in &names {
                let solved = driven + offsets[n] - offsets[target];
                let expected = binary[n].metres[d] + delta[d];
                max = max.max((solved - expected).abs() * 1000.);
                moves.entry(n.to_owned()).or_default()[d] = delta[d];
            }
        }
        if d < 3 {
            cycles += edges + cc - binary.len();
        }
    }
    for group in axis_groups.values_mut() {
        group.sort();
        group.dedup();
    }
    let positions = binary
        .iter()
        .map(|(&n, b)| {
            (
                n,
                add(b.metres, moves.get(n).copied().unwrap_or_default()).map(|x| x * 1000.),
            )
        })
        .collect::<BTreeMap<_, _>>();
    let rows = 3 * planes.len() + 6 * binary.values().filter(|b| b.fixed).count();
    let rank = 6 * binary.len() - free;
    summary["mates"] = json!(mates);
    summary["translation_axes"] = map;
    summary["assembly_solver"] = json!({
        "method":"datum plane coordinate graph","scope":"aligned orthogonal planes, saved orientation","groups":groups,"dof":free,
        "translation_dof":translational,"rank":rank,"rows":rows,"redundant_rows":rows-rank,"cycles":cycles,
        "cycle_residual_mm":closure,"residual_mm":max,"tolerance_mm":1e-7,"solved":max.max(closure)<1e-7,"positions_mm":positions,
    });
    if max.max(closure) >= 1e-7 {
        return Err("基准面配合闭合校验失败".into());
    }
    Ok(axis_groups)
}
