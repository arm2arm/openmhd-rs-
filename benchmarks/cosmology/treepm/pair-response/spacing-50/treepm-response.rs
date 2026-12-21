//! Directional TSC TreePM pair response, exact short walk, fixed comoving coordinates, no cosmological integration.
use cosmology::{
    ComovingParticle as Particle, EntityId, ParticleId, ParticleMesh, Vec3, periodic_point_pair,
};
type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;
const L: f64 = 50.;
const G: f64 = 43.0187083681447;
const M: f64 = 0.5093952007948054;
const PHASES: [Vec3; 4] = [
    [0.; 3],
    [0.5; 3],
    [0.125, 0.375, 0.625],
    [0.8125, 0.1875, 0.5625],
];
const RADII: [f64; 9] = [0.04, 0.056, 0.112, 0.25, 0.5, 1., 1.5, 2., 4.];
fn dot(a: Vec3, b: Vec3) -> f64 {
    a.into_iter().zip(b).map(|(x, y)| x * y).sum()
}
fn magnitude(a: Vec3) -> f64 {
    dot(a, a).sqrt()
}
fn particle(i: usize, m: f64, x: Vec3) -> Result<Particle> {
    Ok(Particle::from_canonical_momentum(
        ParticleId::new(EntityId::new(1, i as u64)),
        m,
        x,
        [0.; 3],
    )?)
}
fn run(side: usize, phase: usize) -> Result<()> {
    let h = L / side as f64;
    let x = PHASES[phase].map(|p| h * ((side / 2) as f64 + p));
    let pm = ParticleMesh::gaussian_split_tsc(side, L, 0.0078125)?
        .with_octree(0., cosmology::Multipole::Quadrupole)?;
    let mut particles = vec![particle(0, M, x)?];
    let mut cases = Vec::new();
    for r in RADII {
        for (dir, t) in [[1., 0., 0.], [1., 1., 0.], [1., 1., 1.], [1., 2., 3.]]
            .into_iter()
            .enumerate()
        {
            for sign in [-1., 1.] {
                let u = t.map(|a| sign * a / magnitude(t));
                let y: Vec3 = std::array::from_fn(|i| x[i] + h * r * u[i]);
                let d: Vec3 = std::array::from_fn(|i| y[i] - x[i]);
                let f = periodic_point_pair(d, L)?.1.map(|a| a * G * M);
                assert!(dot(f, u) < 0.);
                let index = particles.len();
                particles.push(particle(index, M * 1e-32, y)?);
                cases.push((index, r, dir, sign, u, f));
            }
        }
    }
    let force = pm.forces(&particles, G)?;
    let scale = G * M / (h * h);
    assert!(magnitude(force[0]) < 1e-11 * scale);
    // Recompute the positive axial one-cell pair at equal mass without probes.
    let i = cases
        .iter()
        .find(|c| c.1 == 1. && c.2 == 0 && c.3 > 0.)
        .unwrap()
        .0;
    let pair = pm.forces(&[particles[0], particle(1, M, particles[i].position())?], G)?;
    let err: Vec3 = std::array::from_fn(|k| pair[1][k] - force[i][k]);
    let net: Vec3 = std::array::from_fn(|k| pair[1][k] + pair[0][k]);
    assert!(magnitude(err) < 1e-11 * scale && magnitude(net) < 1e-11 * scale);
    eprintln!(
        "CHECK {side} {phase} {:.17e} {:.17e} {:.17e}",
        magnitude(force[0]) / scale,
        magnitude(err) / scale,
        magnitude(net) / scale
    );
    println!(
        "phase,r_over_cell,r_ckpc_h,direction,sign,treepm_inward,point_inward,ratio,relative_vector_error"
    );
    for (index, r, dir, sign, u, f) in cases {
        let a = force[index];
        let err: Vec3 = std::array::from_fn(|k| a[k] - f[k]);
        let (raw, reference) = (-dot(a, u), -dot(f, u));
        assert!(raw.is_finite() && reference > 0.);
        println!(
            "{phase},{r},{},{dir},{sign},{raw:.17e},{reference:.17e},{:.17e},{:.17e}",
            1000. * h * r,
            raw / reference,
            magnitude(err) / magnitude(f)
        );
    }
    Ok(())
}

// Direct real sum of the truncated PM Green function on an axial grid pair.
// Transverse Nyquist modes enter once per axis and the axial one has zero derivative.
fn direct(side: i32, steps: f64) -> f64 {
    let mut total = 0.;
    let n = side / 2;
    for a in 1..n {
        let mut shell = 0.;
        for b in 1 - n..=n {
            for c in 1 - n..=n {
                shell += f64::from(a) / f64::from(a * a + b * b + c * c);
            }
        }
        total += shell * (std::f64::consts::TAU * f64::from(a) * steps / f64::from(side)).sin();
    }
    4. * G * M / (L * L) * total
}

fn pair(side: usize, n: f64) -> Result<()> {
    let h = L / side as f64;
    let x = [L * 0.5; 3];
    let y = [x[0] + h * n, x[1], x[2]];
    let particles = [particle(0, M, x)?, particle(1, M, y)?];
    let point = -n.signum() * periodic_point_pair([y[0] - x[0], 0., 0.], L)?.1[0] * G * M;
    let pm = ParticleMesh::new(side, L)?;
    let tree = ParticleMesh::gaussian_split_tsc(side, L, 0.0078125)?
        .with_octree(0.3, cosmology::Multipole::Quadrupole)?;
    let at = |mesh: &ParticleMesh| -> Result<f64> {
        let forces = mesh.forces(&particles, G)?;
        let net = std::array::from_fn(|i| forces[0][i] + forces[1][i]);
        assert!(magnitude(net) < 1e-11 * point);
        Ok(-n.signum() * forces[1][0])
    };
    let raw = at(&pm)?;
    let predicted = n.signum() * direct(side as i32, n);
    let hybrid = at(&tree)?;
    let short = tree.tree_short(&particles, G)?;
    assert_eq!(short.exact_pairs, 1);
    assert_eq!(short.accepted_groups, 0);
    assert!((raw - predicted).abs() < 5e-11 * point);
    println!(
        "signed_cell_offset,point_inward,pm_inward,mode_sum_inward,treepm_inward,pm_ratio,treepm_ratio"
    );
    println!(
        "{n},{point:.17e},{raw:.17e},{predicted:.17e},{hybrid:.17e},{:.17e},{:.17e}",
        raw / point,
        hybrid / point
    );
    Ok(())
}
fn main() -> Result<()> {
    match std::env::args().nth(1).as_deref() {
        Some("check") => {
            for phase in 0..4 {
                run(32, phase)?;
            }
            for n in [2., 4., -2., -4.] {
                pair(32, n)?;
            }
            Ok(())
        }
        Some(n) => match n.parse::<usize>()? {
            i @ 0..=3 => run(256, i),
            i @ 4..=7 => pair(256, [2., 4., -2., -4.][i - 4]),
            _ => Err("case index".into()),
        },
        _ => Err("select check or case 0..7".into()),
    }
}
