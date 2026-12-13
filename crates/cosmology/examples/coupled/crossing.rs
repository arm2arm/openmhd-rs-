//! Plane-symmetric first crossing. The uniform mass label u is distinct
//! from the stored specific momentum q = a v_pec. G = H0 = L = 1.
use super::{A0, GAMMA, Primitive, Result, State, TAU};
use std::io::Write;

pub(super) const END: f64 = 0.625;
const DUST_CROSSING: f64 = 0.4;
const D0: f64 = A0 / DUST_CROSSING;
const SOUND: f64 = 0.018;

pub(super) fn displacement(u: f64) -> f64 {
    if u == 0. || u == 1. {
        return 0.;
    }
    -D0 * (TAU * (u - 0.5)).sin() / TAU
}

fn label(x: f64) -> f64 {
    // At initialization dx/du >= 1-D0 > 0. Do not invert a folded sheet.
    if x == 0. || x == 1. || x == 0.5 {
        return x;
    }
    let (mut lo, mut hi) = (0., 1.);
    for _ in 0..56 {
        let u = (lo + hi) * 0.5;
        if u + displacement(u) < x {
            lo = u;
        } else {
            hi = u;
        }
    }
    (lo + hi) * 0.5
}

pub(super) fn gas(x: f64, side: usize, mean: f64) -> Primitive {
    let n = side as f64;
    let (l, r) = (label(x - 0.5 / n), label(x + 0.5 / n));
    let factor = n * (r - l);
    // Integrate mass and x momentum in label space. Initialize one common
    // entropy at the resulting cell-average density.
    let c = |u: f64| (TAU * (u - 0.5)).cos();
    let q = A0.sqrt() * D0 * (c(r) - c(l)) / (TAU * TAU * (r - l));
    Primitive {
        density: mean * factor,
        velocity: [q, 0., 0.],
        pressure: mean * SOUND * SOUND * factor.powf(GAMMA) / GAMMA,
        magnetic: [0.; 3],
    }
}

/// Gas columns are Eulerian. DM columns follow original labels, retaining
/// sheet order information even after a caustic. Unwrap about each label.
pub(super) fn write(out: &mut impl Write, state: &State, side: usize, header: bool) -> Result<()> {
    for x in 0..side {
        if header {
            for name in ["rho", "q", "pressure", "entropy", "dm_x", "dm_q"] {
                write!(out, ",{name}_{x}")?;
            }
            continue;
        }
        let u = x as f64 / side as f64;
        let mut totals = [0.; 6];
        for i in (x..state.dm.len()).step_by(side) {
            let p = &state.gas.primitives()[i];
            let dm = &state.dm[i];
            let pos = dm.position()[0];
            let values = [
                p.density,
                p.velocity[0],
                p.pressure,
                p.pressure / p.density.powf(GAMMA),
                pos - (pos - u).round(),
                dm.canonical_momentum()[0],
            ];
            for (sum, v) in totals.iter_mut().zip(values) {
                *sum += v;
            }
        }
        for sum in totals {
            if !sum.is_finite() {
                return Err("nonfinite first-crossing profile".into());
            }
            write!(out, ",{:.17e}", sum / (side * side) as f64)?;
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::coupled::{Case, Setup};

    #[test]
    fn exact_sheet_starts_ordered_with_uniform_gas_entropy() {
        for side in [8, 16, 32, 64] {
            let mut momentum = 0.;
            let mut total = 0.;
            for i in 0..side {
                let x = (i as f64 + 0.5) / side as f64;
                let p = gas(x, side, 1.);
                let u = label(x);
                assert!((u + displacement(u) - x).abs() < 4e-16);
                assert!(label(x - 0.5 / side as f64) < u);
                assert!((p.velocity[0] * (x - 0.5)) < 0.);
                assert!((p.pressure / p.density.powf(GAMMA) - SOUND * SOUND / GAMMA).abs() < 1e-18);
                total += p.density;
                momentum += p.density * p.velocity[0];
            }
            assert!((total / side as f64 - 1.).abs() < 1e-14);
            assert!(momentum.abs() < 1e-14);
        }
    }

    #[test]
    fn crossing_has_a_distinct_clock_and_restart() -> Result<()> {
        let args = ["crossing", "4", "32", "128", "0"].map(str::to_owned);
        let (setup, _) = Setup::parse(&args)?;
        assert_eq!(setup.a(0), A0);
        assert!(setup.a(65) < DUST_CROSSING && setup.a(66) > DUST_CROSSING);
        assert_eq!(setup.a(setup.steps), END);
        let state = State::initial(setup)?;
        let bytes = state.checkpoint(setup)?;
        assert!(
            State::restore(
                Setup {
                    case: Case::Mode,
                    ..setup
                },
                &bytes
            )
            .is_err()
        );
        let restored = State::restore(setup, &bytes)?;
        let mut profile = Vec::new();
        write(&mut profile, &restored, setup.side, false)?;
        assert_eq!(
            profile.iter().filter(|&&b| b == b',').count(),
            6 * setup.side
        );
        Ok(())
    }
}
