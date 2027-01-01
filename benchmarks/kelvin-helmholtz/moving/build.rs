//! Make the benchmark binary a crate-root caller of Gas::adapted.
//! All modules are compiled directly from their original source paths.
use std::{env, fs, path::PathBuf};
fn main() {
    let dir = PathBuf::from("../../../crates/galaxy-sim/src")
        .canonicalize()
        .unwrap();
    let out = PathBuf::from(env::var_os("OUT_DIR").unwrap());
    println!("cargo:rerun-if-changed={}", dir.display());
    for entry in fs::read_dir(&dir).unwrap() {
        let path = entry.unwrap().path();
        let link = out.join(path.file_name().unwrap());
        if !link.exists() {
            std::os::unix::fs::symlink(path, link).unwrap();
        }
    }
    let root = fs::read_to_string(dir.join("lib.rs")).unwrap();
    let modules = root
        .lines()
        .filter(|line| line.starts_with("pub mod "))
        .collect::<Vec<_>>()
        .join("\n");
    fs::write(out.join("modules.rs"), modules).unwrap();
}
