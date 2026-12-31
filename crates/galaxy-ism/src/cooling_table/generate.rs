//! Public model generators. Neither caller nor table owns private UV rows.

use super::{Axes, CoolingTable, Provenance, Sample, TableError};
use crate::{
    IsmError,
    constants::{BOLTZMANN, GAMMA, PROTON},
    cooling::{Evaluation, Primordial},
    photo::PhotoRates,
    rates::cooling_coefficients,
};

pub(super) fn hydrogen_helium(state: &Evaluation) -> Sample {
    Sample {
        energy: state.energy,
        electrons: state.species.electrons * 1.0e6,
        cooling: state.channels.iter().sum(),
        heating: state.photoheating,
    }
}

impl CoolingTable {
    /// Tabulate the existing direct H/He solver at Z = 0. Query the radiation
    /// history once at each redshift knot. The caller must take the identity
    /// and rate function from the same registered history.
    ///
    /// The cold and hot extensions of [Primordial] apply only when the caller
    /// explicitly includes those temperatures in the supplied grid.
    pub fn primordial(
        axes: Axes,
        uv_identity: [u8; 32],
        mut rates: impl FnMut(f64) -> Result<PhotoRates, IsmError>,
    ) -> Result<Self, TableError> {
        let count = axes.count()?;
        if axes.metallicities.len() != 1 {
            return Err(TableError::InvalidAxis("metallicity"));
        }
        let mut samples = storage(count)?;
        for &z in &axes.redshifts {
            let photo = rates(z).map_err(|_| TableError::Generation)?;
            if uv_identity == [0; 32] && (photo.ionization != [0.; 3] || photo.heating != [0.; 3]) {
                return Err(TableError::IncompatibleUv);
            }
            let model = Primordial::new(photo, z)
                .map_err(|_| TableError::Generation)?
                .with_cold_gas()
                .with_hot_gas();
            for &rho in &axes.densities {
                for &t in &axes.temperatures {
                    let state = model.evaluate(rho, t).map_err(|_| TableError::Generation)?;
                    samples.push(hydrogen_helium(&state));
                }
            }
        }
        Self::new(
            axes,
            samples,
            Provenance {
                model: "OpenMHD KWH96 H/He".into(),
                version: "v1 corrected dielectronic sign, extended cold and hot".into(),
                usage: "MIT generator, caller supplies authorized UV history".into(),
                composition: "X=0.76 Y=0.24 Z=0".into(),
                uv_identity,
            },
        )
    }

    /// Restricted zero-UV continuum control for hot, optically thin gas.
    /// The metal fraction is entirely fully stripped carbon-12. Its ions
    /// contribute charge and free-free emission with the KWH Gaunt factor.
    /// This model omits carbon bound states and metal-line cooling.
    ///
    /// Engineering range 2e7 to 1e8 K, 1e-30 to 1e-23 kg/m³, z <= 63,
    /// Z <= 0.03. Do not extend this control to cold or shielded gas.
    pub fn hot_carbon(axes: Axes) -> Result<Self, TableError> {
        let count = axes.count()?;
        for (axis, low, high, name) in [
            (&axes.temperatures, 2e7, 1e8, "temperature"),
            (&axes.densities, 1e-30, 1e-23, "density"),
            (&axes.redshifts, 0., 63., "redshift"),
            (&axes.metallicities, 0., 0.03, "metallicity"),
        ] {
            if axis[0] < low || axis[axis.len() - 1] > high {
                return Err(TableError::Outside(name));
            }
        }
        let mut samples = storage(count)?;
        for &z in &axes.redshifts {
            let model = Primordial::new(PhotoRates::ZERO, z).map_err(|_| TableError::Generation)?;
            for &metal in &axes.metallicities {
                for &rho in &axes.densities {
                    for &t in &axes.temperatures {
                        // At zero UV all ion fractions are independent of
                        // electron density. Dilute the H/He targets first.
                        let state = model.evaluate(rho, t).map_err(|_| TableError::Generation)?;
                        let mut node = hydrogen_helium(&state);
                        if metal > 0. {
                            let remaining = 1. - metal;
                            let carbon = rho * metal / (12. * PROTON);
                            let electrons = remaining * node.electrons + 6. * carbon;
                            let particles =
                                remaining * state.species.particles() * 1e6 + 7. * carbon;
                            node.energy = BOLTZMANN * t * (particles / rho) / (GAMMA - 1.);
                            node.cooling *= remaining * (electrons / node.electrons);
                            // KWH uses cm^-3 and erg cm^3/s. Convert the
                            // two number densities and erg/cm³ to SI.
                            node.cooling +=
                                1e-13 * cooling_coefficients(t)[9] * electrons * (36. * carbon);
                            node.electrons = electrons;
                        }
                        samples.push(node);
                    }
                }
            }
        }
        Self::new(
            axes,
            samples,
            Provenance {
                model: "OpenMHD KWH96 H/He + carbon continuum".into(),
                version: "v1 zero UV, common KWH Gaunt factor".into(),
                usage: "MIT generator, hot fully stripped carbon control only".into(),
                composition: "X=0.76(1-Z) Y=0.24(1-Z) Z=bare C-12".into(),
                uv_identity: [0; 32],
            },
        )
    }
}

pub(super) fn storage<T>(count: usize) -> Result<Vec<T>, TableError> {
    let mut samples = Vec::new();
    samples
        .try_reserve_exact(count)
        .map_err(|_| TableError::WrongSize)?;
    Ok(samples)
}
