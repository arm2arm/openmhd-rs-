//! Compare with the unsplit team, including every ordered scalar product
//! used by the recurrence, restarts and full-precision residual checks.
use super::*;
use std::cell::RefCell;

thread_local! {
    static HISTORY: RefCell<Option<Vec<u64>>> = const { RefCell::new(None) };
}

pub(super) fn observe(values: &[f64]) {
    HISTORY.with_borrow_mut(|record| {
        if let Some(bits) = record {
            bits.push(values.len() as u64);
            bits.extend(values.iter().map(|x| x.to_bits()));
        }
    });
}

fn trace<T>(work: impl FnOnce() -> T) -> (T, Vec<u64>) {
    HISTORY.set(Some(Vec::new()));
    (work(), HISTORY.take().unwrap())
}

const METHOD: InductionCorrection3 = InductionCorrection3::MeshScaledResidualLattice;
const COUNT: usize = 64;

#[derive(Clone, Copy)]
enum Stencil {
    Local,
    Mixed,
    Across,
}

/// Four planes. Rows in one plane share a column. Moving just the odd
/// rows across a cut would reorder that sum in a naive split transpose.
fn fixture(stencil: Stencil) -> ScreenedCurl {
    let volumes: Vec<_> = (0..COUNT).map(|i| 1. + 0.01 * i as f64).collect();
    let row = |i: usize| -> Row<Vec3> {
        let start = i / 16 * 16;
        let shift = match stencil {
            Stencil::Local => 0,
            Stencil::Mixed => 16 * (i % 2),
            Stencil::Across => 32,
        };
        [
            (i, [1., 0.25, -0.5]),
            (start, [-0.17, 0.1, 0.4]),
            ((start + (i + 1) % 16 + shift) % COUNT, [0.25, 1., 0.75]),
        ]
        .into_iter()
        .collect()
    };
    let mut screen = if let Some(p) = peers::current().filter(|p| p.size() > 1) {
        let own = own_cells(COUNT, METHOD, p.rank(), p.size()).unwrap();
        let rows = own.clone().map(row).collect();
        ScreenedCurl::divide(&*p, &volumes, own, Some(rows), METHOD, [1.; 3])
            .unwrap()
            .unwrap()
    } else {
        ScreenedCurl::from_rows(volumes, (0..COUNT).map(row).collect(), METHOD, [1.; 3]).unwrap()
    };
    screen.require_true_residual = true;
    screen
}

fn build(screen: &ScreenedCurl, schedule: Schedule) -> Team<'_> {
    Team::with_schedule(screen, schedule).unwrap()
}

fn bits(x: &[Vec3]) -> Vec<u64> {
    x.iter().flatten().map(|v| v.to_bits()).collect()
}

#[test]
fn subscriptions_and_products_follow_the_current_stencil_and_cut() {
    for size in [1, 2, 3, 5] {
        peers::local::run(size, |rank| {
            let own = own_cells(COUNT, METHOD, rank, size).unwrap();
            let x = lattice::tests::values(COUNT);
            for stencil in [
                Stencil::Local,
                Stencil::Mixed,
                Stencil::Across,
                Stencil::Local,
            ] {
                let screen = fixture(stencil);
                let reference = build(&screen, Schedule::Reference);
                for mode in [Schedule::Split, Schedule::Overlap, Schedule::Owned] {
                    let team = build(&screen, mode);
                    let share = &team.share;
                    let mut remote = one_pass::columns(&screen.rows[own.clone()]);
                    remote.retain(|&j| !own.contains(&(j as usize)));
                    assert_eq!(share.imports.concat(), remote);
                    if mode == Schedule::Owned {
                        let needed = own.len() + remote.len();
                        assert_eq!(share.workspace.lock().unwrap().x.len(), needed);
                        assert_eq!(
                            share
                                .light
                                .as_ref()
                                .unwrap()
                                .workspace
                                .lock()
                                .unwrap()
                                .x
                                .len(),
                            needed
                        );
                    } else {
                        let dependent: usize = share.plans.iter().map(|p| p.boundary.len()).sum();
                        let independent: usize = share.plans.iter().map(|p| p.interior.len()).sum();
                        assert_eq!(independent + dependent, own.len());
                        if matches!(stencil, Stencil::Local) {
                            assert_eq!(dependent, 0);
                        }
                        if matches!(stencil, Stencil::Across) && size == 2 {
                            assert_eq!(independent, 0);
                        }
                    }
                    for factor in [1., -0.375] {
                        let local: Vec<_> = x[own.clone()]
                            .iter()
                            .map(|v| v.map(|a| a * factor))
                            .collect();
                        let actions = |solver: &Team<'_>| {
                            let mut y = vec![[f64::NAN; 3]; own.len()];
                            solver.apply_normal(&local, &mut [], &mut y).unwrap();
                            let normal = bits(&y);
                            assert!(solver.apply_light(&local, 8., &mut y).unwrap());
                            let single = bits(&y);
                            assert!(!solver.apply_light(&local, 0., &mut y).unwrap());
                            [
                                normal,
                                single,
                                bits(&solver.direct(&local).unwrap()),
                                bits(&solver.adjoint(&local).unwrap()),
                            ]
                        };
                        let matches = actions(&team) == actions(&reference);
                        assert!(
                            peers::agree(matches),
                            "different sparse product at size {size}"
                        );
                    }
                }
            }
        });
    }
}

fn cut(rows: Range<usize>) -> OwnedStage {
    OwnedStage {
        rows,
        generation: 1 << 60,
        step: 7,
        trial: 2,
        stage: 1,
    }
}

#[test]
fn compact_and_split_solve_histories_match_on_reuse_retry_and_restart() {
    let screen = fixture(Stencil::Mixed);
    let defect = lattice::tests::values(COUNT);
    let serial = build(&screen, Schedule::Reference);
    let mut earlier = Earlier::default();
    let mut expected = Vec::new();
    for reuse in [false, true, true] {
        let result = trace(|| {
            serial
                .parts(&defect, 0.25, reuse.then_some((&earlier, 0..COUNT)))
                .unwrap()
        });
        if reuse {
            earlier.add(Arc::new(result.0.0.clone()));
        }
        expected.push(result);
    }
    for size in [1, 2, 3, 5] {
        peers::local::run(size, |rank| {
            let own = own_cells(COUNT, METHOD, rank, size).unwrap();
            let screen = fixture(Stencil::Mixed);
            let mut earlier = Earlier::default();
            let local = &defect[own.clone()];
            for (case, ((parts, report), history)) in expected.iter().enumerate() {
                let old = (case > 0).then_some(&earlier);
                let check = |((found, actual), log): ((Parts, SolveReport), Vec<u64>)| {
                    assert_eq!(&log, history);
                    assert_eq!(actual.iterations, report.iterations);
                    assert_eq!(actual.rhs_norm.to_bits(), report.rhs_norm.to_bits());
                    assert_eq!(
                        actual.true_residual.to_bits(),
                        report.true_residual.to_bits()
                    );
                    assert!(actual.true_residual <= SOLVE_TOLERANCE);
                    assert!(peers::agree(
                        (0..2).all(|i| bits(&found[i]) == bits(&parts[i][own.clone()]))
                    ));
                    found
                };
                for mode in [Schedule::Split, Schedule::Overlap] {
                    let team = build(&screen, mode);
                    check(trace(|| {
                        team.parts(local, 0.25, old.map(|h| (h, 0..local.len())))
                            .unwrap()
                    }));
                }
                let mut stage = cut(own.clone());
                let solve = |stage| trace(|| screen.owned_parts(stage, local, 0.25, old).unwrap());
                check(solve(stage.clone()));
                stage.trial += 1;
                stage.generation += 1;
                let found = check(solve(stage));
                if case > 0 {
                    earlier.add(Arc::new(found));
                }
            }
        });
    }
}

#[test]
fn one_bad_cut_tag_or_history_rejects_collectively_before_solving() {
    peers::local::run(3, |rank| {
        let screen = fixture(Stencil::Mixed);
        for fault in 0..7 {
            let mut stage = cut(own_cells(COUNT, METHOD, rank, 3).unwrap());
            let mut defect = vec![[0.; 3]; stage.rows.len()];
            let mut old = Some(Earlier::default());
            if rank == 1 {
                match fault {
                    0 => stage.rows = 0..stage.rows.len(),
                    1 => stage.generation += 1,
                    2 => stage.trial += 1,
                    3 => old = None,
                    4 => old.as_mut().unwrap().add(Arc::new([vec![], vec![]])),
                    5 => defect[0][0] = f64::NAN,
                    _ => defect.clear(),
                }
            }
            assert!(
                screen
                    .owned_parts(stage, &defect, 1., old.as_ref())
                    .is_err()
            );
        }
    });
}

#[test]
fn retry_rebuilds_subscriptions_even_when_the_operator_is_retained() {
    peers::local::run(3, |_| {
        let screen = fixture(Stencil::Mixed);
        for mode in [Schedule::Split, Schedule::Overlap, Schedule::Owned] {
            let first = build(&screen, mode);
            let retry = build(&screen, mode);
            assert!(!Arc::ptr_eq(&first.share, &retry.share));
            assert_eq!(first.share.imports, retry.share.imports);
        }
        let first = build(&screen, Schedule::Reference);
        let retry = build(&screen, Schedule::Reference);
        assert!(Arc::ptr_eq(&first.share, &retry.share));
    });
}

#[test]
fn incomplete_nonordinal_duplicate_and_out_of_cut_subscriptions_fail() {
    let parse = |message: &[f64]| subscriptions(message, &mut [vec![], vec![]], &(4..9)).is_some();
    assert!(parse(&[2., 4., 8., 0.]));
    assert!(parse(&[0., 0.]));
    for bad in [
        &[1., 6.][..],
        &[0., 0., 1.],
        &[2., 6., 6., 0.],
        &[2., 8., 5., 0.],
        &[1., 9., 0.],
        &[1., 3., 0.],
        &[1.5, 6., 0.],
        &[1., 6.5, 0.],
        &[f64::NAN, 0.],
    ] {
        assert!(!parse(bad));
    }
}

#[test]
fn reshard_history_for_a_changed_stencil_and_force_double_directions() {
    // Simulate the compact state handed to projection after a rank-changing
    // restart. Native checkpoint I/O belongs to the integration comparison.
    let mut defect = lattice::tests::values(COUNT);
    let saved = peers::local::run(2, |rank| {
        let own = own_cells(COUNT, METHOD, rank, 2).unwrap();
        fixture(Stencil::Mixed)
            .owned_parts(
                cut(own.clone()),
                &defect[own],
                0.25,
                Some(&Earlier::default()),
            )
            .unwrap()
            .0
    });
    let full: Parts =
        std::array::from_fn(|k| saved.iter().flat_map(|p| p[k].iter().copied()).collect());
    let history = |range: Range<usize>| {
        let mut earlier = Earlier::default();
        earlier.add(Arc::new(std::array::from_fn(|k| {
            full[k][range.clone()].to_vec()
        })));
        earlier
    };
    defect.rotate_left(5);
    let old = history(0..COUNT);
    let screen = fixture(Stencil::Across);
    let serial = build(&screen, Schedule::Reference);
    let (expected, report) = serial
        .parts(&defect, 0.125, Some((&old, 0..COUNT)))
        .unwrap();
    let results = peers::local::run(3, |rank| {
        let own = own_cells(COUNT, METHOD, rank, 3).unwrap();
        let screen = fixture(Stencil::Across);
        let mut stage = cut(own.clone());
        stage.step += 1;
        stage.generation += 1;
        let old = history(own.clone());
        let local = &defect[own.clone()];
        let result = screen.owned_parts(stage, local, 0.125, Some(&old)).unwrap();
        let mut double = build(&screen, Schedule::Overlap);
        Arc::get_mut(&mut double.share).unwrap().light = None;
        let (_, fallback) = double.correction(local, 0.125).unwrap();
        (own, result, fallback)
    });
    for (own, (parts, found), fallback) in results {
        assert_eq!(found.iterations, report.iterations);
        assert_eq!(
            found.true_residual.to_bits(),
            report.true_residual.to_bits()
        );
        for k in 0..2 {
            assert_eq!(bits(&parts[k]), bits(&expected[k][own.clone()]));
        }
        assert!(fallback.iterations > 0 && fallback.true_residual <= SOLVE_TOLERANCE);
    }
}

#[test]
fn geometry_slots_and_sparse_ids_are_not_projection_ordinals() {
    use moving_mesh::three_d::{OwnedGeometry3, owned_fixture::two_rank_sites};
    // #554 has nonconsecutive counters above 2^53 and a slot table
    // that includes ghosts. Exercise the #557 mapping with a synthetic matrix,
    // independently of the wider curl stencil's geometry requirements.
    let sites: Vec<_> = (0..2).flat_map(|r| two_rank_sites(r).1).collect();
    let n = sites.len();
    let volumes = vec![1. / n as f64; n];
    let row = |i| -> Row<Vec3> {
        [(i, [1., 2., -1.]), ((i + n / 2) % n, [0.25, -0.5, 0.125])]
            .into_iter()
            .collect()
    };
    let reference =
        ScreenedCurl::from_rows(volumes.clone(), (0..n).map(row).collect(), METHOD, [1.; 3])
            .unwrap();
    let defect: Vec<_> = sites.iter().map(|g| g.position).collect();
    let (expected, report) = reference
        .correction_from(&defect, 0.25, &Earlier::default())
        .unwrap();

    let results = peers::local::run(2, |rank| {
        let peers = peers::current().unwrap();
        let (domain, local) = two_rank_sites(rank);
        let mesh = OwnedGeometry3::build(domain, 19, &local, Arc::clone(&peers)).unwrap();
        let mut counts = [0; 2];
        counts[rank] = mesh.owned_cells().count() as i64;
        peers.sum(&mut counts).unwrap();
        let first = counts[..rank].iter().sum::<i64>() as usize;
        let own = first..first + counts[rank] as usize;
        assert_eq!(Some(&own), own_cells(n, METHOD, rank, 2).as_ref());
        assert!(
            mesh.owned_cells()
                .map(|(_, c)| c.generator.id)
                .eq(local.iter().map(|g| g.id))
        );
        let defect: Vec<_> = mesh
            .owned_cells()
            .map(|(_, c)| c.generator.position)
            .collect();
        let rows = own.clone().map(row).collect();
        let screen =
            ScreenedCurl::divide(&*peers, &volumes, own.clone(), Some(rows), METHOD, [1.; 3])
                .unwrap()
                .unwrap();
        let stage = OwnedStage {
            generation: mesh.generation(),
            ..cut(own.clone())
        };
        let result = screen
            .owned_parts(stage, &defect, 0.25, Some(&Earlier::default()))
            .unwrap();
        (own, result)
    });
    for (own, (parts, actual)) in results {
        assert_eq!(actual.iterations, report.iterations);
        assert_eq!(
            actual.true_residual.to_bits(),
            report.true_residual.to_bits()
        );
        for i in 0..2 {
            assert_eq!(bits(&parts[i]), bits(&expected[i][own.clone()]));
        }
    }
}
