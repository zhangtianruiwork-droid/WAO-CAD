//! Cached occurrence transforms and assembly bounds, v19000 identity rotations.
//! All locations are tied to the same component ID, qualified occurrence name
//! and current transform. Refuse any mismatch instead of updating one copy.
use super::*;

const DISPLAY: &str = "Contents/DisplayLists";
const MANAGER: &str = "SwDocContentMgr/SwDocContentMgrInfo";
const LIGHT: &str = "Contents/Config-0-LWDATA";
const BOXES: [(&str, usize); 5] = [
    ("Contents/Config-0", 2),
    (LIGHT, 1),
    ("Contents/Config-0-ModelHeader", 1),
    (DISPLAY, 2),
    ("Header2", 1),
];
fn bytes(nums: &[f64]) -> Vec<u8> {
    nums.iter().flat_map(|x| x.to_le_bytes()).collect()
}
fn values<const N: usize>(b: &[u8]) -> Option<[f64; N]> {
    let mut ret = [0.; N];
    for (dest, a) in ret.iter_mut().zip(b.get(..N * 8)?.chunks_exact(8)) {
        *dest = f64::from_le_bytes(a.try_into().ok()?);
        if !dest.is_finite() || dest.abs() > 1000. {
            return None;
        }
    }
    Some(ret)
}

pub(super) fn limits(b: &[u8]) -> Option<[f64; 6]> {
    let a = values::<6>(b.get(203..)?)?;
    (0..3).all(|j| a[j] > a[j + 3]).then_some(a)
}
fn take_mfc<'a>(b: &'a [u8], at: &mut usize) -> Option<&'a [u8]> {
    if b.get(*at..*at + 3)? != [255, 254, 255] {
        return None;
    }
    let n = *b.get(*at + 3)?;
    if n == 255 {
        return None;
    }
    let start = *at + 4;
    *at = start + 2 * usize::from(n);
    b.get(start..*at)
}
fn manager_at(b: &[u8], p: &Pose, sub: bool) -> Option<usize> {
    let prefix = [p.id, u32::MAX, 1, if sub { 2 } else { 1 }]
        .into_iter()
        .flat_map(u32::to_le_bytes)
        .collect::<Vec<_>>();
    let mut hits = b
        .windows(prefix.len())
        .enumerate()
        .filter(|(_, v)| *v == prefix);
    let mut at = hits.next()?.0 + prefix.len();
    if hits.next().is_some() {
        return None;
    }
    take_mfc(b, &mut at)?;
    at += 4;
    take_mfc(b, &mut at)?;
    take_mfc(b, &mut at)?;
    if b.get(at..at + 5)? != [u8::from(sub), 0, 0, 0, 0] {
        return None;
    }
    Some(at + 5)
}

fn display_at(b: &[u8], name: &str) -> Option<usize> {
    let key = name
        .encode_utf16()
        .flat_map(u16::to_le_bytes)
        .collect::<Vec<_>>();
    let mut hits = memchr::memmem::find_iter(b, &key).filter_map(|i| {
        let mut at = i.checked_sub(4)?;
        if take_mfc(b, &mut at)? != key || *b.get(at)? != 0 {
            return None;
        }
        Some(at + 1)
    });
    let pos = hits.next()?;
    hits.next().is_none().then_some(pos)
}
fn bounds(poses: &BTreeMap<&str, Pose>, moves: &Moves) -> [f64; 6] {
    let mut a = [f64::NEG_INFINITY; 6];
    a[3..].fill(f64::INFINITY);
    for (name, p) in poses {
        let shift = moves.get(*name).copied().unwrap_or_default();
        for j in 0..3 {
            let t = p.metres[j] + shift[j];
            a[j] = a[j].max(t + p.limits[j]);
            a[j + 3] = a[j + 3].min(t + p.limits[j + 3]);
        }
    }
    a
}
#[derive(Default)]
pub(super) struct Cache {
    offsets: BTreeMap<String, Vec<usize>>,
    poses: BTreeMap<String, Vec<(String, usize, [f64; 3])>>,
    header: [f64; 10],
}
impl Cache {
    pub(super) fn build(raw: &[u8], poses: &BTreeMap<&str, Pose>, tree: &nest::Tree) -> R<Self> {
        let mut cache = Self::default();
        let mut members = BTreeMap::new();
        labels::named(
            raw,
            |key, b| {
                if (key == MANAGER || BOXES.iter().any(|(n, _)| key == *n))
                    && (b.len() > 12 * 1024 * 1024
                        || members.insert(key.to_owned(), std::mem::take(b)).is_some())
                {
                    return Err("缓存记录不唯一或过大".into());
                }
                Ok(0)
            },
            0,
        )?;
        let h = members
            .get(LIGHT)
            .and_then(|m| m.get(4..))
            .and_then(values::<10>)
            .ok_or("缺少装配包围盒")?;
        let a = bounds(poses, &Moves::new());
        if h[9] <= 0. || (0..6).any(|i| (h[3 + i] - a[i]).abs() > 1e-10) {
            return Err("装配包围盒与零件位姿不匹配".into());
        }
        if !tree
            .bbox
            .is_some_and(|a| (0..6).all(|i| (a[i] - h[3 + (i + 3) % 6]).abs() < 1e-10))
        {
            return Err("装配树与二进制包围盒不匹配".into());
        }
        cache.header = h;
        let pattern = bytes(&h);
        for (key, required) in BOXES {
            let data = members.get(key).ok_or("装配缓存缺失")?;
            let hits = data
                .windows(pattern.len())
                .enumerate()
                .filter_map(|(i, x)| (x == pattern).then_some(i))
                .take(required + 1)
                .collect::<Vec<_>>();
            if hits.len() != required {
                return Err(format!("{} 包围盒副本不匹配", key).into());
            }
            cache.offsets.insert(key.to_owned(), hits);
        }
        for key in [DISPLAY, MANAGER] {
            let data = members.get(key).ok_or("装配显示缓存缺失")?;
            let mut locs = vec![];
            let mut assigned = std::collections::BTreeSet::new();
            for node in &tree.items {
                if key == MANAGER && node.depth != 1 {
                    continue;
                }
                let at = if key == DISPLAY {
                    display_at(data, &node.display)
                } else {
                    manager_at(data, &poses[node.name.as_str()], node.sub)
                }
                .ok_or_else(|| format!("{key} 组件索引无法确认 {}", node.path))?;
                let old = values::<4>(&data[at..]).ok_or("显示位姿超出范围")?;
                let pos = [old[0], old[1], old[2]];
                if old[3] != 1. || !same(pos, node.metres()) || !assigned.insert(at) {
                    return Err(format!("{key} 位姿副本不一致 {}", node.path).into());
                }
                locs.push((node.top.clone(), at, pos));
            }
            cache.poses.insert(key.to_owned(), locs);
        }
        Ok(cache)
    }
    pub(super) fn set_box(&mut self, poses: &BTreeMap<&str, Pose>, moves: &Moves) {
        let a = bounds(poses, moves);
        // An enclosing sphere based on the AABB is conservative even if the
        // original minimum sphere had a different centre.
        self.header[3..9].copy_from_slice(&a);
        self.header[9] = 0.;
        for j in 0..3 {
            self.header[j] = (a[j] + a[j + 3]) / 2.;
            self.header[9] += (a[j] - self.header[j]).powi(2);
        }
        self.header[9] = self.header[9].sqrt();
    }
    pub(super) fn apply(&self, key: &str, b: &mut [u8], moves: &Moves) -> usize {
        let mut count = 0;
        if let Some(hits) = self.offsets.get(key) {
            for &at in hits {
                b[at..at + 80].copy_from_slice(&bytes(&self.header));
                count += 1;
            }
        }
        if let Some(rows) = self.poses.get(key) {
            for (name, at, coords) in rows {
                if let Some(shift) = moves.get(name) {
                    let end: [f64; 3] = std::array::from_fn(|i| coords[i] + shift[i]);
                    b[*at..*at + 24].copy_from_slice(&bytes(&end));
                    count += 1;
                }
            }
        }
        count
    }
    pub(super) fn box_mm(&self) -> V {
        json!(self.header[6..9]
            .iter()
            .chain(&self.header[3..6])
            .map(|x| x * 1000.)
            .collect::<Vec<_>>())
    }
}
