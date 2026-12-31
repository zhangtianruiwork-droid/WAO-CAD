# WAO CAD dependency inventory

[Credits and distribution notes](../THIRD_PARTY.md) · [Application license](../LICENSE) · [Rust notices](rust-notices.txt)

This inventory separates libraries fetched at setup, Rust packages in the lockfiles, and archived test infrastructure. A package listed for another target may never run on a Windows machine. The upstream notices govern each package.

## Geometry wheel

The Windows x64 `cadquery-ocp-novtk` 8.0.1.2.0 wheel contains OCP bindings and 71 DLLs. Its `cadquery_ocp_novtk/THIRD-PARTY-NOTICES.txt` names 47 OCCT DLLs plus 24 DLLs from other packages. The last two entries below are compiled into other binaries. The package also provides `CORRESPONDING-SOURCE.txt` with source locations and `BUILD-MANIFEST.txt` with the [build revision](https://github.com/CadQuery/ocp-build-system/tree/787f710d0b701fecf2676abc0bd71386e5db8796). The `licenses/` subdirectory inside that wheel carries the component texts.

| Project | Version | Terms reported by upstream |
|---|---|---|
| [CadQuery OCP](https://github.com/CadQuery/OCP) | 8.0.1.2 | Apache-2.0 for the bindings |
| [Open CASCADE Technology](https://github.com/Open-Cascade-SAS/OCCT/tree/V8_0_1) | 8.0.1 | LGPL-2.1-only WITH OCCT-exception-1.0 |
| [FreeImage](https://freeimage.sourceforge.io/) | 3.18.0 | GPL-2.0-or-later OR GPL-3.0-or-later OR FreeImage |
| [FreeType](https://freetype.org/) | 2.12.1 | GPL-2.0-only OR FTL |
| [Imath](https://github.com/AcademySoftwareFoundation/Imath) | 3.2.3 | BSD-3-Clause |
| [Little CMS](https://www.littlecms.com/) | 2.20 | MIT |
| [LERC](https://github.com/Esri/lerc) | 4.3.0 | Apache-2.0 |
| [libdeflate](https://github.com/ebiggers/libdeflate) | 1.27 | MIT |
| [libjpeg-turbo](https://libjpeg-turbo.org/) | 3.2.2 | IJG AND BSD-3-Clause AND Zlib |
| [XZ Utils / liblzma](https://tukaani.org/xz/) | 5.8.5 | 0BSD |
| [libpng](https://www.libpng.org/pub/png/libpng.html) | 1.6.59 | zlib-acknowledgement |
| [LibRaw](https://github.com/LibRaw/LibRaw) | 0.22.3 | LGPL-2.1-only |
| [LibTIFF](https://gitlab.com/libtiff/libtiff) | 4.7.2 | HPND |
| [WebP](https://developers.google.com/speed/webp) | 1.6.0 | BSD-3-Clause |
| [zlib](https://zlib.net/) | 1.3.2 | Zlib |
| [OpenEXR](https://github.com/AcademySoftwareFoundation/openexr) | 3.5.5 | BSD-3-Clause |
| [OpenJPEG](https://github.com/uclouvain/openjpeg) | 2.5.4 | BSD-2-Clause |
| [OpenJPH](https://github.com/aous72/OpenJPH) | 0.33.0 | BSD-2-Clause |
| [Microsoft VC++ runtime](https://visualstudio.microsoft.com/downloads/) | 14.52.37029 | Microsoft Visual C++ runtime terms |
| [Microsoft OpenMP runtime](https://visualstudio.microsoft.com/downloads/) | 14.52.37029 | Microsoft Visual C++ runtime terms |
| [Zstandard](https://github.com/facebook/zstd) | 1.6.0 | BSD-3-Clause |
| [RapidJSON](https://github.com/Tencent/rapidjson) | 1.1.0.post20250205 | MIT with BSD-3-Clause and JSON notices for bundled material |
| [pybind11](https://github.com/pybind/pybind11) | 3.1.0 | BSD-3-Clause |

## Rust packages

The [application lockfile](../Cargo.lock), [native document lockfile](../independent/Cargo.lock), and [desktop host lockfile](../desktop/Cargo.lock) contain **175 external name/version pairs** in total. Of these, **140** occur in the Cargo metadata for the Windows MSVC builds. This count includes build-time and procedural macro dependencies. The rest occur only in the broader lockfiles. The [standard library notice](COPYRIGHT-library.html) covers a separate graph built with Rust.

The Lockfiles column uses A for the application, N for the native document engine and D for the desktop host. A version link opens the precise release on crates.io. The project link comes from its Cargo manifest. The License column reproduces the upstream declaration, including older slash syntax.

| Crate | Version | License | Lockfiles | Windows graph |
|---|---|---|---|---|
| [adler2](https://github.com/oyvindln/adler2) | [2.0.1](https://crates.io/crates/adler2/2.0.1) | `0BSD OR MIT OR Apache-2.0` | N | Yes |
| [adler32furious](https://github.com/srijs/adler32furious) | [0.1.2](https://crates.io/crates/adler32furious/0.1.2) | `MIT OR Apache-2.0` | N | Yes |
| [ascii](https://github.com/tomprogrammer/rust-ascii) | [1.1.0](https://crates.io/crates/ascii/1.1.0) | `Apache-2.0 OR MIT` | A | Yes |
| [autocfg](https://github.com/cuviper/autocfg) | [1.5.2](https://crates.io/crates/autocfg/1.5.2) | `Apache-2.0 OR MIT` | N | Yes |
| [base64](https://github.com/marshallpierce/rust-base64) | [0.23.1](https://crates.io/crates/base64/0.23.1) | `MIT OR Apache-2.0` | A · N | Yes |
| [base64ct](https://github.com/RustCrypto/formats) | [1.8.3](https://crates.io/crates/base64ct/1.8.3) | `Apache-2.0 OR MIT` | A | Yes |
| [bitflags](https://github.com/bitflags/bitflags) | [2.13.2](https://crates.io/crates/bitflags/2.13.2) | `MIT OR Apache-2.0` | A | Other targets |
| [bitflags](https://github.com/bitflags/bitflags) | [2.13.3](https://crates.io/crates/bitflags/2.13.3) | `MIT OR Apache-2.0` | N | Other targets |
| [block-buffer](https://github.com/RustCrypto/utils) | [0.10.4](https://crates.io/crates/block-buffer/0.10.4) | `MIT OR Apache-2.0` | A | Yes |
| [block-buffer](https://github.com/RustCrypto/utils) | [0.12.3](https://crates.io/crates/block-buffer/0.12.3) | `MIT OR Apache-2.0` | N | Yes |
| [bumpalo](https://github.com/fitzgen/bumpalo) | [3.20.4](https://crates.io/crates/bumpalo/3.20.4) | `MIT OR Apache-2.0` | N | Other targets |
| [bytes](https://github.com/tokio-rs/bytes) | [1.12.2](https://crates.io/crates/bytes/1.12.2) | `MIT` | A | Yes |
| [cadmpeg-check](https://github.com/cadmpeg/cadmpeg) | [0.7.19](https://crates.io/crates/cadmpeg-check/0.7.19) | `Apache-2.0` | N | Yes |
| [cadmpeg-codec-sldprt](https://github.com/cadmpeg/cadmpeg) | [0.7.19](https://crates.io/crates/cadmpeg-codec-sldprt/0.7.19) | `Apache-2.0` | N | Yes |
| [cadmpeg-container](https://github.com/cadmpeg/cadmpeg) | [0.7.19](https://crates.io/crates/cadmpeg-container/0.7.19) | `Apache-2.0` | N | Yes |
| [cadmpeg-core](https://github.com/cadmpeg/cadmpeg) | [0.7.19](https://crates.io/crates/cadmpeg-core/0.7.19) | `Apache-2.0` | N | Yes |
| [cadmpeg-derive](https://github.com/cadmpeg/cadmpeg) | [0.7.19](https://crates.io/crates/cadmpeg-derive/0.7.19) | `Apache-2.0` | N | Yes |
| [cadmpeg-ir](https://github.com/cadmpeg/cadmpeg) | [0.7.19](https://crates.io/crates/cadmpeg-ir/0.7.19) | `Apache-2.0` | N | Yes |
| [cadmpeg-lower](https://github.com/cadmpeg/cadmpeg) | [0.7.19](https://crates.io/crates/cadmpeg-lower/0.7.19) | `Apache-2.0` | N | Yes |
| [cadmpeg-parasolid](https://github.com/cadmpeg/cadmpeg) | [0.7.19](https://crates.io/crates/cadmpeg-parasolid/0.7.19) | `Apache-2.0` | N | Yes |
| [cc](https://github.com/rust-lang/cc-rs) | [1.15.0](https://crates.io/crates/cc/1.15.0) | `MIT OR Apache-2.0` | A | Other targets |
| [cfg-if](https://github.com/rust-lang/cfg-if) | [1.0.5](https://crates.io/crates/cfg-if/1.0.5) | `MIT OR Apache-2.0` | A · N | Yes |
| [cfg_aliases](https://github.com/katharostech/cfg_aliases) | [0.2.2](https://crates.io/crates/cfg_aliases/0.2.2) | `MIT` | N | Other targets |
| [chunked_transfer](https://tangled.org/rwell.org/rust-chunked-transfer) | [1.6.0](https://crates.io/crates/chunked_transfer/1.6.0) | `MIT OR Apache-2.0` | A | Yes |
| [const-oid](https://github.com/RustCrypto/formats) | [0.10.3](https://crates.io/crates/const-oid/0.10.3) | `Apache-2.0 OR MIT` | N | Yes |
| [constant_time_eq](https://codeberg.org/cesarb/constant_time_eq) | [0.6.2](https://crates.io/crates/constant_time_eq/0.6.2) | `CC0-1.0 OR MIT-0 OR Apache-2.0` | N | Yes |
| [core-foundation](https://github.com/servo/core-foundation-rs) | [0.10.1](https://crates.io/crates/core-foundation/0.10.1) | `MIT OR Apache-2.0` | A | Other targets |
| [core-foundation-sys](https://github.com/servo/core-foundation-rs) | [0.8.7](https://crates.io/crates/core-foundation-sys/0.8.7) | `MIT OR Apache-2.0` | A | Other targets |
| [core_detect](https://github.com/thomcc/core_detect) | [1.0.0](https://crates.io/crates/core_detect/1.0.0) | `MIT/Apache-2.0` | N | Yes |
| [cpufeatures](https://github.com/RustCrypto/utils) | [0.2.17](https://crates.io/crates/cpufeatures/0.2.17) | `MIT OR Apache-2.0` | A | Yes |
| [cpufeatures](https://github.com/RustCrypto/utils) | [0.3.2](https://crates.io/crates/cpufeatures/0.3.2) | `MIT OR Apache-2.0` | N | Yes |
| [crc32fast](https://github.com/srijs/rust-crc32fast) | [1.5.6](https://crates.io/crates/crc32fast/1.5.6) | `MIT OR Apache-2.0` | A · N | Yes |
| [crossbeam-deque](https://github.com/crossbeam-rs/crossbeam) | [0.8.8](https://crates.io/crates/crossbeam-deque/0.8.8) | `MIT OR Apache-2.0` | N | Yes |
| [crossbeam-epoch](https://github.com/crossbeam-rs/crossbeam) | [0.9.21](https://crates.io/crates/crossbeam-epoch/0.9.21) | `MIT OR Apache-2.0` | N | Yes |
| [crossbeam-utils](https://github.com/crossbeam-rs/crossbeam) | [0.8.23](https://crates.io/crates/crossbeam-utils/0.8.23) | `MIT OR Apache-2.0` | N | Yes |
| [crypto-common](https://github.com/RustCrypto/traits) | [0.1.7](https://crates.io/crates/crypto-common/0.1.7) | `MIT OR Apache-2.0` | A | Yes |
| [crypto-common](https://github.com/RustCrypto/traits) | [0.2.2](https://crates.io/crates/crypto-common/0.2.2) | `MIT OR Apache-2.0` | N | Yes |
| [der](https://github.com/RustCrypto/formats) | [0.8.3](https://crates.io/crates/der/0.8.3) | `Apache-2.0 OR MIT` | A | Yes |
| [digest](https://github.com/RustCrypto/traits) | [0.10.7](https://crates.io/crates/digest/0.10.7) | `MIT OR Apache-2.0` | A | Yes |
| [digest](https://github.com/RustCrypto/traits) | [0.11.3](https://crates.io/crates/digest/0.11.3) | `MIT OR Apache-2.0` | N | Yes |
| [displaydoc](https://github.com/yaahc/displaydoc) | [0.2.7](https://crates.io/crates/displaydoc/0.2.7) | `MIT OR Apache-2.0` | A | Yes |
| [encoding_rs](https://github.com/hsivonen/encoding_rs) | [0.8.44](https://crates.io/crates/encoding_rs/0.8.44) | `(Apache-2.0 OR MIT) AND BSD-3-Clause` | N | Yes |
| [equivalent](https://github.com/indexmap-rs/equivalent) | [1.0.3](https://crates.io/crates/equivalent/1.0.3) | `Apache-2.0 OR MIT` | N | Yes |
| [errno](https://github.com/lambda-fairy/rust-errno) | [0.3.15](https://crates.io/crates/errno/0.3.15) | `MIT OR Apache-2.0` | A | Other targets |
| [fastrand](https://github.com/smol-rs/fastrand) | [2.5.0](https://crates.io/crates/fastrand/2.5.0) | `Apache-2.0 OR MIT` | A | Other targets |
| [find-msvc-tools](https://github.com/rust-lang/cc-rs) | [0.1.18](https://crates.io/crates/find-msvc-tools/0.1.18) | `MIT OR Apache-2.0` | A | Other targets |
| [flate2](https://github.com/rust-lang/flate2-rs) | [1.2.0](https://crates.io/crates/flate2/1.2.0) | `MIT OR Apache-2.0` | N | Yes |
| [foreign-types](https://github.com/sfackler/foreign-types) | [0.3.2](https://crates.io/crates/foreign-types/0.3.2) | `MIT/Apache-2.0` | A | Other targets |
| [foreign-types-shared](https://github.com/sfackler/foreign-types) | [0.1.1](https://crates.io/crates/foreign-types-shared/0.1.1) | `MIT/Apache-2.0` | A | Other targets |
| [form_urlencoded](https://github.com/servo/rust-url) | [1.2.3](https://crates.io/crates/form_urlencoded/1.2.3) | `MIT OR Apache-2.0` | A | Yes |
| [generic-array](https://github.com/fizyk20/generic-array.git) | [0.14.7](https://crates.io/crates/generic-array/0.14.7) | `MIT` | A | Yes |
| [getrandom](https://github.com/rust-random/getrandom) | [0.4.4](https://crates.io/crates/getrandom/0.4.4) | `MIT OR Apache-2.0` | A · N | Yes |
| [hashbrown](https://github.com/rust-lang/hashbrown) | [0.17.2](https://crates.io/crates/hashbrown/0.17.2) | `MIT OR Apache-2.0` | N | Yes |
| [http](https://github.com/hyperium/http) | [1.6.0](https://crates.io/crates/http/1.6.0) | `MIT OR Apache-2.0` | A | Yes |
| [httparse](https://github.com/seanmonstar/httparse) | [1.10.1](https://crates.io/crates/httparse/1.10.1) | `MIT OR Apache-2.0` | A | Yes |
| [httpdate](https://github.com/pyfisch/httpdate) | [1.0.4](https://crates.io/crates/httpdate/1.0.4) | `MIT OR Apache-2.0` | A | Yes |
| [hybrid-array](https://github.com/RustCrypto/hybrid-array) | [0.4.16](https://crates.io/crates/hybrid-array/0.4.16) | `MIT OR Apache-2.0` | N | Yes |
| [icu_collections](https://github.com/unicode-org/icu4x) | [2.4.0](https://crates.io/crates/icu_collections/2.4.0) | `Unicode-3.0` | A | Yes |
| [icu_locale_core](https://github.com/unicode-org/icu4x) | [2.4.0](https://crates.io/crates/icu_locale_core/2.4.0) | `Unicode-3.0` | A | Yes |
| [icu_normalizer](https://github.com/unicode-org/icu4x) | [2.4.0](https://crates.io/crates/icu_normalizer/2.4.0) | `Unicode-3.0` | A | Yes |
| [icu_normalizer_data](https://github.com/unicode-org/icu4x) | [2.4.0](https://crates.io/crates/icu_normalizer_data/2.4.0) | `Unicode-3.0` | A | Yes |
| [icu_properties](https://github.com/unicode-org/icu4x) | [2.4.0](https://crates.io/crates/icu_properties/2.4.0) | `Unicode-3.0` | A | Yes |
| [icu_properties_data](https://github.com/unicode-org/icu4x) | [2.4.0](https://crates.io/crates/icu_properties_data/2.4.0) | `Unicode-3.0` | A | Yes |
| [icu_provider](https://github.com/unicode-org/icu4x) | [2.4.0](https://crates.io/crates/icu_provider/2.4.0) | `Unicode-3.0` | A | Yes |
| [idna](https://github.com/servo/rust-url/) | [1.1.0](https://crates.io/crates/idna/1.1.0) | `MIT OR Apache-2.0` | A | Yes |
| [idna_adapter](https://github.com/hsivonen/idna_adapter) | [1.2.2](https://crates.io/crates/idna_adapter/1.2.2) | `Apache-2.0 OR MIT` | A | Yes |
| [indexmap](https://github.com/indexmap-rs/indexmap) | [2.15.0](https://crates.io/crates/indexmap/2.15.0) | `Apache-2.0 OR MIT` | N | Yes |
| [itoa](https://github.com/dtolnay/itoa) | [1.0.19](https://crates.io/crates/itoa/1.0.19) | `MIT OR Apache-2.0` | A · N | Yes |
| [js-sys](https://github.com/wasm-bindgen/wasm-bindgen/tree/master/crates/js-sys) | [0.3.108](https://crates.io/crates/js-sys/0.3.108) | `MIT OR Apache-2.0` | N | Other targets |
| [libc](https://github.com/rust-lang/libc) | [0.2.192](https://crates.io/crates/libc/0.2.192) | `MIT OR Apache-2.0` | A · N | Other targets |
| [libm](https://github.com/rust-lang/compiler-builtins) | [0.2.16](https://crates.io/crates/libm/0.2.16) | `MIT` | N | Yes |
| [linux-raw-sys](https://github.com/sunfishcode/linux-raw-sys) | [0.12.1](https://crates.io/crates/linux-raw-sys/0.12.1) | `Apache-2.0 WITH LLVM-exception OR Apache-2.0 OR MIT` | A | Other targets |
| [litemap](https://github.com/unicode-org/icu4x) | [0.8.3](https://crates.io/crates/litemap/0.8.3) | `Unicode-3.0` | A | Yes |
| [log](https://github.com/rust-lang/log) | [0.4.35](https://crates.io/crates/log/0.4.35) | `MIT OR Apache-2.0` | A | Yes |
| [lzma-rust2](https://github.com/hasenbanck/lzma-rust2/) | [0.16.5](https://crates.io/crates/lzma-rust2/0.16.5) | `Apache-2.0` | A | Yes |
| [memchr](https://github.com/BurntSushi/memchr) | [2.8.4](https://crates.io/crates/memchr/2.8.4) | `Unlicense OR MIT` | A · N | Yes |
| [miniz_oxide](https://github.com/Frommi/miniz_oxide/tree/master/miniz_oxide) | [0.9.1](https://crates.io/crates/miniz_oxide/0.9.1) | `MIT OR Zlib OR Apache-2.0` | N | Yes |
| [multiversion_no_op](https://github.com/hsivonen/multiversion_no_op) | [1.0.0](https://crates.io/crates/multiversion_no_op/1.0.0) | `Apache-2.0 OR MIT` | N | Yes |
| [native-tls](https://github.com/rust-native-tls/rust-native-tls) | [0.2.18](https://crates.io/crates/native-tls/0.2.18) | `MIT OR Apache-2.0` | A | Yes |
| [nix](https://github.com/nix-rust/nix) | [0.32.0](https://crates.io/crates/nix/0.32.0) | `MIT` | N | Other targets |
| [num-traits](https://github.com/rust-num/num-traits) | [0.2.19](https://crates.io/crates/num-traits/0.2.19) | `MIT OR Apache-2.0` | N | Yes |
| [once_cell](https://github.com/matklad/once_cell) | [1.21.4](https://crates.io/crates/once_cell/1.21.4) | `MIT OR Apache-2.0` | A | Other targets |
| [openssl](https://github.com/rust-openssl/rust-openssl) | [0.10.83](https://crates.io/crates/openssl/0.10.83) | `Apache-2.0` | A | Other targets |
| [openssl-macros](https://github.com/rust-openssl/rust-openssl) | [0.1.2](https://crates.io/crates/openssl-macros/0.1.2) | `MIT OR Apache-2.0` | A | Other targets |
| [openssl-probe](https://github.com/rustls/openssl-probe) | [0.2.2](https://crates.io/crates/openssl-probe/0.2.2) | `MIT OR Apache-2.0` | A | Other targets |
| [openssl-sys](https://github.com/rust-openssl/rust-openssl) | [0.9.119](https://crates.io/crates/openssl-sys/0.9.119) | `MIT` | A | Other targets |
| [pem-rfc7468](https://github.com/RustCrypto/formats) | [1.0.0](https://crates.io/crates/pem-rfc7468/1.0.0) | `Apache-2.0 OR MIT` | A | Yes |
| [percent-encoding](https://github.com/servo/rust-url/) | [2.3.2](https://crates.io/crates/percent-encoding/2.3.2) | `MIT OR Apache-2.0` | A | Yes |
| [pin-project-lite](https://github.com/taiki-e/pin-project-lite) | [0.2.19](https://crates.io/crates/pin-project-lite/0.2.19) | `Apache-2.0 OR MIT` | N | Other targets |
| [pkg-config](https://github.com/rust-lang/pkg-config-rs) | [0.3.34](https://crates.io/crates/pkg-config/0.3.34) | `MIT OR Apache-2.0` | A | Other targets |
| [potential_utf](https://github.com/unicode-org/icu4x) | [0.1.6](https://crates.io/crates/potential_utf/0.1.6) | `Unicode-3.0` | A | Yes |
| [proc-macro2](https://github.com/dtolnay/proc-macro2) | [1.0.113](https://crates.io/crates/proc-macro2/1.0.113) | `MIT OR Apache-2.0` | A · N · D | Yes |
| [quote](https://github.com/dtolnay/quote) | [1.0.47](https://crates.io/crates/quote/1.0.47) | `MIT OR Apache-2.0` | A · N · D | Yes |
| [r-efi](https://github.com/r-efi/r-efi) | [7.2.0](https://crates.io/crates/r-efi/7.2.0) | `MIT OR Apache-2.0 OR LGPL-2.1-or-later` | A · N | Other targets |
| [rayon-core](https://github.com/rayon-rs/rayon) | [1.13.0](https://crates.io/crates/rayon-core/1.13.0) | `MIT OR Apache-2.0` | N | Yes |
| [rmp](https://github.com/3Hren/msgpack-rust) | [0.8.15](https://crates.io/crates/rmp/0.8.15) | `MIT` | N | Yes |
| [roxmltree](https://github.com/RazrFalcon/roxmltree) | [0.21.3](https://crates.io/crates/roxmltree/0.21.3) | `MIT OR Apache-2.0` | N | Yes |
| [rustix](https://github.com/bytecodealliance/rustix) | [1.1.7](https://crates.io/crates/rustix/1.1.7) | `Apache-2.0 WITH LLVM-exception OR Apache-2.0 OR MIT` | A | Other targets |
| [rustls-pki-types](https://github.com/rustls/pki-types) | [1.16.0](https://crates.io/crates/rustls-pki-types/1.16.0) | `MIT OR Apache-2.0` | A | Yes |
| [rustversion](https://github.com/dtolnay/rustversion) | [1.0.23](https://crates.io/crates/rustversion/1.0.23) | `MIT OR Apache-2.0` | N | Yes |
| [ruzstd](https://github.com/KillingSpark/zstd-rs) | [0.9.1](https://crates.io/crates/ruzstd/0.9.1) | `MIT` | N | Yes |
| [schannel](https://github.com/steffengy/schannel-rs) | [0.1.31](https://crates.io/crates/schannel/0.1.31) | `MIT` | A | Yes |
| [scopeguard](https://github.com/bluss/scopeguard) | [1.2.0](https://crates.io/crates/scopeguard/1.2.0) | `MIT OR Apache-2.0` | N | Yes |
| [security-framework](https://github.com/kornelski/rust-security-framework) | [3.7.0](https://crates.io/crates/security-framework/3.7.0) | `MIT OR Apache-2.0` | A | Other targets |
| [security-framework-sys](https://github.com/kornelski/rust-security-framework) | [2.17.0](https://crates.io/crates/security-framework-sys/2.17.0) | `MIT OR Apache-2.0` | A | Other targets |
| [self_cell](https://github.com/Voultapher/self_cell) | [1.3.0](https://crates.io/crates/self_cell/1.3.0) | `Apache-2.0 OR GPL-2.0-only` | N | Yes |
| [serde](https://github.com/serde-rs/serde) | [1.0.230](https://crates.io/crates/serde/1.0.230) | `MIT OR Apache-2.0` | A · N | Yes |
| [serde_core](https://github.com/serde-rs/serde) | [1.0.230](https://crates.io/crates/serde_core/1.0.230) | `MIT OR Apache-2.0` | A · N | Yes |
| [serde_derive](https://github.com/serde-rs/serde) | [1.0.230](https://crates.io/crates/serde_derive/1.0.230) | `MIT OR Apache-2.0` | A · N | Yes |
| [serde_json](https://github.com/serde-rs/json) | [1.0.157](https://crates.io/crates/serde_json/1.0.157) | `MIT OR Apache-2.0` | A · N | Yes |
| [sha2](https://github.com/RustCrypto/hashes) | [0.10.9](https://crates.io/crates/sha2/0.10.9) | `MIT OR Apache-2.0` | A | Yes |
| [sha2](https://github.com/RustCrypto/hashes) | [0.11.3](https://crates.io/crates/sha2/0.11.3) | `MIT OR Apache-2.0` | N | Yes |
| [shlex](https://github.com/comex/rust-shlex) | [2.0.1](https://crates.io/crates/shlex/2.0.1) | `MIT OR Apache-2.0` | A | Other targets |
| [simd-adler32](https://github.com/mcountryman/simd-adler32) | [0.3.10](https://crates.io/crates/simd-adler32/0.3.10) | `MIT` | N | Yes |
| [simdutf8](https://github.com/rusticstuff/simdutf8) | [0.1.5](https://crates.io/crates/simdutf8/0.1.5) | `MIT OR Apache-2.0` | N | Yes |
| [sirocco](https://github.com/srijs/sirocco) | [0.4.3](https://crates.io/crates/sirocco/0.4.3) | `MIT OR Apache-2.0` | N | Yes |
| [smallvec](https://github.com/smallvec/smallvec) | [1.16.7](https://crates.io/crates/smallvec/1.16.7) | `MIT OR Apache-2.0` | A | Yes |
| [stable_deref_trait](https://github.com/storyyeller/stable_deref_trait) | [1.2.1](https://crates.io/crates/stable_deref_trait/1.2.1) | `MIT OR Apache-2.0` | A | Yes |
| [syn](https://github.com/dtolnay/syn) | [2.0.119](https://crates.io/crates/syn/2.0.119) | `MIT OR Apache-2.0` | A · N · D | Yes |
| [syn](https://github.com/dtolnay/syn) | [3.0.12](https://crates.io/crates/syn/3.0.12) | `MIT OR Apache-2.0` | A · N · D | Yes |
| [synstructure](https://github.com/mystor/synstructure) | [0.14.0](https://crates.io/crates/synstructure/0.14.0) | `MIT` | A | Yes |
| [tempfile](https://github.com/Stebalien/tempfile) | [3.27.0](https://crates.io/crates/tempfile/3.27.0) | `MIT OR Apache-2.0` | A | Other targets |
| [thiserror](https://github.com/dtolnay/thiserror) | [2.0.27](https://crates.io/crates/thiserror/2.0.27) | `MIT OR Apache-2.0` | A · N · D | Yes |
| [thiserror-impl](https://github.com/dtolnay/thiserror) | [2.0.27](https://crates.io/crates/thiserror-impl/2.0.27) | `MIT OR Apache-2.0` | A · N · D | Yes |
| [tiny_http](https://github.com/tiny-http/tiny-http) | [0.12.2](https://crates.io/crates/tiny_http/0.12.2) | `MIT OR Apache-2.0` | A | Yes |
| [tinystr](https://github.com/unicode-org/icu4x) | [0.8.5](https://crates.io/crates/tinystr/0.8.5) | `Unicode-3.0` | A | Yes |
| [tokio](https://github.com/tokio-rs/tokio) | [1.55.1](https://crates.io/crates/tokio/1.55.1) | `MIT` | N | Other targets |
| [twox-hash](https://github.com/shepmaster/twox-hash) | [2.1.5](https://crates.io/crates/twox-hash/2.1.5) | `MIT` | N | Yes |
| [typed-path](https://github.com/chipsenkbeil/typed-path) | [0.13.0](https://crates.io/crates/typed-path/0.13.0) | `MIT OR Apache-2.0` | N | Yes |
| [typenum](https://github.com/paholg/typenum) | [1.20.1](https://crates.io/crates/typenum/1.20.1) | `MIT OR Apache-2.0` | A · N | Yes |
| [unicode-ident](https://github.com/dtolnay/unicode-ident) | [1.0.27](https://crates.io/crates/unicode-ident/1.0.27) | `(MIT OR Apache-2.0) AND Unicode-3.0` | A · N · D | Yes |
| [ureq](https://github.com/algesten/ureq) | [3.6.1](https://crates.io/crates/ureq/3.6.1) | `MIT OR Apache-2.0` | A | Yes |
| [ureq-proto](https://github.com/algesten/ureq-proto) | [0.7.3](https://crates.io/crates/ureq-proto/0.7.3) | `MIT OR Apache-2.0` | A | Yes |
| [url](https://github.com/servo/rust-url) | [2.5.9](https://crates.io/crates/url/2.5.9) | `MIT OR Apache-2.0` | A | Yes |
| [utf8-zero](https://github.com/algesten/utf8-zero) | [0.8.1](https://crates.io/crates/utf8-zero/0.8.1) | `MIT OR Apache-2.0` | A | Yes |
| [utf8_iter](https://github.com/hsivonen/utf8_iter) | [1.1.0](https://crates.io/crates/utf8_iter/1.1.0) | `Apache-2.0 OR MIT` | A | Yes |
| [utf_types](https://github.com/hsivonen/utf_types) | [1.0.0](https://crates.io/crates/utf_types/1.0.0) | `Apache-2.0 OR MIT` | A | Yes |
| [vcpkg](https://github.com/mcgoo/vcpkg-rs) | [0.2.15](https://crates.io/crates/vcpkg/0.2.15) | `MIT/Apache-2.0` | A | Other targets |
| [version_check](https://github.com/SergioBenitez/version_check) | [0.9.5](https://crates.io/crates/version_check/0.9.5) | `MIT/Apache-2.0` | A | Yes |
| [wasm-bindgen](https://github.com/wasm-bindgen/wasm-bindgen) | [0.2.131](https://crates.io/crates/wasm-bindgen/0.2.131) | `MIT OR Apache-2.0` | N | Other targets |
| [wasm-bindgen-macro](https://github.com/wasm-bindgen/wasm-bindgen/tree/master/crates/macro) | [0.2.131](https://crates.io/crates/wasm-bindgen-macro/0.2.131) | `MIT OR Apache-2.0` | N | Other targets |
| [wasm-bindgen-macro-support](https://github.com/wasm-bindgen/wasm-bindgen/tree/main/crates/macro-support) | [0.2.131](https://crates.io/crates/wasm-bindgen-macro-support/0.2.131) | `MIT OR Apache-2.0` | N | Other targets |
| [wasm-bindgen-shared](https://github.com/wasm-bindgen/wasm-bindgen/tree/master/crates/shared) | [0.2.131](https://crates.io/crates/wasm-bindgen-shared/0.2.131) | `MIT OR Apache-2.0` | N | Other targets |
| [webpki-root-certs](https://github.com/rustls/webpki-roots) | [1.0.12](https://crates.io/crates/webpki-root-certs/1.0.12) | `CDLA-Permissive-2.0` | A | Yes |
| [webview2-com](https://github.com/wravery/webview2-rs) | [0.39.1](https://crates.io/crates/webview2-com/0.39.1) | `MIT` | A · D | Yes |
| [webview2-com-macros](https://github.com/wravery/webview2-rs) | [0.8.1](https://crates.io/crates/webview2-com-macros/0.8.1) | `MIT` | A · D | Yes |
| [webview2-com-sys](https://github.com/wravery/webview2-rs) | [0.39.1](https://crates.io/crates/webview2-com-sys/0.39.1) | `MIT` | A · D | Yes |
| [windows](https://github.com/microsoft/windows-rs) | [0.62.2](https://crates.io/crates/windows/0.62.2) | `MIT OR Apache-2.0` | A · D | Yes |
| [windows-collections](https://github.com/microsoft/windows-rs) | [0.3.2](https://crates.io/crates/windows-collections/0.3.2) | `MIT OR Apache-2.0` | A · D | Yes |
| [windows-core](https://github.com/microsoft/windows-rs) | [0.62.2](https://crates.io/crates/windows-core/0.62.2) | `MIT OR Apache-2.0` | A · D | Yes |
| [windows-future](https://github.com/microsoft/windows-rs) | [0.3.2](https://crates.io/crates/windows-future/0.3.2) | `MIT OR Apache-2.0` | A · D | Yes |
| [windows-implement](https://github.com/microsoft/windows-rs) | [0.60.2](https://crates.io/crates/windows-implement/0.60.2) | `MIT OR Apache-2.0` | A · D | Yes |
| [windows-interface](https://github.com/microsoft/windows-rs) | [0.59.3](https://crates.io/crates/windows-interface/0.59.3) | `MIT OR Apache-2.0` | A · D | Yes |
| [windows-link](https://github.com/microsoft/windows-rs) | [0.101.0](https://crates.io/crates/windows-link/0.101.0) | `MIT OR Apache-2.0` | N | Yes |
| [windows-link](https://github.com/microsoft/windows-rs) | [0.2.1](https://crates.io/crates/windows-link/0.2.1) | `MIT OR Apache-2.0` | A · D | Yes |
| [windows-numerics](https://github.com/microsoft/windows-rs) | [0.3.1](https://crates.io/crates/windows-numerics/0.3.1) | `MIT OR Apache-2.0` | A · D | Yes |
| [windows-result](https://github.com/microsoft/windows-rs) | [0.4.1](https://crates.io/crates/windows-result/0.4.1) | `MIT OR Apache-2.0` | A · D | Yes |
| [windows-strings](https://github.com/microsoft/windows-rs) | [0.5.1](https://crates.io/crates/windows-strings/0.5.1) | `MIT OR Apache-2.0` | A · D | Yes |
| [windows-sys](https://github.com/microsoft/windows-rs) | [0.101.0](https://crates.io/crates/windows-sys/0.101.0) | `MIT OR Apache-2.0` | N | Yes |
| [windows-sys](https://github.com/microsoft/windows-rs) | [0.61.2](https://crates.io/crates/windows-sys/0.61.2) | `MIT OR Apache-2.0` | A | Yes |
| [windows-threading](https://github.com/microsoft/windows-rs) | [0.2.1](https://crates.io/crates/windows-threading/0.2.1) | `MIT OR Apache-2.0` | A · D | Yes |
| [writeable](https://github.com/unicode-org/icu4x) | [0.6.4](https://crates.io/crates/writeable/0.6.4) | `Unicode-3.0` | A | Yes |
| [xmlparser](https://github.com/RazrFalcon/xmlparser) | [0.13.6](https://crates.io/crates/xmlparser/0.13.6) | `MIT/Apache-2.0` | N | Yes |
| [yoke](https://github.com/unicode-org/icu4x) | [0.8.4](https://crates.io/crates/yoke/0.8.4) | `Unicode-3.0` | A | Yes |
| [yoke-derive](https://github.com/unicode-org/icu4x) | [0.8.4](https://crates.io/crates/yoke-derive/0.8.4) | `Unicode-3.0` | A | Yes |
| [zerofrom](https://github.com/unicode-org/icu4x) | [0.1.8](https://crates.io/crates/zerofrom/0.1.8) | `Unicode-3.0` | A | Yes |
| [zerofrom-derive](https://github.com/unicode-org/icu4x) | [0.1.8](https://crates.io/crates/zerofrom-derive/0.1.8) | `Unicode-3.0` | A | Yes |
| [zeroize](https://github.com/RustCrypto/utils) | [1.9.2](https://crates.io/crates/zeroize/1.9.2) | `Apache-2.0 OR MIT` | A · N | Yes |
| [zeroize_derive](https://github.com/RustCrypto/utils) | [1.5.0](https://crates.io/crates/zeroize_derive/1.5.0) | `Apache-2.0 OR MIT` | N | Yes |
| [zerotrie](https://github.com/unicode-org/icu4x) | [0.2.5](https://crates.io/crates/zerotrie/0.2.5) | `Unicode-3.0` | A | Yes |
| [zerovec](https://github.com/unicode-org/icu4x) | [0.11.9](https://crates.io/crates/zerovec/0.11.9) | `Unicode-3.0` | A | Yes |
| [zerovec-derive](https://github.com/unicode-org/icu4x) | [0.11.7](https://crates.io/crates/zerovec-derive/0.11.7) | `Unicode-3.0` | A | Yes |
| [zip](https://github.com/zip-rs/zip2) | [9.10.1](https://crates.io/crates/zip/9.10.1) | `MIT` | N | Yes |
| [zlib-rs](https://github.com/trifectatechfoundation/zlib-rs) | [0.6.10](https://crates.io/crates/zlib-rs/0.6.10) | `Zlib` | N | Yes |
| [zmij](https://github.com/dtolnay/zmij) | [1.0.23](https://crates.io/crates/zmij/1.0.23) | `MIT` | A · N | Yes |

## Optional Python tools

These are the packages and transitive dependencies resolved in the development environments used for integration tests, artwork and VM validation. Versions are a snapshot of those environments. They are separate from the Python and OCP files fetched by WAO CAD setup.

- MCP uses the official Python SDK for integration tests.
- Art covers optional SVG rendering and icon regeneration.
- VM covers the isolated guest test utilities.
- Legacy covers the download helper for historical test environments.

| Package | Observed version | Used by |
|---|---|---|
| [annotated-types](https://pypi.org/project/annotated-types/0.7.0/) | 0.7.0 | MCP |
| [anyio](https://pypi.org/project/anyio/4.12.1/) | 4.12.1 | MCP |
| [appdirs](https://pypi.org/project/appdirs/1.4.4/) | 1.4.4 | VM |
| [attrs](https://pypi.org/project/attrs/25.4.0/) | 25.4.0 | MCP |
| [certifi](https://pypi.org/project/certifi/2026.1.4/) | 2026.1.4 | Legacy · MCP |
| [cffi](https://pypi.org/project/cffi/2.0.0/) | 2.0.0 | MCP |
| [charset-normalizer](https://pypi.org/project/charset-normalizer/3.4.4/) | 3.4.4 | Legacy |
| [click](https://pypi.org/project/click/8.3.1/) | 8.3.1 | MCP |
| [colorama](https://pypi.org/project/colorama/0.4.6/) | 0.4.6 | MCP |
| [cryptography](https://pypi.org/project/cryptography/46.0.5/) | 46.0.5 | MCP |
| [fs](https://pypi.org/project/fs/2.4.16/) | 2.4.16 | VM |
| [h11](https://pypi.org/project/h11/0.16.0/) | 0.16.0 | MCP |
| [httpcore](https://pypi.org/project/httpcore/1.0.9/) | 1.0.9 | MCP |
| [httpx](https://pypi.org/project/httpx/0.28.1/) | 0.28.1 | MCP |
| [httpx-sse](https://pypi.org/project/httpx-sse/0.4.3/) | 0.4.3 | MCP |
| [idna](https://pypi.org/project/idna/3.11/) | 3.11 | Legacy · MCP |
| [jsonschema](https://pypi.org/project/jsonschema/4.26.0/) | 4.26.0 | MCP |
| [jsonschema-specifications](https://pypi.org/project/jsonschema-specifications/2025.9.1/) | 2025.9.1 | MCP |
| [mcp](https://pypi.org/project/mcp/1.26.0/) | 1.26.0 | MCP |
| [pillow](https://pypi.org/project/pillow/10.3.0/) | 10.3.0 | VM |
| [pycdlib](https://pypi.org/project/pycdlib/1.23.0/) | 1.23.0 | VM |
| [pycparser](https://pypi.org/project/pycparser/3.0/) | 3.0 | MCP |
| [pydantic](https://pypi.org/project/pydantic/2.12.5/) | 2.12.5 | MCP |
| [pydantic_core](https://pypi.org/project/pydantic_core/2.41.5/) | 2.41.5 | MCP |
| [pydantic-settings](https://pypi.org/project/pydantic-settings/2.13.1/) | 2.13.1 | MCP |
| [pyfatfs](https://pypi.org/project/pyfatfs/1.1.0/) | 1.1.0 | VM |
| [PyJWT](https://pypi.org/project/PyJWT/2.12.1/) | 2.12.1 | MCP |
| [PyMuPDF](https://pypi.org/project/PyMuPDF/1.27.2.2/) | 1.27.2.2 | Art |
| [python-dotenv](https://pypi.org/project/python-dotenv/1.2.2/) | 1.2.2 | MCP |
| [python-multipart](https://pypi.org/project/python-multipart/0.0.22/) | 0.0.22 | MCP |
| [pywin32](https://pypi.org/project/pywin32/311/) | 311 | MCP |
| [referencing](https://pypi.org/project/referencing/0.36.2/) | 0.36.2 | MCP |
| [requests](https://pypi.org/project/requests/2.33.1/) | 2.33.1 | Legacy |
| [resvg_py](https://pypi.org/project/resvg_py/0.5.0/) | 0.5.0 | Art |
| [rpds-py](https://pypi.org/project/rpds-py/0.30.0/) | 0.30.0 | MCP |
| [setuptools](https://pypi.org/project/setuptools/84.2.1/) | 84.2.1 | VM |
| [six](https://pypi.org/project/six/1.17.0/) | 1.17.0 | VM |
| [sse-starlette](https://pypi.org/project/sse-starlette/3.3.4/) | 3.3.4 | MCP |
| [starlette](https://pypi.org/project/starlette/0.52.1/) | 0.52.1 | MCP |
| [typing_extensions](https://pypi.org/project/typing_extensions/4.15.0/) | 4.15.0 | MCP |
| [typing-inspection](https://pypi.org/project/typing-inspection/0.4.2/) | 0.4.2 | MCP |
| [urllib3](https://pypi.org/project/urllib3/2.6.3/) | 2.6.3 | Legacy |
| [uvicorn](https://pypi.org/project/uvicorn/0.40.0/) | 0.40.0 | MCP |

## Archived test environment

Earlier Linux and Wine checks used the following host utilities, guest OS packages and support libraries. These package names come from the development test manifest. They are outside the Windows desktop build.

### MSYS2 UCRT64 · 88 packages

`sdl3` · `aom` · `atk` · `brotli` · `bzip2` · `cairo` · `capstone` · `curl` · `cyrus-sasl` · `dav1d` · `db` · `dtc` · `expat` · `fontconfig` · `freetype` · `fribidi` · `gdk-pixbuf2` · `gettext-runtime` · `glib2` · `gmp` · `gnutls` · `graphite2` · `gst-plugins-base` · `gstreamer` · `gtk3` · `harfbuzz` · `highway` · `jack2` · `jbigkit` · `lcms2` · `leancrypto` · `lerc` · `libavif` · `libcacard` · `libdatrie` · `libdeflate` · `libepoxy` · `libffi` · `libgcc` · `libiconv` · `libidn2` · `libjpeg-turbo` · `libjxl` · `libnfs` · `libpng` · `libpsl` · `libslirp` · `libssh` · `libssh2` · `libstdc++` · `libsystre` · `libtasn1` · `libthai` · `libtiff` · `libtre` · `libunistring` · `libusb` · `libwebp` · `libwinpthread` · `libyuv` · `lz4` · `lzo2` · `ncurses` · `nettle` · `nghttp2` · `nghttp3` · `ngtcp2` · `nspr` · `nss` · `openssl` · `opus` · `orc` · `p11-kit` · `pango` · `pcre2` · `pixman` · `qemu` · `rav1e` · `sdl2-compat` · `sdl2-image` · `snappy` · `spice` · `svt-av1` · `usbredir` · `virglrenderer` · `xz` · `zlib` · `zstd`

### Debian · 25 packages

`busybox-static` · `wine64` · `libwine` · `libz-mingw-w64` · `libc6` · `libgcc-s1` · `libstdc++6` · `libunwind8` · `zlib1g` · `libfreetype6` · `libfontconfig1` · `libpng16-16t64` · `libexpat1` · `libbrotli1` · `libbz2-1.0` · `liblzma5` · `libudev1` · `libuuid1` · `fonts-dejavu-core` · `fonts-wine` · `fontconfig-config` · `libmd0` · `libbsd0` · `wine64-preloader` · `kernel`
