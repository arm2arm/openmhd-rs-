//! Read-only replay for checking the two advective gauge stages.
use super::projection::Normal;
use super::{DepartureSide3, InductionCorrection3, PeriodicMhd3, PredictorState3, Result, Vec3};
use crate::auxiliary3::Velocity3;

/// One cell in the same order as `PeriodicMhd3::cells`. All rates are
/// potential rates, before taking a curl. Only the correction includes time.
#[derive(Clone, Copy, Debug)]
pub struct GaugeRate3 {
    pub auxiliary: Velocity3,
    pub guide_cleaning: Vec3,
    /// Signed contribution −(∇u)ᵀ A.
    pub distortion: Vec3,
    pub electromotive: Vec3,
    pub transport: Vec3,
    pub raw: Vec3,
    /// Screened increment at dt (opening) or dt/2 (predictor).
    pub correction: Vec3,
}

impl PeriodicMhd3 {
    /// Replay the opening (outgoing) stage on this state. With a predictor,
    /// call on its accepted endpoint to replay the incoming stage instead.
    /// Pass the full positive interval dt in either case. For the Heun
    /// update add half the opening correction and the predictor correction.
    /// This diagnostic only covers the globally stepped screened method.
    pub fn gauge_rates(
        &self,
        dt: f64,
        predictor: Option<&PredictorState3>,
    ) -> Result<Vec<GaugeRate3>> {
        if self.dual.is_some() || self.induction_correction() != InductionCorrection3::Screened {
            return Err("gauge replay requires single-energy screened induction".into());
        }
        let rebuilt;
        let (cells, closure, side, scale) = if let Some(p) = predictor {
            if p.cells.len() != self.state.len() || p.field.len() != self.state.len() {
                return Err("predictor catalogue differs from endpoint".into());
            }
            rebuilt = self.epoch.close(&self.model, &p.cells, p.origin.position)?;
            if rebuilt.b != p.field {
                return Err("predictor field differs from endpoint-geometry curl".into());
            }
            (&p.cells, &rebuilt, DepartureSide3::Past, 0.5 * dt)
        } else {
            (&self.state, &self.closure, DepartureSide3::Future, dt)
        };
        if !scale.is_finite() || scale <= 0. {
            return Err("invalid gauge replay interval".into());
        }
        let mut terms = Vec::with_capacity(cells.len());
        let rates = self.epoch.stage_geometry(side).rates_observing::<true>(
            cells,
            closure,
            &self.model,
            &self.velocity,
            self.methods.induction,
            None,
            |terms_i, _| terms.push(terms_i),
        )?;
        let words = |v: &Vec3| v.map(f64::to_bits);
        if predictor.is_none()
            && (!rates
                .raw
                .iter()
                .map(words)
                .eq(self.staged.raw.iter().map(words))
                || !rates
                    .defect
                    .iter()
                    .map(words)
                    .eq(self.staged.defect.iter().map(words)))
        {
            return Err("gauge replay differs from cached opening rates".into());
        }
        let (correction, _) = self.epoch.screen.correction(&rates.defect, scale)?;
        let owners = self.epoch.magnetic.samples().mesh().cells();
        if [terms.len(), rates.raw.len(), correction.len(), owners.len()]
            .into_iter()
            .any(|n| n != cells.len())
        {
            return Err("incomplete gauge rate catalogue".into());
        }
        terms
            .into_iter()
            .enumerate()
            .map(|(i, row)| {
                Ok(GaugeRate3 {
                    auxiliary: closure.auxiliary.sample(owners[i].centroid)?,
                    guide_cleaning: row.guide_cleaning,
                    distortion: row.distortion.map(|x| -x),
                    electromotive: row.electromotive,
                    transport: row.transport,
                    raw: rates.raw[i],
                    correction: correction[i],
                })
            })
            .collect()
    }
}
