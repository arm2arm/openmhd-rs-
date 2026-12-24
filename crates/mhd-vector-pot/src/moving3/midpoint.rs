//! State-dependent periodic motion using a private Euler midpoint predictor
//! and one immutable certified linear path shared by the physical branches.

use super::{
    Epoch, Model3, PeriodicMhd3, PredictorState3, Result, SolveReport, StageUpdate, axpy,
    event::{CertifiedEventLimits3, CertifiedEventPlan3, EventRefinementReport3, EventStep3},
};
use mhd_core::{Primitive, dot};
use moving_mesh::three_d::{
    Generator3, GeometryEpoch3, ValidatedGeometry3, Vec3,
    kinetic::{
        clock::{DyadicClock3, StageTime3},
        frozen_periodic_cloud3, rounded_endpoint_velocities3, sampled_periodic_cloud3,
    },
    operator_mesh::CellId,
    sweeps::SharedSweeps3,
};
use std::collections::BTreeMap;

pub const PROFILE: &str = "midpoint-predicted-frozen-path-v1";
pub const ROUNDED_ENDPOINT_PROFILE: &str = "midpoint-rounded-endpoint-frozen-path-v1";

/// Select the continuous affine path after evaluating the same private predictor.
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub enum MidpointPath3 {
    #[default]
    PredictedVelocity,
    RoundedEndpoint,
}

impl MidpointPath3 {
    pub fn profile(self) -> &'static str {
        match self {
            Self::PredictedVelocity => PROFILE,
            Self::RoundedEndpoint => ROUNDED_ENDPOINT_PROFILE,
        }
    }
}

/// How the discarded half step places its sites.
#[derive(Clone, Copy, Eq, PartialEq)]
enum Half {
    Frozen,
    /// One Cartesian product with x-directed motion.
    Planar,
    /// Uniform steps without a certificate, rounded once at the lower seam.
    Sampled,
}

/// SM1 with alpha=1/4, or the separately named alpha=0 control.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum MeshMotionLaw3 {
    CentroidRegularized,
    FluidFollowingControl,
}

/// The discarded MF1 state and the velocities of the proposed MF2 path.
/// Midpoint cells, volumes and centroid offsets use the same persistent order.
#[derive(Debug)]
pub struct MidpointPrediction3 {
    pub law: MeshMotionLaw3,
    pub clock: DyadicClock3,
    pub stage: StageTime3,
    pub epoch: GeometryEpoch3,
    pub generators: Vec<Generator3>,
    pub volumes: Vec<f64>,
    pub centroid_offsets: Vec<Vec3>,
    pub midpoint: PredictorState3,
    pub initial_velocity: BTreeMap<CellId, Vec3>,
    pub frozen_velocity: BTreeMap<CellId, Vec3>,
    /// The applied chord speeds for the rounded endpoint path, when selected.
    pub endpoint_anchored_velocity: Option<BTreeMap<CellId, Vec3>>,
    pub solve: SolveReport,
    pub max_gcl_residual: f64,
    pub mean_field: Vec3,
    pub min_density: f64,
    pub min_pressure: f64,
}

/// Predictor and geometric observations carry no physical face contributions.
/// Only a selected physical branch can supply an accepted exchange history.
pub enum MidpointObservation3<'a> {
    Prediction(&'a MidpointPrediction3),
    CertifiedPath(&'a CertifiedEventPlan3),
    PhysicalStep {
        level: u8,
        step: &'a EventStep3,
        state: &'a PeriodicMhd3,
    },
}

#[derive(Debug)]
pub struct MidpointRefinementReport3 {
    pub prediction: MidpointPrediction3,
    pub physical: EventRefinementReport3,
}

fn motion_velocity(
    gas: Primitive,
    volume: f64,
    offset: Vec3,
    model: Model3,
    law: MeshMotionLaw3,
) -> Result<Vec3> {
    let velocity = match law {
        MeshMotionLaw3::FluidFollowingControl => gas.velocity,
        MeshMotionLaw3::CentroidRegularized => {
            let sound_and_alfven = (model.eos.gamma() * gas.pressure / gas.density
                + dot(gas.magnetic, gas.magnetic) / gas.density)
                .sqrt();
            let length = volume.cbrt();
            let denominator = (length * length + dot(offset, offset)).sqrt();
            if !sound_and_alfven.is_finite() || !denominator.is_finite() || denominator <= 0. {
                return Err("invalid centroid regularization scale".into());
            }
            axpy(gas.velocity, 0.25 * sound_and_alfven / denominator, offset)
        }
    };
    if !velocity.into_iter().all(f64::is_finite) {
        return Err("nonfinite state-dependent generator velocity".into());
    }
    Ok(velocity)
}

fn velocities(
    geometry: &ValidatedGeometry3,
    gas: &[Primitive],
    model: Model3,
    law: MeshMotionLaw3,
) -> Result<BTreeMap<CellId, Vec3>> {
    if geometry.cells().len() != gas.len() {
        return Err("state-dependent velocity inventory differs from geometry".into());
    }
    geometry
        .cells()
        .iter()
        .zip(gas)
        .map(|(c, &q)| {
            Ok((
                c.generator.id,
                motion_velocity(q, c.volume, c.centroid_offset, model, law)?,
            ))
        })
        .collect()
}

/// In a planar problem, a tiny transverse speed or a one-ulp difference
/// between copies of an x plane would spuriously split the product topology.
/// Retain the first owner's axial speed only after checking all copies.
/// This constraint applies to mesh velocities only, never to the gas or field.
fn constrain_x_planes(
    geometry: &ValidatedGeometry3,
    speeds: &mut BTreeMap<CellId, Vec3>,
) -> Result<()> {
    let mut planes = BTreeMap::new();
    for cell in geometry.cells() {
        let v = speeds
            .get_mut(&cell.generator.id)
            .ok_or("missing generator velocity")?;
        let x = cell.generator.position[0];
        let u = *planes.entry(x.to_bits()).or_insert(v[0]);
        let tol = 4096. * f64::EPSILON * u.abs().max(1.);
        if (v[0] - u).abs().max(v[1].abs()).max(v[2].abs()) > tol {
            return Err("nonplanar generator velocity in x-plane motion".into());
        }
        *v = [u, 0., 0.];
    }
    Ok(())
}

impl PeriodicMhd3 {
    fn rebuild_midpoint_base(&self, velocity: BTreeMap<CellId, Vec3>) -> Result<Self> {
        let sites: Vec<_> = self
            .geometry()
            .cells()
            .iter()
            .map(|c| c.generator)
            .collect();
        let trial = self.rebuild_for_velocity(&sites, velocity)?;
        if !self
            .field()
            .iter()
            .map(|b| b.map(f64::to_bits))
            .eq(trial.field().iter().map(|b| b.map(f64::to_bits)))
        {
            return Err("rebinding generator velocities changed the accepted field".into());
        }
        Ok(trial)
    }

    /// Build MF1 on a private half-step with W0 and evaluate the same law on
    /// its positive primitives. This method has no physical event ledger.
    pub fn midpoint_prediction(
        &self,
        clock: DyadicClock3,
        law: MeshMotionLaw3,
    ) -> Result<MidpointPrediction3> {
        self.predict_motion(clock, law, Half::Frozen)
    }

    /// This accepted state with the mesh velocities that the flow at the middle
    /// of `clock` prescribes. Follow it on the same clock with
    /// `sampled_coarse_branch` or a certified branch. Nothing here certifies
    /// contacts or compares refinements.
    pub fn with_midpoint_velocity(
        &self,
        clock: DyadicClock3,
        law: MeshMotionLaw3,
    ) -> Result<(Self, MidpointPrediction3)> {
        let prediction = self.predict_motion(clock, law, Half::Sampled)?;
        let bound = self.rebuild_midpoint_base(prediction.frozen_velocity.clone())?;
        Ok((bound, prediction))
    }

    /// One product-mesh step for a periodic, x-directed planar flow in code units.
    /// Both the discarded half step and the frozen full step must have a
    /// certified smooth path. Reject nonplanar motion without committing a trial.
    pub fn step_planar_midpoint(
        &mut self,
        clock: DyadicClock3,
        law: MeshMotionLaw3,
    ) -> Result<(MidpointPrediction3, super::StepReport3)> {
        if !self.epoch.support.is_cartesian_product() {
            return Err("planar midpoint requires a periodic Cartesian product".into());
        }
        let prediction = self.predict_motion(clock, law, Half::Planar)?;
        let mut trial = self.rebuild_midpoint_base(prediction.frozen_velocity.clone())?;
        let report = trial.step(clock.interval(0, clock.ticks())?.step_arg)?;
        *self = trial;
        Ok((prediction, report))
    }

    fn predict_motion(
        &self,
        clock: DyadicClock3,
        law: MeshMotionLaw3,
        half: Half,
    ) -> Result<MidpointPrediction3> {
        let planar = half == Half::Planar;
        if self.epoch.translation.is_some() {
            return Err("split translation requires a prescribed event trajectory".into());
        }
        if clock.stage(0)?.time_arg.to_bits() != self.time.to_bits() {
            return Err("midpoint clock does not start at the accepted state".into());
        }
        let interval = clock.interval(0, clock.ticks() / 2)?;
        let dt = interval.step_arg;
        let mut w0 = velocities(self.geometry(), self.primitives(), self.model, law)?;
        if planar {
            constrain_x_planes(self.geometry(), &mut w0)?;
            super::smooth_path(self.geometry(), &w0, dt)?;
        }
        let base = self.rebuild_midpoint_base(w0)?;
        base.check_interval(dt, interval.end.time_arg)?;
        let old_geometry = base.geometry();
        let elapsed = interval.end.elapsed_arg;
        let sites = match half {
            Half::Sampled => sampled_periodic_cloud3(old_geometry, &base.velocity, elapsed)?,
            _ => frozen_periodic_cloud3(old_geometry, &base.velocity, elapsed)?,
        };
        let end = Epoch::new(old_geometry.domain(), &sites, &base.velocity, base.methods)?;
        let midpoint_geometry = end.support.geometry();
        let sweep = SharedSweeps3::euler(
            old_geometry,
            base.epoch.magnetic.rates.cells_and_faces(),
            midpoint_geometry,
            dt,
        )?;
        let increment = base.epoch.screen.correction(&base.staged.defect, dt)?;
        let origin = base
            .origin
            .shifted(old_geometry.domain(), base.closure.bulk, dt)?;
        let bg = base.field_on_epoch(&end)?;
        let (cells, closure, report) = base.trial_stage(
            &end,
            dt,
            &bg,
            StageUpdate {
                ranks: None,
                clocks: None,
                next: None,
                sweep: &sweep,
                increment: Some(&increment),
                origin,
            },
        )?;
        if report
            .mean_field
            .iter()
            .zip(base.model.mean_field)
            .any(|(&observed, expected)| {
                !observed.is_finite() || (observed - expected).abs() > 1e-9 * base.model.field_scale
            })
        {
            return Err("midpoint configured magnetic mean exceeded".into());
        }
        let mut frozen_velocity = velocities(midpoint_geometry, &closure.gas, base.model, law)?;
        if planar {
            constrain_x_planes(midpoint_geometry, &mut frozen_velocity)?;
        }
        Ok(MidpointPrediction3 {
            law,
            clock,
            stage: interval.end,
            epoch: midpoint_geometry.epoch(),
            generators: midpoint_geometry
                .cells()
                .iter()
                .map(|c| c.generator)
                .collect(),
            volumes: midpoint_geometry.cells().iter().map(|c| c.volume).collect(),
            centroid_offsets: midpoint_geometry
                .cells()
                .iter()
                .map(|c| c.centroid_offset)
                .collect(),
            midpoint: PredictorState3 {
                cells,
                field: closure.b,
                origin,
                gauge_offset: base.gauge_offset_after(dt)?,
            },
            initial_velocity: base.velocity,
            frozen_velocity,
            endpoint_anchored_velocity: None,
            solve: report.solve,
            max_gcl_residual: report.max_gcl_residual,
            mean_field: report.mean_field,
            min_density: report.min_density,
            min_pressure: report.min_pressure,
        })
    }

    /// Evaluate MF1, rebuild all old physical rates using nu, and use the same
    /// certified MF2 path for every refinement. The accepted state is replaced
    /// only after the native gates and the caller's independent review pass.
    pub fn review_and_commit_midpoint_frozen(
        &mut self,
        clock: DyadicClock3,
        limits: CertifiedEventLimits3,
        law: MeshMotionLaw3,
        record: impl FnMut(MidpointObservation3<'_>) -> Result<()>,
        review: impl FnOnce(&MidpointPrediction3, &EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<MidpointRefinementReport3> {
        self.review_and_commit_midpoint_path(
            clock,
            limits,
            law,
            MidpointPath3::PredictedVelocity,
            record,
            review,
        )
    }

    /// Certify the selected continuous path and require the full physical branch
    /// review. A rejected chord, certificate or branch leaves the state untouched.
    pub fn review_and_commit_midpoint_path(
        &mut self,
        clock: DyadicClock3,
        limits: CertifiedEventLimits3,
        law: MeshMotionLaw3,
        path: MidpointPath3,
        mut record: impl FnMut(MidpointObservation3<'_>) -> Result<()>,
        review: impl FnOnce(&MidpointPrediction3, &EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<MidpointRefinementReport3> {
        let mut prediction = self.midpoint_prediction(clock, law)?;
        if path == MidpointPath3::RoundedEndpoint {
            let duration = clock.stage(clock.ticks())?.elapsed_arg;
            prediction.endpoint_anchored_velocity = Some(rounded_endpoint_velocities3(
                self.geometry(),
                &prediction.frozen_velocity,
                duration,
            )?);
        }
        record(MidpointObservation3::Prediction(&prediction))?;
        let velocity = prediction
            .endpoint_anchored_velocity
            .as_ref()
            .unwrap_or(&prediction.frozen_velocity);
        let mut trial = self.rebuild_midpoint_base(velocity.clone())?;
        let plan = trial.plan_certified_event_indexed_witnesses(clock, limits)?;
        record(MidpointObservation3::CertifiedPath(&plan))?;
        let physical = trial.review_and_commit_event_refinements(
            &plan,
            |level, step, state| record(MidpointObservation3::PhysicalStep { level, step, state }),
            |report, state| review(&prediction, report, state),
        )?;
        *self = trial;
        Ok(MidpointRefinementReport3 {
            prediction,
            physical,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::moving3::{CellState3, CoupledMethods3, MagneticReconstruction3};
    use mhd_core::IdealGas;
    use moving_mesh::three_d::{
        Boundary3, Domain3, Image3, kinetic::contact::topology::FaceTopologyLimits3,
    };

    const CASE_LIMITS: CertifiedEventLimits3 = CertifiedEventLimits3 {
        max_owner_images: 100_000,
        topology: FaceTopologyLimits3 {
            fraction_bits: 60,
            max_minors: 120_000,
            max_root_occurrences: 100_000,
            max_basis_checks: 50_000_000,
        },
        max_candidate_clouds: 64,
    };

    fn fixture(pressure_gradient: bool) -> (PeriodicMhd3, Vec<Generator3>) {
        const SIDE: usize = 4;
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..SIDE.pow(3))
            .map(|index| Generator3 {
                id: CellId::new(
                    format!("{:016x}{:016x}", 302_u64, index as u64 + 1)
                        .parse()
                        .unwrap(),
                ),
                position: [index % SIDE, index / SIDE % SIDE, index / (SIDE * SIDE)]
                    .map(|axis| (axis as f64 + 0.5) / SIDE as f64),
                winding: Image3::ZERO,
            })
            .collect();
        let zero = sites.iter().map(|g| (g.id, [0.; 3])).collect();
        let model = Model3 {
            eos: IdealGas::new(5. / 3.).unwrap(),
            mean_field: [0.125, -0.0625, 0.25],
            reference_velocity: [0.; 3],
            field_scale: 1.,
        };
        let sim = PeriodicMhd3::from_conserved_integrals_with_methods(
            domain,
            &sites,
            zero,
            model,
            CoupledMethods3 {
                magnetic: MagneticReconstruction3::PeriodicMetric,
                ..CoupledMethods3::default()
            },
            |g, owner| {
                let c = g.cell(owner)?;
                let position_index = (c.generator.position[0] * SIDE as f64) as usize;
                let pressure = if pressure_gradient {
                    [1., 1.125, 1.25, 1.125][position_index]
                } else {
                    1.
                };
                let gas = Primitive {
                    density: 1.,
                    velocity: [0.; 3],
                    pressure,
                    magnetic: model.mean_field,
                };
                Ok(CellState3 {
                    conserved: model.eos.conservative(gas)?.map(|q| q * c.volume),
                    potential: [0.; 3],
                    phi: 0.,
                })
            },
        )
        .unwrap();
        (sim, sites)
    }

    #[test]
    fn planar_midpoint_preserves_constant_state_and_rejects_transverse_motion_atomically() {
        let (mut sim, sites) = fixture(false);
        let law = MeshMotionLaw3::CentroidRegularized;
        let dt = 1. / 1024.;
        sim.step_planar_midpoint(DyadicClock3::new(0., dt, 1.).unwrap(), law)
            .unwrap();
        assert_eq!(sim.time(), dt);
        assert!(
            sim.primitives()
                .iter()
                .all(|q| (q.density - 1.).abs() < 1e-13 && (q.pressure - 1.).abs() < 1e-13)
        );
        sim.kick_fixed_mhd(&vec![[0., 1., 0.]; sites.len()], dt)
            .unwrap();
        let before = sim.checkpoint_bytes(b"planar").unwrap();
        let error = sim
            .step_planar_midpoint(DyadicClock3::new(dt, dt, 1.).unwrap(), law)
            .unwrap_err();
        assert!(error.to_string().contains("nonplanar"));
        assert_eq!(before, sim.checkpoint_bytes(b"planar").unwrap());
    }

    #[test]
    fn centroid_quarter_law_matches_scalar_reference_and_joint_boost() {
        let model = Model3 {
            eos: IdealGas::new(2.).unwrap(),
            mean_field: [3., 0., 0.],
            reference_velocity: [0.; 3],
            field_scale: 3.,
        };
        let mut gas = Primitive {
            density: 1.,
            velocity: [1., -2., 0.5],
            pressure: 8.,
            magnetic: model.mean_field,
        };
        let law = MeshMotionLaw3::CentroidRegularized;
        // c_sig = 5, h = 4 and d = (3,0,0), so the correction is (3/4,0,0).
        let initial = motion_velocity(gas, 64., [3., 0., 0.], model, law).unwrap();
        assert_eq!(initial, [1.75, -2., 0.5]);
        assert_eq!(
            motion_velocity(gas, 64., [0.; 3], model, law).unwrap(),
            gas.velocity
        );
        let boost = [2., -1., 0.5];
        gas.velocity = axpy(gas.velocity, 1., boost);
        let shifted = motion_velocity(gas, 64., [3., 0., 0.], model, law).unwrap();
        assert_eq!(shifted, axpy(initial, 1., boost));
        assert_eq!(
            motion_velocity(
                gas,
                64.,
                [3., 0., 0.],
                model,
                MeshMotionLaw3::FluidFollowingControl
            )
            .unwrap(),
            gas.velocity
        );
    }

    #[test]
    fn pressure_gradient_changes_midpoint_velocity_without_moving_the_private_cloud() {
        let (sim, sites) = fixture(true);
        let before = sim.checkpoint_bytes(b"midpoint-control").unwrap();
        let clock = DyadicClock3::new(sim.time(), 1. / 1024., 1.).unwrap();
        let prediction = sim
            .midpoint_prediction(clock, MeshMotionLaw3::CentroidRegularized)
            .unwrap();
        assert_eq!(prediction.stage.elapsed_arg, 1. / 2048.);
        assert_ne!(prediction.epoch, sim.geometry().epoch());
        assert_eq!(prediction.generators.len(), sites.len());
        assert!(prediction.initial_velocity.values().all(|w| *w == [0.; 3]));
        assert!(
            prediction
                .generators
                .iter()
                .zip(&sites)
                .all(|(m, a)| m.id == a.id && m.position == a.position && m.winding == a.winding)
        );
        let rising_pressure_cell = sites[1].id;
        assert!(prediction.frozen_velocity[&rising_pressure_cell][0] < -1e-8);
        assert!(prediction.min_pressure > 0.);
        assert_eq!(sim.checkpoint_bytes(b"midpoint-control").unwrap(), before);
    }

    #[test]
    fn physical_observer_rejection_preserves_the_accepted_state() {
        let (mut sim, _) = fixture(false);
        let before = sim.checkpoint_bytes(b"midpoint-rejection").unwrap();
        let clock = DyadicClock3::new(sim.time(), 1. / 1024., 1.).unwrap();
        let mut observed = Vec::new();
        let error = sim
            .review_and_commit_midpoint_frozen(
                clock,
                CASE_LIMITS,
                MeshMotionLaw3::CentroidRegularized,
                |entry| match entry {
                    MidpointObservation3::Prediction(_) => {
                        observed.push("prediction");
                        Ok(())
                    }
                    MidpointObservation3::CertifiedPath(_) => {
                        observed.push("path");
                        Ok(())
                    }
                    MidpointObservation3::PhysicalStep { level, step, state } => {
                        assert_eq!(level, 8);
                        assert_eq!(state.time(), step.interval.end.time_arg);
                        assert!(state.time() > 0.);
                        observed.push("physical");
                        Err("observed private physical step".into())
                    }
                },
                |_, _, _| panic!("the final review cannot precede complete branches"),
            )
            .unwrap_err();
        assert_eq!(error.to_string(), "observed private physical step");
        assert_eq!(observed, ["prediction", "path", "physical"]);
        assert_eq!(sim.checkpoint_bytes(b"midpoint-rejection").unwrap(), before);
    }

    #[test]
    fn midpoint_frozen_path_commits_nonuniform_motion_and_preserves_uniform_mhd() {
        use moving_mesh::three_d::fit::SampleKey3;

        const DURATION: f64 = 1. / 256.;
        const TOLERANCE: f64 = 1e-10;
        const CHECKPOINT: &[u8] = b"midpoint-uniform-slab";
        let columns = [1. / 16., 5. / 16., 11. / 16.];
        let transverse = [1. / 8., 3. / 8., 5. / 8.];
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1., 0.75, 0.75],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..27)
            .map(|i| Generator3 {
                id: SampleKey3::from_words(303, i as u64, Image3::ZERO).owner,
                position: [columns[i % 3], transverse[(i / 3) % 3], transverse[i / 9]],
                winding: Image3::ZERO,
            })
            .collect();
        let gas = Primitive {
            density: 1.,
            velocity: [0.; 3],
            pressure: 0.5,
            magnetic: [1.; 3],
        };
        let model = Model3 {
            eos: IdealGas::new(2.).unwrap(),
            mean_field: gas.magnetic,
            reference_velocity: gas.velocity,
            field_scale: 2.,
        };
        let mut sim = PeriodicMhd3::from_conserved_integrals_with_methods(
            domain,
            &sites,
            sites.iter().map(|g| (g.id, [0.; 3])).collect(),
            model,
            CoupledMethods3 {
                magnetic: MagneticReconstruction3::PeriodicMetric,
                ..CoupledMethods3::default()
            },
            |geometry, owner| {
                let volume = geometry.cell(owner)?.volume;
                Ok(CellState3 {
                    conserved: model.eos.conservative(gas)?.map(|q| q * volume),
                    potential: [0.; 3],
                    phi: 0.,
                })
            },
        )
        .unwrap();

        // The Cartesian product makes each x face the midpoint of two
        // neighbouring x coordinates. The transverse area is exactly 1/16.
        // Uniform rho, p and B give a signal speed of exactly 2.
        let slab = |x: [f64; 3], i: usize| {
            let left = (x[i] - x[(i + 2) % 3]).rem_euclid(1.);
            let right = (x[(i + 1) % 3] - x[i]).rem_euclid(1.);
            ((left + right) / 32., (right - left) / 4.)
        };
        let reference_velocity = |x, i| {
            let (volume, offset) = slab(x, i);
            0.5 * offset / (volume.powf(2. / 3.) + offset * offset).sqrt()
        };
        let initial_velocity = std::array::from_fn::<_, 3, _>(|i| reference_velocity(columns, i));
        let middle = std::array::from_fn(|i| columns[i] + (DURATION / 2.) * initial_velocity[i]);
        let frozen_velocity = std::array::from_fn::<_, 3, _>(|i| reference_velocity(middle, i));
        let end = std::array::from_fn(|i| columns[i] + DURATION * frozen_velocity[i]);
        assert!((end[0] - columns[0] - DURATION * initial_velocity[0]).abs() > 1e-8);

        let clock = DyadicClock3::new(sim.time(), DURATION, 1.).unwrap();
        let before = sim.geometry().epoch();
        let mut observed = [0; 3];
        let mut reviewed_checkpoint = None;
        let report = sim
            .review_and_commit_midpoint_frozen(
                clock,
                CASE_LIMITS,
                MeshMotionLaw3::CentroidRegularized,
                |entry| {
                    if let MidpointObservation3::PhysicalStep { level, step, state } = entry {
                        assert_eq!(step.interval.end.time_arg.to_bits(), state.time().to_bits());
                        observed[usize::from(level - 8)] += 1;
                    }
                    Ok(())
                },
                |prediction, refinement, fine| {
                    assert_eq!(prediction.stage.elapsed_arg, DURATION / 2.);
                    assert_eq!(fine.time(), DURATION);
                    assert!(refinement.within_candidate_tolerance);
                    let mut position_error = 0_f64;
                    let mut volume_error = 0_f64;
                    let mut gas_error = 0_f64;
                    for (i, ((cell, &q), site)) in fine
                        .geometry()
                        .cells()
                        .iter()
                        .zip(fine.primitives())
                        .zip(&sites)
                        .enumerate()
                    {
                        let col = i % 3;
                        assert_eq!(cell.generator.id, site.id);
                        assert_eq!(cell.generator.winding, Image3::ZERO);
                        let mut expected = site.position;
                        expected[0] = end[col];
                        for (actual, want) in cell.generator.position.into_iter().zip(expected) {
                            position_error = position_error.max((actual - want).abs());
                        }
                        volume_error = volume_error.max((cell.volume - slab(end, col).0).abs());
                        for (actual, want) in q
                            .magnetic
                            .into_iter()
                            .zip(gas.magnetic)
                            .chain(q.velocity.into_iter().zip(gas.velocity))
                            .chain([(q.pressure, gas.pressure), (q.density, gas.density)])
                        {
                            assert!(actual.is_finite());
                            gas_error = gas_error.max((actual - want).abs());
                        }
                        assert!(
                            (prediction.frozen_velocity[&site.id][0] - frozen_velocity[col]).abs()
                                <= TOLERANCE
                        );
                    }
                    println!(
                        "accepted slab endpoint position_error={position_error:e} \
                         volume_error={volume_error:e} primitive_error={gas_error:e}"
                    );
                    assert!(position_error <= TOLERANCE && volume_error <= TOLERANCE);
                    assert!(gas_error <= TOLERANCE);
                    reviewed_checkpoint = Some(fine.checkpoint_bytes(CHECKPOINT)?);
                    Ok(())
                },
            )
            .unwrap();
        assert_ne!(sim.geometry().epoch(), before);
        assert_eq!(sim.time(), DURATION);
        assert_eq!(
            observed,
            report.physical.branches.map(|branch| {
                assert_eq!(branch.end_tick, clock.ticks());
                assert!(branch.intervals >= (1 << branch.level));
                branch.intervals
            })
        );
        println!("slab physical intervals={observed:?}");
        assert_eq!(
            sim.checkpoint_bytes(CHECKPOINT).unwrap(),
            reviewed_checkpoint.unwrap()
        );
    }

    /// Displaced sites with a strong wave on the compact profile.
    fn strong_wave(wave: crate::benchmarks::oblique3::ObliqueWave3) -> PeriodicMhd3 {
        use crate::moving3::{FaceReconstruction3, InductionCorrection3};
        // The indexed cell builder starts at this size and is much faster.
        const SIDE: usize = 8;
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..SIDE.pow(3))
            .map(|i| {
                let index = [i / (SIDE * SIDE), i / SIDE % SIDE, i % SIDE];
                Generator3 {
                    id: CellId::new(
                        format!("{:016x}{:016x}", 305_u64, i as u64 + 1)
                            .parse()
                            .unwrap(),
                    ),
                    position: std::array::from_fn(|k| {
                        let shift = ((i * 37 + k * 53) % 64) as f64 / 64. - 0.5;
                        (index[k] as f64 + 0.5 + 0.25 * shift) / SIDE as f64
                    }),
                    winding: Image3::ZERO,
                }
            })
            .collect();
        PeriodicMhd3::from_conserved_integrals_with_projected_field(
            domain,
            &sites,
            sites.iter().map(|g| (g.id, [0.; 3])).collect(),
            wave.model().unwrap(),
            CoupledMethods3 {
                magnetic: MagneticReconstruction3::PeriodicMetricCompact,
                face: FaceReconstruction3::CompactCellAverages,
                correction: InductionCorrection3::MeshScaledResidualLattice,
                ..CoupledMethods3::default()
            },
            |g, owner| {
                let sample = wave.sample(g, owner, 0.)?;
                Ok((sample.state, sample.mean_field))
            },
        )
        .unwrap()
    }

    #[test]
    fn a_new_velocity_on_the_same_cells_matches_a_complete_build() {
        let sim = strong_wave(crate::benchmarks::oblique3::ObliqueWave3::Strong);
        let sites: Vec<_> = sim.geometry().cells().iter().map(|c| c.generator).collect();
        let speeds: BTreeMap<_, _> = sites
            .iter()
            .map(|g| (g.id, [0.3 * g.position[1], -0.2 * g.position[2], 0.1]))
            .collect();
        assert!(sim.epoch.with_velocity(&speeds, sim.methods).is_some());
        let quick = sim.rebuild_for_velocity(&sites, speeds.clone()).unwrap();
        let state = sim.state.clone();
        let complete = PeriodicMhd3::assemble_integrals(
            sim.geometry().domain(),
            &sites,
            (speeds, None),
            sim.model,
            sim.methods,
            Some(crate::moving3::Continuation {
                time: sim.time,
                origin: sim.origin,
                gauge_offset: sim.gauge_offset,
                initial_totals: sim.initial_totals,
                injected_energy: 0.,
            }),
            |g, owner| Ok(state[g.cell(owner).map(|_| owner.index() as usize)?]),
        )
        .unwrap();
        assert!(std::sync::Arc::ptr_eq(
            &quick.epoch.support,
            &sim.epoch.support
        ));
        let bytes = |sim: &PeriodicMhd3| sim.checkpoint_bytes(b"velocity").unwrap();
        assert_eq!(bytes(&quick), bytes(&complete));
        let clock = DyadicClock3::new(0., 1. / 512., 1.).unwrap();
        let ends = [quick, complete].map(|sim| {
            let mut branch = sim.sampled_coarse_branch(1, clock).unwrap();
            while branch.advance().unwrap().is_some() {}
            bytes(&branch.finish().unwrap())
        });
        assert_eq!(ends[0], ends[1]);
    }

    #[test]
    fn a_mesh_that_follows_the_strong_wave_keeps_its_budgets_in_both_frames() {
        use crate::benchmarks::oblique3::ObliqueWave3;
        let clock = DyadicClock3::new(0., 1. / 512., 1.).unwrap();
        let guide = ObliqueWave3::Strong.model().unwrap().mean_field;
        let ends = [ObliqueWave3::Strong, ObliqueWave3::StrongStanding].map(|wave| {
            let sim = strong_wave(wave);
            let law = MeshMotionLaw3::CentroidRegularized;
            let (bound, middle) = sim.with_midpoint_velocity(clock, law).unwrap();
            assert_eq!(bound.velocity, middle.frozen_velocity);
            assert_eq!(bound.time(), 0.);
            let mut branch = bound.sampled_coarse_branch(1, clock).unwrap();
            while let Some(step) = branch.advance().unwrap() {
                assert!(step.report.corrector.max_gcl_residual <= 1e-12);
            }
            let end = branch.finish().unwrap();
            for ((a, b), scale) in crate::moving3::totals(&end.state)
                .into_iter()
                .zip(sim.initial_totals)
                .zip(sim.conservation_scales())
            {
                assert!((a - b).abs() <= 1e-13 * scale);
            }
            end
        });
        // The same mesh and field in a frame that moves along the guide field.
        for (i, (a, b)) in ends[0]
            .primitives()
            .iter()
            .zip(ends[1].primitives())
            .enumerate()
        {
            assert!((a.density - b.density).abs() <= 1e-10, "{i}");
            for (k, stream) in guide.iter().enumerate() {
                assert!(
                    (a.velocity[k] + stream - b.velocity[k]).abs() <= 1e-10,
                    "{i}"
                );
                assert!((a.magnetic[k] - b.magnetic[k]).abs() <= 1e-10, "{i}");
            }
        }
    }
}
