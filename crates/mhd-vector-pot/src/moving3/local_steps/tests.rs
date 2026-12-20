use super::*;
use crate::benchmarks::oblique3::ObliqueWave3;
use crate::dual_energy::DualEnergy;
use moving_mesh::three_d::fit::SampleKey3;

#[test]
fn face_bin_census_matches_a_full_scan_including_periodic_images() {
    let ticks = 16u32;
    for bins in [[0u8, 1, 1, 0], [3, 2, 1, 0], [0, 0, 0, 0]] {
        let finest = *bins.iter().max().unwrap();
        let faces = vec![[0, 1], [1, 0], [1, 2], [2, 3], [3, 3], [0, 3], [2, 2]];
        let mut counts = [0; MAX_BIN as usize + 1];
        for &bin in &bins {
            counts[usize::from(bin)] += 1;
        }
        let mut schedule = Schedule {
            face_bins: FaceBins::new(&bins, faces.iter().copied()),
            faces: ClockFaces::Dense(faces),
            counts,
            bins: bins.to_vec(),
            finest,
            shared_stages: false,
        };
        for shared in [false, true] {
            schedule.shared_stages = shared && finest == 1;
            for planes in [false, true] {
                for tick in 1..=ticks {
                    let mut expected = [0; 3];
                    for [l, r] in schedule.faces.pairs() {
                        let stride = if planes {
                            ticks >> finest
                        } else {
                            (ticks >> bins[l]).min(ticks >> bins[r])
                        };
                        assert_eq!(schedule.face_stride([l, r], ticks, planes), stride);
                        let sample = if schedule.shared_stages && stride == ticks {
                            3 * (ticks / 4)
                        } else {
                            stride / 2
                        };
                        if tick % stride == 0 {
                            expected[0] += 1;
                            expected[1] += usize::from(bins[l] != bins[r]);
                        }
                        expected[2] += usize::from(tick % stride == sample);
                    }
                    assert_eq!(schedule.face_counts(tick, ticks, planes), expected);
                }
            }
        }
    }
}

#[test]
fn macro_cfl_limit_brackets_distinct_limits_within_the_bin_depth() {
    assert_eq!(macro_cfl_limit([0.26, 0.48].into_iter()), 0.37 * 0.875);
    assert_eq!(macro_cfl_limit([0.26, 0.26].into_iter()), 0.26 * 0.875);
    assert_eq!(macro_cfl_limit([0.25, 16.].into_iter()), 1.75);
    assert_eq!(macro_cfl_limit([0.25, f64::INFINITY].into_iter()), 1.75);
}

#[test]
fn reciprocal_posting_includes_periodic_images_and_deferred_entropy() {
    // Two images connect 0 to 1. Owner 2 has a coarser clock, and one face is
    // periodic to itself. Rates are small integers so all six budgets are exact.
    let pairs = [[0, 1], [1, 0], [1, 2], [2, 2]];
    let fluxes = [[1., 2., 3., 4., 5., 6.], [2.; 6], [3.; 6], [1000.; 6]];
    for cell_widths in [[4, 4, 8], [2, 4, 8]] {
        let mut pending = [[0.; 6]; 3];
        let mut state = [[0.; 6]; 3];
        let mut cursors = [0; 4];
        let mut sampled = [FaceSample::default(); 4];
        for tick in 1..=8 {
            for (j, owners) in pairs.into_iter().enumerate() {
                let stride = cell_widths[owners[0]].min(cell_widths[owners[1]]);
                if tick % stride == 0 {
                    sampled[j]
                        .post(
                            owners.map(Some),
                            (tick, stride, f64::from(stride)),
                            &mut cursors[j],
                            &mut pending,
                        )
                        .unwrap();
                    let before = pending;
                    assert!(
                        sampled[j]
                            .post(
                                owners.map(Some),
                                (tick, stride, f64::from(stride)),
                                &mut cursors[j],
                                &mut pending
                            )
                            .is_err()
                    );
                    assert_eq!(before, pending);
                }
                if tick % stride == stride / 2 {
                    sampled[j] = FaceSample {
                        flux: fluxes[j],
                        midpoint_tick: tick,
                        post_shock_right: None,
                    };
                }
            }
            for (i, stride) in cell_widths.into_iter().enumerate() {
                if tick % stride == 0 {
                    state[i] = add(state[i], std::mem::take(&mut pending[i]));
                }
            }
            let total = state
                .into_iter()
                .zip(pending)
                .fold([0.; 6], |sum, (s, p)| add(sum, add(s, p)));
            assert_eq!(total, [0.; 6]);
            if tick == 4 {
                assert_eq!(pending[2], [12.; 6]);
            }
        }
        assert_eq!(cursors, [8; 4]);
        assert_eq!(pending, [[0.; 6]; 3]);
        let want: [[f64; 3]; 6] = std::array::from_fn(|k| {
            [
                8. * (fluxes[1][k] - fluxes[0][k]),
                8. * (fluxes[0][k] - fluxes[1][k] - fluxes[2][k]),
                8. * fluxes[2][k],
            ]
        });
        assert_eq!(want, std::array::from_fn(|k| state.map(|row| row[k])));
    }
}

fn wave(moving: bool) -> PeriodicMhd3 {
    let sim = total_wave(moving);
    if moving {
        sim
    } else {
        sim.with_dual_energy(DualEnergy::V1).unwrap()
    }
}

fn total_wave(moving: bool) -> PeriodicMhd3 {
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let n = 8;
    let generators: Vec<_> = (0..n * n * n)
        .map(|i| Generator3 {
            id: SampleKey3::from_words(14, i as u64, Image3::ZERO).owner,
            position: [i % n, (i / n) % n, i / (n * n)]
                .map(|j| (f64::from(j) + 0.5) / f64::from(n)),
            winding: Image3::ZERO,
        })
        .collect();
    let velocity = generators
        .iter()
        .map(|g| {
            let shape = if moving { g.position[0] } else { 0. };
            (g.id, [shape, 0., 0.])
        })
        .collect();
    let wave = ObliqueWave3::Standing;
    PeriodicMhd3::from_conserved_integrals_with_projected_field(
        domain,
        &generators,
        velocity,
        wave.model().unwrap(),
        CoupledMethods3 {
            face: FaceReconstruction3::CompactCellAverages,
            correction: InductionCorrection3::MeshScaledResidual,
            ..CoupledMethods3::default()
        },
        |g, i| wave.sample(g, i, 0.).map(|w| (w.state, w.mean_field)),
    )
    .unwrap()
}

#[test]
fn shared_stages_integrate_affine_slow_rates_and_preserve_the_depth_bound() {
    for (a, b) in [(-2., 4.), (0., 0.), (7., -12.)] {
        assert_eq!(slow_average(a, a + 0.75 * b), a + 0.5 * b);
    }
    assert_eq!(macro_limit([1., 4.].into_iter(), 2. / 3.), 3. * 0.875);
    assert_eq!(macro_limit([1., 100.].into_iter(), 2. / 3.), 8. * 0.875);
}

#[test]
fn shared_stages_leave_single_and_deeper_clocks_unchanged() {
    let h = 1. / 2048.;
    assert!(
        LocalSteps3::new(wave(false), h, h)
            .unwrap()
            .with_quadrature(LocalQuadrature3::SharedStages)
            .is_err()
    );
    for split in [false, true] {
        let run = |rule| {
            let sim = total_wave(false);
            let caps = sim
                .geometry()
                .cells()
                .iter()
                .map(|c| {
                    if split && c.generator.position[0] < 0.5 {
                        h / 4.
                    } else {
                        h
                    }
                })
                .collect();
            let mut local = LocalSteps3::new(sim, h, h)
                .unwrap()
                .with_cell_step_caps(caps)
                .unwrap()
                .with_quadrature(rule)
                .unwrap();
            let mut events = vec![];
            while !local.is_finished() {
                events.push(local.advance(100_000).unwrap());
            }
            assert_eq!(events.len(), if split { 8 } else { 1 });
            (
                events,
                local.synchronized().local_parent_checkpoint(&[]).unwrap(),
            )
        };
        assert_eq!(
            run(LocalQuadrature3::Midpoint),
            run(LocalQuadrature3::SharedStages)
        );
    }
}

#[test]
fn shared_stages_preserve_all_three_pending_restarts_and_fast_face_counts() {
    let h = 1. / 2048.;
    let n = 8usize;
    let faces = 3 * n.pow(3);
    let fine = faces / 2 + n.pow(2);
    let sim = total_wave(false);
    let caps = sim
        .geometry()
        .cells()
        .iter()
        .map(|c| {
            if c.generator.position[0] < 0.5 {
                h / 2.
            } else {
                h
            }
        })
        .collect();
    let mut local = LocalSteps3::new(sim, h, h)
        .unwrap()
        .with_cell_step_caps(caps)
        .unwrap()
        .with_quadrature(LocalQuadrature3::SharedStages)
        .unwrap();
    let mut saved = vec![];
    let mut history = vec![];
    for i in 0..4 {
        let e = local.advance(100_000).unwrap();
        assert_eq!(e.cells_per_bin, [256, 256, 0, 0]);
        assert_eq!(e.rejected_trials, 0);
        assert_eq!(e.committed_cells, [0, 256, 0, 512][i]);
        assert_eq!(e.committed_faces, [0, fine, 0, faces][i]);
        assert_eq!(
            e.committed_mixed_faces,
            [0, 2 * n.pow(2), 0, 2 * n.pow(2)][i]
        );
        assert_eq!(e.sampled_faces, [faces, 0, faces, 0][i]);
        assert_eq!(e.projections, [2, 0, 1, 0][i]);
        assert_eq!(e.riemann_solves, [faces, 0, faces, faces][i]);
        assert_eq!(local.pending_cells() > 0, i == 1 || i == 2);
        assert!(e.budget.iter().all(|v| v.abs() <= 1e-10));
        history.push(e);
        if i < 3 {
            saved.push(local.checkpoint_bytes(b"shared").unwrap());
        }
    }
    let terminal = local.checkpoint_bytes(&[]).unwrap();
    for (i, bytes) in saved.iter().enumerate() {
        let (mut resumed, meta) = LocalSteps3::from_checkpoint(bytes).unwrap();
        assert_eq!(resumed.quadrature(), LocalQuadrature3::SharedStages);
        assert_eq!(resumed.checkpoint_bytes(&meta).unwrap(), *bytes);
        for expected in &history[i + 1..] {
            assert_eq!(&resumed.advance(100_000).unwrap(), expected);
        }
        assert_eq!(resumed.checkpoint_bytes(&[]).unwrap(), terminal);
    }
    let (trial, _) = LocalSteps3::from_checkpoint(&saved[1]).unwrap();
    assert!(trial.with_quadrature(LocalQuadrature3::Midpoint).is_err());
    let (mut invalid, _) = LocalSteps3::from_checkpoint(&saved[1]).unwrap();
    let state = invalid.hierarchy.as_mut().unwrap();
    let j = state
        .schedule
        .faces
        .pairs()
        .position(|[l, r]| state.schedule.bins[l] == 0 && state.schedule.bins[r] == 0)
        .unwrap();
    state.face_sample[j].midpoint_tick = state.clock.ticks() / 2;
    assert!(LocalSteps3::from_checkpoint(&invalid.checkpoint_bytes(&[]).unwrap()).is_err());
    let wide = local
        .with_quadrature(LocalQuadrature3::SharedStagesWide)
        .unwrap();
    let (wide, _) = LocalSteps3::from_checkpoint(&wide.checkpoint_bytes(&[]).unwrap()).unwrap();
    assert_eq!(wide.quadrature(), LocalQuadrature3::SharedStagesWide);
}

#[test]
fn one_bin_has_the_global_checkpoint_and_injection() {
    let mut baseline = wave(false);
    let end = 1. / 1024.;
    let mut local = LocalSteps3::new(wave(false), end, end).unwrap();
    let report = local.advance(100_000).unwrap();
    assert!(report.synchronized);
    baseline
        .step_with_certified_predictor(end, 100_000)
        .unwrap();
    let baseline = LocalSteps3::new(baseline, end, end).unwrap();
    assert_eq!(
        baseline.checkpoint_bytes(&[]).unwrap(),
        local.checkpoint_bytes(&[]).unwrap()
    );
    assert!(LocalSteps3::new(wave(true), end, end).is_err());
}

#[test]
fn real_mixed_hierarchy_restarts_with_pending_face_fluxes() {
    let initial = wave(false);
    let end = 1. / 512.;
    let caps = initial
        .geometry()
        .cells()
        .iter()
        .map(|c| {
            if c.generator.position[0] < 0.5 {
                end / 2.
            } else {
                end
            }
        })
        .collect();
    let mut local = LocalSteps3::new(initial, end, end)
        .unwrap()
        .with_cell_step_caps(caps)
        .unwrap();
    let mut checkpoint = None;
    let mut mixed_faces = 0;
    let mut suffix = Vec::new();
    while !local.is_finished() {
        let event = local.advance(100_000).unwrap();
        mixed_faces += event.committed_mixed_faces;
        assert_eq!(event.rejected_trials, 0);
        if checkpoint.is_some() {
            suffix.push(event);
        } else if local.pending_cells() > 0 {
            checkpoint = Some(local.checkpoint_bytes(b"partial").unwrap());
        }
    }
    assert!(mixed_faces > 0);
    parallel::with_threads(4, || {
        let checkpoint = checkpoint.unwrap();
        let (mut resumed, metadata) = LocalSteps3::from_checkpoint(&checkpoint).unwrap();
        assert_eq!(metadata, b"partial");
        assert_eq!(resumed.checkpoint_bytes(&metadata).unwrap(), checkpoint);
        for event in suffix {
            assert_eq!(resumed.advance(100_000).unwrap(), event);
        }
        assert!(resumed.is_finished());
        assert_eq!(
            resumed.checkpoint_bytes(&[]).unwrap(),
            local.checkpoint_bytes(&[]).unwrap()
        );
    })
    .unwrap();
}

#[test]
fn failed_exchange_does_not_change_published_checkpoint() {
    let initial = wave(false);
    let width = 1. / 512.;
    let caps = initial
        .geometry()
        .cells()
        .iter()
        .enumerate()
        .map(|(i, _)| if i % 2 == 0 { width / 2. } else { width })
        .collect::<Vec<_>>();
    let mut sim = initial;
    let original = sim.local_parent_checkpoint(&[]).unwrap();
    let schedule = Schedule::new(&sim, &caps, width).unwrap();
    let (mut h, _) = Hierarchy::new(&sim, width, schedule).unwrap();
    h.advance(&mut sim).unwrap();
    h.face_sample.iter_mut().for_each(|f| f.midpoint_tick = 0);
    assert!(h.advance(&mut sim).is_err());
    assert_eq!(sim.local_parent_checkpoint(&[]).unwrap(), original);
}

#[test]
fn restart_preserves_prior_dual_energy_injection() {
    let mut sim = wave(false);
    let previous = sim.state[0].conserved[4];
    sim.state[0].conserved[4] += 1e-6 * sim.budget_scales[4];
    let mut dual = sim.dual.take().unwrap();
    dual.injected = sim.state[0].conserved[4] - previous;
    sim.closure = sim
        .epoch
        .close(&sim.model, &sim.state, sim.origin.position)
        .unwrap();
    sim.install_dual_energy(dual.clone()).unwrap();
    let end = 1. / 1024.;
    let local = LocalSteps3::new(sim, end, end).unwrap();
    let bytes = local.checkpoint_bytes(&[]).unwrap();
    let (restored, _) = LocalSteps3::from_checkpoint(&bytes).unwrap();
    assert_eq!(restored.synchronized().injected_energy(), dual.injected);
    assert_eq!(restored.synchronized().entropy().unwrap(), dual.entropy);
    assert_eq!(restored.checkpoint_bytes(&[]).unwrap(), bytes);
}

#[test]
fn periodic_four_bin_forecast_matches_all_exchanges() {
    let sim = wave(false);
    let width = 1. / 2048.;
    let caps = sim
        .geometry()
        .cells()
        .iter()
        .map(|c| {
            if c.generator.position[0] < 0.125 {
                width / 8.
            } else {
                width
            }
        })
        .collect::<Vec<_>>();
    let schedule = Schedule::new(&sim, &caps, width).unwrap();
    // In x order the periodic bin sequence is 3, 2, 1, 0, 0, 0, 1, 2.
    assert_eq!(schedule.counts, [192, 128, 128, 64]);
    let cells = sim
        .geometry()
        .cells()
        .iter()
        .zip(&caps)
        .map(|(c, &cap)| (c.generator.id.entity(), cap))
        .collect::<Vec<_>>();
    let work =
        parallel::time_bins::dyadic_work(width, MAX_BIN, &cells, &schedule.faces.migration())
            .unwrap();
    let mut local = LocalSteps3::new(sim, width, width)
        .unwrap()
        .with_cell_step_caps(caps)
        .unwrap();
    let mut commits = 0;
    let mut posts = 0;
    let mut events = 0;
    while !local.is_finished() {
        let event = local.advance(100_000).unwrap();
        assert_eq!(event.rejected_trials, 0);
        commits += event.committed_cells as u64;
        posts += event.committed_faces as u64;
        events += 1;
    }
    assert_eq!(events, 16);
    assert_eq!(commits, 64 * (8 + 4 + 2 + 1 + 1 + 1 + 2 + 4));
    assert_eq!(commits, work.iter().map(|w| w.cell_updates()).sum::<u64>());
    assert_eq!(
        commits + posts,
        work.iter().map(|w| w.weight()).sum::<u64>()
    );
    assert_eq!(local.pending_cells(), 0);
}
