use cadmpeg_parasolid::xt::{layout_profile::ParasolidFixedLayout, topology::Graph};
fn main() {
    let path = std::env::args().nth(1).unwrap();
    let b = std::fs::read(&path).unwrap();
    let g = Graph::parse(&b, &ParasolidFixedLayout);
    for n in g.nodes() {
        let meta = if let Some(x) = n.face_fields() {
            format!("{x:?}")
        } else if let Some(x) = n.loop_fields() {
            format!("{x:?}")
        } else if let Some(x) = n.shell_fields() {
            format!("{x:?}")
        } else {
            String::new()
        };
        println!(
            "{} {} {} {:?} {} {} {}",
            n.pos(),
            n.end(),
            n.xmt(),
            n.kind(),
            n.node_id().unwrap_or(0),
            n.bytes()
                .iter()
                .map(|v| format!("{v:02x}"))
                .collect::<String>(),
            meta
        );
    }
}
