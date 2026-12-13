//! Short periodic face-birth, face-retirement and mixed-clock controls.
use mhd_core::{IdealGas, Primitive};
use mhd_vector_pot::{
    moving3::{
        event::{CertifiedEventLimits3, EventRefinementReport3, EventStep3},
        local_steps::{AdaptiveSteps3, MovingAdvance3, MovingSteps3},
        *,
    },
    operators3::independent_divergence,
};
use moving_mesh::three_d::{
    fit::{FitOrder3, SampleKey3},
    kinetic::contact::topology::FaceTopologyLimits3,
    operator_mesh::OperatorMesh3,
    *,
};
use std::collections::BTreeMap;

const H: f64 = 1. / 256.;
const SPEED: f64 = 0.125;
const MEAN: Vec3 = [0.25, -0.125, 0.5];
const TAG: &[u8] = b"event clocks v1";
const LIMITS: CertifiedEventLimits3 = CertifiedEventLimits3 {
    max_owner_images: 100_000,
    topology: FaceTopologyLimits3 {
        fraction_bits: 60,
        max_minors: 120_000,
        max_root_occurrences: 100_000,
        max_basis_checks: 50_000_000,
    },
    max_candidate_clouds: 128,
};

fn start(path: &str, field: &str, boost: Vec3) -> Result<MovingSteps3> {
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let phase = match path {
        "birth" => 0.,
        "death" => 1.,
        "cross" | "shear" => 0.375,
        "offset" | "fluid" | "lloyd" | "jitter" | "chain" => 0.375 + 1. / 2048.,
        "smooth" => 0.,
        _ => return Err("unknown path".into()),
    };
    let mut sites = Vec::new();
    let mut speeds = BTreeMap::new();
    let mut caps = Vec::new();
    let mut seed = 0x3271_a6bd_u32;
    for i in 0..27 {
        let id = SampleKey3::from_words(7, i as u64, Image3::ZERO).owner;
        let mut p = [i % 3, i / 3 % 3, i / 9].map(|j| [0.125, 0.4375, 0.8125][j]);
        if path == "jitter" {
            for x in &mut p {
                seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
                *x += (f64::from(seed >> 16) - 32768.) / 134_217_728.;
            }
        }
        let selected = if path == "shear" {
            i / 3 % 3 == 1
        } else {
            i == 13 && path != "smooth"
        };
        let mut w = boost;
        if selected {
            p[0] -= phase * H * SPEED;
            w[0] += SPEED;
        }
        sites.push(Generator3 {
            id,
            position: p,
            winding: Image3::ZERO,
        });
        speeds.insert(id, w);
        caps.push(if i % 3 == 1 { H / 2. } else { H });
    }
    let eos = IdealGas::new(5. / 3.)?;
    let v = std::array::from_fn(|k| [0.125, -0.0625, 0.25][k] + boost[k]);
    let motion = if matches!(path, "fluid" | "lloyd" | "jitter") {
        if field != "wave" {
            return Err("fluid test requires nonuniform gas".into());
        }
        MeshMotion3::Fluid(LloydConfig3 {
            iterations: usize::from(path != "fluid"),
            sound_speed_fraction: Some(0.01),
        })
    } else {
        MeshMotion3::Prescribed
    };
    let centre = sites[13].id;
    let sim = PeriodicMhd3::from_conserved_integrals_with_methods(
        domain,
        &sites,
        speeds,
        Model3 {
            eos,
            mean_field: MEAN,
            reference_velocity: v,
            field_scale: 1.,
        },
        CoupledMethods3 {
            magnetic: MagneticReconstruction3::PeriodicMetric,
            ..CoupledMethods3::default()
        },
        |geometry, owner| {
            let c = geometry.cell(owner)?;
            let p = c.generator.position;
            let a = if field == "wave" {
                (std::f64::consts::TAU * p[1]).sin()
            } else {
                0.
            };
            let gas = Primitive {
                velocity: if matches!(motion, MeshMotion3::Fluid(_)) {
                    [
                        boost[0] + if c.generator.id == centre { SPEED } else { 0. },
                        boost[1],
                        boost[2],
                    ]
                } else {
                    [v[0] + 0.01 * a, v[1], v[2]]
                },
                density: 1. + 0.03 * a,
                pressure: 1. + 0.02 * a,
                magnetic: MEAN,
            };
            Ok(CellState3 {
                conserved: eos.conservative(gas)?.map(|x| x * c.volume),
                potential: [0., 0., 0.001 * a],
                phi: 0.0001 * a,
            })
        },
    )?;
    let end = if path == "chain" { 2. * H } else { H };
    MovingSteps3::new(sim, motion, end, H, LIMITS.max_owner_images)?.with_cell_step_caps(caps)
}

#[derive(Default)]
struct Audit {
    intervals: usize,
    births: usize,
    deaths: usize,
    commits: usize,
    mixed: usize,
    deferred: usize,
    deferred_contacts: usize,
    max_error: f64,
    max_uniform: f64,
    prev: Vec<[f64; 5]>,
    pending: Vec<[f64; 5]>,
    tick: u32,
}

impl Audit {
    fn observe(
        &mut self,
        step: &EventStep3,
        state: &PeriodicMhd3,
        uniform: bool,
        boost: Vec3,
    ) -> Result<()> {
        let clocks = step.clocks.as_ref();
        if self.tick != step.interval.begin.tick {
            return Err("history gap".into());
        }
        self.tick = step.interval.end.tick;
        self.intervals += 1;
        if let Some(clocks) = clocks {
            self.mixed += clocks.mixed_faces;
        }
        let ids: BTreeMap<_, _> = state
            .geometry()
            .cells()
            .iter()
            .enumerate()
            .map(|(i, c)| (c.generator.id, i))
            .collect();
        for (face, r) in step.ledger.faces() {
            let FaceKey3::Interior { lo, hi, .. } = face else {
                return Err("wall".into());
            };
            self.births += usize::from(r.old.area == 0. && r.predictor.area > 0.);
            self.deaths += usize::from(r.old.area > 0. && r.predictor.area == 0.);
            if lo == hi {
                continue;
            }
            if (r.old.area == 0.) != (r.predictor.area == 0.)
                && clocks.is_some_and(|clocks| {
                    [ids[lo], ids[hi]]
                        .iter()
                        .any(|&i| !clocks.committed[i] && clocks.pending[i] != [0.; 5])
                })
            {
                self.deferred_contacts += 1;
            }
            // Independently integrate physical face rates and their geometric
            // correction. Never use the solver's cell increment as the oracle.
            for k in 0..5 {
                let x = step.interval.endpoint_weight * (r.old.rate[k] + r.predictor.rate[k])
                    + r.gcl_exchange[k];
                self.pending[ids[lo]][k] -= x;
                self.pending[ids[hi]][k] += x;
            }
        }
        let scales = state.conservation_scales();
        for (i, c) in state.cells().iter().enumerate() {
            let committed = clocks.is_none_or(|c| c.committed[i]);
            let pending = clocks.map_or([0.; 5], |c| c.pending[i]);
            for (k, scale) in scales.into_iter().enumerate() {
                let expected = self.prev[i][k] + self.pending[i][k];
                let error = (expected - c.conserved[k]).abs() / scale;
                if !error.is_finite() || error > 1e-10 {
                    return Err("face replay differs from gas".into());
                }
                self.max_error = self.max_error.max(error);
                let wanted = if committed { 0. } else { self.pending[i][k] };
                if (pending[k] - wanted).abs() > 1e-10 * scale {
                    return Err("pending replay".into());
                }
            }
            if committed {
                self.commits += 1;
                self.prev[i] = c.conserved;
                self.pending[i] = [0.; 5];
            } else if pending != [0.; 5] {
                self.deferred += 1;
            }
            if uniform {
                let q = state.primitives()[i];
                self.max_uniform = self
                    .max_uniform
                    .max((q.density - 1.).abs())
                    .max((q.pressure - 1.).abs());
                for k in 0..3 {
                    self.max_uniform = self
                        .max_uniform
                        .max((q.magnetic[k] - MEAN[k]).abs())
                        .max((q.velocity[k] - boost[k] - [0.125, -0.0625, 0.25][k]).abs());
                }
            }
        }
        if self.intervals % 256 == 0 {
            eprintln!(
                "at {} births={} deaths={}",
                self.intervals, self.births, self.deaths
            );
        }
        Ok(())
    }
}

/// At the event boundary insert one child. Resume a second copy from an
/// actual pending checkpoint and require equal edits and final native bytes.
fn follow_event(solver: MovingSteps3) -> Result<AdaptiveSteps3> {
    let mut run = AdaptiveSteps3::new(solver, 8, 17)?;
    let target = run.synchronized().geometry().cells()[13].generator.id;
    let split = run.adapt_with(1, |c, _, _| {
        if c.generator.id == target {
            CellAction3::Split
        } else {
            CellAction3::Keep
        }
    })?;
    let [insert] = split.as_slice() else {
        return Err("missing child".into());
    };
    if run.synchronized().cells().len() != 28 || insert.action != CellAction3::Split {
        return Err("incorrect insertion".into());
    }
    // The first half tick samples the fastest face midpoints. The next
    // tick posts them, leaving their slow neighbours with real transfers.
    let mid = run.advance()?;
    if mid.event.committed_faces != 0 || run.pending_cells() != 0 || run.is_synchronized() {
        return Err("unexpected commit at the first face midpoint".into());
    }
    let fast = run.advance()?;
    let pending = run.pending_cells();
    if pending == 0 || fast.event.committed_mixed_faces == 0 || run.is_synchronized() {
        return Err("no pending gas after insertion".into());
    }
    let checkpoint = run.checkpoint_bytes(TAG)?;
    let (mut restart, tag) = AdaptiveSteps3::from_checkpoint(&checkpoint)?;
    if tag != TAG || restart.checkpoint_bytes(TAG)? != checkpoint {
        return Err("pending checkpoint mismatch".into());
    }
    while !run.is_finished() {
        if run.advance()? != restart.advance()? {
            return Err("pending continuation mismatch".into());
        }
    }
    let retire = |trial: &mut AdaptiveSteps3| {
        trial.adapt_with(1, |c, _, _| {
            if c.generator.id == insert.site.id {
                CellAction3::Merge
            } else {
                CellAction3::Keep
            }
        })
    };
    let merge = retire(&mut run)?;
    let [remove] = merge.as_slice() else {
        return Err("missing retirement".into());
    };
    if !restart.is_finished()
        || !run.is_synchronized()
        || run.synchronized().time() != 2. * H
        || run.synchronized().cells().len() != 27
        || remove.action != CellAction3::Merge
        || remove.site.id != insert.site.id
        || merge != retire(&mut restart)?
        || run.checkpoint_bytes(TAG)? != restart.checkpoint_bytes(TAG)?
    {
        return Err("adaptive event continuation failed".into());
    }
    let worst = |edit: &CellEdit3| edit.budget.map(f64::abs).into_iter().fold(0., f64::max);
    println!(
        "EDIT {pending} {:.12e} {:.12e} {:.12e} {:.12e}",
        worst(insert),
        worst(remove),
        insert.magnetic_energy_change,
        remove.magnetic_energy_change
    );
    Ok(run)
}

fn run(path: &str, field: &str, chart: &str) -> Result<()> {
    let boost = match chart {
        "rest" | "sync" => [0.; 3],
        "boost" => [0.25, -0.125, 0.0625],
        _ => return Err("unknown frame".into()),
    };
    if !matches!(field, "uniform" | "wave") {
        return Err("unknown field".into());
    }
    let sync = chart == "sync";
    let mut solver = start(path, field, boost)?;
    let parent = solver.checkpoint_bytes(TAG)?;
    let mut audits: [Audit; 3] = std::array::from_fn(|_| Audit {
        prev: solver
            .synchronized()
            .cells()
            .iter()
            .map(|c| c.conserved)
            .collect(),
        pending: vec![[0.; 5]; 27],
        ..Audit::default()
    });
    let histories = std::cell::RefCell::new(&mut audits);
    let record = |level: u8, step: &EventStep3, state: &PeriodicMhd3| {
        if step.clocks.is_none() != sync {
            return Err("unexpected time integrator".into());
        }
        histories.borrow_mut()[usize::from(level - 8)].observe(
            step,
            state,
            field == "uniform",
            boost,
        )
    };
    let review = |r: &EventRefinementReport3, s: &PeriodicMhd3| -> Result<()> {
        if !r.within_candidate_tolerance || s.time() != H {
            return Err("invalid terminal state".into());
        }
        for (i, a) in histories.borrow().iter().enumerate() {
            if a.intervals != r.branches[i].intervals
                || a.max_uniform > 1e-10
                || a.pending.iter().any(|p| *p != [0.; 5])
                || (sync && (a.mixed != 0 || a.commits != a.intervals * 27 || a.deferred != 0))
                || (!sync
                    && (a.mixed == 0
                        || a.commits >= a.intervals * 27
                        || (path != "smooth" && a.deferred == 0)))
                || (path != "smooth" && path != "death" && a.births == 0)
                || (path != "smooth" && path != "birth" && a.deaths == 0)
                || (!sync
                    && matches!(path, "offset" | "fluid" | "lloyd" | "jitter" | "chain")
                    && a.deferred_contacts == 0)
            {
                return Err(format!(
                    "coverage level {} births={} deaths={} deferred={} contacts={} uniform={}",
                    i + 8,
                    a.births,
                    a.deaths,
                    a.deferred,
                    a.deferred_contacts,
                    a.max_uniform
                )
                .into());
            }
        }
        Ok(())
    };
    let result = if sync {
        solver.advance_reviewed_event(H, LIMITS, record, review)
    } else if path == "smooth" {
        solver.advance_reviewed_local_event(H, LIMITS, record, review)
    } else {
        solver
            .advance_resolving_events(LIMITS, record, review)
            .and_then(|outcome| match outcome {
                MovingAdvance3::Topology(report) => Ok(*report),
                MovingAdvance3::Tick(_) => Err("topology test followed the ordinary path".into()),
            })
    };
    if result.is_err() {
        assert_eq!(parent, solver.checkpoint_bytes(TAG)?);
    }
    let report = result?;
    for (i, a) in audits.iter().enumerate() {
        println!(
            "BRANCH {} {} {} {} {} {} {} {:.12e} {:.12e} {:.12e}",
            i + 8,
            a.intervals,
            a.births,
            a.deaths,
            a.commits,
            a.mixed,
            a.deferred,
            a.max_error,
            a.max_uniform,
            report.branches[i].max_gcl_residual
        );
        println!("CONTACTS {} {}", i + 8, a.deferred_contacts);
    }
    for pair in report.pairs {
        println!(
            "PAIR {:.12e} {:.12e} {:.12e}",
            pair.exchange.signed.into_iter().fold(0., f64::max),
            pair.endpoint.gas_max.into_iter().fold(0., f64::max),
            pair.endpoint.field_vector_max
        );
    }
    let bytes = solver.checkpoint_bytes(TAG)?;
    let (resume, tag) = MovingSteps3::from_checkpoint(&bytes)?;
    if solver.is_finished() != (path != "chain")
        || resume.is_finished() != solver.is_finished()
        || tag != TAG
        || resume.checkpoint_bytes(TAG)? != bytes
    {
        return Err("synchronized event restart differs".into());
    }
    let continued;
    let s = if path == "chain" {
        continued = follow_event(solver)?;
        continued.synchronized()
    } else {
        solver.synchronized()
    };
    let mesh = OperatorMesh3::from_validated(s.geometry())?;
    let fits = (0..27)
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(&mesh, s.field(), &fits)?;
    for (i, q) in s.primitives().iter().enumerate() {
        print!("CELL {i}");
        for v in [q.density, q.pressure]
            .into_iter()
            .chain((0..3).map(|k| q.velocity[k] - boost[k]))
            .chain(q.magnetic)
            .chain([div.cell_ls[i], div.face_mean[i], div.face_limited[i]])
            .chain(s.cells()[i].potential)
            .chain([s.cells()[i].phi])
        {
            if !v.is_finite() {
                return Err("nonfinite endpoint".into());
            }
            print!(" {v:.17e}");
        }
        println!();
    }
    println!("PASS {path} {field} {chart}");
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [path, field, chart, threads] = args.as_slice() else {
        return Err("expected path field chart threads".into());
    };
    moving_mesh::parallel::with_threads(threads.parse()?, || run(path, field, chart))?
}
