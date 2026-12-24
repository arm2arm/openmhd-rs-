use super::*;
use mhd_vector_pot::moving3::event::{
    CertifiedEventLimits3, CertifiedEventPlan3, EventStep3, SampledRanks3,
};
use mhd_vector_pot::moving3::local_steps::Migration3;
use moving_mesh::parallel::layout::Exchange;
use moving_mesh::three_d::kinetic::contact::topology::FaceTopologyLimits3;
use moving_mesh::three_d::kinetic::{clock::DyadicClock3, frozen_periodic_cloud3};

#[test]
fn frozen_cloud_preserves_seams_and_rejects_an_inexact_backend_chart() {
    let s = sites();
    let g = HalfSpaceOracle3::build(domain(), &s).unwrap();
    let speeds = |wx| s.iter().map(|s| (s.id, [wx, 0., 0.])).collect();
    let seam = frozen_periodic_cloud3(&g, &speeds(-1.125), 1.).unwrap();
    assert_eq!(seam[0].position[0], 0.);
    assert_eq!(seam[0].winding.0, [-1, 0, 0]);
    let wide = frozen_periodic_cloud3(&g, &speeds(2_f64.powi(54)), 1.).unwrap();
    assert_eq!(wide[0].winding.0[0], 1_i64 << 54);
    assert_eq!(wide[0].position[0], 0.);
    let outside = -f64::from_bits(0.125_f64.to_bits() + 1);
    assert!(matches!(
        frozen_periodic_cloud3(&g, &speeds(outside), 1.),
        Err(GeometryError3::Unrepresentable(_))
    ));
    assert!(matches!(
        frozen_periodic_cloud3(&g, &speeds(2_f64.powi(64)), 1.),
        Err(GeometryError3::ImageOverflow)
    ));
}

#[test]
fn event_branch_uses_absolute_macro_positions_and_keeps_accepted_state() {
    let s = sites();
    let speed = 2_f64.powi(-48);
    let velocity = s.iter().map(|s| (s.id, [speed, 0., 0.])).collect();
    let base = PeriodicMhd3::new(domain(), &s, velocity, model(), init).unwrap();
    let epoch = base.geometry().epoch();
    let clock = DyadicClock3::new(0., 1., 1.).unwrap();
    let mut branch = base.event_branch(clock, 8, &[]).unwrap();
    let first = branch.advance().unwrap().unwrap();
    assert_eq!(
        branch.state().geometry().cells()[0].generator.position[0],
        0.125
    );
    let second = branch.advance().unwrap().unwrap();
    let x = branch.state().geometry().cells()[0].generator.position[0];
    assert_eq!(x.to_bits(), 0.125_f64.to_bits() + 1);
    assert_eq!(second.ledger.interval(), [1. / 256., 2. / 256.]);
    assert_eq!(first.interval.end, second.interval.begin);
    assert_eq!(second.predictor.cells.len(), 27);
    assert_eq!(base.time(), 0.);
    assert_eq!(base.geometry().epoch(), epoch);
    assert_eq!(base.geometry().cells()[0].generator.position[0], 0.125);
}

#[test]
fn event_trial_reproduces_the_smooth_solver_on_a_shared_dyadic_step() {
    let s = sites();
    let mut smooth = PeriodicMhd3::new(domain(), &s, flow(&s), model(), init).unwrap();
    let clock = DyadicClock3::new(0., 1. / 2., 1.).unwrap();
    let witness = clock.ticks() / 512;
    let (trial, ledger) = {
        let mut branch = smooth.event_branch(clock, 8, &[witness]).unwrap();
        assert_eq!(&branch.knots()[..3], &[0, witness, witness * 2]);
        let step = branch.advance().unwrap().unwrap();
        assert_eq!(step.interval.end.tick, witness);
        let q = branch
            .state()
            .cells()
            .iter()
            .map(|s| s.conserved)
            .collect::<Vec<_>>();
        (q, step.ledger)
    };
    let (_, standard) = smooth.step_with_face_ledger(1. / 1024.).unwrap();
    assert!(smooth.cells().iter().map(|s| s.conserved).eq(trial));
    assert_eq!(ledger.interval(), standard.interval());
    for (&k, row) in ledger.faces() {
        assert_eq!(row.old.rate, standard.faces()[&k].old.rate);
        assert_eq!(row.predictor.rate, standard.faces()[&k].predictor.rate);
        assert_eq!(row.gcl_exchange, standard.faces()[&k].gcl_exchange);
    }
}

#[test]
fn failed_event_microstep_preserves_its_knot_and_physical_state() {
    let s = sites();
    let base = PeriodicMhd3::new(domain(), &s, flow(&s), model(), init).unwrap();
    assert!(
        base.event_branch(DyadicClock3::new(1., 1., 1.).unwrap(), 8, &[])
            .is_err()
    );
    let clock = DyadicClock3::new(0., 512. * base.timestep_limit(), 1.).unwrap();
    let mut branch = base.event_branch(clock, 8, &[]).unwrap();
    let epoch = branch.state().geometry().epoch();
    for _ in 0..2 {
        assert!(matches!(branch.advance(),Err(e) if e.to_string().contains("old-stage CFL")));
        assert_eq!(branch.state().time(), 0.);
        assert_eq!(branch.state().geometry().epoch(), epoch);
        assert!(
            branch
                .state()
                .cells()
                .iter()
                .zip(base.cells())
                .all(|(a, b)| a.conserved == b.conserved
                    && a.potential == b.potential
                    && a.phi == b.phi)
        );
    }
}

#[test]
fn private_irregular_trial_rebuilds_geometry_and_closes_uniform_material_budgets() {
    let mut s = sites();
    for (g, line) in s
        .iter_mut()
        .zip(include_str!("../fixtures/m2c_shared_jitter.bits").lines())
    {
        let coords = line
            .split_whitespace()
            .map(|w| f64::from_bits(u64::from_str_radix(w, 16).unwrap()))
            .collect::<Vec<_>>();
        g.position = coords.try_into().unwrap();
    }
    let base = PeriodicMhd3::new(domain(), &s, flow(&s), model(), init).unwrap();
    let clock = DyadicClock3::new(0., 1. / 16., 1.).unwrap();
    let mut branch = base.event_branch(clock, 8, &[]).unwrap();
    let first = branch.advance().unwrap().unwrap();
    let final_state = branch.state();
    assert!(
        base.geometry()
            .cells()
            .iter()
            .zip(final_state.geometry().cells())
            .any(|(a, b)| (a.volume - b.volume).abs() > 1e-9)
    );
    let total = |states: &[CellState3]| {
        states.iter().fold([0.; 5], |mut q, c| {
            for (a, b) in q.iter_mut().zip(c.conserved) {
                *a += b;
            }
            q
        })
    };
    assert!(
        total(final_state.cells())
            .into_iter()
            .zip(total(base.cells()))
            .zip(base.conservation_scales())
            .all(|((a, b), scale)| (a - b).abs() < 1e-10 * scale)
    );
    for p in final_state.primitives() {
        assert!((p.density - 1.).abs() < 1e-10 && (p.pressure - 1.).abs() < 1e-10);
    }
    assert!(
        first.report.predictor.max_gcl_residual < 1e-12
            && first.report.corrector.max_gcl_residual < 1e-12
    );
    assert_eq!(base.time(), 0.);
}

#[test]
fn candidate_event_plan_reaches_a_weighted_stage_on_the_actual_branch() {
    let sites = sites();
    let base = PeriodicMhd3::new(domain(), &sites, flow(&sites), model(), init).unwrap();
    let epoch = base.geometry().epoch();
    let clock = DyadicClock3::new(0., 1. / 16., 1.).unwrap();
    let limits = CertifiedEventLimits3 {
        max_owner_images: 100_000,
        topology: FaceTopologyLimits3 {
            fraction_bits: 52,
            max_minors: 80_000,
            max_root_occurrences: 16_000,
            max_basis_checks: 20_000_000,
        },
        max_candidate_clouds: 1,
    };
    let full = base.plan_certified_event(clock, limits).unwrap();
    let plan = base
        .plan_certified_event_indexed_witnesses(clock, limits)
        .unwrap();
    assert_eq!(plan.candidate_clouds(), full.candidate_clouds());
    assert_eq!(plan.witnesses().len(), full.witnesses().len());
    for (local, complete) in plan.witnesses().iter().zip(full.witnesses()) {
        assert_eq!(local.face, complete.face);
        assert_eq!(local.component, complete.component);
        assert_eq!(local.stage, complete.stage);
        assert_eq!(local.root_bounds, complete.root_bounds);
        assert_eq!(local.root_fraction_bits, complete.root_fraction_bits);
        assert_eq!(local.rejected, complete.rejected);
    }
    for level in [8, 9, 10] {
        assert_eq!(
            plan.refinement_intervals(level).unwrap(),
            full.refinement_intervals(level).unwrap()
        );
    }
    let rest = sites.iter().map(|g| (g.id, [0.; 3])).collect();
    let other_path =
        PeriodicMhd3::plan_indexed_event_geometry(base.geometry(), &rest, clock, limits).unwrap();
    assert!(matches!(
        base.certified_event_branch(8, &other_path),
        Err(error) if error.to_string() == "event plan belongs to a different prescribed velocity"
    ));
    let middle = clock.ticks() / 2;
    assert_eq!(plan.witnesses().len(), base.geometry().faces().len());
    assert!(
        plan.witnesses()
            .iter()
            .all(|w| w.stage.tick == middle && w.component == 0 && w.rejected.is_empty())
    );
    let mut branch = base.certified_event_branch(8, &plan).unwrap();
    loop {
        let step = branch.advance().unwrap().unwrap();
        if step.interval.end.tick == middle {
            assert!(step.interval.endpoint_weight > 0.);
            assert_eq!(
                step.ledger.interval()[1],
                clock.stage(middle).unwrap().time_arg
            );
            for w in plan.witnesses() {
                let integrated = step.ledger.faces()[&w.face];
                assert!(integrated.predictor.area > 0.);
                assert!(integrated.predictor.rate.into_iter().all(f64::is_finite));
            }
            assert!(
                step.report.predictor.max_gcl_residual <= 1e-12
                    && step.report.corrector.max_gcl_residual <= 1e-12
            );
            break;
        }
    }
    assert_eq!(base.geometry().epoch(), epoch);
    assert_eq!(base.time(), 0.);
    let other = PeriodicMhd3::new(domain(), &sites, flow(&sites), model(), init).unwrap();
    assert!(other.certified_event_branch(8, &plan).is_err());
}

fn refinement_plan(base: &PeriodicMhd3, clock: DyadicClock3) -> CertifiedEventPlan3 {
    base.plan_certified_event(
        clock,
        CertifiedEventLimits3 {
            max_owner_images: 100_000,
            topology: FaceTopologyLimits3 {
                fraction_bits: 52,
                max_minors: 80_000,
                max_root_occurrences: 16_000,
                max_basis_checks: 20_000_000,
            },
            max_candidate_clouds: 1,
        },
    )
    .unwrap()
}

#[test]
fn certified_refinements_compare_three_complete_private_branches() {
    let sites = sites();
    let base = PeriodicMhd3::new(domain(), &sites, flow(&sites), model(), init).unwrap();
    let epoch = base.geometry().epoch();
    let clock = DyadicClock3::new(0., 1. / 16., 1.).unwrap();
    let plan = refinement_plan(&base, clock);

    let mut previous = [0; 3];
    let mut recorded = [0; 3];
    let mut geometry_at_tick = BTreeMap::new();
    let mut middle_frames = Vec::new();
    let flux_words = |step: &EventStep3| {
        step.ledger
            .faces()
            .iter()
            .map(|(&face, row)| {
                let words = [
                    row.old.area,
                    row.predictor.area,
                    row.predictor_raw_swept_volume,
                    row.predictor_swept_volume_correction,
                    row.raw_swept_volume,
                    row.swept_volume_correction,
                ]
                .into_iter()
                .chain(row.old.rate)
                .chain(row.predictor.rate)
                .chain(row.predictor_gcl_exchange)
                .chain(row.gcl_exchange)
                .map(f64::to_bits)
                .collect::<Vec<_>>();
                (face, words)
            })
            .collect::<Vec<_>>()
    };
    let report = base
        .review_event_refinements(&plan, |level, step, trial| {
            let i = usize::from(level - 8);
            assert_eq!(step.interval.begin.tick, previous[i]);
            assert_eq!(trial.time().to_bits(), step.interval.end.time_arg.to_bits());
            assert_eq!(
                step.ledger.interval(),
                [step.interval.begin.time_arg, trial.time()]
            );
            assert_eq!(step.predictor.cells.len(), sites.len());
            previous[i] = step.interval.end.tick;
            recorded[i] += 1;
            let current = trial.geometry().epoch();
            assert_eq!(step.ledger.geometry_epochs()[1], current);
            if let Some(shared) = geometry_at_tick.insert(previous[i], current) {
                assert_eq!(current, shared);
            }
            if level == 9 {
                middle_frames.push((
                    previous[i],
                    flux_words(step),
                    trial.checkpoint_bytes(b"certified level 9")?,
                ));
            }
            Ok(())
        })
        .unwrap();
    assert_eq!(recorded, [256, 512, 1024]);
    assert_eq!(geometry_at_tick.len(), recorded[2]);
    println!(
        "physical intervals={} distinct_endpoint_geometries={}",
        recorded.into_iter().sum::<usize>(),
        geometry_at_tick.len()
    );
    assert_eq!(previous, [clock.ticks(); 3]);
    assert!(report.within_candidate_tolerance, "{report:?}");
    assert_eq!(report.branches.map(|branch| branch.intervals), recorded);
    let faces = base.geometry().faces().len();
    assert_eq!(
        report.pairs.map(|pair| pair.exchange.face_bins),
        [faces * 512, faces * 1024]
    );
    let mut separate_intervals = 0;
    let separate = base
        .review_event_refinement(9, &plan, |step, trial| {
            let (tick, words, checkpoint) = &middle_frames[separate_intervals];
            assert_eq!(step.interval.end.tick, *tick);
            assert_eq!(&flux_words(step), words);
            assert_eq!(&trial.checkpoint_bytes(b"certified level 9")?, checkpoint);
            separate_intervals += 1;
            Ok(())
        })
        .unwrap();
    assert_eq!(separate_intervals, recorded[1]);
    assert_eq!(separate.intervals, separate_intervals);
    assert_eq!(separate.end_tick, clock.ticks());
    assert!(
        base.review_event_refinement(7, &plan, |_, _| unreachable!())
            .is_err()
    );
    assert_eq!(base.geometry().epoch(), epoch);
    assert_eq!(base.time().to_bits(), 0_f64.to_bits());
}

#[test]
fn event_commit_preserves_the_original_on_failure_and_selects_only_the_reviewed_fine_state() {
    let sites = sites();
    let expected = model();
    let mut base = PeriodicMhd3::new(domain(), &sites, flow(&sites), expected, init).unwrap();
    let clock = DyadicClock3::new(0., 1. / 16., 1.).unwrap();
    let plan = refinement_plan(&base, clock);
    let initial_epoch = base.geometry().epoch();
    let initial = base.checkpoint_bytes(b"atomic event control").unwrap();

    let record_failure = base
        .review_and_commit_event_refinements(
            &plan,
            |_, _, _| Err("could not record the first interval".into()),
            |_, _| unreachable!(),
        )
        .unwrap_err();
    assert_eq!(
        record_failure.to_string(),
        "could not record the first interval"
    );
    let review_failure = base
        .review_and_commit_event_refinements(
            &plan,
            |_, _, _| Ok(()),
            |report, fine| {
                assert_eq!(fine.time(), 1. / 16.);
                assert!(report.within_candidate_tolerance);
                Err("independent review withheld".into())
            },
        )
        .unwrap_err();
    assert_eq!(review_failure.to_string(), "independent review withheld");
    assert_eq!(base.geometry().epoch(), initial_epoch);
    assert_eq!(
        base.checkpoint_bytes(b"atomic event control").unwrap(),
        initial
    );

    let volumes = |sim: &PeriodicMhd3| {
        sim.geometry()
            .cells()
            .iter()
            .map(|cell| (cell.generator.id, cell.volume))
            .collect::<BTreeMap<_, _>>()
    };
    let mut old_volumes = volumes(&base);
    let mut reviewed_checkpoint = None;
    let report = base
        .review_and_commit_event_refinements(
            &plan,
            |level, step, trial| {
                if level == 10 {
                    let new_volumes = volumes(trial);
                    let largest =
                        step.ledger
                            .faces()
                            .iter()
                            .fold(0.0_f64, |largest, (face, row)| {
                                let FaceKey3::Interior { lo, hi, .. } = face else {
                                    unreachable!("periodic face");
                                };
                                let min_volume = old_volumes[lo]
                                    .min(old_volumes[hi])
                                    .min(new_volumes[lo])
                                    .min(new_volumes[hi]);
                                largest.max(row.swept_volume_correction.abs() / min_volume)
                            });
                    assert_eq!(step.report.corrector.max_relative_sweep_correction, largest);
                    old_volumes = new_volumes;
                }
                Ok(())
            },
            |report, fine| {
                assert!(report.within_candidate_tolerance);
                assert_eq!(report.branches[2].end_tick, clock.ticks());
                assert!(report.branches[2].max_relative_corrector_sweep <= 1e-4);
                for gas in fine.primitives() {
                    assert!((gas.density - 1.).abs() <= 1e-10);
                    assert!((gas.pressure - 1.).abs() <= 1e-10);
                    assert!(
                        gas.velocity
                            .into_iter()
                            .zip(expected.reference_velocity)
                            .chain(gas.magnetic.into_iter().zip(expected.mean_field))
                            .all(|(value, reference)| (value - reference).abs() <= 1e-10)
                    );
                }
                reviewed_checkpoint = Some(fine.checkpoint_bytes(b"atomic event control")?);
                Ok(())
            },
        )
        .unwrap();
    assert!(report.within_candidate_tolerance);
    assert_ne!(base.geometry().epoch(), initial_epoch);
    assert_eq!(base.time(), 1. / 16.);
    let accepted = base.checkpoint_bytes(b"atomic event control").unwrap();
    assert_eq!(Some(&accepted), reviewed_checkpoint.as_ref());
    assert!(
        base.review_and_commit_event_refinements(
            &plan,
            |_, _, _| unreachable!(),
            |_, _| unreachable!()
        )
        .is_err()
    );
    assert_eq!(
        base.checkpoint_bytes(b"atomic event control").unwrap(),
        accepted
    );
}

/// Exercise the synchronous event protocol on a smooth compression with
/// known exact material state. A real face birth or death needs its own
/// independently certified exposure history.
#[test]
fn mixed_clocks_bracket_a_reviewed_synchronous_interval() -> Result<()> {
    use mhd_vector_pot::moving3::local_steps::MovingSteps3;
    const H: f64 = 1. / 256.;
    const TAG: &[u8] = b"reviewed clock switch";

    fn mixed_interval(run: &mut MovingSteps3) -> Result<()> {
        let mut pending = false;
        let mut commits = 0;
        loop {
            let r = run.advance()?;
            assert_eq!(r.event.cells_per_bin, [18, 9, 0, 0]);
            commits += r.event.committed_cells;
            pending |= run.pending_cells() > 0;
            if r.event.synchronized {
                break;
            }
        }
        assert!(pending);
        assert_eq!(commits, 36);
        assert_eq!(run.pending_cells(), 0);
        Ok(())
    }

    fn check_material(sim: &PeriodicMhd3) {
        let expected = model();
        for gas in sim.primitives() {
            assert!((gas.density - 1.).abs() < 1e-10 && (gas.pressure - 1.).abs() < 1e-10);
            for (actual, reference) in gas
                .velocity
                .into_iter()
                .zip(expected.reference_velocity)
                .chain(gas.magnetic.into_iter().zip(expected.mean_field))
            {
                assert!((actual - reference).abs() < 1e-10);
            }
        }
    }

    let generators = sites();
    let gas = PeriodicMhd3::new(domain(), &generators, flow(&generators), model(), init)?;
    let caps = (0..27)
        .map(|i| if i % 3 == 1 { H / 2. } else { H })
        .collect();
    let mut run = MovingSteps3::new(gas, MeshMotion3::Prescribed, 3. * H, H, 100_000)?
        .with_cell_step_caps(caps)?;
    mixed_interval(&mut run)?;
    assert_eq!(run.synchronized().time(), H);
    check_material(run.synchronized());
    let before = run.checkpoint_bytes(TAG)?;
    let limits = CertifiedEventLimits3 {
        max_owner_images: 100_000,
        topology: FaceTopologyLimits3 {
            fraction_bits: 52,
            max_minors: 80_000,
            max_root_occurrences: 16_000,
            max_basis_checks: 20_000_000,
        },
        max_candidate_clouds: 1,
    };
    let failed = run
        .advance_reviewed_event(
            H,
            limits,
            |_, _, _| Ok(()),
            |_, _| Err("withheld mixed review".into()),
        )
        .unwrap_err();
    assert_eq!(failed.to_string(), "withheld mixed review");
    assert_eq!(run.checkpoint_bytes(TAG)?, before);
    let mut counts = [0usize; 3];
    let mut reviewed = None;
    let report = run.advance_reviewed_event(
        H,
        limits,
        |level, step, trial| {
            counts[usize::from(level - 8)] += 1;
            assert!(step.interval.step_arg <= H / 2.);
            assert_eq!(trial.time(), step.interval.end.time_arg);
            assert!(
                step.report.predictor.max_gcl_residual <= 1e-12
                    && step.report.corrector.max_gcl_residual <= 1e-12
            );
            check_material(trial);
            Ok(())
        },
        |r, fine| {
            assert!(r.within_candidate_tolerance);
            assert_eq!(fine.time(), 2. * H);
            reviewed = Some(fine.checkpoint_bytes(TAG)?);
            Ok(())
        },
    )?;
    assert_eq!(counts, [256, 512, 1024]);
    assert_eq!(counts, report.branches.map(|b| b.intervals));
    assert_eq!(reviewed, Some(run.synchronized().checkpoint_bytes(TAG)?));
    let checkpoint = run.checkpoint_bytes(TAG)?;
    let (mut restart, tag) = MovingSteps3::from_checkpoint(&checkpoint)?;
    assert_eq!(tag, TAG);
    assert_eq!(restart.checkpoint_bytes(TAG)?, checkpoint);
    mixed_interval(&mut run)?;
    mixed_interval(&mut restart)?;
    assert!(run.is_finished() && restart.is_finished());
    check_material(run.synchronized());
    assert_eq!(run.checkpoint_bytes(TAG)?, restart.checkpoint_bytes(TAG)?);
    Ok(())
}

// Stop as soon as both fast and slow owner boundaries have occurred. A
// recorder rejection must discard the entire private three-level trial.
#[test]
fn local_event_registers_close_by_owner_and_roll_back_on_record_error() -> Result<()> {
    use local_steps::MovingSteps3;
    let sites = sites();
    let base = PeriodicMhd3::new(domain(), &sites, flow(&sites), model(), init)?;
    let dt = 1. / 256.;
    let limits = CertifiedEventLimits3 {
        max_owner_images: 100_000,
        topology: FaceTopologyLimits3 {
            fraction_bits: 52,
            max_minors: 80_000,
            max_root_occurrences: 16_000,
            max_basis_checks: 20_000_000,
        },
        max_candidate_clouds: 1,
    };
    let caps = (0..27)
        .map(|i| if i % 3 == 1 { dt / 2. } else { dt })
        .collect();
    let mut run = MovingSteps3::new(base, MeshMotion3::Prescribed, dt, dt, 100_000)?
        .with_cell_step_caps(caps)?;
    let before = run.checkpoint_bytes(b"clocks")?;
    let mut observed = [0; 3];
    let error = run
        .advance_reviewed_local_event(
            dt,
            limits,
            |level, step, sim| {
                let i = usize::from(level - 8);
                observed[i] += 1;
                let c = step.clocks.as_ref().unwrap();
                assert_eq!(c.births + c.deaths, 0);
                assert!(c.mixed_faces > 0);
                for (j, gas) in sim.primitives().iter().enumerate() {
                    let fast = j % 3 == 1;
                    assert_eq!(c.committed[j], fast || observed[i] % 2 == 0);
                    assert_eq!(c.pending[j] == [0.; 5], c.committed[j]);
                    assert!((gas.density - 1.).abs() < 1e-10 && (gas.pressure - 1.).abs() < 1e-10);
                }
                if observed[2] == 2 {
                    return Err("stop after slow close".into());
                }
                Ok(())
            },
            |_, _| panic!("rejected before review"),
        )
        .unwrap_err();
    assert_eq!(error.to_string(), "stop after slow close");
    assert_eq!(observed, [1, 1, 2]);
    assert_eq!(before, run.checkpoint_bytes(b"clocks")?);
    Ok(())
}

fn contact_budget() -> CertifiedEventLimits3 {
    CertifiedEventLimits3 {
        max_owner_images: 100_000,
        topology: FaceTopologyLimits3 {
            fraction_bits: 52,
            max_minors: 80_000,
            max_root_occurrences: 16_000,
            max_basis_checks: 20_000_000,
        },
        max_candidate_clouds: 0,
    }
}

const ROUTING_DT: f64 = 1. / 256.;

fn routing_case(crossing: bool) -> Result<local_steps::MovingSteps3> {
    let dt = ROUTING_DT;
    let mut generators = sites();
    let speed = if crossing {
        generators[13].position[0] -= dt / 16.;
        let mut speed: BTreeMap<_, _> = generators.iter().map(|g| (g.id, [0.; 3])).collect();
        speed.get_mut(&generators[13].id).unwrap()[0] = 0.125;
        speed
    } else {
        flow(&generators)
    };
    let caps: Vec<_> = (0..27)
        .map(|i| if i % 3 == 1 { dt / 2. } else { dt })
        .collect();
    let sim = PeriodicMhd3::new(domain(), &generators, speed, model(), init)?;
    local_steps::MovingSteps3::new(sim, MeshMotion3::Prescribed, dt, dt, 100_000)?
        .with_cell_step_caps(caps)
}

#[test]
fn automatic_event_routing_preserves_smooth_ticks_and_budget_errors() -> Result<()> {
    use local_steps::{MovingAdvance3, MovingSteps3};
    let limits = contact_budget();
    let mut ordinary = routing_case(false)?;
    let (mut routed, _) = MovingSteps3::from_checkpoint(&ordinary.checkpoint_bytes(b"")?)?;
    while !ordinary.is_finished() {
        let expected = ordinary.advance()?;
        let MovingAdvance3::Tick(actual) = routed.advance_resolving_events(
            limits,
            |_, _, _| panic!("smooth event record"),
            |_, _| panic!("smooth review"),
        )?
        else {
            panic!("unexpected topology route")
        };
        assert_eq!(expected, *actual);
        assert_eq!(
            ordinary.checkpoint_bytes(b"")?,
            routed.checkpoint_bytes(b"")?
        );
    }
    let mut crossing = routing_case(true)?;
    let initial = crossing.checkpoint_bytes(b"original")?;
    let e = crossing
        .advance_resolving_events(
            limits,
            |_, _, _| panic!("unplanned record"),
            |_, _| panic!("unplanned review"),
        )
        .unwrap_err();
    assert!(
        matches!(
            e.downcast_ref::<GeometryError3>(),
            Some(GeometryError3::ResourceLimit("materialized event clouds"))
        ),
        "{e:?}"
    );
    assert_eq!(initial, crossing.checkpoint_bytes(b"original")?);
    Ok(())
}

#[test]
fn kick_event_windows_preserve_ordinary_hydro_and_roll_back_contact_failure() -> Result<()> {
    use local_steps::{MovingAdvance3, MovingSteps3};
    let limits = contact_budget();
    let dt = ROUTING_DT;
    let mut plain = routing_case(false)?;
    let (mut routed, _) = MovingSteps3::from_checkpoint(&plain.checkpoint_bytes(b"")?)?;
    let force = |s: &PeriodicMhd3| Ok(vec![[0.125, -s.time(), 0.]; s.cells().len()]);
    let expected = plain.advance_kdk(dt, force)?;
    let actual = routed.advance_kdk_resolving_events(
        dt,
        limits,
        force,
        |_, _, _| panic!("unexpected event"),
        |_, _| panic!("unexpected review"),
    )?;
    assert_eq!(expected.opening, actual.opening);
    assert_eq!(expected.closing, actual.closing);
    assert_eq!(expected.events.len(), actual.events.len());
    for (tick, next) in expected.events.into_iter().zip(actual.events) {
        let MovingAdvance3::Tick(got) = next else {
            panic!("smooth step changed support")
        };
        assert_eq!(tick, *got);
    }
    assert_eq!(plain.checkpoint_bytes(b"")?, routed.checkpoint_bytes(b"")?);

    let mut crossing = routing_case(true)?;
    let parent = crossing.checkpoint_bytes(b"original")?;
    let mut calls = 0;
    let err = crossing
        .advance_kdk_resolving_events(
            dt,
            limits,
            |s| {
                calls += 1;
                force(s)
            },
            |_, _, _| panic!("unplanned record"),
            |_, _| panic!("unplanned review"),
        )
        .unwrap_err();
    assert!(matches!(
        err.downcast_ref::<GeometryError3>(),
        Some(GeometryError3::ResourceLimit("materialized event clouds"))
    ));
    assert_eq!(calls, 1);
    assert_eq!(parent, crossing.checkpoint_bytes(b"original")?);
    Ok(())
}

/// Displaced sites change neighbours inside the coarse intervals. The volume
/// correction must still close every cell and keep a uniform state uniform,
/// and the endpoint must be the one the certified branch reaches.
#[test]
fn sampled_intervals_cross_contacts_without_disturbing_a_uniform_state() {
    let mut s = sites();
    for (i, g) in s.iter_mut().enumerate() {
        for (k, x) in g.position.iter_mut().enumerate() {
            *x += 0.015 * (((5 * i + 3 * k) % 7) as f64 - 3.) / 3.;
        }
    }
    let base = PeriodicMhd3::new(domain(), &s, flow(&s), model(), init).unwrap();
    let clock = DyadicClock3::new(0., 1. / 16., 1.).unwrap();
    assert!(base.sampled_coarse_branch(8, clock).is_err());
    let mut branch = base.sampled_coarse_branch(4, clock).unwrap();
    let mut steps = 0;
    while let Some(step) = branch.advance().unwrap() {
        for stage in [&step.report.predictor, &step.report.corrector] {
            assert!(stage.max_gcl_residual <= 1e-12);
        }
        steps += 1;
    }
    assert_eq!(steps, 16);
    let end = branch.finish().unwrap();
    let keys = |sim: &PeriodicMhd3| -> std::collections::BTreeSet<_> {
        sim.geometry().faces().iter().map(|f| f.key).collect()
    };
    assert_ne!(keys(&base), keys(&end));
    for p in end.primitives() {
        assert!((p.density - 1.).abs() < 1e-10 && (p.pressure - 1.).abs() < 1e-10);
    }
}

/// Ranks as threads that exchange bytes through shared slots.
struct Team<'a> {
    slots: &'a [std::sync::Mutex<Vec<u8>>],
    barrier: &'a std::sync::Barrier,
    rank: usize,
}

impl Team<'_> {
    fn run<T: Send>(count: usize, work: impl Fn(&Team<'_>, usize) -> T + Sync) -> Vec<T> {
        let slots: Vec<_> = (0..count).map(|_| std::sync::Mutex::default()).collect();
        let barrier = std::sync::Barrier::new(count);
        std::thread::scope(|scope| {
            let (slots, barrier, work) = (&slots, &barrier, &work);
            let start = |rank| {
                scope.spawn(move || {
                    let team = Team {
                        slots,
                        barrier,
                        rank,
                    };
                    work(&team, rank)
                })
            };
            let threads: Vec<_> = (0..count).map(start).collect();
            threads.into_iter().map(|t| t.join().unwrap()).collect()
        })
    }

    fn gather(&self, bytes: Vec<u8>) -> Vec<Vec<u8>> {
        *self.slots[self.rank].lock().unwrap() = bytes;
        self.barrier.wait();
        let all = self.slots.iter().map(|s| s.lock().unwrap().clone());
        let all = all.collect();
        self.barrier.wait();
        all
    }

    /// Give every rank all rows, each a list of byte strings.
    fn rows(&self, row: &[Vec<u8>]) -> Vec<Vec<Vec<u8>>> {
        let mut out = Vec::new();
        for item in row {
            out.extend((item.len() as u64).to_le_bytes());
            out.extend(item);
        }
        let split = |bytes: Vec<u8>| {
            let (mut rest, mut items) = (&bytes[..], Vec::new());
            while !rest.is_empty() {
                let (n, tail) = rest.split_at(8);
                let (item, tail) =
                    tail.split_at(u64::from_le_bytes(n.try_into().unwrap()) as usize);
                items.push(item.to_vec());
                rest = tail;
            }
            items
        };
        self.gather(out).into_iter().map(split).collect()
    }
}

impl Exchange for Team<'_> {
    fn rank_count(&self) -> std::num::NonZeroUsize {
        self.slots.len().try_into().unwrap()
    }
    fn direct_messages(&self, out: &[Vec<u8>]) -> std::result::Result<Vec<Vec<u8>>, String> {
        let rows = self.rows(out).into_iter();
        Ok(rows.map(|mut row| row.swap_remove(self.rank)).collect())
    }
    fn agree_bytes(&self, bytes: &[u8]) -> std::result::Result<(), String> {
        let same = self.gather(bytes.to_vec()).iter().all(|b| b == bytes);
        same.then_some(()).ok_or_else(|| "ranks disagree".into())
    }
    fn exchange(
        &self,
        owners: &[usize],
        compute: &(dyn Fn(usize) -> std::result::Result<Vec<u8>, String> + Send + Sync),
    ) -> std::result::Result<Vec<Vec<u8>>, String> {
        let own = (0..owners.len()).filter(|&i| owners[i] == self.rank);
        let own = own
            .map(compute)
            .collect::<std::result::Result<Vec<_>, _>>()?;
        let mut rows: Vec<_> = self.rows(&own).into_iter().map(Vec::into_iter).collect();
        Ok(owners.iter().map(|&r| rows[r].next().unwrap()).collect())
    }
}

/// Cells on their own clocks cross the same contacts. Totals must stay, all
/// cells must end together, and equal clocks must give the plain branch.
#[test]
fn sampled_cell_clocks_cross_contacts_and_reduce_to_the_plain_branch() {
    let mut s = sites();
    for (i, g) in s.iter_mut().enumerate() {
        for (k, x) in g.position.iter_mut().enumerate() {
            *x += 0.015 * (((5 * i + 3 * k) % 7) as f64 - 3.) / 3.;
        }
    }
    let wave = |x: f64| 0.05 * (std::f64::consts::TAU * x).sin();
    let base = PeriodicMhd3::new(domain(), &s, flow(&s), model(), |c| {
        let mut state = init(c)?;
        let x = c.generator.position;
        state.potential = [wave(x[1]), wave(x[2]), wave(x[0])].map(|a| a * c.volume);
        state.conserved[4] += c.volume * wave(x[0]);
        Ok(state)
    })
    .unwrap();
    let clock = DyadicClock3::new(0., 1. / 32., 1.).unwrap();
    let step = 1. / 512.;
    let n = base.cells().len();
    let mut plain = base.sampled_coarse_branch(4, clock).unwrap();
    while plain.advance().unwrap().is_some() {}
    let plain = plain.finish().unwrap();
    let equal = base
        .advance_sampled_clocks(4, clock, &vec![step; n], None)
        .unwrap();
    let bytes = |x: &PeriodicMhd3| x.checkpoint_bytes(b"").unwrap();
    assert!(bytes(&plain) == bytes(&equal.state));
    assert!(
        equal
            .steps
            .iter()
            .all(|(_, c)| c.committed.iter().all(|&x| x))
    );

    let mut caps = vec![1.; n];
    caps[..6].fill(step);
    let mixed = base.advance_sampled_clocks(4, clock, &caps, None).unwrap();
    assert_eq!(mixed.steps.len(), 16);
    let last = &mixed.steps[15].1;
    assert!(last.committed.iter().all(|&x| x) && last.pending.iter().flatten().all(|&x| x == 0.));
    assert!(mixed.steps.iter().any(|(_, c)| c.pending_changes > 0));
    for k in 0..5 {
        let sum = |x: &PeriodicMhd3| x.cells().iter().map(|c| c.conserved[k]).sum::<f64>();
        assert!((sum(&mixed.state) - sum(&base)).abs() < 1e-13);
    }
    // Two and three ranks own the cells, and hand waiting ones over.
    for count in [2, 3] {
        let runs = Team::run(count, |team, rank| {
            let ranks = SampledRanks3 { layout: team, rank };
            base.advance_sampled_clocks(4, clock, &caps, Some(ranks))
                .unwrap()
        });
        assert!(runs.iter().all(|r| bytes(&r.state) == bytes(&mixed.state)));
        let sum = |f: fn(&Migration3) -> usize| runs.iter().map(|r| f(&r.migration)).sum::<usize>();
        assert!(sum(|m| m.sent_pending) > 0 && sum(|m| m.sent) == sum(|m| m.received));
    }
    let gap = |a: &PeriodicMhd3| {
        a.primitives()
            .iter()
            .zip(plain.primitives())
            .map(|(a, b)| (a.pressure - b.pressure).abs())
            .fold(0., f64::max)
    };
    let gap = gap(&mixed.state);
    assert!(gap > 0. && gap < 1e-4, "{gap:e}");
}

#[test]
fn one_pass_projection_agrees_with_two_passes_on_deforming_cells_and_restarts() {
    use mhd_vector_pot::moving3::InductionCorrection3;
    let (two, plain) = displaced_wave(sites(), InductionCorrection3::MeshScaledResidual, 1);
    let method = InductionCorrection3::MeshScaledResidualOnePass;
    let (one, iterations) = displaced_wave(sites(), method, 1);
    let (team, _) = displaced_wave(sites(), method, 4);
    assert!(plain > 0 && iterations > 0);
    assert_same_field_and_restart(&one, &team, &two, method);
}

/// The lattice average needs four cells along each side.
#[test]
fn lattice_projection_agrees_with_the_diagonal_one_on_deforming_cells_and_restarts() {
    use mhd_vector_pot::moving3::InductionCorrection3;
    let cube = || -> Vec<Generator3> {
        let turn = |j: usize, k: usize| ((29 * j + 53 * k + 1) as f64 * 0.618_033_988_75).fract();
        (0..64)
            .map(|j| Generator3 {
                id: SampleKey3::from_words(7, j as u64, Image3::ZERO).owner,
                position: std::array::from_fn(|k| {
                    let cell = [j / 16, (j / 4) % 4, j % 4][k] as f64;
                    (cell + 0.4 + 0.2 * turn(j, k)) / 4.
                }),
                winding: Image3::ZERO,
            })
            .collect()
    };
    let (slow, many) = displaced_wave(cube(), InductionCorrection3::MeshScaledResidualOnePass, 1);
    let method = InductionCorrection3::MeshScaledResidualLattice;
    let (fast, fewer) = displaced_wave(cube(), method, 1);
    let (team, _) = displaced_wave(cube(), method, 4);
    assert!(fewer > 0 && fewer < many, "{fewer} {many}");
    assert_same_field_and_restart(&fast, &team, &slow, method);
}

/// One macro interval of a wave on displaced deforming cells, with the
/// iterations of its closing solves.
fn displaced_wave(
    mut s: Vec<Generator3>,
    correction: mhd_vector_pot::moving3::InductionCorrection3,
    threads: usize,
) -> (PeriodicMhd3, usize) {
    use mhd_vector_pot::moving3::CoupledMethods3;
    for (i, g) in s.iter_mut().enumerate() {
        for (k, x) in g.position.iter_mut().enumerate() {
            *x += 0.015 * (((5 * i + 3 * k) % 7) as f64 - 3.) / 3.;
        }
    }
    let wave = |x: f64| 0.05 * (std::f64::consts::TAU * x).sin();
    moving_mesh::parallel::with_threads(threads, || {
        let methods = CoupledMethods3 {
            correction,
            ..CoupledMethods3::default()
        };
        let start = PeriodicMhd3::from_conserved_integrals_with_methods(
            domain(),
            &s,
            flow(&s),
            model(),
            methods,
            |g, h| {
                let c = &g.cells()[h.index() as usize];
                let mut state = init(c)?;
                let x = c.generator.position;
                state.potential = [wave(x[1]), wave(x[2]), wave(x[0])].map(|a| a * c.volume);
                Ok(state)
            },
        )
        .unwrap();
        let clock = DyadicClock3::new(0., 1. / 64., 1.).unwrap();
        let mut branch = start.sampled_coarse_branch(3, clock).unwrap();
        let mut iterations = 0;
        while let Some(step) = branch.advance().unwrap() {
            iterations += step.report.corrector.solve.iterations;
        }
        (branch.finish().unwrap(), iterations)
    })
    .unwrap()
}

/// `found` and `team` differ only in threads, `reference` in the solver.
fn assert_same_field_and_restart(
    found: &PeriodicMhd3,
    team: &PeriodicMhd3,
    reference: &PeriodicMhd3,
    method: mhd_vector_pot::moving3::InductionCorrection3,
) {
    let peak = |f: &[[f64; 3]]| f.iter().flatten().fold(0_f64, |a, x| a.max(x.abs()));
    for (a, b) in found.field().iter().zip(reference.field()) {
        for (x, y) in a.iter().zip(b) {
            assert!((x - y).abs() <= 1e-9 * peak(reference.field()), "{x} {y}");
        }
    }
    let saved = found.checkpoint_bytes(b"solver").unwrap();
    assert_eq!(saved, team.checkpoint_bytes(b"solver").unwrap());
    let (restored, metadata) = PeriodicMhd3::from_checkpoint(&saved).unwrap();
    assert_eq!(metadata, b"solver");
    assert_eq!(restored.induction_correction(), method);
    assert_eq!(restored.checkpoint_bytes(b"solver").unwrap(), saved);
}

/// A site drifts from slightly above the lower seam to slightly below it. Its
/// exact position has no binary64 value there, so only the sampled branch
/// continues. The same wave moved by half a box crosses nothing.
#[test]
fn sampled_intervals_cross_the_lower_seam_like_the_displaced_wave() {
    let mut s = sites();
    for (i, g) in s.iter_mut().enumerate() {
        for (k, x) in g.position.iter_mut().enumerate() {
            *x += 0.015 * (((5 * i + 3 * k) % 7) as f64 - 3.) / 3.;
        }
        g.position[0] -= 0.108;
    }
    let mut velocity = flow(&s);
    for w in velocity.values_mut() {
        *w = [0.1 * w[1] - 0.5, 0.1 * w[2], 0.1 * w[0]];
    }
    let clock = |k| DyadicClock3::new(k as f64 / 16., 1. / 16., 1.).unwrap();
    let wave = |x: f64| 0.05 * (std::f64::consts::TAU * x).sin();
    let start = |shift: f64| {
        let mut moved = s.clone();
        for g in &mut moved {
            g.position[0] += shift;
            if g.position[0] >= 1. {
                g.position[0] -= 1.;
            }
        }
        let initial = |c: &CellGeometry3| {
            let mut state = init(c)?;
            let x = c.generator.position;
            state.potential = [wave(x[1]), wave(x[2]), wave(x[0] - shift)].map(|a| a * c.volume);
            Ok(state)
        };
        PeriodicMhd3::new(domain(), &moved, velocity.clone(), model(), initial).unwrap()
    };
    let run = |mut sim: PeriodicMhd3| {
        for k in 0..2 {
            let mut branch = sim.sampled_coarse_branch(4, clock(k)).unwrap();
            while let Some(step) = branch.advance().unwrap() {
                for stage in [&step.report.predictor, &step.report.corrector] {
                    assert!(stage.max_gcl_residual <= 1e-12);
                }
            }
            let end = branch.finish().unwrap();
            let saved = end.checkpoint_bytes(b"seam").unwrap();
            sim = PeriodicMhd3::from_checkpoint(&saved).unwrap().0;
            assert_eq!(sim.checkpoint_bytes(b"seam").unwrap(), saved);
        }
        sim
    };
    let base = start(0.);
    let mut strict = base.event_branch(clock(0), 8, &[]).unwrap();
    let stopped = loop {
        match strict.advance() {
            Ok(Some(_)) => (),
            Ok(None) => panic!("no site crossed the seam"),
            Err(e) => break e.to_string(),
        }
    };
    assert!(stopped.contains("periodic cloud recenter"), "{stopped}");
    let crossed = run(base);
    let control = run(start(0.5));
    let winding = |sim: &PeriodicMhd3| -> usize {
        let cells = sim.geometry().cells().iter();
        cells.filter(|c| c.generator.winding.0[0] == -1).count()
    };
    assert!(winding(&crossed) >= 5);
    assert_eq!(winding(&control), 0);
    for (p, q) in crossed.primitives().iter().zip(control.primitives()) {
        assert!((p.density - q.density).abs() < 1e-9 && (p.pressure - q.pressure).abs() < 1e-9);
        for k in 0..3 {
            assert!((p.velocity[k] - q.velocity[k]).abs() < 1e-9);
            assert!((p.magnetic[k] - q.magnetic[k]).abs() < 1e-9);
        }
    }
}
