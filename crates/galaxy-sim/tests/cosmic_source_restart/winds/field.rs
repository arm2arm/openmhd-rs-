//! The same dense control as the source restart tests, with a damped field.
use super::*;
use galaxy_sim::cosmic::{Background, StellarField};

const MODEL: StellarField = StellarField {
    seed: 1e-12,
    clock: CLOCK,
};

fn reload(path: &Path, model: StellarField) -> Result<Universe, CosmicError> {
    Universe::from_divided_magnetic_checkpoint(
        path,
        background(),
        ACCURACY,
        config(1e8),
        Some(HOLE),
        model,
        Background::zero(),
    )
}

fn magnetize(rank: usize, n: usize) -> Universe {
    let mut run = initialize(rank, n);
    run.enable_divided_stellar_field(MODEL).unwrap();
    run
}

fn mass(runs: &[Universe]) -> f64 {
    runs.iter()
        .map(|u| {
            u.gas.own().map(|i| u.gas.cells[i].mass).sum::<f64>()
                + u.dark.iter().map(|p| p.mass).sum::<f64>()
                + u.stars().iter().map(|p| p.mass).sum::<f64>()
        })
        .sum::<f64>()
        + runs[0].black_hole().map_or(0., |p| p.mass)
}

fn fields(runs: &[Universe]) -> Vec<([f64; 3], f64)> {
    let mut result = Vec::new();
    let reference = runs[0].carried().unwrap();
    for u in runs {
        let b = u.carried().unwrap();
        let heat = b.heat.as_ref().unwrap();
        let first = reference.heat.as_ref().unwrap();
        assert_eq!(
            (
                b.mean, b.work, b.linear, b.grown, b.growth, heat.given, heat.taken
            ),
            (
                reference.mean,
                reference.work,
                reference.linear,
                reference.grown,
                reference.growth,
                first.given,
                first.taken
            )
        );
        assert!(b.mean[2] > 0. && b.mean[2].is_finite());
        for (i, &id) in u.gas.own().zip(u.field_ids().unwrap()) {
            assert_eq!(id as usize, result.len());
            let p = u.gas.primitive(i);
            assert!(
                p.density.is_finite()
                    && p.density > 0.
                    && p.pressure.is_finite()
                    && p.pressure > 0.
            );
            assert!(b.potential[i].iter().all(|v| v.is_finite()));
            assert!(heat.energy[i].is_finite() && heat.energy[i] >= 0.);
            result.push((b.potential[i], heat.energy[i]));
        }
    }
    assert_eq!(result.len(), 64);
    result
}

#[test]
fn live_field_winds_and_sink_restart_on_new_owners() {
    let dir = Scratch::new("field-live");
    let path = dir.0.join("seed");
    let final_path = dir.0.join("final");
    let seed = local::run(2, |r| {
        let mut u = magnetize(r, 2);
        u.step_particle_blocks(HOLE.seed_a, 1., 8).unwrap();
        u.write_divided_checkpoint_with_clock(&path, CLOCK).unwrap();
        u
    });
    let s = seed[0].sources().unwrap();
    assert!(s.star_count() > 0 && s.wind_budget().unwrap().launched.events > 0);
    assert_eq!(&fs::read(&path).unwrap()[..8], b"C3part04");
    let recovered = local::run(3, |_| reload(&path, MODEL).unwrap());
    check(&seed, &recovered);
    assert_eq!(fields(&seed), fields(&recovered));
    let end = local::run(3, |_| {
        let mut u = reload(&path, MODEL).unwrap();
        u.step_particle_blocks(END, 1., 8).unwrap();
        u.write_divided_checkpoint_with_clock(&final_path, CLOCK)
            .unwrap();
        u
    });
    let direct = local::run(1, |r| {
        let mut u = magnetize(r, 1);
        u.step_particle_blocks(HOLE.seed_a, 1., 8).unwrap();
        u.step_particle_blocks(END, 1., 8).unwrap();
        u
    });
    check(&direct, &end);
    assert_eq!(fields(&direct), fields(&end));
    assert!(end[0].k08().unwrap().total.heat > 0.);
    let opening = local::run(1, |r| magnetize(r, 1));
    assert!((mass(&end) / mass(&opening) - 1.).abs() <= 1e-10);
    // Canonicalize both continuations to three writers, including every
    // magnetic ledger and every particle, then compare the complete files.
    let other = dir.0.join("direct");
    local::run(1, |_| {
        direct[0]
            .write_divided_checkpoint_with_clock(&other, CLOCK)
            .unwrap()
    });
    let rewritten = dir.0.join("rewritten");
    local::run(3, |_| {
        reload(&other, MODEL)
            .unwrap()
            .write_divided_checkpoint_with_clock(&rewritten, CLOCK)
            .unwrap()
    });
    assert_eq!(fs::read(final_path).unwrap(), fs::read(rewritten).unwrap());
}

#[test]
fn seed_clock_and_page_corruption_are_rejected() {
    let dir = Scratch::new("field-guard");
    let path = dir.0.join("seed");
    local::run(2, |r| {
        let mut u = initialize(r, 2);
        let mut model = MODEL;
        if r == 1 {
            model.seed *= 2.;
        }
        assert!(u.enable_divided_stellar_field(model).is_err());
        assert!(u.carried().is_none());
        u.enable_divided_stellar_field(MODEL).unwrap();
        assert!(u.write_divided_field(&path, MODEL.seed).is_err());
        assert!(
            u.write_divided_checkpoint_with_clock(&path, GravityClock::Shared)
                .is_err()
        );
        u.write_divided_checkpoint_with_clock(&path, CLOCK).unwrap();
        assert!(restore(&path, config(1e8), CLOCK).is_err());
        assert!(reload(&path, StellarField { seed: 0., ..MODEL }).is_err());
        assert!(
            reload(
                &path,
                StellarField {
                    clock: GravityClock::Dark(1., 8),
                    ..MODEL
                }
            )
            .is_err()
        );
        assert!(reload(&path, model).is_err());
    });
    let mut bytes = fs::read(&path).unwrap();
    let i = bytes.len() - 48;
    bytes[i] ^= 1;
    fs::write(&path, bytes).unwrap();
    local::run(3, |_| assert!(reload(&path, MODEL).is_err()));
}

#[test]
fn late_source_rejection_preserves_the_field_and_all_ledgers() {
    let dir = Scratch::new("field-rejected");
    let (a, b) = (dir.0.join("a"), dir.0.join("b"));
    local::run(2, |r| {
        let mut u = magnetize(r, 2);
        if r == 1 {
            let i = u.gas.own().last().unwrap();
            let q = &mut u.gas.cells[i];
            q.tracers[0] = 0.03 * q.mass;
        }
        u.write_divided_checkpoint_with_clock(&a, CLOCK).unwrap();
        let next = START + 1e-7;
        assert!(u.step(next).is_err());
        assert!(u.step_dark_blocks(next, 1., 8).is_err());
        let err = u.step_particle_blocks(next, 1., 8).unwrap_err();
        if r == 1 {
            assert!(matches!(err, CosmicError::Source { cell: 63, .. }), "{err}");
        }
        u.write_divided_checkpoint_with_clock(&b, CLOCK).unwrap();
    });
    assert_eq!(fs::read(a).unwrap(), fs::read(b).unwrap());
}

#[test]
fn all_clocks_apply_sources_and_bend_the_seed() {
    for clock in [GravityClock::Shared, GravityClock::Dark(1., 8), CLOCK] {
        let end = local::run(2, |r| {
            let mut u = initial(r, 2, None);
            // A transverse shear along the seed. Preserve internal energy.
            for i in u.gas.own() {
                let v = if u.gas.name(i) / 16 < 2 { 0.01 } else { -0.01 };
                let q = &mut u.gas.cells[i];
                q.energy += v * (q.momentum[0] + 0.5 * q.mass * v);
                q.momentum[0] += v * q.mass;
            }
            u.gas.refresh();
            u.enable_divided_stellar_field(StellarField { clock, ..MODEL })
                .unwrap();
            match clock {
                GravityClock::Shared => u.step(HOLE.seed_a).unwrap(),
                GravityClock::Dark(e, d) => {
                    u.step_dark_blocks(HOLE.seed_a, e, d).unwrap();
                }
                GravityClock::Particles(e, d) => {
                    u.step_particle_blocks(HOLE.seed_a, e, d).unwrap();
                }
            }
            u
        });
        assert!(end[0].sources().unwrap().star_count() > 0);
        assert!(fields(&end).iter().any(|(a, _)| *a != [0.; 3]));
    }
}
