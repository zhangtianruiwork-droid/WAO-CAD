//! Invalid origins must fail before profile creation or COM initialization.
use std::path::Path;

#[test]
fn refuses_untrusted_or_noncanonical_start_pages() {
    for url in [
        "https://example.com/",
        "http://0.0.0.0:8793/",
        "http://127.0.0.1:8793.example.com/",
        "http://127.0.0.1:8793@example.com/",
        "http://127.0.0.1:0/",
        "file:///C:/index.html",
        "http://127.0.0.1:65536/",
    ] {
        let message = wao_desktop::run(url, Path::new("?:invalid")).unwrap_err();
        assert_eq!(message, "WAO requires a loopback origin", "{url}");
    }
}
