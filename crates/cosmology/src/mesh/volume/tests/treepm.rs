use super::*;
use crate::{Multipole, mesh::Complex64};
use mhd_parallel::layout::LocalLayout;
use std::f64::consts::PI;

const N: usize = 32;
const H: f64 = 2. / N as f64;
const G: f64 = 1.3;
const BUDGET: usize = 200_000;
const MASS: [f64; 8] = [0.31, 0.61, 0.39, 0.41, 0.73, 0.35, 0.1, 0.33];

fn points() -> Vec<ComovingParticle> {
    let mut p = dm();
    // An interacting pair across two periodic seams.
    p[2] = ComovingParticle::from_canonical_momentum(
        p[2].id(),
        p[2].mass(),
        [0.01, 0.47, 1.83],
        [0.; 3],
    )
    .unwrap();
    p
}

fn check(got: f64, expected: f64) {
    assert!((got - expected).abs() < 2e-11, "{got} vs {expected}");
}

// Signed mode rows independent of the FFT, polyhedron clipping and point
// stencils. Integrate each linear hat exactly over a unit interval, with
// half weight on its two boundaries. The periodic cube has side two.
fn axis(x: f64, gas: bool, k: f64) -> Complex64 {
    let phase = |j| Complex64::from_polar(1., k * H * j);
    if gas {
        let start = (x - 0.5) / H;
        let half = N / 2;
        return H
            * ((phase(start) + phase(start + half as f64)) * 0.5
                + (1..half)
                    .map(|j| phase(start + j as f64))
                    .sum::<Complex64>());
    }
    let base = (x / H).floor();
    let f = x / H - base;
    (1. - f) * phase(base) + f * phase(base + 1.)
}

#[test]
fn gaussian_gas_matches_signed_modes() {
    let g = geometry(2, 0., [0.; 3]);
    let p = points();
    let pm = ParticleMesh::gaussian_split(N, 2., 0.01).unwrap();
    let map = pm.treepm_volume_long(&g, BUDGET).unwrap();
    let f = map.forces(&g, &MASS, &p, G).unwrap();
    let e = map.energy(&g, &MASS, &p, G).unwrap();
    let positions = g
        .cells()
        .iter()
        .map(|c| c.generator.position)
        .chain(p.iter().map(ComovingParticle::position));
    let mass: Vec<_> = MASS
        .into_iter()
        .chain(p.iter().map(ComovingParticle::mass))
        .collect();
    let k = |j: usize| {
        let x = if j <= N / 2 {
            j as f64
        } else {
            j as f64 - N as f64
        };
        PI * x
    };
    let rows: Vec<[[Complex64; N]; 3]> = positions
        .enumerate()
        .map(|(i, x)| x.map(|v| std::array::from_fn(|j| axis(v, i < MASS.len(), k(j)))))
        .collect();
    let mut truth = vec![[0.; 4]; mass.len()];
    let (mut full, mut diagonal) = (0., 0.);
    for mode in 1..N.pow(3) {
        let index = [mode % N, (mode / N) % N, mode / (N * N)];
        let wave = index.map(k);
        let square = wave.iter().map(|v| v * v).sum::<f64>();
        let mut kernel = -4. * PI * G / (8. * square) * (-square * (1.5 * H).powi(2)).exp();
        for v in wave {
            let q = 0.5 * H * v;
            if q != 0. {
                kernel *= (q / q.sin()).powi(4);
            }
        }
        let phase = |i: usize| rows[i][0][index[0]] * rows[i][1][index[1]] * rows[i][2][index[2]];
        let rho: Complex64 = mass
            .iter()
            .enumerate()
            .map(|(i, m)| phase(i).conj() * m)
            .sum();
        full += 0.5 * kernel * rho.norm_sqr();
        for (i, row) in truth.iter_mut().enumerate() {
            let phi = kernel * rho * phase(i);
            for d in 0..3 {
                if index[d] != N / 2 {
                    row[d] += wave[d] * phi.im;
                }
            }
            row[3] += phi.re;
            if i >= MASS.len() {
                let own = kernel * mass[i] * phase(i).norm_sqr();
                row[3] -= own;
                diagonal += 0.5 * mass[i] * own;
            }
        }
    }
    check(e.deposited, full);
    check(e.particle_diagonal, diagonal);
    let force = f.gas.iter().chain(&f.particles);
    let potential = e.gas_potential.iter().chain(&e.particle_potential);
    let mut balance = [0.; 3];
    for (((a, value), m), target) in force.zip(potential).zip(&mass).zip(truth) {
        for d in 0..3 {
            check(a[d], target[d]);
            balance[d] += m * a[d];
        }
        check(*value, target[3]);
    }
    for net in balance {
        check(net, 0.);
    }
    let layout = LocalLayout(NonZeroUsize::MIN);
    assert_eq!(
        map.distributed_forces(&layout, &g, &MASS, &p, G).unwrap().0,
        f
    );
}

#[test]
fn particle_component_recovers_the_existing_split() {
    let g = geometry(2, 0.08, [0.12, 0.3, 0.45]);
    let p = points();
    let direct = ParticleMesh::gaussian_split(N, 2., 0.01).unwrap();
    let tree = ParticleMesh::gaussian_split(N, 2., 0.01)
        .unwrap()
        .with_octree(0., Multipole::Quadrupole)
        .unwrap();
    let map = tree.treepm_volume_long(&g, BUDGET).unwrap();
    let v = map.interactions(&g, &MASS, &p, G).unwrap();
    assert_eq!(v.from_particles.particles, tree.tree_long(&p, G).unwrap());
    assert_eq!(v.particle_pairs, tree.mesh_energy(&p, G).unwrap().pairs());
    let e = map.energy(&g, &MASS, &p, G).unwrap();
    check(
        v.gas_self + v.gas_particle + v.particle_pairs,
        e.deposited - e.particle_diagonal,
    );
    let short = tree.tree_short(&p, G).unwrap();
    assert!(short.energy.abs() > 0.01);
    let total = direct.forces(&p, G).unwrap();
    for ((long, local), a) in v
        .from_particles
        .particles
        .iter()
        .zip(short.acceleration)
        .zip(total)
    {
        for d in 0..3 {
            check(long[d] + local[d], a[d]);
        }
    }
}

#[test]
fn split_cannot_change_mid_block() {
    let g = geometry(2, 0., [0.; 3]);
    let p = points();
    let pm = ParticleMesh::gaussian_split(N, 2., 0.01).unwrap();
    let base = ParticleMesh::new(N, 2.).unwrap();
    let tsc = ParticleMesh::gaussian_split_tsc(N, 2., 0.01).unwrap();
    let other = ParticleMesh::gaussian_split(N, 2., 0.02).unwrap();
    let bad_box = ParticleMesh::gaussian_split(N, 1., 0.01).unwrap();
    for wrong in [&base, &tsc, &bad_box] {
        assert!(wrong.treepm_volume_long(&g, BUDGET).is_err());
    }
    assert!(pm.volume_cic(&g, BUDGET).is_err());
    assert!(pm.treepm_volume_long(&g, 0).is_err());
    let make = || pm.treepm_volume_long(&g, BUDGET).unwrap();
    assert!(make().with_band(3, CicWindow::Raw).is_err());
    assert!(make().with_interlaced_band(3).is_err());
    let map = make();
    assert!(map.is_treepm_long() && map.band().is_none());
    let plain = base.volume_cic(&g, BUDGET).unwrap();
    let changed = other.treepm_volume_long(&g, BUDGET).unwrap();
    let bins = VolumeKickBins::new(&g, &[0; 8], &p, &[0, 1, 2]).unwrap();
    let layout = LocalLayout(NonZeroUsize::MIN);
    let mut clean = bins.held_kicks();
    let mut trial = bins.slab_kicks(&layout);
    for tick in 0..=bins.intervals() {
        if tick == 1 {
            let old = trial.retained_rows();
            for wrong in [&plain, &changed] {
                assert!(trial.evaluate(wrong, &g, &MASS, &p, G, tick).is_err());
                assert_eq!(old, trial.retained_rows());
            }
        }
        let want = clean.evaluate(&map, &g, &MASS, &p, G, tick).unwrap();
        assert_eq!(trial.evaluate(&map, &g, &MASS, &p, G, tick).unwrap(), want);
    }
}
