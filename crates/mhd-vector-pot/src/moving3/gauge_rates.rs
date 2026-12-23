//! Read-only replay for checking the two advective gauge stages.
use super::{DepartureSide3, PeriodicMhd3, PredictorState3, Result, Vec3};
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

/// One magnetic rate per cell. All three are per unit physical time.
#[derive(Clone, Copy, Debug)]
pub struct ScreenRate3 {
    /// Conservative induction rate in the stage frame.
    pub target: Vec3,
    /// Rate due to the moving curl with the potential held fixed.
    pub geometry: Vec3,
    /// Target minus the geometric rate and the curl of the raw rate.
    pub defect: Vec3,
}

impl PeriodicMhd3 {
    /// Replay the opening (outgoing) stage on this state. With a predictor,
    /// call on its accepted endpoint to replay the incoming stage instead.
    /// Pass the full positive interval dt in either case. For the Heun
    /// update add half the opening correction and the predictor correction.
    /// The correction uses the selected solve, including its second pass. This
    /// diagnostic only covers globally stepped single-energy states.
    pub fn gauge_rates(
        &self,
        dt: f64,
        predictor: Option<&PredictorState3>,
    ) -> Result<Vec<GaugeRate3>> {
        self.replay_gauge(dt, predictor, None)
    }

    /// As in [Self::gauge_rates], additionally report the source of the
    /// screened normal equation. Both vectors are in cell order.
    pub fn gauge_and_screen_rates(
        &self,
        dt: f64,
        predictor: Option<&PredictorState3>,
    ) -> Result<(Vec<GaugeRate3>, Vec<ScreenRate3>)> {
        let mut screen = Vec::with_capacity(self.state.len());
        let gauge = self.replay_gauge(dt, predictor, Some(&mut screen))?;
        Ok((gauge, screen))
    }

    /// The part of one vector per cell that the discrete curl of this state
    /// does not see. Added to the potential it changes the gauge and leaves
    /// the field, up to `tolerance` times the curl of `vectors`. Also returns
    /// the iterations. Vectors are in cell order.
    pub fn curl_free_part(&self, vectors: &[Vec3], tolerance: f64) -> Result<(Vec<Vec3>, usize)> {
        self.epoch.screen.curl_free_part(vectors, tolerance)
    }

    fn replay_gauge(
        &self,
        dt: f64,
        predictor: Option<&PredictorState3>,
        screen: Option<&mut Vec<ScreenRate3>>,
    ) -> Result<Vec<GaugeRate3>> {
        if self.dual.is_some() {
            return Err("gauge replay requires a single total energy".into());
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
            |terms_i, target| terms.push((terms_i, target)),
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
        if [
            terms.len(),
            rates.raw.len(),
            rates.defect.len(),
            correction.len(),
            owners.len(),
        ]
        .into_iter()
        .any(|n| n != cells.len())
        {
            return Err("incomplete gauge rate catalogue".into());
        }
        if let Some(output) = screen {
            let magnetic = self.epoch.stage_geometry(side).magnetic;
            let a: Vec<_> = cells.iter().map(|state| state.potential).collect();
            let geometry = magnetic.rate(&self.epoch.support, &self.velocity, &a)?;
            if geometry.len() != cells.len() {
                return Err("incomplete moving curl diagnostic".into());
            }
            output.extend(
                geometry
                    .into_iter()
                    .enumerate()
                    .map(|(i, geometry)| ScreenRate3 {
                        target: terms[i].1,
                        geometry,
                        defect: rates.defect[i],
                    }),
            );
        }
        terms
            .into_iter()
            .enumerate()
            .map(|(i, (row, _))| {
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
