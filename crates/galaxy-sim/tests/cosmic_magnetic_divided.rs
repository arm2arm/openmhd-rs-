//! Reference and collective controls for the fixed-catalogue magnetic gas.
use cosmology::{BlockStepReport, FlatLambdaCdm};
use galaxy_sim::{
    cosmic::{Accuracy, CosmicError, Dark, GAMMA, GravityClock, Universe},
    gas::{Gas, Motion, Primitive, TRACERS, bounds, conserved},
    magnetic::carried::Carried,
    vector::Vec3,
    voronoi::Domain,
};
use mhd_parallel::peers::{current, profile, range};
use std::f64::consts::TAU;

const BOX: Domain = Domain::cube(1.0, true);
const FIRST: f64 = 0.2;
const END: f64 = 0.2002;
const SIDE: usize = 16;

fn point(i: usize, side: usize, offset: f64) -> Vec3 {
    [i % side, i / side % side, i / (side * side)].map(|j| (j as f64 + offset) / side as f64)
}

fn initial(side: usize) -> Universe {
    initial_state(side, false)
}

fn initial_state(side: usize, pair: bool) -> Universe {
    let count = side.pow(3);
    let peers = current();
    let (rank, size) = peers.as_ref().map_or((0, 1), |p| (p.rank(), p.size()));
    let cuts = bounds(count, size);
    let own = cuts[rank]..cuts[rank + 1];
    let volume = 1.0 / count as f64;
    let sites: Vec<_> = own.clone().map(|i| point(i, side, 0.25)).collect();
    let contents = sites
        .iter()
        .map(|&[x, y, z]| {
            conserved(
                &Primitive {
                    density: 0.16,
                    pressure: 0.02,
                    velocity: [
                        0.02 * (TAU * y).sin(),
                        0.012 * (TAU * z).cos(),
                        0.01 * (TAU * x).sin(),
                    ],
                    tracers: [0.; TRACERS],
                },
                volume,
                GAMMA,
            )
        })
        .collect();
    let gas = if peers.is_some() {
        Gas::divided(
            BOX,
            GAMMA,
            Motion::Angled,
            count,
            (sites, contents),
            &vec![volume; own.len()],
        )
        .unwrap()
    } else {
        Gas::restore(BOX, GAMMA, Motion::Angled, sites, contents).unwrap()
    };
    let dark = range(rank, size, count)
        .map(|i| Dark {
            mass: 0.84 * volume,
            position: {
                let mut x = point(i, side, 0.75);
                // Across the cut of the two dark owners. The force and
                // initial acceleration must see the displaced pair.
                if pair && i == count / 2 - side * side {
                    x[2] += 0.4 / side as f64;
                } else if pair && i == count / 2 {
                    x[2] -= 0.4 / side as f64;
                }
                x
            },
            velocity: [0.; 3],
        })
        .collect();
    let background = FlatLambdaCdm::new(1., 1., 3. / (4. * TAU)).unwrap();
    let accuracy = Accuracy {
        mesh: 32,
        softening: 0.04 / side as f64,
        opening: 0.3,
        longest: 0.02,
        fall: 0.01,
        courant: 0.3,
        gas_steps: 4,
        cool: 0.,
    };
    if peers.is_some() {
        Universe::divided(background, accuracy, FIRST, gas, dark, count).unwrap()
    } else {
        Universe::new(background, accuracy, FIRST, gas, dark).unwrap()
    }
}

fn seed(gas: &Gas, amplitude: f64) -> Carried {
    Carried::new(gas, |[x, y, z]| {
        [
            amplitude * (TAU * z).cos(),
            amplitude * (TAU * x).sin(),
            amplitude * (TAU * y).cos(),
        ]
    })
    .with_mean(gas, [0., 0., amplitude])
    .unwrap()
    .damped(gas)
    .unwrap()
}

fn attach(run: &mut Universe, amplitude: f64) {
    let field = seed(&run.gas, amplitude);
    if run.gas.part().is_some() {
        run.carry_divided(field).unwrap();
    } else {
        run.carry(field).unwrap();
    }
}

#[derive(Debug, PartialEq)]
struct Sample {
    cells: Vec<Vec<f64>>,
    dark: Vec<Vec<f64>>,
    totals: Vec<f64>,
    ids: Vec<u32>,
}

fn sample(run: &Universe) -> Sample {
    let g = &run.gas;
    let f = run.carried().unwrap();
    let h = f.heat.as_ref().unwrap();
    let (b, failed) = f.field(g);
    let (m, samples) = f.summary_with_field(g, [0.; 3]);
    assert_eq!(samples, b);
    assert_eq!(m.failed, failed);
    let e = run.energy();
    let balance = e.thermal + e.owed + e.kinetic + m.energy - f.grown + run.released_now().unwrap();
    let mut totals = vec![
        run.a,
        run.steps as f64,
        run.repeated as f64,
        e.thermal,
        e.kinetic,
        e.owed,
        e.potential,
        m.energy,
        m.magnitude,
        m.toroidal,
        m.peak,
        m.ratio,
        m.strong,
        m.cells as f64,
        m.failed as f64,
        failed as f64,
        f.linear as f64,
        f.grown,
        f.growth,
        f.work,
        h.given,
        h.taken,
        balance,
    ];
    if m.magnitude > 0. {
        totals.extend(m.divergence);
    } else {
        assert!(m.divergence.iter().all(|x| x.is_nan()));
        assert!(b.iter().all(|&row| row == [0.; 3]));
    }
    totals.extend(f.mean);
    let cells = g
        .own()
        .map(|i| {
            let q = g.cells[i];
            let mut row = vec![
                q.mass,
                q.thermal(),
                q.energy,
                h.energy[i],
                g.mesh.shapes[i].volume,
            ];
            row.extend(g.sites[i]);
            row.extend(q.momentum);
            row.extend(q.tracers);
            row.extend(f.potential[i]);
            row.extend(b[i]);
            row
        })
        .collect();
    let dark = run
        .dark
        .iter()
        .map(|p| {
            let mut row = vec![p.mass];
            row.extend(p.position);
            row.extend(p.velocity);
            row
        })
        .collect();
    Sample {
        cells,
        dark,
        totals,
        ids: run.field_ids().unwrap_or_default().to_vec(),
    }
}

fn trajectory(side: usize, amplitude: f64) -> Vec<Sample> {
    let mut run = initial(side);
    attach(&mut run, amplitude);
    let mut states = vec![sample(&run)];
    for end in [0.2001, END] {
        let step = || run.step(end);
        if let Some(peers) = current() {
            let rank = peers.rank();
            let (done, report) = profile::measure(peers, step);
            done.unwrap();
            let p = report.total;
            println!(
                "FIELD step={} rank={} owned={} held={} seconds={} sent={} received={} reduced={}",
                run.steps,
                rank,
                run.gas.own().len(),
                run.carried().unwrap().potential.len(),
                p.elapsed.as_secs_f64(),
                p.sent,
                p.received,
                p.reduced
            );
        } else {
            run.step(end).unwrap();
        }
        states.push(sample(&run));
        if end < END {
            run.sort().unwrap();
            states.push(sample(&run));
        }
    }
    states
}

#[cfg(test)]
fn verify(side: usize, size: usize, amplitude: f64) {
    let reference = trajectory(side, amplitude);
    let parts = mhd_parallel::peers::local::run(size, |_| trajectory(side, amplitude));
    check_states(side, amplitude, &reference, &parts);
}

fn check_states(side: usize, amplitude: f64, reference: &[Sample], parts: &[Vec<Sample>]) {
    let size = parts.len();
    let n = side.pow(3);
    let cuts = bounds(n, size);
    for (time, expected) in reference.iter().enumerate() {
        let mut worst = 0_f64;
        let mut check = |a: &[f64], b: &[f64]| {
            assert_eq!(a.len(), b.len());
            for (&a, &b) in a.iter().zip(b) {
                assert!(a.is_finite() && b.is_finite());
                let error = (a - b).abs() / b.abs().max(1.);
                worst = worst.max(error);
                assert!(
                    error <= 1e-11 && (time != 0 || a == b),
                    "time {time}: {a} versus {b}"
                );
            }
        };
        let mut labels = Vec::new();
        let mut crossed = 0;
        for (r, states) in parts.iter().enumerate() {
            let got = &states[time];
            check(&got.totals, &expected.totals);
            let own = cuts[r]..cuts[r + 1];
            assert_eq!(got.cells.len(), own.len());
            assert_eq!(got.ids.len(), own.len());
            for ((row, &id), cell) in got.cells.iter().zip(&got.ids).zip(own.clone()) {
                assert!(row[0] > 0. && row[1] > 0.);
                check(row, &expected.cells[cell]);
                let original = point(id as usize, side, 0.25);
                for k in 0..3 {
                    assert!((row[5 + k] - original[k]).abs() < 0.1 / side as f64);
                }
                crossed += usize::from(!own.contains(&(id as usize)));
                labels.push(id);
            }
            let dark = range(r, size, n);
            assert_eq!(got.dark.len(), dark.len());
            for (row, cell) in got.dark.iter().zip(dark) {
                check(row, &expected.dark[cell]);
            }
        }
        labels.sort_unstable();
        assert!(labels.into_iter().eq(0..n as u32));
        if size > 1 && n >= 4096 && time >= 2 {
            assert!(crossed > 0);
        }
        println!(
            "PARITY side={side} ranks={size} amplitude={amplitude} sample={time} crossed={crossed} worst={worst:.17e}"
        );
    }
}

#[test]
fn one_owner() {
    verify(SIDE, 1, 1e-3)
}
#[test]
fn two_owners() {
    verify(SIDE, 2, 1e-3)
}
#[test]
fn uneven_owners() {
    verify(SIDE, 3, 1e-3)
}
#[test]
fn zero_one() {
    verify(SIDE, 1, 0.)
}
#[test]
fn zero_two() {
    verify(SIDE, 2, 0.)
}
#[test]
fn zero_three() {
    verify(SIDE, 3, 0.)
}
#[test]
fn empty_owner() {
    verify(8, 3, 1e-3)
}

const ETA: f64 = 1e-7;
const DEPTH: u8 = 8;

fn magnetic_blocks(side: usize) -> (Vec<Sample>, Vec<BlockStepReport>) {
    let mut run = initial_state(side, true);
    let field = seed(&run.gas, 1e-3);
    if run.gas.part().is_some() {
        run.carry_divided_with_clock(field, GravityClock::Dark(ETA, DEPTH))
            .unwrap();
    } else {
        run.carry(field).unwrap();
    }
    let mut states = vec![sample(&run)];
    let mut reports = Vec::new();
    for end in [0.2001, END] {
        let report = run.step_dark_blocks(end, ETA, DEPTH).unwrap();
        assert_eq!(run.a, end);
        reports.push(report);
        states.push(sample(&run));
        if end < END {
            run.sort().unwrap();
            states.push(sample(&run));
        }
    }
    (states, reports)
}

fn check_blocks(side: usize, size: usize) {
    let (reference, expected) = magnetic_blocks(side);
    let parts = mhd_parallel::peers::local::run(size, |_| magnetic_blocks(side));
    for report in &expected {
        let counts = &report.particles_per_bin;
        assert_eq!(counts.iter().sum::<usize>(), side.pow(3));
        assert!(counts.iter().filter(|&&n| n > 0).count() >= 2);
        assert!(report.pair_kicks_per_bin.iter().skip(1).any(|&n| n > 0));
        assert!(report.finest_intervals > 1);
    }
    let samples: Vec<_> = parts
        .into_iter()
        .map(|(states, reports)| {
            assert_eq!(reports, expected);
            states
        })
        .collect();
    println!("CLOCK side={side} ranks={size} reports={expected:?}");
    check_states(side, 1e-3, &reference, &samples);
}

#[test]
fn blocks_one_owner() {
    check_blocks(SIDE, 1);
}

#[test]
fn blocks_two_owners() {
    check_blocks(SIDE, 2);
}

#[test]
fn blocks_uneven_owners() {
    check_blocks(SIDE, 3);
}

#[test]
fn blocks_empty_owner() {
    check_blocks(8, 3);
}

#[test]
fn bin_zero_matches_shared_field() {
    mhd_parallel::peers::local::run(3, |_| {
        let mut shared = initial_state(SIDE, true);
        let mut blocks = shared.clone();
        let field = seed(&shared.gas, 1e-3);
        shared.carry_divided(field.clone()).unwrap();
        blocks
            .carry_divided_with_clock(field, GravityClock::Dark(1., 0))
            .unwrap();
        shared.step(END).unwrap();
        let report = blocks.step_dark_blocks(END, 1., 0).unwrap();
        assert_eq!(report.particles_per_bin, [SIDE.pow(3)]);
        assert_eq!(report.finest_intervals, 1);
        assert_eq!(sample(&shared), sample(&blocks));
        assert_eq!(shared.pull(), blocks.pull());
    });
}

#[test]
fn reject_clock_changes_and_failed_trials_collectively() {
    mhd_parallel::peers::local::run(3, |rank| {
        let start = initial_state(SIDE, true);
        let mut run = start.clone();
        let field = seed(&run.gas, 1e-3);
        let wrong = if rank == 1 { 2. * ETA } else { ETA };
        for clock in [
            GravityClock::Dark(wrong, DEPTH),
            GravityClock::Dark(0., DEPTH),
            GravityClock::Dark(ETA, 17),
            GravityClock::Particles(ETA, DEPTH),
        ] {
            assert!(run.carry_divided_with_clock(field.clone(), clock).is_err());
            assert!(run.carried().is_none() && run.field_ids().is_none());
        }
        run.carry_divided_with_clock(field.clone(), GravityClock::Dark(ETA, DEPTH))
            .unwrap();
        let before = sample(&run);
        assert!(run.step(END).is_err());
        assert!(run.step_dark_blocks(END, wrong, DEPTH).is_err());
        assert!(run.step_dark_blocks(END, ETA, DEPTH - 1).is_err());
        assert!(run.step_dark_blocks(END, ETA * 2., DEPTH).is_err());
        assert!(run.step_dark_blocks(1.1, ETA, DEPTH).is_err());
        run.heaviest = 0.1;
        assert!(run.step_dark_blocks(END, ETA, DEPTH).is_err());
        run.heaviest = 0.;
        assert_eq!(sample(&run), before);
        run.step_dark_blocks(END, ETA, DEPTH).unwrap();

        let mut shallow = start.clone();
        shallow
            .carry_divided_with_clock(field, GravityClock::Dark(ETA, 0))
            .unwrap();
        let before = sample(&shallow);
        let error = shallow.step_dark_blocks(END, ETA, 0).unwrap_err();
        assert!(error.to_string().contains("requires a finer bin"));
        assert_eq!(sample(&shallow), before);

        let mut strong = start;
        let field = seed(&strong.gas, 1.);
        strong
            .carry_divided_with_clock(field, GravityClock::Dark(ETA, DEPTH))
            .unwrap();
        let before = sample(&strong);
        let error = strong.step_dark_blocks(END, ETA, DEPTH).unwrap_err();
        assert!(matches!(error, CosmicError::Field(_)), "{error}");
        assert_eq!(before, sample(&strong));
        assert_eq!(strong.pull(), shallow.pull());
    });
}

#[test]
fn reject_and_retry() {
    mhd_parallel::peers::local::run(3, |rank| {
        let mut run = initial(SIDE);
        let mut stale = seed(&run.gas, 1e-3);
        if rank == 0 {
            let ghost = run.gas.own().end;
            stale.potential[ghost][0] += 1.;
        }
        assert!(run.carry_divided(stale).is_err());
        let mut different = seed(&run.gas, 1e-3);
        if rank == 1 {
            different.mean[0] = 1.;
        }
        assert!(run.carry_divided(different).is_err());
        let mut ids: Vec<_> = run.gas.own().map(|i| run.gas.name(i) as u32).collect();
        if rank == 2 {
            ids[0] = 0;
        }
        let f = seed(&run.gas, 1e-3);
        assert!(run.restore_divided_field(f, ids).is_err());
        let f = seed(&run.gas, 1e-3);
        assert!(run.carry(f).is_err());
        attach(&mut run, 1.);
        let before = sample(&run);
        assert!(run.step_dark_blocks(END, 0.1, 2).is_err());
        run.heaviest = 0.1;
        assert!(run.step(END).is_err());
        run.heaviest = 0.;
        let error = run.step(END).unwrap_err();
        assert!(matches!(error, galaxy_sim::cosmic::CosmicError::Field(_)));
        assert_eq!(before, sample(&run));
    });
}
