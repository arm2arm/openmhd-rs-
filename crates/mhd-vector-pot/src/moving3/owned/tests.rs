use super::*;
use crate::benchmarks::oblique3::ObliqueWave3;
use crate::operators3::{IndependentDivergence3, independent_divergences};
use parallel::partition::EntityId;

fn domain() -> Domain3 {
    Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    }
}

#[test]
fn sparse_ids_idle_peer_and_collective_faults() {
    let mut sites = super::super::tests::cubic_jitter_sites();
    for (i, s) in sites.iter_mut().enumerate() {
        s.id = CellId::new(EntityId::new(554, (1 << 60) + 3 * i as u64));
    }
    let g = HalfSpaceOracle3::build_supported_periodic(domain(), &sites).unwrap();
    let bounds = [0, 9, 9, 27];
    let key = FaceKey3::Interior {
        lo: sites[0].id,
        hi: sites[20].id,
        hi_image: Image3([0, 0, -1]),
    };
    let results = peers::local::run(3, |r| {
        let p = peers::current().unwrap();
        let mut cut = Cut {
            peers: &p,
            bounds: &bounds,
            own: bounds[r]..bounds[r + 1],
            cells: g.geometry().cells(),
            stamp: Stamp {
                step: 10,
                trial: 3,
                stage: 2,
                generation: 14,
            },
        };
        let values: Vec<_> = cut.own.clone().map(|j| [j as f64]).collect();
        let mut status = Vec::new();
        let want = if r == 0 {
            BTreeSet::from([20])
        } else {
            BTreeSet::new()
        };
        for bad in 0..4 {
            let good = cut.stamp;
            if r == 2 {
                match bad {
                    0 => cut.stamp.generation += 1,
                    1 => cut.stamp.step += 1,
                    2 => cut.stamp.stage += 1,
                    _ => cut.stamp.trial += 1,
                }
            }
            status.push(cut.field(1, 0, &values, want.clone()).is_err());
            cut.stamp = good;
        }
        let keys = if r == 1 { vec![] } else { vec![key] };
        let row = (key, [2.; 8]);
        for fault in 0..4 {
            let mut k = keys.clone();
            let mut send = BTreeMap::new();
            if r == 0 && fault != 0 {
                send.insert(row.0, row.1);
            }
            if r == 2 {
                match fault {
                    1 => {
                        k.push(key);
                    }
                    2 => {
                        send.insert(row.0, row.1);
                    }
                    3 => {
                        k.clear();
                    }
                    _ => {}
                }
            }
            status.push(cut.deliver(0x557102, &k, true, &send).is_err());
        }
        let v = cut.field(1, 1, &values, want).unwrap();
        let fetched = v.get(20).copied();
        let sent = if r == 0 {
            BTreeMap::from([row])
        } else {
            BTreeMap::new()
        };
        let received = cut.deliver(0x557102, &keys, true, &sent).unwrap();
        (status, fetched, received)
    });
    for (r, (failed, sample, received)) in results.into_iter().enumerate() {
        assert_eq!(failed, vec![true; 8]);
        assert_eq!(sample, (r != 1).then_some([20.]));
        assert_eq!(received.get(&key).copied(), (r == 2).then_some([2.; 8]));
    }
}

fn reference(reuse: bool) -> PeriodicMhd3 {
    // Displace the #554 input by less than 1/80 cell width so the
    // compact metric solve is active and the 8³ radius remains local.
    let mut sites = fixture();
    for (i, s) in sites.iter_mut().enumerate() {
        for (k, x) in s.position.iter_mut().enumerate() {
            *x += ((37 * i + 11 * k) % 64) as f64 / (8. * 5120.);
        }
    }
    let wave = ObliqueWave3::Standing;
    let velocity = sites
        .iter()
        .map(|s| {
            let [x, y, z] = s.position;
            (
                s.id,
                [y, z, x].map(|u| 0.2 * (std::f64::consts::TAU * u).sin()),
            )
        })
        .collect();
    let mut sim = PeriodicMhd3::from_conserved_integrals_with_methods(
        domain(),
        &sites,
        velocity,
        wave.model().unwrap(),
        METHODS,
        |g, i| Ok(wave.sample(g, i, 0.)?.state),
    )
    .unwrap();
    if reuse {
        sim.reuse_projections().unwrap()
    }
    sim
}

fn bits<const N: usize>(rows: &[[f64; N]]) -> Vec<[u64; N]> {
    rows.iter().map(|r| r.map(f64::to_bits)).collect()
}
fn state_bits(rows: &[CellState3]) -> Vec<[u64; 9]> {
    rows.iter()
        .map(|s| {
            let mut v = Vec::new();
            s.write(&mut v);
            v.into_iter()
                .map(f64::to_bits)
                .collect::<Vec<_>>()
                .try_into()
                .unwrap()
        })
        .collect()
}

fn compare_stage(own: &Range<usize>, local: &StageReport3, full: &StageReport3) {
    assert_eq!(local.solve.iterations, full.solve.iterations);
    assert_eq!(
        local.solve.rhs_norm.to_bits(),
        full.solve.rhs_norm.to_bits()
    );
    assert_eq!(
        local.solve.true_residual.to_bits(),
        full.solve.true_residual.to_bits()
    );
    assert_eq!(
        local.mean_field.map(f64::to_bits),
        full.mean_field.map(f64::to_bits)
    );
    assert_eq!(local.min_density.to_bits(), full.min_density.to_bits());
    assert_eq!(local.min_pressure.to_bits(), full.min_pressure.to_bits());
    assert_eq!(local.auxiliary_intervals, full.auxiliary_intervals);
    assert_eq!(
        local.max_gcl_residual.to_bits(),
        full.max_gcl_residual.to_bits()
    );
    assert_eq!(
        local.max_relative_sweep_correction.to_bits(),
        full.max_relative_sweep_correction.to_bits()
    );
    assert_eq!(
        bits(&local.target_field),
        bits(&full.target_field[own.clone()])
    );
    assert_eq!(
        bits(&local.magnetic_transfers),
        bits(&full.magnetic_transfers[own.clone()])
    );
    for (key, row) in &local.exchanges {
        assert_eq!(row.map(f64::to_bits), full.exchanges[key].map(f64::to_bits));
    }
}

fn compare(
    local: &OwnedWave3,
    step: &OwnedStep3,
    div: &IndependentDivergence3,
    full: &PeriodicMhd3,
    expected: &event::EventStep3,
) {
    let range = local.rows();
    assert_eq!(
        state_bits(local.cells()),
        state_bits(&full.state[range.clone()])
    );
    assert_eq!(bits(local.field()), bits(&full.field()[range.clone()]));
    assert_eq!(
        local.gauge_offset().map(f64::to_bits),
        full.gauge_offset().map(f64::to_bits)
    );
    assert_eq!(
        local.origin().position.map(f64::to_bits),
        full.origin().position.map(f64::to_bits)
    );
    assert_eq!(local.origin().winding, full.origin().winding);
    assert_eq!(local.time().to_bits(), full.time().to_bits());
    assert_eq!(
        local.timestep_limit().to_bits(),
        full.timestep_limit().to_bits()
    );
    let rates = &local.accepted.rates;
    assert_eq!(bits(&rates.raw), bits(&full.staged.raw[range.clone()]));
    assert_eq!(
        bits(&rates.defect),
        bits(&full.staged.defect[range.clone()])
    );
    assert_eq!(rates.chi, full.staged.chi[range.clone()]);
    assert_eq!(rates.counts[0], full.geometry().faces().len());
    assert_eq!(step.report.riemann_solves, expected.report.riemann_solves);
    assert_eq!(
        step.report.face_reconstruction_fallbacks,
        expected.report.face_reconstruction_fallbacks
    );
    compare_stage(&range, &step.report.predictor, &expected.report.predictor);
    compare_stage(&range, &step.report.corrector, &expected.report.corrector);
    assert_eq!(
        state_bits(&step.predictor.cells),
        state_bits(&expected.predictor.cells[range.clone()])
    );
    assert_eq!(
        bits(&step.predictor.field),
        bits(&expected.predictor.field[range.clone()])
    );
    let wanted = expected.ledger.faces().keys().filter(|&&key| {
        let FaceKey3::Interior { lo, hi, .. } = key else {
            panic!()
        };
        [lo, hi].iter().any(|id| {
            full.geometry().cells()[range.clone()]
                .binary_search_by_key(id, |c| c.generator.id)
                .is_ok()
        })
    });
    assert_eq!(step.ledger.interval(), expected.ledger.interval());
    assert!(step.ledger.faces().keys().eq(wanted));
    assert!(
        step.ledger
            .faces()
            .keys()
            .eq(step.report.corrector.exchanges.keys())
    );
    for (key, row) in step.ledger.faces() {
        assert_eq!(
            format!("{row:?}"),
            format!("{:?}", expected.ledger.faces()[key])
        );
    }
    let truth = independent_divergences(full.geometry(), &[full.field()])
        .unwrap()
        .pop()
        .unwrap();
    for (actual, expected) in [
        (&div.cell_ls, &truth.cell_ls),
        (&div.face_mean, &truth.face_mean),
        (&div.face_limited, &truth.face_limited),
    ] {
        assert!(
            actual
                .iter()
                .map(|x| x.to_bits())
                .eq(expected[range.clone()].iter().map(|x| x.to_bits()))
        );
    }
    let earlier = |h: &Option<projection::Earlier>, r: Range<usize>| {
        h.as_ref().map(|h| {
            h.0.iter()
                .flat_map(|parts| parts.iter().map(|part| bits(&part[r.clone()])))
                .collect::<Vec<_>>()
        })
    };
    assert_eq!(
        earlier(&local.accepted.earlier, 0..range.len()),
        earlier(&full.earlier, range)
    );
}

#[test]
fn sampled_stages_retry_and_restart_on_new_planes() {
    let clock = DyadicClock3::new(0., 1. / 1024., 1.).unwrap();
    for reuse in [false, true] {
        let control = reference(reuse);
        let mut full = control.sampled_coarse_branch(3, clock).unwrap();
        let first = full.advance().unwrap().unwrap();
        let mut saved = Vec::new();
        let mut restart = None;
        // Nine ranks on eight planes exercise the actual idle solve and
        // all stage collectives. The three-rank idle face case is separate.
        for size in [1, 2, 9] {
            let results = peers::local::run_divided(size, |rank| -> Result<_> {
                let mut local = OwnedWave3::start(&control, clock, 3, 7)?;
                if size == 9 {
                    assert_eq!(local.rows().is_empty(), rank == 0);
                    assert_eq!(local.accepted.earlier.is_some(), reuse);
                    let trial = if rank == 0 { 8 } else { 9 };
                    assert!(local.advance(trial, |_, _| Ok(())).is_err());
                }
                if size == 2 {
                    let before = state_bits(local.cells());
                    let rejected = local.advance(8, |_, _| {
                        if rank == 1 {
                            Err("reject".into())
                        } else {
                            Ok(())
                        }
                    });
                    assert!(rejected.is_err());
                    assert_eq!(before, state_bits(local.cells()));
                    assert_eq!(local.generation(), 7);
                    assert_eq!(local.accepted.earlier.is_some(), reuse);
                    assert!(
                        local
                            .accepted
                            .earlier
                            .as_ref()
                            .is_none_or(|h| h.0.is_empty())
                    );
                    assert!(local.advance(8, |_, _| Ok(())).is_err());
                }
                let step = local.advance(9, |_, _| Ok(()))?.unwrap();
                let div = local.divergences(local.field())?;
                Ok((local, step, div))
            });
            for part in results {
                let (local, step, div) = part.unwrap();
                compare(&local, &step, &div, full.state(), &first);
                if size == 2 {
                    restart = Some(local.restart());
                    saved.extend(local.restart_rows().map(|(_, b)| b));
                }
            }
        }
        let restart = restart.unwrap();
        let second = full.advance().unwrap().unwrap();
        let results = peers::local::run_divided(3, |rank| -> Result<_> {
            let rows = &saved[restart.rows(rank, 3)?];
            let mut bad = rows.to_vec();
            if rank == 1 {
                bad.swap(0, 1)
            }
            assert!(restart.resume(10, &bad).is_err());
            let mut local = restart.resume(11, rows)?;
            let step = local.advance(12, |_, _| Ok(()))?.unwrap();
            let div = local.divergences(local.field())?;
            let bytes = local.reference_for_output()?.checkpoint_bytes(b"557")?;
            Ok((local, step, div, bytes))
        });
        let expected = full.state().checkpoint_bytes(b"557").unwrap();
        for part in results {
            let (local, step, div, bytes) = part.unwrap();
            assert!(bytes == expected, "native output differs after migration");
            compare(&local, &step, &div, full.state(), &second);
        }
    }
}

fn fixture() -> Vec<Generator3> {
    (0..2)
        .flat_map(|r| owned_fixture::two_rank_sites(r).1)
        .collect()
}

#[test]
fn certified_faces_cross_seams_and_change_neighbors() {
    let sites = fixture();
    let speed = |g: &Generator3| {
        [
            if g.position[1] < 0.5 {
                1. / 512.
            } else {
                -1. / 512.
            },
            0.,
            1. / 8.,
        ]
    };
    let velocity = sites.iter().map(|s| (s.id, speed(s))).collect();
    let before = HalfSpaceOracle3::build_supported_indexed_periodic(domain(), &sites).unwrap();
    let moved =
        sampled_periodic_cloud3(&GeneratorPath3::new(before.geometry()), &velocity, 1.).unwrap();
    let after = HalfSpaceOracle3::build_supported_indexed_periodic(domain(), &moved).unwrap();
    let keys = |g: &SupportedGeometry3| {
        g.geometry()
            .faces()
            .iter()
            .map(|f| f.key)
            .collect::<BTreeSet<_>>()
    };
    assert_ne!(keys(&before), keys(&after));
    assert!(moved.iter().any(|g| g.winding != Image3::ZERO));
    for bounds in [&[0, 256, 512][..], &[0, 256, 256, 512], &[0, 128, 320, 512]] {
        let results = peers::local::run(bounds.len() - 1, |rank| -> Result<_> {
            let peers = peers::current().unwrap();
            let own = bounds[rank]..bounds[rank + 1];
            let local = &sites[own.clone()];
            let start = OwnedGeometry3::build(domain(), 1, local, peers.clone())?;
            let rates: Vec<_> = local.iter().map(speed).collect();
            let next = start.drift(3, &rates, 1., peers.clone())?;
            let mut inventories = Vec::new();
            for (patch, full) in [(&start, &before), (&next, &after)] {
                let g = full.geometry();
                let mut cut = Cut {
                    peers: &peers,
                    bounds,
                    own: own.clone(),
                    cells: g.cells(),
                    stamp: Stamp {
                        step: 0,
                        stage: 1,
                        trial: patch.generation(),
                        generation: patch.generation(),
                    },
                };
                let expected: Vec<_> = (0..g.faces().len())
                    .filter(|&j| g.face_touches(j, &own))
                    .map(|j| g.faces()[j].key)
                    .collect();
                let (rows, generation) =
                    cut.check_patch(patch, domain(), expected.iter().copied())?;
                let compact: Vec<_> = patch
                    .owned_cells()
                    .map(|(_, c)| c.generator.position)
                    .collect();
                let ghost_offset = patch.owned_cells().next().is_some_and(|(slot, _)| slot > 0);
                let mut offsets = [i64::from(ghost_offset)];
                peers.sum(&mut offsets)?;
                cut.vote(
                    (offsets[0] > 0 && rows == own && generation == patch.generation())
                        .then_some(())
                        .ok_or_else(|| "missing ghost offset or ordinal mismatch".into()),
                )?;
                let needed = patch
                    .cells()
                    .iter()
                    .map(|c| cut.ordinal(c.generator.id))
                    .collect::<Result<_>>()?;
                let field = cut.field(17, 0, &compact, needed)?;
                let valid = patch.cells().iter().all(|c| {
                    let i = cut.ordinal(c.generator.id).unwrap();
                    field[i].map(f64::to_bits) == c.generator.position.map(f64::to_bits)
                });
                cut.vote(
                    valid
                        .then_some(())
                        .ok_or_else(|| "mismatched patch field".into()),
                )?;
                if rank == 0 {
                    cut.stamp.generation += 1;
                }
                assert!(
                    cut.check_patch(patch, domain(), expected.iter().copied())
                        .is_err()
                );
                cut.stamp.generation = patch.generation();
                let produced: BTreeMap<_, _> =
                    patch.produced_faces().map(|f| (f.key, [f.area])).collect();
                let incoming = cut.deliver(0x557102, &expected, true, &produced)?;
                let correct = patch.faces().iter().all(|f| {
                    produced.get(&f.key).or_else(|| incoming.get(&f.key)) == Some(&[f.area])
                });
                cut.vote(
                    correct
                        .then_some(())
                        .ok_or_else(|| "wrong face payload".into()),
                )?;
                inventories.push(produced);
            }
            Ok(inventories)
        });
        let parts = results.into_iter().collect::<Result<Vec<_>>>().unwrap();
        for (i, full) in [&before, &after].into_iter().enumerate() {
            assert_eq!(
                parts.iter().map(|p| p[i].len()).sum::<usize>(),
                full.geometry().faces().len()
            );
            assert_eq!(
                parts
                    .iter()
                    .flat_map(|p| p[i].keys().copied())
                    .collect::<BTreeSet<_>>(),
                keys(full)
            );
        }
    }
}
