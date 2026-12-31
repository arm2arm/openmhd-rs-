//! Matched fixed and plane-moving runs share both the force catalogue and face method.
use super::*;
use mhd_vector_pot::moving3::{MeshMotion3, StepReport3};
use moving_mesh::three_d::LloydConfig3;

#[derive(Clone, Copy, PartialEq, Debug)]
pub(super) enum Grid {
    Original,
    FixedLinear,
    Planes,
    FixedCompact,
    PlanesCompact,
    FixedProduct,
    PlanesProduct,
    FixedProductE32,
    PlanesProductE32,
    FixedVolume,
    PlanesVolume,
    FixedVolumeE32,
    PlanesVolumeE32,
}

impl Grid {
    pub fn parse(args: &[String]) -> Result<(Self, Case)> {
        let (grid, rest) = match args.split_first() {
            Some((flag, rest)) if flag == "--fixed-linear" => (Self::FixedLinear, rest),
            Some((flag, rest)) if flag == "--planes" => (Self::Planes, rest),
            Some((flag, rest)) if flag == "--fixed-compact" => (Self::FixedCompact, rest),
            Some((flag, rest)) if flag == "--planes-compact" => (Self::PlanesCompact, rest),
            Some((flag, rest)) if flag == "--fixed-product" => (Self::FixedProduct, rest),
            Some((flag, rest)) if flag == "--planes-product" => (Self::PlanesProduct, rest),
            Some((flag, rest)) if flag == "--fixed-product-e32" => (Self::FixedProductE32, rest),
            Some((flag, rest)) if flag == "--planes-product-e32" => (Self::PlanesProductE32, rest),
            Some((flag, rest)) if flag == "--fixed-volume" => (Self::FixedVolume, rest),
            Some((flag, rest)) if flag == "--planes-volume" => (Self::PlanesVolume, rest),
            Some((flag, rest)) if flag == "--fixed-volume-e32" => (Self::FixedVolumeE32, rest),
            Some((flag, rest)) if flag == "--planes-volume-e32" => (Self::PlanesVolumeE32, rest),
            _ => (Self::Original, args),
        };
        Ok((grid, Case::parse(rest)?))
    }

    pub fn face(self) -> FaceReconstruction3 {
        match self {
            Self::Original => FaceReconstruction3::CartesianDriftHlld,
            Self::FixedLinear | Self::Planes => FaceReconstruction3::LimitedLinear,
            Self::FixedCompact | Self::PlanesCompact => {
                FaceReconstruction3::CompactCellAveragesHlld
            }
            Self::FixedProduct
            | Self::PlanesProduct
            | Self::FixedProductE32
            | Self::PlanesProductE32
            | Self::FixedVolume
            | Self::PlanesVolume
            | Self::FixedVolumeE32
            | Self::PlanesVolumeE32 => FaceReconstruction3::ProductHlld,
        }
    }

    pub fn softening(self) -> f64 {
        match self {
            Self::FixedProductE32
            | Self::PlanesProductE32
            | Self::FixedVolumeE32
            | Self::PlanesVolumeE32 => EPS / 2.,
            _ => EPS,
        }
    }

    pub fn moving(self) -> bool {
        matches!(
            self,
            Self::Planes
                | Self::PlanesCompact
                | Self::PlanesProduct
                | Self::PlanesProductE32
                | Self::PlanesVolume
                | Self::PlanesVolumeE32
        )
    }

    pub fn volume(self) -> bool {
        matches!(
            self,
            Self::FixedVolume | Self::PlanesVolume | Self::FixedVolumeE32 | Self::PlanesVolumeE32
        )
    }

    pub fn header(self, case: Case) -> &'static str {
        match self {
            Self::Original if case.warm() => "EXPANDING_WARM_V1",
            Self::Original => "EXPANDING_GUIDE_V1",
            Self::FixedLinear => "EXPANDING_FIXED_LINEAR_V1",
            Self::Planes => "EXPANDING_PLANES_V1",
            Self::FixedCompact => "EXPANDING_FIXED_COMPACT_V1",
            Self::PlanesCompact => "EXPANDING_PLANES_COMPACT_V1",
            Self::FixedProduct => "EXPANDING_FIXED_PRODUCT_V1",
            Self::PlanesProduct => "EXPANDING_PLANES_PRODUCT_V1",
            Self::FixedProductE32 => "EXPANDING_FIXED_PRODUCT_E32_V1",
            Self::PlanesProductE32 => "EXPANDING_PLANES_PRODUCT_E32_V1",
            Self::FixedVolume => "EXPANDING_FIXED_VOLUME_V1",
            Self::PlanesVolume => "EXPANDING_PLANES_VOLUME_V1",
            Self::FixedVolumeE32 => "EXPANDING_FIXED_VOLUME_E32_V1",
            Self::PlanesVolumeE32 => "EXPANDING_PLANES_VOLUME_E32_V1",
        }
    }

    pub fn restart_tag(self, case: Case) -> &'static str {
        match self {
            Self::Original => restart::tag(case),
            Self::FixedLinear => "c2-expanding-fixed-linear-v1",
            Self::Planes => "c2-expanding-planes-v1",
            Self::FixedCompact => "c2-expanding-fixed-compact-v1",
            Self::PlanesCompact => "c2-expanding-planes-compact-v1",
            Self::FixedProduct => "c2-expanding-fixed-product-v1",
            Self::PlanesProduct => "c2-expanding-planes-product-v1",
            Self::FixedProductE32 => "c2-expanding-fixed-product-e32-v1",
            Self::PlanesProductE32 => "c2-expanding-planes-product-e32-v1",
            Self::FixedVolume => "c2-expanding-fixed-volume-v1",
            Self::PlanesVolume => "c2-expanding-planes-volume-v1",
            Self::FixedVolumeE32 => "c2-expanding-fixed-volume-e32-v1",
            Self::PlanesVolumeE32 => "c2-expanding-planes-volume-e32-v1",
        }
    }

    pub fn drift(self, gas: &mut PeriodicMhd3, dt: f64) -> Result<(StepReport3, f64)> {
        let cfl = |state: &PeriodicMhd3| -> Result<f64> {
            let ratio = dt / state.timestep_limit();
            if !(ratio > 0. && ratio <= 1.) {
                return Err("guide CFL".into());
            }
            Ok(ratio)
        };
        if !self.moving() {
            let ratio = cfl(gas)?;
            return Ok((gas.step(dt)?, ratio));
        }
        let motion = MeshMotion3::Planes(LloydConfig3 {
            iterations: 0,
            sound_speed_fraction: None,
        });
        // The pre-kick path is stale. Use the same new rates for CFL and the step.
        let mut trial = gas.motion_trial(motion, dt)?;
        let ratio = cfl(&trial)?;
        let report = trial.step_with_certified_predictor(dt, 100_000)?.0;
        *gas = trial;
        Ok((report, ratio))
    }
}

pub(super) fn motion(gas: &PeriodicMhd3, report: &StepReport3) -> Result<[f64; 4]> {
    let mut peaks = [0.; 4];
    for values in [&report.predictor, &report.corrector] {
        for (peak, x) in peaks
            .iter_mut()
            .zip([values.max_gcl_residual, values.solve.true_residual])
        {
            if !x.is_finite() || x < 0. {
                return Err("invalid moving stage report".into());
            }
            *peak = f64::max(*peak, x);
        }
    }
    for cell in gas.geometry().cells() {
        let v = gas.generator_velocities()[&cell.generator.id];
        let volume = cell.volume * gas.cells().len() as f64;
        let speed = dot(v, v).sqrt();
        if !volume.is_finite() || volume <= 0. || !speed.is_finite() {
            return Err("invalid moving volume or generator speed".into());
        }
        peaks[2] = peaks[2].max((volume - 1.).abs());
        peaks[3] = peaks[3].max(speed);
    }
    Ok(peaks)
}

// Coordinates are stored by dimension and then plane, never inferred from volume.
// Recheck the tensor-product assumption before compressing the site inventory.
pub(super) fn planes(out: &mut impl Write, state: &State) -> Result<()> {
    let n = state.case.side();
    let cells = state.gas.geometry().cells();
    let mut coords = Vec::with_capacity(3 * n);
    for (d, stride) in [1, n, n * n].into_iter().enumerate() {
        for j in 0..n {
            coords.push(cells[j * stride].generator.position[d]);
        }
        for (i, cell) in cells.iter().enumerate() {
            if cell.generator.position[d] != coords[d * n + i / stride % n] {
                return Err("departed from registered product mesh".into());
            }
        }
    }
    observe::line(out, "PLANES", state.j, &coords)
}
