use cadmpeg_codec_sldprt::SldprtCodec;
use cadmpeg_ir::{Codec, DecodeOptions};
fn main() {
    let mut f = std::fs::File::open(std::env::args().nth(1).unwrap()).unwrap();
    let (ir, _, _) = SldprtCodec
        .decode(&mut f, &DecodeOptions::default())
        .unwrap()
        .into_parts();
    println!("{}", serde_json::to_string(&ir.geometry).unwrap());
}
