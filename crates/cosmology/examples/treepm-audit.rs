//! Static 3D periodic comparison against direct bucket sums and a fully
//! opened octree. Every timing is a single serial observation.
use cosmology::{
    ComovingParticle, EntityId, Multipole, ParticleId, ParticleMesh, ShortForces, Vec3,
};
use mhd_core::dot;
use std::{error::Error, time::Instant};

type Result<T> = std::result::Result<T, Box<dyn Error>>;
const N: usize = 4096;

fn catalog(name: &str) -> Result<Vec<ComovingParticle>> {
    if !matches!(name, "uniform" | "clouds" | "seams") {
        return Err("unknown force catalog".into());
    }
    let mut state = 0x5e7723e08676a111u64;
    let mut random = || {
        state = state.wrapping_mul(6364136223846793005).wrapping_add(1);
        (state >> 11) as f64 / ((1u64 << 53) as f64)
    };
    (0..N)
        .map(|i| {
            let position = std::array::from_fn(|axis| {
                let u = random();
                if name == "uniform" {
                    return u;
                }
                let origin = if name == "seams" { 0. } else { 0.5 };
                let offset = if i & (1 << axis) == 0 { -0.085 } else { 0.085 };
                (origin + offset + 0.07 * (u - 0.5)).rem_euclid(1.)
            });
            let mass = (1. + (i % 8) as f64) / (4.5 * N as f64);
            Ok(ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(1, i as u64)),
                mass,
                position,
                [0.; 3],
            )?)
        })
        .collect()
}

fn relative(a: &[Vec3], b: &[Vec3]) -> f64 {
    let mut err = 0.;
    let mut total = 0.;
    for (&x, &y) in a.iter().zip(b) {
        let diff = std::array::from_fn(|k| x[k] - y[k]);
        err += dot(diff, diff);
        total += dot(y, y);
    }
    (err / total).sqrt()
}

fn budgets(p: &[ComovingParticle], field: &ShortForces) -> (f64, f64) {
    let mut net = [0.; 3];
    let mut magnitude = 0.;
    let mut energy = 0.;
    for (i, q) in p.iter().enumerate() {
        let a = field.acceleration[i];
        for (f, v) in net.iter_mut().zip(a) {
            *f += q.mass() * v;
        }
        magnitude += q.mass() * dot(a, a).sqrt();
        energy += q.mass() * field.potential[i] * 0.5;
    }
    (
        dot(net, net).sqrt() / magnitude,
        (energy / field.energy - 1.).abs(),
    )
}

fn main() -> Result<()> {
    let name = std::env::args()
        .nth(1)
        .ok_or("expected uniform, clouds or seams")?;
    let p = catalog(&name)?;
    let make = || ParticleMesh::gaussian_split_tsc(32, 1., 0.0015);
    let direct = make()?;
    let start = Instant::now();
    let reference = direct.forces(&p, 1.)?;
    let bucket_seconds = start.elapsed().as_secs_f64();
    let opened = make()?.with_octree(0., Multipole::Quadrupole)?;
    let full = opened.tree_short(&p, 1.)?;
    let opened_error = relative(&opened.forces(&p, 1.)?, &reference);
    let (net, closure) = budgets(&p, &full);
    eprintln!(
        "bucket_seconds={bucket_seconds} opened_error={opened_error} net={net} closure={closure} full_energy={} full_pairs={}",
        full.energy, full.exact_pairs
    );
    if !(opened_error < 1e-11
        && net < 1e-11
        && closure < 1e-11
        && full.accepted_groups == 0
        && full.exact_pairs > 0)
    {
        return Err("full opening comparison".into());
    }
    println!(
        "catalog,order,theta,nodes,groups,exact_pairs,pairs,short_error,combined_error,net,closure,energy,energy_error,seconds"
    );
    for order in [Multipole::Monopole, Multipole::Quadrupole] {
        for theta in [0.7, 0.5, 0.3, 0.15] {
            let tree = make()?.with_octree(theta, order)?;
            let field = tree.tree_short(&p, 1.)?;
            let start = Instant::now();
            let combined = tree.forces(&p, 1.)?;
            let seconds = start.elapsed().as_secs_f64();
            let short_error = relative(&field.acceleration, &full.acceleration);
            let error = relative(&combined, &reference);
            let (net, closure) = budgets(&p, &field);
            let energy_error = (field.energy / full.energy - 1.).abs();
            println!(
                "{name},{order:?},{theta},{},{},{},{},{short_error},{error},{net},{closure},{},{energy_error},{seconds}",
                field.nodes,
                field.accepted_groups,
                field.exact_pairs,
                field.covered_pairs,
                field.energy
            );
            if !(field.covered_pairs == full.exact_pairs
                && net < 1e-11
                && closure < 1e-11
                && short_error.is_finite()
                && error.is_finite())
            {
                return Err("pair count or budget".into());
            }
        }
    }
    Ok(())
}
