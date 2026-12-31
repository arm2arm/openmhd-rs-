//! Shared limit, collective recovery and a change of rank count for the joint clock.
use super::*;
use galaxy_sim::cosmic::GravityClock;

const JOINT: GravityClock = GravityClock::Particles(1., 0);
const DARK: GravityClock = GravityClock::Dark(1., 0);
const END: f64 = 0.010101;

fn one_bin(run: &mut Universe, end: f64) {
    let n = run.sources().unwrap().star_count();
    let sink = run.black_hole().is_some();
    let report = run.step_particle_blocks(end, 1., 0).unwrap();
    assert_eq!(run.a, end);
    assert_eq!(report.dark_per_bin, [64]);
    assert_eq!(report.stars_per_bin, [n]);
    assert_eq!(report.hole_bin, sink.then_some(0));
    assert_eq!(
        report.gravity.particles_per_bin,
        [64 + n + usize::from(sink)]
    );
    assert_eq!(report.gravity.finest_intervals, 1);
}

#[test]
fn shared_limit_includes_only_opening_particles() {
    for bh in [None, Some(HOLE)] {
        let direct = local::run(3, |rank| {
            let mut u = initial(rank, 3, bh);
            u.step(HOLE.seed_a).unwrap();
            u.step(END).unwrap();
            u
        });
        let joint = local::run(3, |rank| {
            let mut u = initial(rank, 3, bh);
            one_bin(&mut u, HOLE.seed_a);
            assert!(u.sources().unwrap().star_count() > 0);
            one_bin(&mut u, END);
            u
        });
        assert!(joint.iter().any(|u| u.gas.own().is_empty()));
        same(&direct, &joint);
        if bh.is_some() {
            let total = joint[0].k08().unwrap().total;
            assert!(total.accreted > 0. && total.heat > 0.);
        }
    }
}

#[test]
fn reject_clock_disagreement_and_exhaustion_then_retry() {
    let run = |failures| {
        local::run(3, |rank| {
            let mut u = initial(rank, 3, Some(HOLE));
            one_bin(&mut u, HOLE.seed_a);
            if failures {
                let snapshot = |v: &Universe| {
                    (
                        v.pull().to_vec(),
                        v.stars().to_vec(),
                        v.dark.clone(),
                        v.gas.cells.clone(),
                        v.gas.sites.clone(),
                        v.k08().cloned(),
                        (v.steps, v.repeated, v.a, v.released),
                        v.sources().unwrap().total,
                        v.sources().unwrap().last,
                        v.sources().unwrap().expected_by_cell.clone(),
                    )
                };
                let before = snapshot(&u);
                for attempt in 0..3 {
                    let rejected = match (attempt, rank) {
                        (0, 1) => u.step_dark_blocks(END, 1., 0).is_err(),
                        (1, 1) => u.step(END).is_err(),
                        (2, _) => u.step_particle_blocks(END, 1e-40, 0).is_err(),
                        _ => u.step_particle_blocks(END, 1., 0).is_err(),
                    };
                    assert!(rejected);
                    assert_eq!(snapshot(&u), before);
                }
            }
            one_bin(&mut u, END);
            u
        })
    };
    same(&run(false), &run(true));
}

#[test]
fn joint_checkpoint_rejects_dark_clock_and_changes_owners() {
    let dir = Scratch::new("particles");
    let path = dir.0.join("live");
    let restore = |clock| {
        Universe::from_divided_checkpoint_with_clock(
            &path,
            background(),
            ACCURACY,
            STARS,
            Some(HOLE),
            clock,
        )
    };
    let direct = local::run(3, |rank| {
        let mut u = initial(rank, 3, Some(HOLE));
        one_bin(&mut u, HOLE.seed_a);
        u.write_divided_checkpoint_with_clock(&path, DARK).unwrap();
        assert!(restore(JOINT).is_err());
        u.write_divided_checkpoint_with_clock(&path, JOINT).unwrap();
        assert!(
            u.write_divided_checkpoint_with_clock(&path, if rank == 1 { DARK } else { JOINT })
                .is_err()
        );
        one_bin(&mut u, END);
        u
    });
    assert_eq!(&fs::read(&path).unwrap()[..8], b"C3part02");
    let from_disk = local::run(2, |rank| {
        assert!(restore(DARK).is_err());
        assert!(restore(if rank == 1 { DARK } else { JOINT }).is_err());
        let mut u = restore(JOINT).unwrap();
        one_bin(&mut u, END);
        u.write_divided_checkpoint_with_clock(&path, JOINT).unwrap();
        u
    });
    same(&direct, &from_disk);
    same(&direct, &local::run(1, |_| restore(JOINT).unwrap()));
}
