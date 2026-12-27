//! Two passive entropy estimates on the actual mass fluxes of a certified Heun step.
//! Neither estimate supplies a pressure or changes the conservative update.

use super::{AcceptedStages, HeunFaceLedger3, Result};
use crate::moving3::{MeshMotion3, PeriodicMhd3, StepReport3};
use mhd_core::Primitive;
use moving_mesh::three_d::{FaceKey3, operator_mesh::CellId};
use std::collections::BTreeMap;

/// Entropy per unit mass in units of c_v, relative to unit pressure and density.
/// Each pair of estimates is ordered as upwind, then arithmetic mean.
#[derive(Clone, Copy, Debug)]
pub struct CellEntropy3 {
    /// Old, predicted and corrected values of log(P) − γ log(ρ).
    pub specific: [f64; 3],
    /// The predictor density entering the geometric correction.
    pub predictor_density: f64,
    /// Net inflow of mass times specific entropy, including the volume correction.
    pub transported: [f64; 2],
}

/// Oriented outward from the canonical left owner. The rates include face area.
/// Each pair of entropy transports is ordered as upwind, then arithmetic mean.
#[derive(Clone, Copy, Debug)]
pub struct FaceEntropy3 {
    /// Old and predicted mass fluxes in the moving frame.
    pub mass_rates: [f64; 2],
    /// GCL adjustment to swept volume, positive when the left cell grows.
    pub volume_correction: f64,
    /// Integrated GCL contribution to both entropy estimates.
    pub entropy_correction: f64,
    /// Full time-integrated transports, including entropy_correction.
    pub transported: [f64; 2],
}

/// Synchronized entropy accounting. The estimates use the adjacent cell states.
/// A local residual can include numerical mixing, quadrature error, or
/// irreversible changes.
#[derive(Debug)]
pub struct FaceEntropyLedger3 {
    pub cells: BTreeMap<CellId, CellEntropy3>,
    pub faces: BTreeMap<FaceKey3, FaceEntropy3>,
}

fn rates(mass: f64, left: f64, right: f64) -> [f64; 2] {
    [
        mass * if mass >= 0. { left } else { right },
        mass * (0.5 * left + 0.5 * right),
    ]
}

impl FaceEntropyLedger3 {
    fn capture(step: AcceptedStages<'_>) -> Result<Self> {
        let gamma = step.old.model.eos.gamma();
        let log_k = |q: &Primitive| q.pressure.ln() - gamma * q.density.ln();
        let ids = step.sweep.owners();
        let gas = [
            step.old.primitives(),
            step.predictor_gas,
            step.corrector_gas,
        ];
        if gas.iter().any(|rows| rows.len() != ids.len())
            || [step.old.geometry(), step.endpoint]
                .into_iter()
                .any(|mesh| {
                    !mesh
                        .cells()
                        .iter()
                        .map(|c| c.generator.id)
                        .eq(ids.iter().copied())
                })
        {
            return Err("entropy ledger requires complete, ordered owners".into());
        }
        let specific: Vec<_> = (0..ids.len()).map(|i| gas.map(|q| log_k(&q[i]))).collect();
        if !specific.iter().flatten().all(|v| v.is_finite()) {
            return Err("nonfinite specific entropy".into());
        }
        let averages = |stage: usize| {
            (0..ids.len())
                .map(|i| [gas[stage][i].density * specific[i][stage]; 3])
                .collect::<Vec<_>>()
        };
        let ledger = HeunFaceLedger3::capture(step)?;
        let mut physical = Vec::with_capacity(ledger.faces().len());
        for (key, face) in ledger.faces() {
            let FaceKey3::Interior { lo, hi, .. } = key else {
                return Err("entropy ledger requires periodic faces".into());
            };
            let index = |id| ids.binary_search(id).map_err(|_| "missing entropy owner");
            let (left, right) = (specific[index(lo)?], specific[index(hi)?]);
            let old = rates(face.old.rate[0], left[0], right[0]);
            let predicted = rates(face.predictor.rate[0], left[1], right[1]);
            physical.push([
                step.dt * (0.5 * (old[0] + predicted[0])),
                step.dt * (0.5 * (old[1] + predicted[1])),
                0.,
            ]);
        }
        // Carry the correction as a third scalar with zero physical flux. This
        // avoids subtracting two nearly equal face integrals to recover it.
        let exchange = step
            .sweep
            .exchange_rows(&physical, &averages(0), Some(&averages(1)))?;
        let cells = ids
            .iter()
            .enumerate()
            .map(|(i, &id)| {
                let [up, mean, _] = exchange.cell_increments[i];
                (
                    id,
                    CellEntropy3 {
                        specific: specific[i],
                        predictor_density: gas[1][i].density,
                        transported: [up, mean],
                    },
                )
            })
            .collect();
        let faces = ledger
            .faces()
            .iter()
            .zip(exchange.faces)
            .map(|((&id, f), [up, mean, gcl])| {
                (
                    id,
                    FaceEntropy3 {
                        mass_rates: [f.old.rate[0], f.predictor.rate[0]],
                        volume_correction: f.swept_volume_correction,
                        entropy_correction: gcl,
                        transported: [up, mean],
                    },
                )
            })
            .collect();
        Ok(Self { cells, faces })
    }
}

impl PeriodicMhd3 {
    /// Advance exactly as in [Self::step_with_motion], also measuring two passive
    /// entropy transports on the accepted mass fluxes. The signs of the two
    /// stage rates select donors independently. The correction uses the same
    /// sweep and incidence as the gas. Failed trials publish neither state nor record.
    pub fn step_with_face_entropy(
        &mut self,
        motion: MeshMotion3,
        dt: f64,
        max_images: usize,
    ) -> Result<(StepReport3, FaceEntropyLedger3)> {
        let mut trial = self.motion_trial(motion, dt)?;
        let result = trial.step_observing::<false, _>(
            dt,
            Some(max_images),
            |_| {},
            FaceEntropyLedger3::capture,
        )?;
        *self = trial;
        Ok(result)
    }
}
