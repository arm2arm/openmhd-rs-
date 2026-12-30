//! Distributed initial-condition loading versus the original serial arithmetic.
#[path = "../examples/cosmic-box.rs"]
#[allow(dead_code)]
mod driver;
use galaxy_sim::gas::bounds;
use mhd_parallel::peers::{current, local, range};
use std::fmt::Write as _;
use std::fs;
use std::path::PathBuf;

struct Input(PathBuf);
impl Input {
    fn new(name: &str) -> Self {
        let path =
            std::env::temp_dir().join(format!("cosmic-catalogue-{name}-{}", std::process::id()));
        fs::File::create_new(&path).unwrap();
        Self(path)
    }
}
impl Drop for Input {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.0);
    }
}

fn rows(side: usize) -> String {
    let count = side.pow(3);
    let mut csv = String::from("id,mass,x,y,z,vx,vy,vz\r\n");
    for row in 0..count {
        let id = (79 * row + 37) % count;
        let [mut x, y, z] = [id / side / side, id / side % side, id % side]
            .map(|i| (50.0 * i as f64 / side as f64 - 0.001).rem_euclid(50.));
        // Two sites with the same Morton key and distinct velocities.
        if id == 2 * side * side {
            x = 50. / side as f64 - 0.001;
        }
        let mass = 1.0 + 0.125 * (id % 3) as f64;
        write!(
            csv,
            "{},{mass},{x},{y},{z},{},0.125,-4.75",
            id + 1,
            id as f64 * 0.25
        )
        .unwrap();
        if row + 1 < count {
            csv.push_str(if row % 3 == 0 { "\r\n" } else { "\n" });
        }
    }
    csv
}

fn verify(side: usize, group: usize, size: usize) {
    let path = Input::new(&format!("groups-{side}-{group}"));
    fs::write(&path.0, rows(side)).unwrap();
    let serial = driver::read(&path.0, group, side).unwrap();
    let b = bounds(serial.len(), size);
    let parts = local::run(size, |_| {
        let p = current().unwrap();
        driver::catalogue::read(&path.0, side, group, &*p).unwrap()
    });
    for (r, part) in parts.iter().enumerate() {
        let matches = |x: &[galaxy_sim::cosmic::Dark], y: &[galaxy_sim::cosmic::Dark]| {
            assert_eq!(x.len(), y.len());
            for (p, q) in x.iter().zip(y) {
                assert_eq!(p.mass.to_bits(), q.mass.to_bits());
                assert_eq!(p.position.map(f64::to_bits), q.position.map(f64::to_bits));
                assert_eq!(p.velocity.map(f64::to_bits), q.velocity.map(f64::to_bits));
            }
        };
        matches(&part.gas, &serial[b[r]..b[r + 1]]);
        matches(&part.dark, &serial[range(r, size, serial.len())]);
    }
}

#[test]
fn permuted_groups_across_rows_and_periodic_edges() {
    verify(32, 2, 3);
}

#[test]
fn stable_ties_uneven_slices_and_empty_cell_owners() {
    verify(16, 1, 7);
}

#[test]
fn malformed_single_reader_and_incomplete_groups_fail_together() {
    let path = Input::new("bad");
    let csv = rows(16);
    let first = csv.lines().nth(1).unwrap();
    let bad = [
        format!("{csv}\n{first}\n"),
        csv.replacen(first, "38,NaN,0,0,0,0,0,0", 1),
        csv.replacen(first, "38,1,0,0", 1),
        csv.rsplit_once('\n').unwrap().0.to_string(),
        csv.replacen(first, "117,1,0,0,0,0,0,0", 1),
    ];
    for input in bad {
        fs::write(&path.0, input).unwrap();
        let outcomes = local::run(3, |_| {
            let peers = current().unwrap();
            driver::catalogue::read(&path.0, 16, 2, &*peers).is_err()
        });
        assert_eq!(outcomes, [true; 3]);
    }
}
