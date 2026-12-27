//! Static opening-angle comparison on four pinned matched 64³ catalogues.
//! See benchmarks/cosmology/nonlinear-clock/opening/PROTOCOL.md.
#[allow(dead_code, reason = "only the shared native CSV reader is needed")]
mod box_io;

use cosmology::{ComovingParticle, Multipole, ParticleMesh, ShortForces, Vec3};
use mhd_core::dot;
use std::{array::from_fn, error::Error, fmt::Write, fs::File, io::Read, time::Instant};

type Result<T> = std::result::Result<T, Box<dyn Error>>;
const N: usize = 64 * 64 * 64;
const SIDE: usize = 512;
const LENGTH: f64 = 100.;
const G: f64 = 43.0187083681447;
const EPS: f64 = 0.01;
const LIMIT: f64 = 1e-11;
const ANGLES: [f64; 4] = [0.7, 0.5, 0.3, 0.15];

#[derive(Clone, Copy)]
struct Epoch {
    name: &'static str,
    a: f64,
    bytes: usize,
    sha: &'static str,
}

const EPOCHS: [Epoch; 4] = [
    Epoch {
        name: "initial",
        a: 1. / 64.,
        bytes: 35_817_620,
        sha: "64f32d501533103653e1f7a5e3faa00b6315d86aae81e889f27d714e9a61224d",
    },
    Epoch {
        name: "epoch1",
        a: 0.3535533905932738,
        bytes: 60_200_727,
        sha: "bbb32961bcafe6774c52c75621b1be705dcdf221f2d98d462b873f43e6e32108",
    },
    Epoch {
        name: "epoch2",
        a: 0.5946035575013605,
        bytes: 60_197_684,
        sha: "82969c49e9f331847f6540ebc8717d0778d3863dedf3d064663d3da6c0dbef15",
    },
    Epoch {
        name: "epoch3",
        a: 1.,
        bytes: 60_198_332,
        sha: "01031636248e545b2330f3f7577eba82bfafeb94d5177d6a84e64066587cad5c",
    },
];

fn arguments(args: &[String]) -> Result<(Epoch, &str)> {
    if let [option, threads, case, path] = args
        && option == "--threads"
        && threads == "8"
        && !path.is_empty()
        && let Some(epoch) = EPOCHS.iter().find(|e| e.name == case)
    {
        return Ok((*epoch, path));
    }
    Err("usage: matched-opening --threads 8 initial|epoch1|epoch2|epoch3 INPUT.csv".into())
}

fn catalogue(text: &str, epoch: Epoch, n: usize) -> Result<Vec<ComovingParticle>> {
    let mut lines = text.lines();
    let cols = box_io::columns(lines.next(), epoch.a)?;
    if cols != if epoch.name == "initial" { 8 } else { 11 } {
        return Err("wrong initial or synchronized CSV schema".into());
    }
    let mut p: Vec<ComovingParticle> = Vec::with_capacity(n);
    for line in lines {
        let q = box_io::parse_row(line, cols, epoch.a)?;
        if p.len() >= n
            || q.id().entity().counter() != p.len() as u64 + 1
            || p.first().is_some_and(|first| q.mass() != first.mass())
            || q.position().iter().any(|x| !(0.0..LENGTH).contains(x))
        {
            return Err("wrong count, ordered ID, mass or periodic coordinate".into());
        }
        p.push(q);
    }
    if p.len() != n {
        return Err("incomplete matched catalogue".into());
    }
    Ok(p)
}

fn load(epoch: Epoch, path: &str) -> Result<Vec<ComovingParticle>> {
    let mut text = String::new();
    File::open(path)?
        .take(epoch.bytes as u64 + 1)
        .read_to_string(&mut text)?;
    let mut sha = String::new();
    for byte in mhd_io::digest(&[text.as_bytes()]) {
        write!(sha, "{byte:02x}")?;
    }
    if text.len() != epoch.bytes || sha != epoch.sha {
        return Err("wrong uncompressed matched snapshot".into());
    }
    catalogue(&text, epoch, N)
}

// Count unordered neighbours geometrically, independently of octree acceptance
// and force summation. Insert only after visiting all previously seen sources.
fn pair_count(p: &[ComovingParticle], cutoff: f64) -> u64 {
    let side = (LENGTH / cutoff).floor() as usize;
    let flat = |[x, y, z]: [usize; 3]| (x * side + y) * side + z;
    let mut cells: Vec<Vec<Vec3>> = vec![vec![]; side.pow(3)];
    let mut count = 0;
    for particle in p {
        let x = particle.position();
        let cell = x.map(|u| ((u / LENGTH * side as f64) as usize).min(side - 1));
        let neighbours = cell.map(|c| (0..side.min(3)).map(move |d| (c + side + d - 1) % side));
        for i in neighbours[0].clone() {
            for j in neighbours[1].clone() {
                for k in neighbours[2].clone() {
                    for y in &cells[flat([i, j, k])] {
                        let delta = from_fn(|axis| {
                            let d = x[axis] - y[axis];
                            d - LENGTH * (d / LENGTH).round()
                        });
                        count += u64::from(dot(delta, delta) < cutoff * cutoff);
                    }
                }
            }
        }
        cells[flat(cell)].push(x);
    }
    count
}

fn total(long: &[Vec3], short: &ShortForces) -> Vec<Vec3> {
    long.iter()
        .zip(&short.acceleration)
        .map(|(a, b)| from_fn(|i| a[i] + b[i]))
        .collect()
}

fn relative(field: &[Vec3], reference: &[Vec3]) -> f64 {
    let mut error = 0.;
    let mut norm = 0.;
    for (&g, &r) in field.iter().zip(reference) {
        let d = from_fn(|i| g[i] - r[i]);
        error += dot(d, d);
        norm += dot(r, r);
    }
    (error / norm).sqrt()
}

fn momentum(p: &[ComovingParticle], field: &[Vec3]) -> f64 {
    let mut net = [0.; 3];
    let mut scale = 0.;
    for (q, &g) in p.iter().zip(field) {
        for (sum, component) in net.iter_mut().zip(g) {
            *sum += q.mass() * component;
        }
        scale += q.mass() * dot(g, g).sqrt();
    }
    dot(net, net).sqrt() / scale
}

struct Reference<'a> {
    particles: &'a [ComovingParticle],
    direct: Vec<Vec3>,
    long: Vec<Vec3>,
    open: ShortForces,
    open_total: Vec<Vec3>,
}

struct Row {
    order: Multipole,
    theta: f64,
    nodes: usize,
    groups: u64,
    exact: u64,
    covered: u64,
    short_error: f64,
    total_error: f64,
    direct_error: f64,
    short_net: f64,
    total_net: f64,
    energy: f64,
    energy_error: f64,
    closure: f64,
    seconds: f64,
}

impl Reference<'_> {
    fn measure(
        &self,
        order: Multipole,
        theta: f64,
        field: &ShortForces,
        seconds: f64,
    ) -> Result<Row> {
        let p = self.particles;
        if field.acceleration.len() != p.len() || field.potential.len() != p.len() {
            return Err("incomplete short force".into());
        }
        let combined = total(&self.long, field);
        let half_sum: f64 = p
            .iter()
            .zip(&field.potential)
            .map(|(q, phi)| 0.5 * q.mass() * phi)
            .sum();
        let row = Row {
            order,
            theta,
            nodes: field.nodes,
            groups: field.accepted_groups,
            exact: field.exact_pairs,
            covered: field.covered_pairs,
            short_error: relative(&field.acceleration, &self.open.acceleration),
            total_error: relative(&combined, &self.open_total),
            direct_error: relative(&combined, &self.direct),
            short_net: momentum(p, &field.acceleration),
            total_net: momentum(p, &combined),
            energy: field.energy,
            energy_error: (field.energy / self.open.energy - 1.).abs(),
            closure: (half_sum / field.energy - 1.).abs(),
            seconds,
        };
        Ok(row)
    }
}

impl Row {
    fn passes(&self, pairs: u64) -> bool {
        self.nodes > 0
            && self.covered == pairs
            && self.exact <= pairs
            && self.groups <= pairs - self.exact
            && (self.groups == 0) == (self.exact == pairs)
            && self.short_net < LIMIT
            && self.total_net < LIMIT
            && self.closure < LIMIT
            && self.short_error.is_finite()
            && self.total_error.is_finite()
            && self.direct_error.is_finite()
            && self.energy.is_finite()
            && self.energy_error.is_finite()
            && (self.theta > 0. || (self.groups == 0 && self.direct_error < LIMIT))
    }
}

fn audit(p: &[ComovingParticle], side: usize) -> Result<(u64, f64, Vec<Row>)> {
    let make = || ParticleMesh::gaussian_split_tsc(side, LENGTH, EPS);
    let pairs = pair_count(p, 8. * 1.5 * LENGTH / side as f64);
    let direct = make()?.forces(p, G)?;
    let net = momentum(p, &direct);
    let opened = make()?.with_octree(0., Multipole::Quadrupole)?;
    // The bucket API includes its own PM calculation. A second PM field is
    // shared by all nine tree evaluations, with no PM subtraction.
    let long = opened.tree_long(p, G)?;
    if pairs == 0
        || direct.len() != p.len()
        || long.len() != p.len()
        || !net.is_finite()
        || net >= LIMIT
    {
        return Err("invalid direct force reference or momentum residual".into());
    }
    let start = Instant::now();
    let open = opened.tree_short(p, G)?;
    let seconds = start.elapsed().as_secs_f64();
    let open_total = total(&long, &open);
    let reference = Reference {
        particles: p,
        direct,
        long,
        open,
        open_total,
    };
    let first = reference.measure(Multipole::Quadrupole, 0., &reference.open, seconds)?;
    let mut rows = vec![first];
    if rows[0].passes(pairs) {
        for order in [Multipole::Monopole, Multipole::Quadrupole] {
            for theta in ANGLES {
                let tree = make()?.with_octree(theta, order)?;
                let start = Instant::now();
                let field = tree.tree_short(p, G)?;
                rows.push(reference.measure(
                    order,
                    theta,
                    &field,
                    start.elapsed().as_secs_f64(),
                )?);
            }
        }
    }
    Ok((pairs, net, rows))
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let (epoch, path) = arguments(&args)?;
    let p = load(epoch, path)?;
    let (pairs, direct_net, rows) = mhd_parallel::run_cli(&args, |_| audit(&p, SIDE))?;
    println!(concat!(
        "epoch,a,sha256,particles,pm_side,census_pairs,direct_net,order,theta,nodes,",
        "accepted_groups,exact_pairs,covered_pairs,short_l2_open,total_l2_open,total_l2_direct,",
        "short_net,total_net,short_energy,energy_error_open,energy_closure,short_seconds,passed"
    ));
    for r in &rows {
        println!(
            "{},{:.17e},{},{},{},{},{:.17e},{:?},{},{},{},{},{},{:.17e},{:.17e},{:.17e},{:.17e},{:.17e},{:.17e},{:.17e},{:.17e},{:.9},{}",
            epoch.name,
            epoch.a,
            epoch.sha,
            p.len(),
            SIDE,
            pairs,
            direct_net,
            r.order,
            r.theta,
            r.nodes,
            r.groups,
            r.exact,
            r.covered,
            r.short_error,
            r.total_error,
            r.direct_error,
            r.short_net,
            r.total_net,
            r.energy,
            r.energy_error,
            r.closure,
            r.seconds,
            r.passes(pairs)
        );
    }
    if rows.len() != 1 + 2 * ANGLES.len() || !rows.iter().all(|r| r.passes(pairs)) {
        return Err("matched opening audit failed".into());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use cosmology::{EntityId, ParticleId};

    #[test]
    fn registered_arguments() {
        let args = |s: &str| s.split_whitespace().map(str::to_owned).collect::<Vec<_>>();
        for epoch in EPOCHS {
            let input = args(&format!("--threads 8 {} input.csv", epoch.name));
            let (selected, path) = arguments(&input).unwrap();
            assert_eq!(selected.a, epoch.a);
            assert_eq!(path, "input.csv");
        }
        for bad in [
            "--threads 8 epoch4 input.csv",
            "--threads 8 epoch1",
            "--threads 9 epoch2 x.csv",
            "--threads 8 initial x.csv 1024",
            "",
        ] {
            assert!(arguments(&args(bad)).is_err());
        }
    }

    #[test]
    fn native_catalogues() {
        let initial = format!("{}\n1,2,1,2,3,64,-32,0\n", box_io::INITIAL_COLUMNS);
        let native = format!(
            "{}\n1,2,1,2,3,1,-0.5,0,1,-0.5,0\n",
            box_io::SNAPSHOT_COLUMNS
        );
        let p = catalogue(&initial, EPOCHS[0], 1).unwrap();
        assert_eq!(p[0].canonical_momentum(), [1., -0.5, 0.]);
        assert_eq!(catalogue(&native, EPOCHS[3], 1).unwrap(), p);
        assert!(catalogue(&native, EPOCHS[1], 1).is_err());
        assert!(catalogue(&native, EPOCHS[0], 1).is_err());
        assert!(catalogue(&initial, EPOCHS[3], 1).is_err());
        assert!(catalogue(&initial, EPOCHS[0], 2).is_err());
        for extra in [
            "1,2,4,5,6,0,0,0",
            "2,3,4,5,6,0,0,0",
            "2,2,100,5,6,0,0,0",
            "2,2,4,NaN,6,0,0,0",
        ] {
            assert!(catalogue(&format!("{initial}{extra}"), EPOCHS[0], 2).is_err());
        }
    }

    fn point(i: u64, x: Vec3) -> ComovingParticle {
        ComovingParticle::from_canonical_momentum(
            ParticleId::new(EntityId::new(1, i + 1)),
            1.,
            x,
            [0.; 3],
        )
        .unwrap()
    }

    #[test]
    fn periodic_pair_census() {
        let p = [
            point(0, [0., 0., 0.]),
            point(1, [99., 0., 0.]),
            point(2, [2., 0., 0.]),
        ];
        // Strict exclusion at the cutoff. Two buckets per axis must not
        // double-count the adjacent bucket through both periodic faces.
        assert_eq!(pair_count(&p, 2.), 1);
        assert_eq!(pair_count(&p, 37.5), 3);
    }

    #[test]
    fn tiny_opening_ladder() {
        let p: Vec<_> = (0..80)
            .map(|i| {
                let dx = 15. * (i / 40) as f64;
                point(
                    i,
                    [
                        42. + dx + 0.07 * (i % 5) as f64,
                        28. + 0.08 * ((i / 5) % 4) as f64,
                        33. + 0.1 * ((i / 20) % 2) as f64,
                    ],
                )
            })
            .collect();
        let (pairs, net, mut rows) = audit(&p, 32).unwrap();
        assert_eq!(pairs, 80 * 79 / 2);
        assert!(net < LIMIT);
        assert_eq!(rows.len(), 9);
        assert!(rows.iter().all(|r| r.passes(pairs)));
        assert_eq!(rows[0].exact, pairs);
        assert_eq!(rows[0].groups, 0);
        assert_eq!(rows[0].short_error, 0.);
        for (i, row) in rows[1..].iter().enumerate() {
            assert_eq!(row.theta, ANGLES[i % 4]);
            assert_eq!(
                row.order,
                if i < 4 {
                    Multipole::Monopole
                } else {
                    Multipole::Quadrupole
                }
            );
            assert!(row.groups > 0 && row.exact < pairs);
        }
        rows[1].covered -= 1;
        assert!(!rows[1].passes(pairs));
    }
}
