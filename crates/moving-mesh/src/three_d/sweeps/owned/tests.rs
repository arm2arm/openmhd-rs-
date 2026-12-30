use super::*;
use crate::three_d::Image3;

fn id(i: u64) -> CellId {
    CellId::new(EntityId::new(554, (1 << 60) + 3 * i))
}

fn contact(lo: u64, hi: u64, image: i64, weight: f64) -> Contact {
    Contact {
        key: FaceKey3::Interior {
            lo: id(lo),
            hi: id(hi),
            hi_image: Image3([0, 0, image]),
        },
        raw: 0.,
        weight,
    }
}

// Seven cells, two periodic images between 2 and 3, uneven weights,
// nonzero compatibility within roundoff and no lattice assumption.
fn case(rank: usize, cuts: &[u64]) -> (Vec<Volume>, Vec<Contact>) {
    let own = cuts[rank]..cuts[rank + 1];
    let cells = own
        .clone()
        .map(|i| Volume {
            id: id(i),
            volumes: [
                1.,
                match i {
                    2 => 1.25,
                    3 => 0.75,
                    4 => 1. + f64::EPSILON,
                    _ => 1.,
                },
            ],
        })
        .collect();
    let mut faces = Vec::new();
    for i in 0..6 {
        if own.contains(&i) || own.contains(&(i + 1)) {
            faces.push(contact(i, i + 1, 0, 1.));
            if i == 2 {
                faces.push(contact(i, i + 1, 1, 3.));
            }
        }
    }
    (cells, faces)
}

#[test]
fn irregular_parallel_images_and_idle_peer() {
    let mut reference = None;
    for cuts in [&[0, 3, 7][..], &[0, 3, 3, 7], &[0, 2, 5, 7]] {
        let parts = peers::local::run(cuts.len() - 1, |rank| {
            let (cells, faces) = case(rank, cuts);
            let team = Team::new(peers::current().unwrap());
            let (balance, stats) = solve(&team, &cells, &faces).unwrap();
            (faces, balance, stats)
        });
        let mut history = std::collections::BTreeMap::new();
        let mut produced = 0;
        for (r, (faces, balance, stats)) in parts.into_iter().enumerate() {
            assert_eq!(stats.rows, (cuts[r + 1] - cuts[r]) as usize);
            assert!(stats.rows + stats.ghosts < 7);
            assert!(balance.max_corrected_relative_defect <= CLOSURE);
            assert_eq!(
                balance.components[0].raw_compatibility_residual,
                f64::EPSILON
            );
            produced += stats.produced_edges;
            for (f, v) in faces.iter().zip(balance.corrections) {
                if let Some(previous) = history.insert(f.key, v.to_bits()) {
                    assert_eq!(previous, v.to_bits());
                }
            }
        }
        assert_eq!(produced, 7);
        let value = |image| f64::from_bits(history[&contact(2, 3, image, 1.).key]);
        assert!((value(0) - 0.0625).abs() < 1e-14);
        assert_eq!(value(1), 3. * value(0));
        if let Some(previous) = reference.replace(history.clone()) {
            assert_eq!(previous, history);
        }
    }
}

#[test]
fn reject_invalid_cut_before_product_and_replay() {
    for fault in 0..8 {
        let outcomes = peers::local::run(3, |r| {
            let team = Team::new(peers::current().unwrap());
            let (mut cells, mut faces) = case(r, &[0, 3, 3, 7]);
            if r == 2 {
                match fault {
                    0 => {
                        faces.remove(0);
                    }
                    1 => faces[0].raw = 1.,
                    2 => faces[0].weight = f64::NAN,
                    3 => faces[1] = faces[0],
                    4 => cells[0].volumes[1] += 0.5,
                    5 => cells[0].id = id(2),
                    6 => faces[0].key = contact(3, 2, 0, 1.).key,
                    _ => faces.truncate(2),
                }
            }
            let err = solve(&team, &cells, &faces).err();
            let (cells, faces) = case(r, &[0, 3, 3, 7]);
            let replay = solve(&team, &cells, &faces);
            (err, replay.is_ok())
        });
        for (err, replayed) in outcomes {
            assert!(replayed);
            match fault {
                4 => assert!(matches!(
                    err,
                    Some(SweepError3::IncompatibleComponent { .. })
                )),
                7 => assert_eq!(err, Some(SweepError3::SingularGraph)),
                _ => assert_eq!(err, Some(SweepError3::ExchangeCatalog)),
            }
        }
    }
}

#[test]
fn refuse_a_full_vector_even_on_one_rank_of_an_uneven_cut() {
    let errors = peers::local::run(2, |rank| {
        let (cells, faces) = case(rank, &[0, 1, 7]);
        let team = Team::new(peers::current().unwrap());
        solve(&team, &cells, &faces).err()
    });
    assert_eq!(
        errors,
        [
            Some(SweepError3::ExchangeCatalog),
            Some(SweepError3::ExchangeCatalog)
        ]
    );
}
