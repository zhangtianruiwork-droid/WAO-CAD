// Small deterministic STORE-only ZIP writer for local study bundles.
pub struct Archive {
    bytes: Vec<u8>,
    directory: Vec<u8>,
    count: u16,
}
fn u16v(buf: &mut Vec<u8>, v: u16) {
    buf.extend(v.to_le_bytes());
}
fn u32v(buf: &mut Vec<u8>, v: u32) {
    buf.extend(v.to_le_bytes());
}
impl Archive {
    pub fn new() -> Self {
        Self {
            bytes: vec![],
            directory: vec![],
            count: 0,
        }
    }
    pub fn add(&mut self, name: &str, bytes: &[u8]) {
        let start = self.bytes.len() as u32;
        let len = bytes.len() as u32;
        let crc = crc32fast::hash(bytes);
        for tiny in [true, false] {
            let b = if tiny {
                &mut self.bytes
            } else {
                &mut self.directory
            };
            if tiny {
                u32v(b, 0x04034b50);
            } else {
                u32v(b, 0x02014b50);
                u16v(b, 20);
            }
            for v in [20, 2048, 0, 0, 33] {
                u16v(b, v);
            }
            for v in [crc, len, len] {
                u32v(b, v);
            }
            u16v(b, name.len() as u16);
            u16v(b, 0);
            if !tiny {
                b.extend([0u8; 10]);
                u32v(b, start);
            }
            b.extend(name.as_bytes());
        }
        self.bytes.extend(bytes);
        self.count += 1;
    }
    pub fn finish(mut self) -> Vec<u8> {
        let b = &mut self.bytes;
        let pos = b.len() as u32;
        let size = self.directory.len() as u32;
        b.append(&mut self.directory);
        u32v(b, 0x06054b50);
        u32v(b, 0);
        u16v(b, self.count);
        u16v(b, self.count);
        u32v(b, size);
        u32v(b, pos);
        u16v(b, 0);
        self.bytes
    }
}
