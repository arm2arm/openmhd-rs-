//! Ionization equilibrium of hydrogen and helium at a fixed temperature.

use crate::{IsmError, photo::PhotoRates, rates::reactions, root::bracketed};

/// Number densities, `cm^-3`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Species {
    pub electrons: f64,
    pub hi: f64,
    pub hii: f64,
    pub hei: f64,
    pub heii: f64,
    pub heiii: f64,
}

impl Species {
    /// All free particles.
    pub fn particles(&self) -> f64 {
        self.hi + self.hii + self.hei + self.heii + self.heiii + self.electrons
    }

    /// The charge of all ions.
    pub fn ion_charge(&self) -> f64 {
        self.hii + self.heii + 2.0 * self.heiii
    }
}

/// Solves the balance of ionization and recombination.
///
/// The ion charge does not increase with the electron density, so the electron
/// density has exactly one root. Without photoionization the ion fractions do
/// not depend on it, which is also the limit of vanishing photoionization.
pub fn equilibrium(
    hydrogen: f64,
    helium: f64,
    temperature: f64,
    photo: &PhotoRates,
) -> Result<Species, IsmError> {
    let r = reactions(temperature);
    let helium_down = r.recombine_heii + r.dielectronic_heii;
    let [gamma_hi, gamma_hei, gamma_heii] = photo.ionization;
    // Ratios of neighbouring ionization stages, upper to lower.
    let species = |electrons: f64| {
        let photo_ratio = |gamma: f64, down: f64| {
            if gamma == 0.0 {
                0.0
            } else {
                gamma / (down * electrons)
            }
        };
        let hydrogen_ratio = r.ionize_hi / r.recombine_hii + photo_ratio(gamma_hi, r.recombine_hii);
        let first = r.ionize_hei / helium_down + photo_ratio(gamma_hei, helium_down);
        let second = r.ionize_heii / r.recombine_heiii + photo_ratio(gamma_heii, r.recombine_heiii);
        let hi = hydrogen / (1.0 + hydrogen_ratio);
        let hei = helium / (1.0 + first * (1.0 + second));
        Species {
            electrons,
            hi,
            hii: hydrogen_ratio * hi,
            hei,
            heii: first * hei,
            heiii: first * second * hei,
        }
    };
    if photo.ionization == [0.0; 3] {
        let mut state = species(0.0);
        state.electrons = state.ion_charge();
        return Ok(state);
    }
    // All electrons give the smallest ion charge, so the root lies between that
    // charge and all electrons. Rounding can move it just outside.
    let full = hydrogen + 2.0 * helium;
    let least = species(full).ion_charge() * (1.0 - 1.0e-9);
    let balance = |electrons: f64| {
        Ok::<_, IsmError>((species(electrons).ion_charge() - electrons) / electrons)
    };
    let electrons = bracketed(balance, least, full * (1.0 + 1.0e-9), 0.0)?
        .ok_or(IsmError::NotConverged("ionization equilibrium"))?;
    let mut state = species(electrons);
    state.electrons = state.ion_charge();
    Ok(state)
}
