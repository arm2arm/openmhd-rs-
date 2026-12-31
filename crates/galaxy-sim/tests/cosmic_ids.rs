//! Output-only dark labels. See arepo/history/ids/PROTOCOL.md.
#[path = "../examples/cosmic-box.rs"]
#[allow(dead_code)]
mod driver;

use cosmology::FlatLambdaCdm;
use driver::{dark_ids::DarkIds, dense_box, divide, load, save};
use galaxy_sim::{
    cosmic::{Accuracy, Dark, GravityClock, Universe},
    gas::{Gas, Motion},
};
use mhd_parallel::{
    partition::{KEY_BITS, hilbert_key},
    peers,
};
use sha2::{Digest, Sha256};
use std::{
    fs,
    path::{Path, PathBuf},
};

const N: usize = 16 * 16 * 16;
const FIRST: f64 = 1. / 64.;

fn folder(case: &str) -> PathBuf {
    let path = std::env::temp_dir().join(format!("cosmic-ids-{case}-{}", std::process::id()));
    fs::create_dir(&path).unwrap();
    path
}

fn build(gas: Gas, dark: Vec<Dark>) -> Universe {
    let model = FlatLambdaCdm::new(100., 0.308, 43.018_708_368_144_7).unwrap();
    let settings = Accuracy {
        mesh: 32,
        softening: 0.125,
        opening: 0.3,
        longest: 0.02,
        fall: 0.01,
        courant: 0.3,
        gas_steps: 4,
        cool: 1.,
    };
    if gas.part().is_some() {
        Universe::divided(model, settings, FIRST, gas, dark, N).unwrap()
    } else {
        Universe::new(model, settings, FIRST, gas, dark).unwrap()
    }
}

fn seed() -> (Gas, Vec<Dark>) {
    let (mut gas, mut dark) = dense_box(16).unwrap();
    gas.motion = Motion::Collapsing;
    for (i, p) in dark.iter_mut().enumerate() {
        p.velocity[2] = (i + 1) as f64 / 1024.;
    }
    (gas, dark)
}

fn key(p: &Dark) -> u64 {
    hilbert_key(
        p.position
            .map(|x| (x / 50. * (1u64 << KEY_BITS) as f64) as u64),
    )
}

// Steps below are controlled row permutations, not time integrations. Put
// two records from opposite ranks in the same Hilbert cell on each pass.
fn place(i: usize, p: &mut Dark, round: usize, tied: [usize; 2]) {
    if tied.contains(&i) {
        p.position = [2.4 + (i as f64) * 1e-10, 7.3, 5.1];
    } else {
        let shift = if round == 1 { -9. } else { 23. };
        p.position[0] = (p.position[0] + shift).rem_euclid(50.);
    }
}

pub(crate) fn reorder(folder: &Path) {
    let restart = folder.join("restart.bin");
    let (gas, mut expected) = seed();
    let own = peers::own_range(N);
    let mut ids = DarkIds::begin(&restart, N, false, true).unwrap();
    let (gas, dark) = divide(gas, expected.clone()).unwrap();
    let initial = build(gas, dark);
    let first = folder.join("a-0.0156.bin");
    save(&initial, &first, GravityClock::Shared, &mut ids).unwrap();
    let mut path = first;
    for round in 1..=2 {
        let (_, gas, mut dark) = load(&path, Motion::Collapsing).unwrap();
        if round == 2 {
            ids = DarkIds::begin(&path, N, true, true).unwrap();
        }
        let tag = |&i: &usize| (expected[i].velocity[2] * 1024.) as u32;
        let tied = if round == 1 {
            [0, N - 1]
        } else {
            // With ties broken by ID instead of old row, these two would flip.
            let left = (0..N / 3).max_by_key(tag).unwrap();
            let right = (N - N / 3..N).min_by_key(tag).unwrap();
            assert!(tag(&left) > tag(&right));
            [left, right]
        };
        let mut crossed = false;
        for (i, p) in own.clone().zip(&mut dark) {
            place(i, p, round, tied);
        }
        for (i, p) in expected.iter_mut().enumerate() {
            let old = p.position[0];
            place(i, p, round, tied);
            crossed |= !tied.contains(&i) && (p.position[0] - old).abs() > 25.;
        }
        assert!(crossed);
        assert_eq!(key(&expected[tied[0]]), key(&expected[tied[1]]));
        let before = expected.clone();
        expected.sort_by_key(key);
        assert_ne!(before, expected);
        let mut run = build(gas, dark);
        ids.as_mut().unwrap().sort(&mut run).unwrap();
        assert_eq!(&run.dark, &expected[own.clone()]);
        path = if round == 1 {
            restart.clone()
        } else {
            folder.join("twice.bin")
        };
        save(&run, &path, GravityClock::Shared, &mut ids).unwrap();
        let data = fs::read(path.with_extension("bin.ids")).unwrap();
        let native = fs::read(&path).unwrap();
        assert_eq!(&data[48..80], &Sha256::digest(&native)[..]);
        for (i, p) in expected.iter().enumerate() {
            let at = 80 + 4 * i;
            let id = u32::from_le_bytes(data[at..at + 4].try_into().unwrap());
            assert_eq!(id, N as u32 + (p.velocity[2] * 1024.) as u32);
            let start = 8 * (6 + 16 * N + 7 * i);
            let original = [
                p.mass,
                p.position[0],
                p.position[1],
                p.position[2],
                p.velocity[0],
                p.velocity[1],
                p.velocity[2],
            ];
            assert_eq!(
                &native[start..start + 56],
                original.map(f64::to_le_bytes).as_flattened()
            );
        }
    }
}

#[test]
fn two_serial_permutations() {
    let path = folder("serial");
    reorder(&path);
    fs::remove_dir_all(path).unwrap();
}

#[test]
fn three_ranks_match_serial() {
    let serial = folder("alone");
    let ranks = folder("peers");
    reorder(&serial);
    peers::local::run(3, |_| reorder(&ranks));
    for name in ["a-0.0156.bin", "restart.bin", "twice.bin"] {
        for suffix in ["", ".ids"] {
            let name = format!("{name}{suffix}");
            let a = fs::read(serial.join(&name)).unwrap();
            let b = fs::read(ranks.join(&name)).unwrap();
            assert_eq!(Sha256::digest(&a), Sha256::digest(&b), "{name}");
            assert!(a == b);
            println!("{name} {:x}", Sha256::digest(&b));
        }
    }
    fs::remove_dir_all(serial).unwrap();
    fs::remove_dir_all(ranks).unwrap();
}

fn prepare(path: &Path) {
    let (gas, dark) = seed();
    let mut run = build(gas, dark);
    let restart = path.join("restart.bin");
    let mut ids = DarkIds::begin(&restart, N, false, true).unwrap();
    save(
        &run,
        &path.join("a-0.0156.bin"),
        GravityClock::Shared,
        &mut ids,
    )
    .unwrap();
    run.steps = 63;
    save(&run, &restart, GravityClock::Shared, &mut ids).unwrap();
    driver::keep_motion(path, "gas", false).unwrap();
}

#[test]
fn prepare_before_scheduled_sort() {
    let out = std::env::var_os("COSMIC_ID_FIXTURE").map(PathBuf::from);
    let path = out.clone().unwrap_or_else(|| folder("fixture"));
    prepare(&path);
    for name in [
        "a-0.0156.bin",
        "restart.bin",
        "a-0.0156.bin.ids",
        "restart.bin.ids",
        "motion.txt",
    ] {
        println!(
            "{name} {:x}",
            Sha256::digest(fs::read(path.join(name)).unwrap())
        );
    }
    if out.is_none() {
        fs::remove_dir_all(path).unwrap();
    }
}

#[test]
fn reject_bad_mapping() {
    let path = folder("bad");
    prepare(&path);
    let file = path.join("restart.bin.ids");
    let state = path.join("restart.bin");
    let load_ids = || DarkIds::begin(&state, N, true, true);
    let data = fs::read(&file).unwrap();
    assert!(load_ids().is_ok());
    assert!(DarkIds::begin(&state, N, true, false).is_err());
    assert!(DarkIds::begin(&state, N + 1, true, true).is_err());
    fs::remove_file(&file).unwrap();
    assert!(load_ids().is_err());
    fs::write(&file, &data[..data.len() - 1]).unwrap();
    assert!(load_ids().is_err());
    for (at, value) in [
        (0, 0),
        (8, 1),
        (80, 0),
        (80, N as u32 + 2),
        (80, 2 * N as u32 + 1),
    ] {
        let mut bad = data.clone();
        bad[at..at + 4].copy_from_slice(&u32::to_le_bytes(value));
        let end = bad.len() - 32;
        let hash = Sha256::digest(&bad[..end]);
        bad[end..].copy_from_slice(&hash);
        fs::write(&file, bad).unwrap();
        assert!(load_ids().is_err());
    }
    let mut bad = data.clone();
    bad[90] ^= 1;
    fs::write(&file, bad).unwrap();
    assert!(load_ids().is_err());
    fs::write(&file, data).unwrap();
    for native in [state.clone(), path.join("a-0.0156.bin")] {
        let mut raw = fs::read(&native).unwrap();
        raw[144] ^= 1;
        fs::write(&native, &raw).unwrap();
        assert!(load_ids().is_err());
        raw[144] ^= 1;
        fs::write(native, raw).unwrap();
    }
    assert!(load_ids().is_ok());
    fs::remove_dir_all(path).unwrap();
}

#[test]
fn clock_flags_do_not_request_labels() {
    let block = ["--dark-blocks", "0.02", "3"].map(str::to_string);
    for mode in ["gas-collapsing", "gas-angled"] {
        assert!(!driver::tracks_dark_ids(mode, &[]));
        assert!(!driver::tracks_dark_ids(mode, &block));
        assert!(driver::tracks_dark_ids(mode, &["--dark-ids".into()]));
    }
}

#[test]
fn invalid_label_count_preserves_carried_field() {
    use galaxy_sim::magnetic::carried::Carried;

    let (gas, dark) = seed();
    let field = Carried::new(&gas, |x| x);
    let mut run = build(gas, dark);
    run.carry(field.clone()).unwrap();
    let sites = run.gas.sites.clone();
    assert!(run.sort_with_dark_ids(&mut []).is_err());
    assert_eq!(run.gas.sites, sites);
    assert_eq!(run.carried(), Some(&field));
}

#[test]
fn reject_incompatible_modes() {
    for mode in ["gas-flow", "gas-refined", "dark", "stars-zero-uv"] {
        let args = [mode, "unused", "8", "0.0157", "1", "unused", "--dark-ids"].map(str::to_string);
        assert!(
            driver::run(&args)
                .unwrap_err()
                .to_string()
                .starts_with("expected")
        );
    }
}
