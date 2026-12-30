//! Two-level, optically thin [C II] with an isotropic CMB.
//!
//! Goldsmith et al. (2012), arXiv:1209.4536v2, §2 and equations 2–3,
//! 6–10, 40 and 42. The joint range of the two collision fits is
//! 100–2,000 K. Densities used with their coefficients are in cm⁻³.

use super::{
    Axes, CoolingTable, Provenance, TableError,
    generate::{hydrogen_helium, storage},
};
use crate::{
    constants::{BOLTZMANN, CMB_TEMPERATURE, GAMMA, PROTON},
    cooling::Primordial,
    photo::PhotoRates,
};
use libm::{exp, expm1, pow};
use sha2::{Digest, Sha256};

const GAP: f64 = 91.25; // hν/k in K
const DECAY: f64 = 2.3e-6; // spontaneous decays per second
const RATIO: f64 = 2.; // upper to lower statistical weight
const MASS: f64 = 12. * PROTON;

// Factor the difference exp(-GAP/T) - exp(-GAP/Tcmb) out of the signed
// exchange. Evaluate it at the actual query even between coarse grid nodes.
// Using expm1 preserves the sign close to radiative equilibrium.
pub(super) fn loss(factor: f64, density: f64, metal: f64, t: f64, z: f64) -> f64 {
    let radiation = CMB_TEMPERATURE * (1. + z);
    let delta = GAP * (radiation - t) / (radiation * t);
    density * density * metal * factor * exp(-GAP / t) * -expm1(delta)
}

// The two level populations add to n(C+). Eliminate them in steady state,
// then multiply numerator and denominator by 1 - exp(-GAP/Tcmb). Remove
// rho² Z analytically so the per-abundance factor is defined even at Z=0.
fn factor(rho: f64, t: f64, z: f64, hi: f64, electrons: f64) -> f64 {
    let down = hi * 7.6e-10 * pow(t / 100., 0.14) + electrons * 8.7e-8 * pow(t / 2000., -0.37);
    let gas = exp(-GAP / t);
    let bath = exp(-GAP / (CMB_TEMPERATURE * (1. + z)));
    let denominator = (1. - bath) * (1. + RATIO * gas) * down + (1. + RATIO * bath) * DECAY;
    BOLTZMANN * GAP / MASS * RATIO * (down / rho) * DECAY / denominator
}

impl CoolingTable {
    /// Optically thin atomic gas with carbon-12 held singly ionized.
    /// No ionizing UV, H₂, dust, shielding, trapping or carbon chemistry.
    /// C⁺ contributes one electron, one ion and the 158 μm line. The line
    /// includes CMB pumping. Compton scattering is evaluated separately.
    ///
    /// Experiment limits are 100–2,000 K, 1e-26 to 1e-16 kg/m³, z ≤ 63,
    /// Z ≤ 0.003. The caller must justify the atomic, optically thin and
    /// fixed ionization assumptions. Density alone does not ensure them.
    pub fn cold_carbon(axes: Axes) -> Result<Self, TableError> {
        let count = axes.count()?;
        for (axis, low, high, name) in [
            (&axes.temperatures, 100., 2000., "temperature"),
            (&axes.densities, 1e-26, 1e-16, "density"),
            (&axes.redshifts, 0., 63., "redshift"),
            (&axes.metallicities, 0., 0.003, "metallicity"),
        ] {
            if axis[0] < low || axis[axis.len() - 1] > high {
                return Err(TableError::Outside(name));
            }
        }
        let mut samples = storage(count)?;
        let mut factors = storage(count)?;
        for &z in &axes.redshifts {
            let model = Primordial::new(PhotoRates::ZERO, z)
                .map_err(|_| TableError::Generation)?
                .with_cold_gas();
            for &metal in &axes.metallicities {
                for &rho in &axes.densities {
                    for &t in &axes.temperatures {
                        // At zero UV the H and He equilibrium fractions are
                        // independent of electron density. Add C+ electrons
                        // before computing *any* collision rate. This also
                        // works when primordial electrons underflow to zero.
                        let mut s = model
                            .species(rho * (1. - metal), t)
                            .map_err(|_| TableError::Generation)?;
                        let carbon = rho * metal / MASS * 1e-6;
                        s.electrons += carbon;
                        let energy =
                            BOLTZMANN * t * ((s.particles() + carbon) * 1e6 / rho) / (GAMMA - 1.);
                        samples.push(hydrogen_helium(&model.assemble(s, t, energy)));
                        let value = factor(rho, t, z, s.hi, s.electrons);
                        if !value.is_finite() || value <= 0. {
                            return Err(TableError::InvalidSample);
                        }
                        factors.push(value);
                    }
                }
            }
        }
        let mut table = Self::new(
            axes,
            samples,
            Provenance {
                model: "OpenMHD extended cold KWH96 H/He + [C II] 158 um".into(),
                version:
                    "v1 Goldsmith et al. arXiv:1209.4536v2 eqs 40,42 H and e, escape=1, CMB only"
                        .into(),
                usage: "MIT generator from published equations, fixed C+ control only".into(),
                composition: "X=0.76(1-Z) Y=0.24(1-Z) Z=singly ionized C-12".into(),
                uv_identity: [0; 32],
            },
        )?;
        // A caller cannot reproduce the line's identity by labeling a
        // four-field payload with the same model name and version.
        let mut digest = Sha256::new();
        digest.update(b"openmhd-cooling-cii-v1/rho^2-Z-boltzmann-difference");
        digest.update(table.identity);
        for value in &factors {
            digest.update(value.to_le_bytes());
        }
        table.identity = digest.finalize().into();
        table.carbon = Some(factors);
        Ok(table)
    }
}
