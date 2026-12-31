use crate::Result;
use sha2::{Digest, Sha256};
use std::{
    env,
    fs::{self, File},
    io::{self, BufReader, Read, Seek, SeekFrom},
    path::{Path, PathBuf},
    process,
};

fn unpack(chunk: &[u8], target: &Path) -> Result<()> {
    let mut input = BufReader::new(lzma_rust2::LzmaReader::new_mem_limit(chunk, 65536, None)?);
    let mut size = 0u64;
    loop {
        let mut buf = [0u8; 6];
        input.read_exact(&mut buf)?;
        let n = u16::from_le_bytes(buf[..2].try_into()?) as usize;
        let len = u32::from_le_bytes(buf[2..].try_into()?) as u64;
        if n == 0 {
            break;
        }
        size += len;
        if size > 512 * 1024 * 1024 || n > 1024 {
            return Err("资源长度异常".into());
        }
        let mut name = vec![0u8; n];
        input.read_exact(&mut name)?;
        let name = String::from_utf8(name)?;
        if name.contains(['\\', ':'])
            || name
                .split('/')
                .any(|s| s.is_empty() || s == "." || s == ".." || s.ends_with([' ', '.']))
        {
            return Err("资源路径异常".into());
        }
        let p = target.join(name);
        fs::create_dir_all(p.parent().ok_or("资源目录无效")?)?;
        let mut f = File::create_new(p)?;
        if io::copy(&mut input.by_ref().take(len), &mut f)? != len {
            return Err("资源不完整".into());
        }
    }
    Ok(())
}
pub fn load(home: &Path) -> Result<PathBuf> {
    let mut exe = File::open(env::current_exe()?)?;
    let mut info = [0u8; 48];
    exe.seek(SeekFrom::End(-48))?;
    exe.read_exact(&mut info)?;
    if &info[40..] != b"WAOPK002" {
        if cfg!(debug_assertions) {
            return Ok(PathBuf::from(env!("CARGO_MANIFEST_DIR")));
        }
        return Err("此文件未打包。请使用 WAO-CAD-7.0-x64.exe".into());
    }
    let size = u64::from_le_bytes(info[..8].try_into()?);
    if !(16..256 * 1024 * 1024).contains(&size) {
        return Err("安装资源损坏".into());
    }
    let tag = info[8..16]
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect::<String>();
    let dir = home.join(format!("app-{tag}"));
    if dir.join(".ready").is_file() {
        return Ok(dir);
    }
    let mut blob = vec![0u8; size as usize];
    exe.seek(SeekFrom::End(-(size as i64) - 48))?;
    exe.read_exact(&mut blob)?;
    if Sha256::digest(&blob)[..] != info[8..40] {
        return Err("压缩资源校验失败，请重新获取程序".into());
    }
    let temp = home.join(format!(
        ".unpack-{tag}-{}-{}",
        process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)?
            .as_millis()
    ));
    fs::create_dir(&temp)?;
    let res = (|| -> Result<()> {
        let mut bytes = &blob[..];
        for _ in 0..2 {
            let mut n = [0u8; 8];
            bytes.read_exact(&mut n)?;
            let len = u64::from_le_bytes(n) as usize;
            let (part, rest) = bytes.split_at_checked(len).ok_or("压缩包已截断")?;
            unpack(part, &temp)?;
            bytes = rest;
        }
        if !bytes.is_empty() {
            return Err("意外的资源".into());
        }
        fs::write(temp.join(".ready"), tag)?;
        fs::rename(&temp, &dir)?;
        Ok(())
    })();
    if res.is_err() {
        let _ = fs::remove_dir_all(&temp);
        if !dir.join(".ready").is_file() {
            res?;
        }
    }
    Ok(dir)
}
