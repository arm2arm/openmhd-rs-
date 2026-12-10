//! Opt-in dual-energy (entropy) closure `dual-energy-entropy-v1`.
//!
//! Each cell also carries the integral S = ∫ ρA dV of the entropy function
//! A = P/ρ^γ. Its face flux is the mass flux times the upwind face value of A.
//! At every stage closure the cell takes its pressure either from the total
//! energy (E − ½ρ|v|² − ½|B|², the default and only path without this option)
//! or from the advected entropy (P = A ρ^γ). See `docs/DUAL_ENERGY.md` for the
//! criterion, the threshold values and where pressure enters the solvers.
//!
//! The switch is an engineering design for this project. It follows the
//! AREPO-style idea of an advected entropy that replaces the energy-derived
//! pressure in cold, unshocked cells (Springel 2010). The criterion and the
//! threshold values below are this project's choices, not values taken from
//! the AREPO source or from a paper.
use mhd_core::{Conservative, Vec3, dot};

/// Parameters of the switch. `V1` is the frozen configuration.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct DualEnergy {
    /// A cell is cold when e_E < `cold_fraction` · (K_w + M): the energy-derived
    /// thermal energy is below this fraction of the kinetic energy relative to
    /// the cell's generator plus the magnetic energy.
    pub cold_fraction: f64,
    /// Shock Mach threshold of the compressive-face detector.
    pub shock_mach: f64,
}

impl DualEnergy {
    /// `dual-energy-entropy-v1`: cold below 10% of K_w + M; shocks from Mach 1.1.
    pub const V1: Self = Self {
        cold_fraction: 0.1,
        shock_mach: 1.1,
    };
    pub const NAME: &'static str = "dual-energy-entropy-v1";

    pub fn validate(self) -> Result<(), String> {
        if !self.cold_fraction.is_finite()
            || self.cold_fraction <= 0.
            || !self.shock_mach.is_finite()
            || self.shock_mach <= 1.
        {
            return Err(
                "dual energy needs a positive cold fraction and a shock Mach above one".into(),
            );
        }
        Ok(())
    }
}

/// Which pressure a closed cell uses.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Branch {
    /// Pressure from E − K − M; the entropy is resynchronized from it.
    Energy,
    /// Pressure from the advected entropy; E is reset to e_S + K + M.
    Entropy,
}

/// Result of the switch for one cell, in densities (per unit volume).
#[derive(Clone, Copy, Debug)]
pub struct Selection {
    pub branch: Branch,
    /// Total energy density after the switch (changed only on the entropy branch).
    pub energy: f64,
    /// Entropy density ρA after the switch (resynchronized on the energy branch).
    pub entropy: f64,
    /// Energy density added by the reset: `energy` minus the conservative value.
    pub injected: f64,
    /// Pressures from the entropy and unmodified energy, on the entropy branch.
    pub entropy_branch_pressures: Option<[f64; 2]>,
    /// The cold test held. With `shocked` false and a positive entropy, the
    /// branch is the entropy branch exactly when the energy update did not
    /// raise the entropy.
    pub cold: bool,
    /// The advected entropy was not finite and positive.
    pub invalid_entropy: bool,
}

/// Entropy density ρA = P ρ^(1−γ) of a positive state.
pub fn entropy_density(gamma: f64, density: f64, pressure: f64) -> f64 {
    pressure * density.powf(1. - gamma)
}

/// Internal energy density of entropy density `s` at `density`: s ρ^(γ−1)/(γ−1).
pub fn entropy_internal_energy(gamma: f64, density: f64, s: f64) -> f64 {
    s * density.powf(gamma - 1.) / (gamma - 1.)
}

/// Apply the switch to one cell. `u` holds densities: ρ, momentum and total
/// energy including ½|B|². `frame` is the generator velocity of the cell in the
/// solver frame. `shocked` is the stage's shock flag for this cell.
///
/// Entropy branch iff: not shocked, cold, the advected entropy is finite and
/// positive, and e_E ≤ e_S (the energy update did not raise the entropy).
/// Otherwise the energy branch keeps E and resynchronizes ρA from P_E when
/// P_E is positive (a nonpositive P_E is left for the usual positivity check).
pub fn select(
    params: DualEnergy,
    gamma: f64,
    u: Conservative,
    b: Vec3,
    s: f64,
    frame: Vec3,
    shocked: bool,
) -> Selection {
    let rho = u[0];
    let velocity = [u[1] / rho, u[2] / rho, u[3] / rho];
    // The expression of `IdealGas::recover`, so both branches agree with it.
    let mechanical = 0.5 * (rho * dot(velocity, velocity) + dot(b, b));
    let thermal = u[4] - mechanical;
    let relative: Vec3 = std::array::from_fn(|k| velocity[k] - frame[k]);
    let reference = 0.5 * (rho * dot(relative, relative) + dot(b, b));
    let cold = thermal < params.cold_fraction * reference;
    let valid = s.is_finite() && s > 0. && rho.is_finite() && rho > 0.;
    let from_entropy = if valid {
        entropy_internal_energy(gamma, rho, s)
    } else {
        f64::NAN
    };
    let use_entropy =
        !shocked && cold && valid && from_entropy.is_finite() && thermal <= from_entropy;
    if use_entropy {
        let energy = from_entropy + mechanical;
        return Selection {
            branch: Branch::Entropy,
            energy,
            entropy: s,
            injected: energy - u[4],
            entropy_branch_pressures: Some([from_entropy, thermal].map(|e| (gamma - 1.) * e)),
            cold,
            invalid_entropy: false,
        };
    }
    let entropy = if thermal > 0. && thermal.is_finite() {
        entropy_density(gamma, rho, (gamma - 1.) * thermal)
    } else {
        s
    };
    Selection {
        branch: Branch::Energy,
        energy: u[4],
        entropy,
        injected: 0.,
        entropy_branch_pressures: None,
        cold,
        invalid_entropy: !valid,
    }
}

/// Cell state seen by the compressive-face shock detector.
#[derive(Clone, Copy, Debug)]
pub struct ShockState {
    pub density: f64,
    pub velocity: Vec3,
    pub pressure: f64,
}

/// Compressive-face detector. `normal` points from `left` to `right`. Returns
/// `Some(true)` when the right cell is the post-shock (higher-pressure) side of
/// a shock, `Some(false)` for the left cell, and `None` without a shock.
///
/// A face is a shock when the normal velocity converges, (v_R − v_L)·n < 0,
/// and both hydrodynamic Rankine–Hugoniot Mach estimates reach `mach`: the one
/// from the gas-pressure ratio, M² = 1 + (γ+1)/(2γ)·(P_hi/P_lo − 1), and the
/// one from the normal velocity jump, |Δu| = 2c_lo/(γ+1)·(M − 1/M), with c_lo
/// the sound speed of the low-pressure (pre-shock) side.
pub fn shock_side(
    gamma: f64,
    mach: f64,
    left: ShockState,
    right: ShockState,
    normal: Vec3,
) -> Option<bool> {
    let du = dot(
        std::array::from_fn(|k| right.velocity[k] - left.velocity[k]),
        normal,
    );
    if du.partial_cmp(&0.) != Some(std::cmp::Ordering::Less) || left.pressure == right.pressure {
        return None;
    }
    let right_high = right.pressure > left.pressure;
    let (low, high) = if right_high {
        (left, right)
    } else {
        (right, left)
    };
    let ratio = high.pressure / low.pressure;
    let pressure_mach_squared = 1. + (gamma + 1.) / (2. * gamma) * (ratio - 1.);
    let sound = (gamma * low.pressure / low.density).sqrt();
    let x = (gamma + 1.) * (-du) / (2. * sound);
    let velocity_mach = 0.5 * (x + (x * x + 4.).sqrt());
    (pressure_mach_squared >= mach * mach && velocity_mach >= mach).then_some(right_high)
}

/// Upwind face value: the left trace when the mass flux leaves the left cell.
pub fn upwind(mass_flux: f64, left: f64, right: f64) -> f64 {
    if mass_flux >= 0. { left } else { right }
}

#[cfg(test)]
mod tests {
    use super::*;
    use mhd_core::IdealGas;

    const GAMMA: f64 = 5. / 3.;

    fn state(rho: f64, v: Vec3, p: f64, b: Vec3) -> Conservative {
        IdealGas::new(GAMMA)
            .unwrap()
            .conservative(mhd_core::Primitive {
                density: rho,
                velocity: v,
                pressure: p,
                magnetic: b,
            })
            .unwrap()
    }

    #[test]
    fn warm_cells_keep_energy_and_resynchronize_entropy() {
        let u = state(1., [0.1, 0., 0.], 1., [0.2, 0., 0.]);
        let s = 0.5;
        let x = select(DualEnergy::V1, GAMMA, u, [0.2, 0., 0.], s, [0.; 3], false);
        assert_eq!(x.branch, Branch::Energy);
        assert_eq!(x.energy.to_bits(), u[4].to_bits());
        assert!(!x.cold);
        assert!((x.entropy - 1.).abs() < 1e-14);
        assert_eq!(x.injected, 0.);
    }

    #[test]
    fn cold_drained_cell_takes_the_entropy_pressure() {
        let gas = IdealGas::new(GAMMA).unwrap();
        let (rho, v, b) = (0.2, [-2., 1.8, 0.], [0.2, 0., 0.]);
        // The advected entropy remembers P = 0.04; the energy holds P = 0.001.
        let s = entropy_density(GAMMA, rho, 0.04);
        let u = state(rho, v, 0.001, b);
        let x = select(DualEnergy::V1, GAMMA, u, b, s, [0.; 3], false);
        assert_eq!(x.branch, Branch::Entropy);
        assert_eq!(x.entropy, s);
        assert!(x.injected > 0.);
        let q = gas.recover([u[0], u[1], u[2], u[3], x.energy], b).unwrap();
        assert!((q.pressure - 0.04).abs() < 1e-14);
        let [entropy_pressure, energy_pressure] = x.entropy_branch_pressures.unwrap();
        assert!((entropy_pressure - q.pressure).abs() < 1e-14);
        assert!((energy_pressure - 0.001).abs() < 1e-14);
        // A negative energy-derived pressure is also replaced.
        let mut negative = u;
        negative[4] -= 0.01;
        let y = select(DualEnergy::V1, GAMMA, negative, b, s, [0.; 3], false);
        assert_eq!(y.branch, Branch::Entropy);
        assert_eq!(y.energy.to_bits(), x.energy.to_bits());
    }

    #[test]
    fn shocks_entropy_gain_and_invalid_entropy_keep_the_energy() {
        let (rho, v, b) = (0.2, [-2., 1.8, 0.], [0.2, 0., 0.]);
        let s = entropy_density(GAMMA, rho, 0.04);
        let drained = state(rho, v, 0.001, b);
        let shocked = select(DualEnergy::V1, GAMMA, drained, b, s, [0.; 3], true);
        assert_eq!(shocked.branch, Branch::Energy);
        assert!((shocked.entropy - entropy_density(GAMMA, rho, 0.001)).abs() < 1e-15);
        // Cold, but heated above the advected entropy: the energy wins.
        let heated = state(rho, v, 0.045, b);
        let gained = select(DualEnergy::V1, GAMMA, heated, b, s, [0.; 3], false);
        assert!(gained.cold);
        assert_eq!(gained.branch, Branch::Energy);
        for bad in [0., -1., f64::NAN] {
            let x = select(DualEnergy::V1, GAMMA, drained, b, bad, [0.; 3], false);
            assert_eq!(x.branch, Branch::Energy);
            assert!(x.invalid_entropy);
        }
    }

    #[test]
    fn the_cold_test_uses_the_velocity_relative_to_the_generator() {
        let (rho, v, b) = (0.2, [-2., 1.8, 0.], [0.; 3]);
        let s = entropy_density(GAMMA, rho, 0.04);
        let u = state(rho, v, 0.001, b);
        // Moving with the cell, there is no kinetic energy to compare with.
        let comoving = select(DualEnergy::V1, GAMMA, u, b, s, v, false);
        assert!(!comoving.cold);
        assert_eq!(comoving.branch, Branch::Energy);
    }

    #[test]
    fn the_detector_marks_only_the_post_shock_side_of_compressive_faces() {
        let gamma = GAMMA;
        let pre = ShockState {
            density: 1.,
            velocity: [1., 0., 0.],
            pressure: 1.,
        };
        // Rankine–Hugoniot states of a Mach 2 shock moving to −x.
        let m: f64 = 2.;
        let ratio = (2. * gamma * m * m - (gamma - 1.)) / (gamma + 1.);
        let compression = (gamma + 1.) * m * m / ((gamma - 1.) * m * m + 2.);
        let c = gamma.sqrt();
        let jump = 2. * c / (gamma + 1.) * (m - 1. / m);
        let post = ShockState {
            density: compression,
            velocity: [1. - jump, 0., 0.],
            pressure: ratio,
        };
        assert_eq!(shock_side(gamma, 1.1, pre, post, [1., 0., 0.]), Some(true));
        assert_eq!(
            shock_side(gamma, 1.1, post, pre, [-1., 0., 0.]),
            Some(false)
        );
        // Diverging flow, a weak jump, and a pressure jump without velocity
        // convergence are not shocks.
        assert_eq!(shock_side(gamma, 1.1, post, pre, [1., 0., 0.]), None);
        let weak = ShockState {
            pressure: 1.1,
            ..post
        };
        assert_eq!(shock_side(gamma, 1.1, pre, weak, [1., 0., 0.]), None);
        let slow = ShockState {
            velocity: [0.99, 0., 0.],
            ..post
        };
        assert_eq!(shock_side(gamma, 1.1, pre, slow, [1., 0., 0.]), None);
        assert_eq!(shock_side(gamma, 2.01, pre, post, [1., 0., 0.]), None);
    }
}
