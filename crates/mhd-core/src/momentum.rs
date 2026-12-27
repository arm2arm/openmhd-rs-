//! Face momentum diagnostics for the pressure-blended MHD solver.
//! The observer never supplies a value to the conservative update.

use super::{
    FaceCompletion, FaceFlux, FaceSignals, FluxMethod, IdealGas, Primitive, State, Vec3, dot,
};
use std::array::from_fn;

#[cfg(test)]
mod tests;

/// Resolved wave region and whether its HLLD flux was blended with HLL.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum MomentumBranch {
    UpwindLeft,
    UpwindRight,
    Hll,
    HllFallback,
    StarLeft,
    StarRight,
    DoubleLeft,
    DoubleRight,
    BlendStarLeft,
    BlendStarRight,
    BlendDoubleLeft,
    BlendDoubleRight,
}

impl MomentumBranch {
    /// Stable names for recording branch counts in scientific output.
    pub const fn tag(self) -> &'static str {
        match self {
            Self::UpwindLeft => "upwind_l",
            Self::UpwindRight => "upwind_r",
            Self::Hll => "hll",
            Self::HllFallback => "fallback",
            Self::StarLeft => "star_l",
            Self::StarRight => "star_r",
            Self::DoubleLeft => "double_l",
            Self::DoubleRight => "double_r",
            Self::BlendStarLeft => "blend_star_l",
            Self::BlendStarRight => "blend_star_r",
            Self::BlendDoubleLeft => "blend_double_l",
            Self::BlendDoubleRight => "blend_double_r",
        }
    }
}

/// Contributions to the outward ALE momentum flux per unit area, in the
/// laboratory frame. For the force on the left cell multiply by minus area.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct MomentumSplit {
    pub branch: MomentumBranch,
    /// Relative mass flux times laboratory velocity of each contributing state.
    pub advection: Vec3,
    /// Normal stress. In the HLLD fan this is the solver total pressure
    /// minus magnetic pressure, which can differ from an EOS reconstruction.
    pub gas_pressure: Vec3,
    /// +|B|² n / 2 with the solver's common normal field.
    pub magnetic_pressure: Vec3,
    /// −Bₙ B, including its normal component.
    pub tension: Vec3,
    /// Explicit HLL jump in laboratory momentum, weighted by the HLL fraction.
    /// This does not measure all numerical dissipation in the face solve.
    pub diffusion: Vec3,
}

impl MomentumSplit {
    /// Compare to `FaceFlux::fluid[1..4]` to measure floating-point closure.
    pub fn total(self) -> Vec3 {
        from_fn(|k| {
            self.advection[k]
                + self.gas_pressure[k]
                + self.magnetic_pressure[k]
                + self.tension[k]
                + self.diffusion[k]
        })
    }

    fn weighted(self, other: Self, x: f64, y: f64) -> Self {
        let mix = |l: Vec3, r: Vec3| from_fn(|k| x * l[k] + y * r[k]);
        Self {
            branch: self.branch,
            advection: mix(self.advection, other.advection),
            gas_pressure: mix(self.gas_pressure, other.gas_pressure),
            magnetic_pressure: mix(self.magnetic_pressure, other.magnetic_pressure),
            tension: mix(self.tension, other.tension),
            diffusion: mix(self.diffusion, other.diffusion),
        }
    }
}

/// Run [`super::riemann_with_pressure_blend`] with an observer on the same
/// face solve. Terms use the selected fan state before A-face completion.
/// For a convex blend each part is blended separately. The selected
/// `FaceFlux` alone supplies the conservative update.
pub fn riemann_with_momentum_split(
    eos: IdealGas,
    left: Primitive,
    right: Primitive,
    normal: Vec3,
    face_velocity: Vec3,
    completion: FaceCompletion,
    omega: f64,
) -> Result<(FaceFlux, MomentumSplit), String> {
    super::pressure_blend(
        eos,
        left,
        right,
        normal,
        face_velocity,
        completion,
        (omega, Recorder(None)),
    )
}

#[derive(Clone, Copy)]
pub(super) enum Fan {
    Left,
    Right,
    DoubleLeft,
    DoubleRight,
}

// Static dispatch leaves the normal solver with a zero-sized observer.
// Only an accepted HLLD state is sampled. This preserves rejection and
// fallback decisions and does not require a second Riemann solve.
pub(super) trait Observe {
    type Output;
    fn star(&mut self, _fan: Fan, _pressure: f64, _mass_flux: f64, _state: &State) {}
    fn finish(
        self,
        signals: &FaceSignals,
        velocity: Vec3,
        flux: FaceFlux,
    ) -> Result<Self::Output, String>;
}

impl Observe for () {
    type Output = FaceFlux;

    fn finish(self, _: &FaceSignals, _: Vec3, flux: FaceFlux) -> Result<FaceFlux, String> {
        Ok(flux)
    }
}

struct Sample {
    fan: Fan,
    total_pressure: f64,
    mass_flux: f64,
    state: State,
}

struct Recorder(Option<Sample>);

impl Observe for Recorder {
    type Output = (FaceFlux, MomentumSplit);

    fn star(&mut self, fan: Fan, total_pressure: f64, mass_flux: f64, state: &State) {
        self.0 = Some(Sample {
            fan,
            total_pressure,
            mass_flux,
            state: *state,
        });
    }

    fn finish(self, s: &FaceSignals, w: Vec3, flux: FaceFlux) -> Result<Self::Output, String> {
        use MomentumBranch as B;

        let rotate = |v: Vec3| -> Vec3 { from_fn(|k| (0..3).map(|j| s.frame[j][k] * v[j]).sum()) };
        let term = |u: State, mass: f64, pressure: f64, branch: B| {
            let magnetic = [u[5], u[6], u[7]];
            let b = rotate(magnetic);
            let v = rotate(from_fn(|k| u[k + 1] / u[0]));
            MomentumSplit {
                branch,
                advection: from_fn(|k| mass * (v[k] + w[k])),
                gas_pressure: s.frame[0].map(|n| pressure * n),
                magnetic_pressure: s.frame[0].map(|n| 0.5 * dot(magnetic, magnetic) * n),
                tension: b.map(|x| -s.bn * x),
                diffusion: [0.; 3],
            }
        };
        let left = |branch| term(s.l, s.l[1], s.lq.pressure, branch);
        let right = |branch| term(s.r, s.r[1], s.rq.pressure, branch);
        let hll = |branch| {
            let width = s.sr - s.sl;
            let mut out = left(branch).weighted(right(branch), s.sr / width, -s.sl / width);
            // The ALE boost also acts on the diffusive part of the mass flux.
            let jump = rotate(from_fn(|k| s.r[k + 1] - s.l[k + 1]));
            let coefficient = s.sl * (s.sr / width);
            out.diffusion = from_fn(|k| coefficient * (jump[k] + w[k] * (s.r[0] - s.l[0])));
            out
        };
        let split = match flux.method {
            FluxMethod::Upwind if s.sl >= 0. => left(B::UpwindLeft),
            FluxMethod::Upwind => right(B::UpwindRight),
            FluxMethod::Hll => hll(B::Hll),
            FluxMethod::HllFallback => hll(B::HllFallback),
            FluxMethod::Hlld | FluxMethod::HlldPressure => {
                let sample = self.0.ok_or("missing selected HLLD branch")?;
                let blend = flux.method == FluxMethod::HlldPressure;
                let branch = match (sample.fan, blend) {
                    (Fan::Left, false) => B::StarLeft,
                    (Fan::Right, false) => B::StarRight,
                    (Fan::DoubleLeft, false) => B::DoubleLeft,
                    (Fan::DoubleRight, false) => B::DoubleRight,
                    (Fan::Left, true) => B::BlendStarLeft,
                    (Fan::Right, true) => B::BlendStarRight,
                    (Fan::DoubleLeft, true) => B::BlendDoubleLeft,
                    (Fan::DoubleRight, true) => B::BlendDoubleRight,
                };
                let u = sample.state;
                let b = [u[5], u[6], u[7]];
                let p = sample.total_pressure - 0.5 * dot(b, b);
                let resolved = term(u, sample.mass_flux, p, branch);
                if blend {
                    let omega = flux.shock_factor;
                    resolved.weighted(hll(B::Hll), omega, 1. - omega)
                } else {
                    resolved
                }
            }
            FluxMethod::Rusanov | FluxMethod::HlldShock => {
                return Err("unsupported momentum decomposition".into());
            }
        };
        if ![
            split.advection,
            split.gas_pressure,
            split.magnetic_pressure,
            split.tension,
            split.diffusion,
            split.total(),
        ]
        .iter()
        .flatten()
        .all(|x| x.is_finite())
        {
            return Err("nonfinite momentum decomposition".into());
        }
        Ok((flux, split))
    }
}
