//! Directional CIC pair response, fixed comoving coordinates, no cosmological integration.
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
const RADII: [f64; 9] = [0.0625, 0.125, 0.25, 0.5, 0.75, 1., 1.5, 2., 4.];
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
    let pm = ParticleMesh::new(side, L)?;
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
        "phase,r_over_cell,r_ckpc_h,direction,sign,pm_inward,point_inward,ratio,relative_vector_error"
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
fn main() -> Result<()> {
    match std::env::args().nth(1).as_deref() {
        Some("check") => {
            for phase in 0..4 {
                run(16, phase)?;
            }
            Ok(())
        }
        Some(n) => run(256, n.parse()?),
        _ => Err("select check or 0..3".into()),
    }
}
