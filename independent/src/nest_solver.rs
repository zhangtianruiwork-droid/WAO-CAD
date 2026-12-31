//! Exact rigid subgraph solver for the v19000 Lock record.
//! Compare the independently stored relative displacement, both mate-side
//! transforms and every instance reference. No inference from AABBs.
#[path = "nest_plane.rs"]
mod plane;
use super::nest::Tree;
use super::*;
type Delta = [f64; 3];
type Graph = BTreeMap<String, Vec<(String, Delta)>>;
pub(super) const STREAM: &str = "Contents/Config-0-MatesList";
pub(super) struct Equations {
    poses: Vec<(String, usize, Delta)>,
    planes: Vec<plane::Plane>,
    edges: Vec<(String, String, String, Delta)>,
}
fn unframe(b: &[u8]) -> R<Vec<(usize, String, usize)>> {
    let mut out = vec![];
    for i in memchr::memmem::find_iter(b, b"\xff\xfe\xff") {
        let len = *b.get(i + 3).ok_or("配合帧截断")? as usize;
        if len == 0 {
            continue;
        }
        if len >= 255 || out.len() >= 1536 {
            return Err("配合表超限".into());
        }
        let end = i + 4 + 2 * len;
        let v = String::from_utf16(
            &b.get(i + 4..end)
                .ok_or("配合文本截断")?
                .chunks_exact(2)
                .map(|c| u16::from_le_bytes([c[0], c[1]]))
                .collect::<Vec<_>>(),
        )?;
        out.push((i, v, end));
    }
    Ok(out)
}
fn read_delta(b: &[u8], at: usize) -> R<Delta> {
    if b.get(at + 24..at + 32) != Some(&1f64.to_le_bytes()) {
        return Err("配合不是单位刚体变换".into());
    }
    let mut v = [0.; 3];
    for (j, d) in v.iter_mut().enumerate() {
        let i = at + 8 * j;
        *d = f64::from_le_bytes(b[i..i + 8].try_into()?);
        if !d.is_finite() || d.abs() > 200. {
            return Err("配合偏移无效".into());
        }
    }
    Ok(v)
}
fn add(a: Delta, b: Delta) -> Delta {
    std::array::from_fn(|j| a[j] + b[j])
}
fn neg(a: Delta) -> Delta {
    a.map(|x| -x)
}
fn norm(a: Delta) -> f64 {
    a.into_iter().map(|x| x * x).sum::<f64>().sqrt()
}
impl Equations {
    pub(super) fn decode(
        bytes: &[u8],
        tree: &Tree,
        features: &V,
        occ: &V,
        binary: &BTreeMap<&str, Pose>,
    ) -> R<Self> {
        let mut sys = Self {
            edges: vec![],
            poses: vec![],
            planes: vec![],
        };
        let fs = array(features);
        if fs.len() > 512
            || bytes.get(4..6) != Some(&(fs.len() as u16).to_le_bytes())
            || bytes.len() > 4 << 20
        {
            return Err("配合表与解析数量不一致".into());
        }
        if fs.is_empty() {
            return if bytes.len() == 6 {
                Ok(sys)
            } else {
                Err("未知配合记录".into())
            };
        }
        if !bytes[6..].starts_with(b"\xff\xff\x01\x00\x0c\x00moMateLock_c") {
            plane::decode(&mut sys, bytes, tree, fs, binary)?;
            return Ok(sys);
        }
        let frames = unframe(bytes)?;
        if frames.len() != fs.len() * 3 || frames[0].0 != 26 {
            return Err("配合结构不匹配".into());
        }
        let mut seen = BTreeSet::new();
        for (j, rows) in frames.chunks_exact(3).enumerate() {
            let name = &rows[0].1;
            let f = fs
                .iter()
                .find(|f| f["name"] == *name)
                .ok_or("未找到配合特征")?;
            if !seen.insert(name) {
                return Err("配合名重复".into());
            }
            let ends = lock_pair(occ, f)?;
            let mut pair = vec![];
            for (side, n) in rows[1..].iter().zip(ends) {
                let item = tree
                    .roots()
                    .find(|x| x.name == n && x.display == side.1)
                    .ok_or("嵌套配合端点或标识不一致")?;
                if bytes.get(side.2..side.2 + 9) != Some(&[0, 0, 0, 0, 1, 0, 0, 0, 0]) {
                    return Err("配合端点不是刚体平移".into());
                }
                let at = side.2 + 9;
                let value = read_delta(bytes, at)?;
                if !same(value, binary[item.name.as_str()].metres) {
                    return Err("配合缓存与配置位姿不一致".into());
                }
                sys.poses.push((n.clone(), at, value));
                pair.push(n);
            }
            // Frames after the first have two MFC type references before their name.
            let end = frames
                .get(3 * (j + 1))
                .map_or(bytes.len(), |next| next.0.saturating_sub(4));
            let at = end.checked_sub(33).ok_or("锁定矩阵截断")?;
            if at != rows[2].2 + 9 + 644
                || bytes.get(at - 9..at) != Some(&[255, 254, 255, 0, 255, 254, 255, 0, 0])
                || bytes[end - 1] != 0
            {
                return Err("未知锁定矩阵格式".into());
            }
            let delta = read_delta(bytes, at)?;
            sys.edges
                .push((name.clone(), pair[0].clone(), pair[1].clone(), delta));
        }
        Ok(sys)
    }
    pub(super) fn solve(
        &self,
        binary: &BTreeMap<&str, Pose>,
        summary: &mut V,
        edit: Option<(&str, Delta)>,
        moves: &mut Moves,
    ) -> R<Groups> {
        if !self.planes.is_empty() {
            return plane::solve(&self.planes, binary, summary, edit, moves);
        }
        let mut graph: Graph = binary.keys().map(|&n| (n.to_owned(), vec![])).collect();
        let mut rows = vec![];
        let mut max: f64 = 0.;
        for (name, a, b, d) in &self.edges {
            let av = binary[a.as_str()].metres;
            let bv = binary[b.as_str()].metres;
            let residual = norm(add(add(av, neg(bv)), neg(*d))) * 1000.;
            max = max.max(residual);
            rows.push(
                json!({"name":name,"kind":"lock","components":[a,b],"offset_mm":d.map(|x|1000.*x)}),
            );
            graph
                .get_mut(a)
                .ok_or("配合端点 A 缺失")?
                .push((b.clone(), neg(*d)));
            graph
                .get_mut(b)
                .ok_or("配合端点 B 缺失")?
                .push((a.clone(), *d));
        }
        let mut visited = BTreeSet::new();
        let mut groups = vec![];
        let mut movable = Groups::new();
        let mut free = 0usize;
        let mut cycle_max: f64 = 0.;
        let mut predicted = BTreeMap::new();
        for first in graph.keys() {
            if !visited.insert(first.clone()) {
                continue;
            }
            let mut relative = BTreeMap::from([(first.clone(), [0.; 3])]);
            let mut queue = vec![first.clone()];
            while let Some(a) = queue.pop() {
                for (b, d) in &graph[&a] {
                    let next = add(relative[&a], *d);
                    if visited.insert(b.clone()) {
                        relative.insert(b.clone(), next);
                        queue.push(b.clone())
                    } else {
                        cycle_max = cycle_max.max(norm(add(relative[b], neg(next))) * 1000.)
                    }
                }
            }
            let names = relative.keys().cloned().collect::<Vec<_>>();
            let fixed = names
                .iter()
                .filter(|n| binary[n.as_str()].fixed)
                .collect::<Vec<_>>();
            let anchor = fixed.first().copied().unwrap_or(first);
            let mut xyz = binary[anchor.as_str()].metres;
            if fixed.is_empty() {
                free += 1;
                for n in &names {
                    movable.insert(n.clone(), names.clone());
                }
                if let Some((target, shift)) = edit {
                    if let Some(delta) = relative.get(target) {
                        xyz = add(add(binary[target].metres, shift), neg(*delta));
                    }
                }
            }
            for (n, offset) in &relative {
                let pos = add(add(xyz, *offset), neg(relative[anchor]));
                let mut expected = binary[n.as_str()].metres;
                if let Some((target, shift)) = edit {
                    if fixed.is_empty() && relative.contains_key(target) {
                        expected = add(expected, shift)
                    }
                }
                max = max.max(norm(add(pos, neg(expected))) * 1000.);
                predicted.insert(n.clone(), json!(pos.map(|x| x * 1000.)));
            }
            groups.push(
                json!({"components":names,"fixed":fixed,"dof":if fixed.is_empty(){6}else{0}}),
            );
        }
        let n = binary.len();
        let constraints = 6 * (self.edges.len() + binary.values().filter(|p| p.fixed).count());
        let rank = 6 * (n - free);
        summary["mates"] = json!(rows);
        summary["assembly_solver"] = json!({
            "method":"rigid-lock graph","scope":"top-level rigid occurrences","groups":groups,"dof":6*free,
            "rank":rank,"rows":constraints,"redundant_rows":constraints-rank,
            "cycles":self.edges.len()+groups.len()-n,"cycle_residual_mm":cycle_max,
            "residual_mm":max,"tolerance_mm":0.0000001,"solved":max.max(cycle_max)<1e-7,
            "positions_mm":predicted
        });
        if max.max(cycle_max) >= 1e-7 {
            return Err("锁定配合位置残差超限或回路不闭合".into());
        }
        if let Some((name, shift)) = edit {
            if let Some(group) = movable.get(name) {
                for s in group {
                    moves.insert(s.clone(), shift);
                }
            }
        }
        Ok(movable)
    }
    pub(super) fn endpoints(&self, records: usize) -> usize {
        if self.planes.is_empty() {
            records
        } else {
            records / 2
        }
    }
    pub(super) fn write(&self, b: &mut [u8], moves: &Moves) -> usize {
        let mut count = 0;
        for (name, at, old) in &self.poses {
            let Some(&shift) = moves.get(name) else {
                continue;
            };
            for (j, x) in add(*old, shift).into_iter().enumerate() {
                let i = at + 8 * j;
                b[i..i + 8].copy_from_slice(&x.to_le_bytes());
            }
            count += 1;
        }
        count
    }
}

#[cfg(test)]
mod test {
    use super::*;
    fn triangle(e: f64) -> Equations {
        Equations {
            poses: vec![],
            planes: vec![],
            edges: vec![
                ("AB".into(), "A".into(), "B".into(), [-0.1, 0., 0.]),
                ("BC".into(), "B".into(), "C".into(), [0., -0.1, 0.]),
                ("CA".into(), "C".into(), "A".into(), [0.1, 0.1 + e, 0.]),
            ],
        }
    }
    fn nodes() -> BTreeMap<&'static str, Pose> {
        let p = |x, y| Pose {
            metres: [x, y, 0.],
            ..Default::default()
        };
        BTreeMap::from([("A", p(0., 0.)), ("B", p(0.1, 0.)), ("C", p(0.1, 0.1))])
    }
    #[test]
    fn rigid_triangle_cycle() {
        let mut result = json!({});
        let mut moves = Moves::new();
        let groups = triangle(0.)
            .solve(
                &nodes(),
                &mut result,
                Some(("B", [0.002, 0., 0.])),
                &mut moves,
            )
            .unwrap();
        let report = &result["assembly_solver"];
        assert_eq!(report["cycles"], 1);
        assert_eq!(report["dof"], 6);
        assert_eq!(report["rank"], 12);
        assert_eq!(report["redundant_rows"], 6);
        assert_eq!(groups["A"].len(), 3);
        assert_eq!(moves["C"], [0.002, 0., 0.]);
        assert!(report["cycle_residual_mm"].as_f64().unwrap() < 1e-9);
    }
    #[test]
    fn anchored_cycle_cannot_be_driven() {
        let mut result = json!({});
        let mut moves = Moves::new();
        let mut data = nodes();
        data.get_mut("A").unwrap().fixed = true;
        let groups = triangle(0.)
            .solve(&data, &mut result, Some(("B", [0.002, 0., 0.])), &mut moves)
            .unwrap();
        assert!(groups.is_empty() && moves.is_empty());
        assert_eq!(result["assembly_solver"]["dof"], 0);
    }
    #[test]
    fn inconsistent_loop_rejected() {
        let mut result = json!({});
        let mut moves = Moves::new();
        assert!(triangle(0.001)
            .solve(&nodes(), &mut result, None, &mut moves)
            .is_err());
        assert!(moves.is_empty());
        let r = &result["assembly_solver"];
        assert_eq!(r["solved"], false);
        assert!((r["cycle_residual_mm"].as_f64().unwrap() - 1.).abs() < 1e-9);
    }
}
