//! Cooling, star formation and supernova feedback in gas cells.
//!
//! The model is the two-phase interstellar medium of Springel & Hernquist
//! (2003, MNRAS 339, 289) with the primordial cooling network of Katz,
//! Weinberg & Hernquist (1996, ApJS 105, 19). Equations, sources and the
//! engineering choices are recorded in `docs/galaxy/COOLING_RATES_SPEC.md` and
//! `docs/galaxy/ISM_STAR_FORMATION_SPEC.md`. The optional paired kinetic
//! feedback in [`wind`] is a project experiment (`docs/galaxy/KINETIC_WINDS.md`).
//!
//! All public quantities are in SI units and physical (not comoving)
//! coordinates. The crate owns no mesh, no force and no threads.

pub mod closure;
pub mod constants;
pub mod cooling;
pub mod cooling_table;
pub mod ionization;
pub mod metals;
pub mod photo;
pub mod radiation;
pub mod rates;
pub mod root;
pub mod source;
pub mod stars;
pub mod wind;

/// Reasons for which the local physics refuses an input or a step.
///
/// The caller keeps its state: no function of this crate changes a state it
/// then rejects.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum IsmError {
    /// A density, energy, mass, volume or time is not finite or has the wrong sign.
    InvalidInput(&'static str),
    /// The temperature or energy lies outside the interval of the atomic rates.
    OutsideRateDomain { density: f64, energy: f64 },
    /// The redshift lies outside the ultraviolet table.
    UvOutOfRange,
    /// An iteration did not reach its tolerance.
    NotConverged(&'static str),
    /// The star formation threshold has no root in the registered density range.
    NoThresholdRoot,
    /// The star formation threshold has more than one root.
    MultipleThresholdRoots(usize),
    /// No equilibrium between cooling and supernova heating exists.
    NoEquilibrium,
    /// The metal fraction lies outside the range of the passive tracer.
    TracerRange(f64),
    /// The step exceeds a registered limit and must be divided.
    StepTooLarge,
    /// More than the allowed number of steps was needed.
    ResolutionLimit,
}

impl std::fmt::Display for IsmError {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::InvalidInput(name) => write!(formatter, "invalid {name}"),
            Self::OutsideRateDomain { density, energy } => write!(
                formatter,
                "gas of density {density:e} kg/m^3 and energy {energy:e} J/kg is outside the selected cooling model's domain"
            ),
            Self::UvOutOfRange => formatter.write_str("redshift outside the ultraviolet table"),
            Self::NotConverged(name) => write!(formatter, "{name} did not converge"),
            Self::NoThresholdRoot => formatter.write_str("no star formation threshold found"),
            Self::MultipleThresholdRoots(count) => {
                write!(formatter, "{count} star formation thresholds found")
            }
            Self::NoEquilibrium => formatter.write_str("no two-phase equilibrium"),
            Self::TracerRange(value) => write!(formatter, "metal fraction {value} out of range"),
            Self::StepTooLarge => formatter.write_str("source step too large"),
            Self::ResolutionLimit => formatter.write_str("too many source steps"),
        }
    }
}

impl std::error::Error for IsmError {}
