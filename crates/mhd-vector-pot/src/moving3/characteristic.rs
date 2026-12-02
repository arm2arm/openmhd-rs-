//! Staged, uniform-flow characteristic transport on the periodic unit box.
mod spline;

use super::{Result, add, axpy, kinematic::PrescribedFlow3, sub};
use crate::operators3::CubicFaceCurl3;
use mhd_core::cross;
use moving_mesh::{
    parallel,
    three_d::{Vec3, operator_mesh::CellId},
};
use spline::Spline3;

pub struct CharacteristicStage3 {
    pub time: f64,
    pub potential: Vec<Vec3>,
    pub magnetic: Vec<Vec3>,
    pub gauge_offset: Vec3,
    pub mean_error: f64,
}

pub struct CharacteristicEvolution3 {
    spline: Spline3,
    owners: Vec<CellId>,
    flow: PrescribedFlow3,
    stage: CharacteristicStage3,
    steps: usize,
}

fn magnetic(curl: &CubicFaceCurl3, potential: &[Vec3], mean: Vec3) -> Result<(Vec<Vec3>, f64)> {
    let b: Vec<_> = curl
        .apply(potential)?
        .into_iter()
        .map(|b| add(b, mean))
        .collect();
    let mut volume = 0.;
    let mut sum = [0.; 3];
    for (cell, &field) in curl.mesh().cells().iter().zip(&b) {
        volume += cell.volume;
        sum = axpy(sum, cell.volume, sub(field, mean));
    }
    let mean_error = sum
        .into_iter()
        .map(|v| (v / volume).abs())
        .fold(0., f64::max);
    if b.iter().flatten().any(|v| !v.is_finite())
        || sum.iter().any(|v| !v.is_finite())
        || !volume.is_finite()
        || (volume - 1.).abs() > 1e-10
        || mean_error > 1e-10
    {
        return Err("invalid unit-box characteristic magnetic volume integral".into());
    }
    Ok((b, mean_error))
}

impl CharacteristicEvolution3 {
    pub fn new(
        n: usize,
        curl: &CubicFaceCurl3,
        flow: PrescribedFlow3,
        initial: Vec<Vec3>,
    ) -> Result<Self> {
        if [
            flow.velocity,
            flow.reference_velocity,
            flow.mean_field,
            cross(sub(flow.velocity, flow.reference_velocity), flow.mean_field),
            cross(flow.reference_velocity, flow.mean_field),
        ]
        .iter()
        .flatten()
        .any(|x| !x.is_finite())
        {
            return Err("invalid uniform flow or harmonic source".into());
        }
        let points: Vec<_> = curl
            .mesh()
            .cells()
            .iter()
            .map(|cell| cell.centroid)
            .collect();
        let owners = curl.mesh().cells().iter().map(|cell| cell.id).collect();
        let spline = Spline3::fit(n, &points, &initial)?;
        let (magnetic, mean_error) = magnetic(curl, &initial, flow.mean_field)?;
        let stage = CharacteristicStage3 {
            time: 0.,
            potential: initial,
            magnetic,
            gauge_offset: [0.; 3],
            mean_error,
        };
        Ok(Self {
            spline,
            owners,
            flow,
            stage,
            steps: 0,
        })
    }

    pub fn fit_report(&self) -> (usize, f64) {
        (self.spline.iterations, self.spline.residual)
    }

    pub fn stage(&self) -> &CharacteristicStage3 {
        &self.stage
    }

    pub fn steps(&self) -> usize {
        self.steps
    }

    /// Pull back each new world centroid to the initial chart. The frame's
    /// world shift may be nonzero when the same geometry is reused rigidly.
    /// A failed epoch leaves the accepted stage and its time untouched.
    pub fn advance(
        &mut self,
        curl: &CubicFaceCurl3,
        from: f64,
        time: f64,
        chart_shift: Vec3,
    ) -> Result<()> {
        let cells = curl.mesh().cells();
        if from != self.stage.time
            || !time.is_finite()
            || time <= from
            || time > 1.
            || chart_shift.iter().any(|x| !x.is_finite())
            || !self
                .owners
                .iter()
                .copied()
                .eq(cells.iter().map(|cell| cell.id))
        {
            return Err("stale or incompatible characteristic epoch".into());
        }
        let foot_shift = axpy(chart_shift, -time, self.flow.velocity);
        let source = cross(
            sub(self.flow.velocity, self.flow.reference_velocity),
            self.flow.mean_field,
        );
        let gauge = cross(self.flow.reference_velocity, self.flow.mean_field);
        let points: Vec<_> = cells
            .iter()
            .map(|cell| add(cell.centroid, foot_shift))
            .collect();
        if points.iter().flatten().any(|x| !x.is_finite()) {
            return Err("nonfinite characteristic foot".into());
        }
        let potential = parallel::map(cells.len(), |i| {
            axpy(self.spline.sample(points[i]), time, source)
        });
        let (magnetic, mean_error) = magnetic(curl, &potential, self.flow.mean_field)?;
        self.stage = CharacteristicStage3 {
            time,
            potential,
            magnetic,
            gauge_offset: gauge.map(|g| time * g),
            mean_error,
        };
        self.steps += 1;
        Ok(())
    }
}
