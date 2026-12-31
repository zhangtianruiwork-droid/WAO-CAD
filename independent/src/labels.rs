//! Limited v4 member editing. Validate both headers for every member. Keep
//! unmodified packed data, aliases, auxiliary spans and directory order intact.
use super::*;
use flate2::{read::DeflateDecoder, write::DeflateEncoder, Compression};
use std::io::{Read, Write};
fn u(b: &[u8], i: usize) -> R<usize> {
    Ok(u32::from_le_bytes(b.get(i..i + 4).ok_or("文档不完整")?.try_into()?) as usize)
}
fn w(b: &[u8], i: usize) -> R<usize> {
    Ok(u16::from_le_bytes(b.get(i..i + 2).ok_or("目录不完整")?.try_into()?) as usize)
}
fn put(b: &mut [u8], i: usize, n: usize) {
    b[i..i + 4].copy_from_slice(&(n as u32).to_le_bytes())
}
fn replace(b: &mut [u8], a: &[u8], t: &[u8]) -> usize {
    let mut i = 0;
    let mut n = 0;
    while i + a.len() <= b.len() {
        if b[i..].starts_with(a) {
            b[i..i + a.len()].copy_from_slice(t);
            n += 1;
            i += a.len()
        } else {
            i += 1
        }
    }
    n
}
fn renumber(b: &mut [u8], old: &str, new: &str) -> usize {
    let wide = |s: &str| {
        let mut bytes = vec![255, 254, 255, s.encode_utf16().count() as u8];
        bytes.extend(s.encode_utf16().flat_map(u16::to_le_bytes));
        bytes
    };
    let mut hits = replace(b, &wide(old), &wide(new));
    // Restrict replacements in text to full XML attribute values, sheet
    // references and the qualified dimension name at a record boundary.
    if b.starts_with(b"<?xml") || b.starts_with(b"\x86<?xml") {
        for (l, r) in [("\"", "\""), ("@", "@"), ("@", "\""), (">", "<")] {
            hits += replace(
                b,
                format!("{l}{old}{r}").as_bytes(),
                format!("{l}{new}{r}").as_bytes(),
            );
        }
    }
    if b.starts_with(b"unqlite") {
        let find = format!("@{old}");
        let write = format!("@{new}");
        for i in 0..b.len().saturating_sub(find.len()) {
            let j = i + find.len();
            if b[j] >= 128 && b[i..].starts_with(find.as_bytes()) {
                b[i..j].copy_from_slice(write.as_bytes());
                hits += 1
            }
        }
    }
    hits
}
fn supported(s: &str) -> bool {
    (3..=64).contains(&s.chars().count())
        && s.chars()
            .all(|c| c.is_alphanumeric() || c == '_' || c == '-')
}
pub fn rename(raw: &[u8], old: &str, new: &str) -> R<(Vec<u8>, V)> {
    if !supported(old)
        || !supported(new)
        || old.len() != new.len()
        || old.encode_utf16().count() != new.encode_utf16().count()
        || old.eq_ignore_ascii_case(new)
    {
        return Err("仅允许不同的等宽名称（UTF-8 和 UTF-16 长度均不变，3 至 64 个字母、数字、中文、短横线或下划线）".into());
    }
    rewrite(raw, |b| renumber(b, old, new), 2)
}
pub fn rewrite(
    raw: &[u8],
    mut f: impl FnMut(&mut [u8]) -> usize,
    min_members: usize,
) -> R<(Vec<u8>, V)> {
    rewrite_vec(raw, |v| f(v), min_members)
}
pub fn rewrite_vec(
    raw: &[u8],
    mut f: impl FnMut(&mut Vec<u8>) -> usize,
    min_members: usize,
) -> R<(Vec<u8>, V)> {
    named(raw, |_, b| Ok(f(b)), min_members)
}
pub fn named(
    raw: &[u8],
    mut f: impl FnMut(&str, &mut Vec<u8>) -> R<usize>,
    min_members: usize,
) -> R<(Vec<u8>, V)> {
    if raw.len() < 64 || raw[4..8] != [0, 0, 0, 4] {
        return Err("仅支持已识别的 v4 文档容器".into());
    }
    let mut end = None;
    for i in (raw.len().saturating_sub(65558)..=raw.len() - 22).rev() {
        if u(raw, i + 16)? + 8 + u(raw, i + 12)? == i
            && w(raw, i + 8)? == w(raw, i + 10)?
            && w(raw, i + 10)? > 0
            && raw[i + 4..i + 8] == [0; 4]
        {
            if end.replace(i).is_some() {
                return Err("目录不唯一".into());
            }
        }
    }
    let end = end.ok_or("未识别目录")?;
    let start = u(raw, end + 16)? + 8;
    let mut directory = raw[start..].to_owned();
    let mut pos = start;
    let mut entries = vec![];
    for _ in 0..w(raw, end + 10)? {
        let p = u(raw, pos + 42)? + 8;
        let len = w(raw, pos + 28)?;
        if p + 30 + len > start
            || pos + 46 + len > end
            || raw[p + 4..p + 30] != raw[pos + 6..pos + 32]
            || raw[p + 30..p + 30 + len] != raw[pos + 46..pos + 46 + len]
            || w(raw, p + 28)? != 0
            || w(raw, p + 8)? != 8
        {
            return Err("本机仅可改写普通压缩且记录一致的文档".into());
        }
        entries.push((p, pos - start, len));
        pos += 46 + len + w(raw, pos + 30)? + w(raw, pos + 32)?;
    }
    if pos > end {
        return Err("目录越界".into());
    }
    entries.sort_unstable();
    let mut out = Vec::with_capacity(raw.len());
    let mut used = 8;
    let mut changes = 0;
    let mut members = 0;
    let mut total = 0;
    out.extend_from_slice(&raw[..8]);
    for (p, dp, len) in entries {
        let from = p + 30 + len;
        let until = from + u(raw, p + 18)?;
        let size = u(raw, p + 22)?;
        total += size;
        if p < used || until > start || total > 384 * 1024 * 1024 {
            return Err("数据越界或解压后过大".into());
        }
        out.extend_from_slice(&raw[used..p]);
        let at = out.len();
        put(&mut directory, dp + 42, at - 8);
        let mut b = vec![];
        DeflateDecoder::new(&raw[from..until])
            .take(size as u64 + 1)
            .read_to_end(&mut b)?;
        if b.len() != size || crc32fast::hash(&b) as usize != u(raw, p + 14)? {
            return Err("源文件记录校验失败".into());
        }
        let name = raw[p + 30..from]
            .iter()
            .map(|v| v.rotate_left(4))
            .collect::<Vec<_>>();
        let count = f(&String::from_utf8_lossy(&name), &mut b)?;
        if count > 0 {
            changes += count;
            members += 1;
            let mut encoder = DeflateEncoder::new(vec![], Compression::default());
            encoder.write_all(&b)?;
            let pack = encoder.finish()?;
            out.extend_from_slice(&raw[p..from]);
            out.extend_from_slice(&pack);
            let crc = crc32fast::hash(&b) as usize;
            put(&mut out, at + 14, crc);
            put(&mut out, at + 18, pack.len());
            put(&mut directory, dp + 16, crc);
            put(&mut directory, dp + 20, pack.len());
            put(&mut out, at + 22, b.len());
            put(&mut directory, dp + 24, b.len());
        } else {
            out.extend_from_slice(&raw[p..until]);
        }
        used = until;
    }
    if members < min_members {
        return Err("未找到成组的名称记录，取消修改".into());
    }
    out.extend_from_slice(&raw[used..start]);
    put(&mut directory, end - start + 16, out.len() - 8);
    out.extend_from_slice(&directory);
    Ok((
        out,
        json!({"path":"WAO local records","members":members,"changes":changes}),
    ))
}
#[test]
fn protected_names() {
    assert!(!supported("A/A"));
    assert!(supported("基准面"));
    assert!(rename(&[0; 80], "Alpha", "Beta").is_err());
}

// Read the saved status of every identified configuration. False does not
// certify freshness, e.g. older files that do not carry this flag.
pub fn dirty(raw: &[u8]) -> bool {
    let mut budget = 64 * 1024 * 1024;
    for (i, h) in raw.windows(26).enumerate() {
        if !h.starts_with(&[20, 0, 6, 0, 8, 0]) {
            continue;
        }
        let from = i + 26 + u(h, 22).unwrap();
        let len = u(h, 18).unwrap();
        let packed = u(h, 14).unwrap();
        if len < 40
            || len > 2 * 1024 * 1024
            || packed > 2 * 1024 * 1024
            || from + packed > raw.len()
        {
            continue;
        }
        if len > budget {
            return true;
        }
        budget -= len;
        let mut data = vec![];
        if DeflateDecoder::new(&raw[from..from + packed])
            .take(len as u64 + 1)
            .read_to_end(&mut data)
            .is_ok()
            && data.len() == len
            && crc32fast::hash(&data) as usize == u(h, 10).unwrap()
        {
            let key = b"swConfigurationNeedsUpdate=\"YES\"";
            if data.windows(key.len()).any(|a| a == key) {
                return true;
            }
        }
    }
    false
}
