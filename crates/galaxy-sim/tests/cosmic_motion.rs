//! A box goes on with the mesh motion it began with.

#[path = "../examples/cosmic-box.rs"]
#[allow(dead_code)]
mod cosmic_box;

use cosmic_box::keep_motion;

#[test]
fn a_run_keeps_its_mesh_motion() {
    let folder = std::env::temp_dir().join(format!("cosmic-motion-{}", std::process::id()));
    std::fs::create_dir_all(&folder).unwrap();
    let keep = |kind, resumed| keep_motion(&folder, kind, resumed).is_ok();

    // Runs from before the file existed used the older motion.
    assert!(keep("gas-flow", true));
    assert!(!keep("gas-angled", true));
    for (kind, other) in [
        ("gas-collapsing", "gas-flow"),
        ("gas-flow", "gas-angled"),
        ("gas-angled", "gas-collapsing"),
    ] {
        assert!(keep(kind, false));
        assert!(keep(kind, true));
        assert!(!keep(other, true));
    }
    // For one day the word `gas` stood for the motion that is now `gas-collapsing`.
    std::fs::write(folder.join("motion.txt"), "gas\n").unwrap();
    assert!(keep("gas-collapsing", true));
    assert!(!keep("gas-angled", true));
    std::fs::remove_dir_all(&folder).unwrap();
}
