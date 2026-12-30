//! Start from a C2 lattice with a nonzero energy debt and no prior stellar transfers.
#[path = "../examples/cosmic-box.rs"]
#[allow(dead_code)]
mod driver;
use mhd_parallel::peers::local;
use std::{fs, path::PathBuf};

struct Fixture(PathBuf);
impl Drop for Fixture {
    fn drop(&mut self) {
        fs::remove_dir_all(&self.0).unwrap();
    }
}

const SIDE: usize = 16;
const N: usize = SIDE * SIDE * SIDE;
const DARK: usize = 6 + 16 * N;

fn state() -> Vec<f64> {
    let width: f64 = 50.;
    let dx = width / SIDE as f64;
    let density = 30000. / (8. * std::f64::consts::PI * 43.018_708_368_144_7);
    let mass = 0.0482 * density * dx.powi(3);
    let heat = 200.;
    let entropy = mass * (2. / 3.) * heat / (mass / dx.powi(3)).powf(2. / 3.);
    let site = |i: usize, delta: f64| {
        [i % SIDE, i / SIDE % SIDE, i / SIDE / SIDE].map(|j| dx * (j as f64 + delta))
    };
    let mut rows = vec![0.5, 173., 4., -38., N as f64, N as f64];
    for i in 0..N {
        let [x, y, z] = site(i, 0.25);
        rows.extend([
            x,
            y,
            z,
            mass,
            0.,
            0.,
            0.,
            mass * heat,
            0.,
            0.,
            -0.125,
            entropy,
            x,
            y,
            z,
            dx.powi(3),
        ]);
    }
    for i in 0..N {
        let [x, y, z] = site(i, 0.75);
        rows.extend([(0.308 - 0.0482) * density * dx.powi(3), x, y, z, 0., 0., 0.]);
    }
    rows
}

impl Fixture {
    fn new(name: &str) -> Self {
        let p = std::env::temp_dir().join(format!("c2-{name}-{}", std::process::id()));
        fs::create_dir(&p).unwrap();
        Self(p)
    }

    fn run(&self, rows: &[f64], mode: &str, end: &str) -> Result<(), String> {
        let file = self.0.join("parent.bin");
        let out = self.0.join("run");
        fs::write(
            &file,
            rows.iter()
                .flat_map(|x| x.to_le_bytes())
                .collect::<Vec<_>>(),
        )
        .unwrap();
        let args = [
            "stars-zero-uv",
            mode,
            file.to_str().unwrap(),
            end,
            "1",
            out.to_str().unwrap(),
            "0.678",
            "0.1",
            "17",
            "--wind-fraction",
            "0.25",
            "--wind-loading",
            "2",
            "--particle-blocks",
            "0.001",
            "8",
        ]
        .map(str::to_owned);
        local::run(1, |_| driver::run(&args).map_err(|e| e.to_string()))
            .pop()
            .unwrap()
    }
}

#[test]
fn rejects_header_and_trailing_data() {
    let f = Fixture::new("header");
    let mut rows = state();
    for (col, bad) in [
        (0, 1.),
        (1, 0.),
        (2, 0.5),
        (3, f64::INFINITY),
        (4, 127.),
        (5, 9.),
    ] {
        let old = std::mem::replace(&mut rows[col], bad);
        assert!(f.run(&rows, "--c2-flow", "0.5").is_err());
        rows[col] = old;
    }
    rows.push(0.);
    assert!(f.run(&rows, "--c2-flow", "0.5").is_err());
    rows.truncate(DARK);
    assert!(f.run(&rows, "--c2-flow", "0.5").is_err());
}

#[test]
fn rejects_invalid_gas_and_dark() {
    let f = Fixture::new("rows");
    let mut rows = state();
    for (col, bad) in [
        (6, -1.),
        (9, 0.),
        (13, 0.),
        (14, 1.),
        (15, 1.),
        (16, f64::NAN),
        (17, -1.),
        (21, 0.),
        (DARK, 0.),
        (DARK + 1, 50.),
        (DARK + 6, f64::NAN),
    ] {
        let old = std::mem::replace(&mut rows[col], bad);
        let err = f.run(&rows, "--c2-angled", "0.5").unwrap_err();
        assert!(err.contains("invalid C2"), "{err}");
        rows[col] = old;
    }
}

#[test]
fn rejects_changed_cell_geometry() {
    let f = Fixture::new("geometry");
    for i in [18, 21] {
        let mut rows = state();
        rows[i] *= 1.01;
        assert!(
            f.run(&rows, "--c2-collapsing", "0.5")
                .unwrap_err()
                .contains("Voronoi")
        );
    }
}

fn round_trip(mode: &str) {
    let f = Fixture::new(mode);
    let out = f.0.join("run");
    let rows = state();
    f.run(&rows, mode, "0.50001").unwrap();
    let data = fs::read(out.join("a-0.5.bin")).unwrap();
    assert_eq!(&data[0..8], b"C3part03");
    // All four conserved tracers, including the negative debt and entropy.
    for i in 0..4 {
        let pos = 2048 + (10 + i) * 8;
        assert_eq!(data[pos..pos + 8], rows[14 + i].to_le_bytes());
    }
    let previous = fs::read(out.join("sources.tsv")).unwrap();
    let mut other = rows.clone();
    other[3] += 1.;
    let error = f.run(&other, mode, "0.50002").unwrap_err();
    assert!(error.contains("origin"), "{error}");
    let other_motion = if mode == "--c2-flow" {
        "--c2-angled"
    } else {
        "--c2-flow"
    };
    assert!(f.run(&rows, other_motion, "0.50002").is_err());
    assert_eq!(previous, fs::read(out.join("sources.tsv")).unwrap());
    f.run(&rows, mode, "0.50002").unwrap();
    assert!(fs::read(out.join("sources.tsv")).unwrap().len() > previous.len());
}

#[test]
fn flow_checkpoint() {
    round_trip("--c2-flow");
}

#[test]
fn collapsing_checkpoint() {
    round_trip("--c2-collapsing");
}

#[test]
fn angled_checkpoint() {
    round_trip("--c2-angled");
}
