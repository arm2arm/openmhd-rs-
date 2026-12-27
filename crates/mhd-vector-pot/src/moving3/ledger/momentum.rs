//! Momentum transport on fixed faces. The opening rates are already cached
//! when a step starts. Replay both stages before commit, using their actual
//! closures and the production reconstruction, and require identical rates.

use super::{AcceptedStages, FaceStageSample3, HeunFaceLedger3, Result};
use crate::moving3::{FaceReconstruction3, PeriodicMhd3, PredictorState3, StepReport3};
use mhd_core::{MomentumBranch, MomentumSplit, Vec3};
use moving_mesh::{
    parallel::peers,
    three_d::{DepartureSide3, FaceKey3},
};
use std::{collections::BTreeMap, sync::OnceLock};

/// Area times each contribution to the outward momentum flux of the
/// canonical left owner. Units are momentum per time, before Heun weighting.
#[derive(Clone, Copy, Debug)]
pub struct MomentumRate3 {
    pub advection: Vec3,
    pub gas_pressure: Vec3,
    pub magnetic_pressure: Vec3,
    pub tension: Vec3,
    /// Only the explicit HLL momentum jump, with its weight in this solve.
    pub diffusion: Vec3,
    /// Pressure-stencil HLLD weight supplied to the solver. The branch
    /// distinguishes a blend from upwinding or a full HLL fallback.
    pub omega: f64,
    pub branch: MomentumBranch,
}

impl MomentumRate3 {
    fn terms(&self) -> [Vec3; 5] {
        [
            self.advection,
            self.gas_pressure,
            self.magnetic_pressure,
            self.tension,
            self.diffusion,
        ]
    }

    /// The sum to compare with entries 1..4 of the physical face rate.
    pub fn total(&self) -> Vec3 {
        let terms = self.terms();
        std::array::from_fn(|k| terms.iter().map(|term| term[k]).sum())
    }

    fn checked(split: MomentumSplit, omega: f64, sample: FaceStageSample3) -> Result<Self> {
        let area = sample.area;
        if !(area.is_finite() && area > 0. && (0. ..=1.).contains(&omega)) {
            return Err("invalid area or pressure weight for momentum attribution".into());
        }
        let rate = |v: Vec3| v.map(|x| area * x);
        let row = Self {
            advection: rate(split.advection),
            gas_pressure: rate(split.gas_pressure),
            magnetic_pressure: rate(split.magnetic_pressure),
            tension: rate(split.tension),
            diffusion: rate(split.diffusion),
            branch: split.branch,
            omega,
        };
        // Check each component in flux units, allowing for cancellation
        // between stresses. Never assign a closure residual to diffusion.
        for (k, total) in row.total().into_iter().enumerate() {
            let scale = area + row.terms().iter().map(|term| term[k].abs()).sum::<f64>();
            let error = (total - sample.rate[k + 1]).abs();
            if !(scale.is_finite() && error <= 1e-11 * scale) {
                return Err("momentum attribution failed to close a stage face".into());
            }
        }
        Ok(row)
    }
}

/// Physical rates at the two samples of the accepted Heun quadrature.
/// Multiply the sum by dt/2. Sweep corrections stay in [HeunFaceLedger3].
#[derive(Clone, Copy, Debug)]
pub struct FaceMomentum3 {
    pub old: MomentumRate3,
    pub predictor: MomentumRate3,
}

/// The same keys and orientation as the companion [HeunFaceLedger3].
#[derive(Debug)]
pub struct HeunMomentumLedger3 {
    faces: BTreeMap<FaceKey3, FaceMomentum3>,
}

impl HeunMomentumLedger3 {
    pub fn faces(&self) -> &BTreeMap<FaceKey3, FaceMomentum3> {
        &self.faces
    }

    fn capture(step: AcceptedStages<'_>, ledger: &HeunFaceLedger3) -> Result<Self> {
        let sim = step.old;
        let faces = sim.geometry().faces();
        if !std::ptr::eq(sim.geometry(), step.endpoint) || faces.len() != ledger.faces().len() {
            return Err("momentum attribution requires an unchanged face catalogue".into());
        }
        let replay = |side| -> Result<Vec<MomentumRate3>> {
            let (cells, closure) = match side {
                DepartureSide3::Future => (sim.cells(), &sim.closure),
                DepartureSide3::Past => (step.predictor, step.predictor_closure),
            };
            let slots: Vec<_> = (0..faces.len()).map(|_| OnceLock::new()).collect();
            let recorded = sim
                .epoch
                .stage_geometry(side)
                .rates_recording::<true, true>(
                    cells,
                    closure,
                    &sim.model,
                    &sim.velocity,
                    sim.methods.induction,
                    None,
                    None,
                    None,
                    None,
                    None,
                    |_, _| {},
                    &slots,
                )?;
            if recorded.face_flux.len() != faces.len() {
                return Err("incomplete replayed momentum catalogue".into());
            }
            faces
                .iter()
                .zip(slots)
                .map(|(face, slot)| {
                    let pair = ledger.faces().get(&face.key).ok_or("missing Heun face")?;
                    let sample = match side {
                        DepartureSide3::Future => pair.old,
                        DepartureSide3::Past => pair.predictor,
                    };
                    let rate = recorded
                        .face_flux
                        .get(&face.key)
                        .ok_or("missing replayed face")?;
                    if face.area.to_bits() != sample.area.to_bits()
                        || rate.map(f64::to_bits) != sample.rate.map(f64::to_bits)
                    {
                        return Err("momentum replay changed the physical rate".into());
                    }
                    let (split, omega) = slot.into_inner().ok_or("missing momentum solve")?;
                    MomentumRate3::checked(split, omega, sample)
                })
                .collect()
        };
        let old = replay(DepartureSide3::Future)?;
        let predictor = replay(DepartureSide3::Past)?;
        let faces = faces
            .iter()
            .zip(old)
            .zip(predictor)
            .map(|((f, old), predictor)| (f.key, FaceMomentum3 { old, predictor }))
            .collect();
        Ok(Self { faces })
    }
}

impl PeriodicMhd3 {
    /// As [Self::step_with_face_ledger_and_predictor], with a separate
    /// checked replay of the momentum terms. Only for full, fixed,
    /// single-process meshes with limited-linear traces and total energy.
    /// The report counts the original evolution's solves only.
    pub fn step_with_momentum_ledger(
        &mut self,
        dt: f64,
    ) -> Result<(
        StepReport3,
        PredictorState3,
        HeunFaceLedger3,
        HeunMomentumLedger3,
    )> {
        if self.methods.face != FaceReconstruction3::LimitedLinear
            || self.dual.is_some()
            || self.epoch.translation.is_some()
            || self.velocity.values().any(|w| *w != [0.; 3])
            || self.geometry().near().is_some()
            || peers::current().is_some()
        {
            return Err(
                "momentum ledger requires fixed, local, limited-linear total-energy MHD".into(),
            );
        }
        let (report, (predictor, faces, momentum)) = self.step_observing::<false, _>(
            dt,
            None,
            |_| {},
            |stages| {
                let faces = HeunFaceLedger3::capture(stages)?;
                let momentum = HeunMomentumLedger3::capture(stages, &faces)?;
                Ok((PredictorState3::capture(stages)?, faces, momentum))
            },
        )?;
        Ok((report, predictor, faces, momentum))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::moving3::{CellState3, Model3};
    use mhd_core::{IdealGas, Primitive, dot};
    use moving_mesh::{
        parallel::partition::EntityId,
        three_d::{Boundary3, Domain3, Generator3, Image3, operator_mesh::CellId},
    };

    const DT: f64 = 1. / 4096.;
    const FIELD: Vec3 = [0.125, -0.25, 0.5];
    const FLOW: Vec3 = [0.375, -0.125, 0.25];

    fn setup(field: Vec3, jump: bool, velocity: Vec3) -> Result<PeriodicMhd3> {
        let sites: Vec<_> = (0..64)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(1, i)),
                position: [i % 4, (i / 4) % 4, i / 16].map(|x| (x as f64 + 0.5) / 4.),
                winding: Image3::ZERO,
            })
            .collect();
        let model = Model3 {
            eos: IdealGas::new(5. / 3.)?,
            mean_field: field,
            reference_velocity: [0.; 3],
            field_scale: 1.,
        };
        PeriodicMhd3::new(
            Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            &sites,
            sites.iter().map(|g| (g.id, velocity)).collect(),
            model,
            |cell| {
                let right = jump && cell.generator.position[0] > 0.5;
                let q = Primitive {
                    density: 1.,
                    velocity: if right { FLOW.map(|v| -v) } else { FLOW },
                    pressure: if right { 0.5 } else { 1. },
                    magnetic: field,
                };
                Ok(CellState3 {
                    conserved: model.eos.conservative(q)?.map(|x| cell.volume * x),
                    potential: [0.; 3],
                    phi: 0.,
                })
            },
        )
    }

    #[test]
    fn uniform_stress_has_canonical_orientation_and_area() -> Result<()> {
        let mut gas = setup(FIELD, false, [0.; 3])?;
        let (_, _, _, momentum) = gas.step_with_momentum_ledger(DT)?;
        assert_eq!(momentum.faces().len(), 3 * 64);
        for face in gas.geometry().faces() {
            let n = face.normal;
            let physical = [
                FLOW.map(|v| dot(FLOW, n) * v),
                n,
                n.map(|x| 0.5 * dot(FIELD, FIELD) * x),
                FIELD.map(|b| -dot(FIELD, n) * b),
                [0.; 3],
            ];
            let sample = momentum.faces()[&face.key];
            for stage in [sample.old, sample.predictor] {
                for (observed, expected) in stage.terms().into_iter().zip(physical) {
                    for (x, y) in observed.into_iter().zip(expected) {
                        assert!((x - face.area * y).abs() < 1e-13);
                    }
                }
            }
        }
        Ok(())
    }

    #[test]
    fn nonuniform_replay_preserves_both_stages_and_restart() -> Result<()> {
        let mut gas = setup(FIELD, true, [0.; 3])?;
        let (mut reference, _) = PeriodicMhd3::from_checkpoint(&gas.checkpoint_bytes(&[])?)?;
        let (plain, trial, ledger) = reference.step_with_face_ledger_and_predictor(DT)?;
        let (report, predictor, flux, momentum) = gas.step_with_momentum_ledger(DT)?;
        assert_eq!(gas.checkpoint_bytes(&[])?, reference.checkpoint_bytes(&[])?);
        assert_eq!(plain.riemann_solves, report.riemann_solves);
        assert_eq!(plain.predictor.exchanges, report.predictor.exchanges);
        assert_eq!(plain.corrector.exchanges, report.corrector.exchanges);
        assert_eq!(trial.field, predictor.field);
        for (a, b) in trial.cells.iter().zip(&predictor.cells) {
            assert_eq!(a.conserved, b.conserved);
            assert_eq!(a.potential, b.potential);
            assert_eq!(a.phi, b.phi);
        }
        assert!(momentum.faces().keys().eq(ledger.faces().keys()));
        assert!(momentum.faces().values().any(|pair| {
            pair.old.branch.tag().starts_with("blend_")
                && pair.old.diffusion != [0.; 3]
                && pair.predictor.total() != pair.old.total()
        }));
        for (key, pair) in momentum.faces() {
            let f = flux.faces()[key];
            let base = ledger.faces()[key];
            assert_eq!(
                f.old.rate.map(f64::to_bits),
                base.old.rate.map(f64::to_bits)
            );
            assert_eq!(
                f.predictor.rate.map(f64::to_bits),
                base.predictor.rate.map(f64::to_bits)
            );
            // Every cell has a pressure neighbour across one of the two jumps.
            assert!((pair.old.omega - 0.5_f64.powi(3)).abs() < 1e-13);
            for k in 0..3 {
                let euler = DT * pair.old.total()[k] + f.predictor_gcl_exchange[k + 1];
                let heun = 0.5 * DT * (pair.old.total()[k] + pair.predictor.total()[k])
                    + f.gcl_exchange[k + 1];
                assert!((euler - report.predictor.exchanges[key][k + 1]).abs() < 1e-15);
                assert!((heun - report.corrector.exchanges[key][k + 1]).abs() < 1e-15);
            }
        }
        Ok(())
    }

    #[test]
    fn zero_field_removes_magnetic_stress() -> Result<()> {
        let mut gas = setup([0.; 3], true, [0.; 3])?;
        let (_, _, _, momentum) = gas.step_with_momentum_ledger(DT)?;
        for pair in momentum.faces().values() {
            for row in [pair.old, pair.predictor] {
                assert_eq!(row.magnetic_pressure, [0.; 3]);
                assert_eq!(row.tension, [0.; 3]);
                assert_ne!(row.gas_pressure, [0.; 3]);
            }
        }
        Ok(())
    }

    #[test]
    fn rejects_unsupported_and_corrupt_records_atomically() -> Result<()> {
        let mut moving = setup(FIELD, false, FLOW)?;
        let before = moving.checkpoint_bytes(&[])?;
        assert!(moving.step_with_momentum_ledger(DT).is_err());
        assert_eq!(before, moving.checkpoint_bytes(&[])?);

        let mut fixed = setup(FIELD, true, [0.; 3])?;
        let before = fixed.checkpoint_bytes(&[])?;
        let result = fixed.step_observing::<false, _>(
            DT,
            None,
            |_| {},
            |s| {
                let mut faces = HeunFaceLedger3::capture(s)?;
                let rate = &mut faces.faces.values_mut().next().unwrap().predictor.rate[2];
                *rate = f64::from_bits(rate.to_bits() ^ 1);
                HeunMomentumLedger3::capture(s, &faces)
            },
        );
        assert_eq!(
            result.unwrap_err().to_string(),
            "momentum replay changed the physical rate"
        );
        assert_eq!(before, fixed.checkpoint_bytes(&[])?);
        Ok(())
    }
}
