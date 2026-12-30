//! A field with no work table can keep the count-balanced first partition.
use super::*;
use TreePmBalance::{Counted, CountedSinglePass};

#[test]
fn potential_and_force_follow_ids_on_the_first_partition() {
    let catalogue = catalogue("clustered", 1500);
    let solve = |balance: TreePmBalance, zeros: bool| {
        run(4, 1, |l| {
            let local = slice(&catalogue, l_rank(l), 4);
            let work = zeros.then(|| vec![0.; local.len()]);
            let field = balance
                .scope(|| {
                    DistributedTreePm::weighed(
                        l,
                        background(),
                        mesh(32, 0.4),
                        0.5,
                        local,
                        work.as_deref(),
                    )
                })
                .unwrap();
            let f = field.forces().unwrap();
            let u = field.short_potential().unwrap();
            let rows = field.particles().zip(f).zip(u).zip(field.works());
            rows.map(|(((p, a), v), w)| {
                (p.id(), (a.map(f64::to_bits), v.to_bits(), w[0].to_bits()))
            })
            .collect::<BTreeMap<_, _>>()
        })
    };
    let first = solve(CountedSinglePass, false);
    // Explicit zero costs on every body leave only the base count charge.
    assert!(first == solve(Counted, true));
    let second = solve(Counted, false);
    assert!(
        first != second,
        "fixture did not move any ownership boundary"
    );
    let first = first.into_iter().flatten().collect::<BTreeMap<_, _>>();
    let second = second.into_iter().flatten().collect::<BTreeMap<_, _>>();
    assert_eq!(first.len(), catalogue.len());
    assert_eq!(
        first.keys().collect::<Vec<_>>(),
        second.keys().collect::<Vec<_>>()
    );
    for (id, (force, potential, _)) in first {
        let (other, energy, _) = second[&id];
        assert_eq!((force, potential), (other, energy));
    }
}

#[test]
fn supplied_work_is_kept_on_each_rank() {
    let p = catalogue("uniform", 2600);
    let solve = |balance: TreePmBalance, weighted: bool| {
        run(4, 1, |l| {
            let local = slice(&p, l_rank(l), 4);
            let work = local
                .iter()
                .map(|q| {
                    if weighted && q.position()[0] < 0.4 {
                        1e7
                    } else {
                        0.
                    }
                })
                .collect::<Vec<_>>();
            let field = balance
                .scope(|| {
                    DistributedTreePm::with_work(l, background(), mesh(32, 0.4), 0.5, local, &work)
                })
                .unwrap();
            let f = field.forces().unwrap();
            field
                .particles()
                .zip(f)
                .map(|(q, a)| (q.id(), a.map(f64::to_bits)))
                .collect::<Vec<_>>()
        })
    };
    let other = solve(CountedSinglePass, true);
    assert!(other == solve(Counted, true));
    assert!(other != solve(CountedSinglePass, false));
}

#[test]
fn new_and_empty_owners_keep_trajectories_and_bins() {
    for (kind, n, ranks) in [("clustered", 600, 4), ("uniform", 9, 5)] {
        let p = catalogue(kind, n);
        let (rows, bins) = evolve(&p, ranks, 1, Counted);
        let (other, active) = evolve(&p, ranks, 1, CountedSinglePass);
        assert_eq!(bins, active);
        assert_eq!(other.len(), n);
        assert!(rows.keys().eq(other.keys()));
        assert!(bits(&rows) == bits(&other));
    }
}

#[test]
fn mixed_policies_are_rejected_collectively() {
    let p = catalogue("uniform", 90);
    let failed = run(3, 1, |l| {
        let policy = if l_rank(l) == 1 {
            Counted
        } else {
            CountedSinglePass
        };
        DistributedTreePm::with_balance(
            l,
            background(),
            mesh(32, 0.5),
            0.5,
            slice(&p, l_rank(l), 3),
            policy,
        )
        .is_err()
    });
    assert_eq!(failed, [true; 3]);
}
