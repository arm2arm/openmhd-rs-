//! An opt-in spatial support experiment. Only the dissipative pressure
//! couples siblings. Both thermal states, velocities and masses stay live.
use super::step::{Stress, secant};
use super::{GAMMA, Mode, Pair, Result, evolve, width};

pub(super) fn schedule(args: &[String]) -> Result<(usize, usize)> {
    let [side, clock, end] = args else {
        return Err("expected paired 128 CLOCK END".into());
    };
    if side != "128"
        || !matches!(clock.as_str(), "384" | "768")
        || !matches!(end.as_str(), "98" | "128" | "192")
    {
        return Err("unregistered paired grid, clock or endpoint".into());
    }
    let clock = clock.parse::<usize>()?;
    Ok((clock, end.parse::<usize>()? * (clock / 192)))
}

pub(crate) fn run(args: &[String]) -> Result<()> {
    let (clock, count) = schedule(args)?;
    evolve(128, clock, count, Mode::Paired)
}

/// Allocate the merged layer's mass-weighted K increment. For a child
/// m ΔK = (γ−1) (h1/m)^(γ−1) δp (h0−h1). Positive compression strain
/// sets the relative pressures, including a zero on an expanding child.
pub(super) fn allocate(
    mass: [f64; 2],
    opening: [f64; 2],
    closing: [f64; 2],
    drift: f64,
) -> Result<[f64; 2]> {
    let m = mass[0] + mass[1];
    let h0 = opening[0] + opening[1];
    let h1 = closing[0] + closing[1];
    if !mass
        .into_iter()
        .chain(opening)
        .chain(closing)
        .chain([m, h0, h1, drift])
        .all(|v| v.is_finite() && v > 0.)
    {
        return Err("invalid paired layer or drift".into());
    }

    // Differencing each layer first retains compression even when h0 and
    // h1 round to the same value. A net expansion suppresses both terms.
    let s = [opening[0] - closing[0], opening[1] - closing[1]];
    let total = s[0] + s[1];
    if total <= 0. {
        return Ok([0.; 2]);
    }
    let alpha = GAMMA - 1.;
    let speed = total / drift;
    let parent = 2. / (1. + (h1 / h0).powf(alpha)) * (m / (0.5 * h0 + 0.5 * h1)) * speed * speed;
    let lambda = (h1 / m).powf(alpha);

    // Divide all lengths by the largest compression and both strains by
    // their maximum. This cancels in the ratio and avoids dividing by a
    // quadratic weight that can underflow near a stationary pair.
    let scale = s[0].max(s[1]);
    let length = s.map(|v| v.max(0.) / scale);
    let strain = [0, 1].map(|i| s[i].max(0.) / (0.5 * opening[i] + 0.5 * closing[i]));
    let peak = strain[0].max(strain[1]);
    if !(peak > 0. && peak.is_finite()) {
        return Err("invalid paired compression".into());
    }
    let weight = strain.map(|v| v / peak);
    let terms = [0, 1].map(|i| (closing[i] / mass[i]).powf(alpha) * length[i] * weight[i]);
    let sum = terms[0] + terms[1];
    if !(sum > 0. && sum.is_finite() && lambda > 0. && lambda.is_finite() && parent.is_finite()) {
        return Err("invalid paired pressure weights".into());
    }
    let factor = parent * (total / scale) * (lambda / sum);
    if !factor.is_finite() {
        return Err("invalid paired pressure".into());
    }
    Ok(weight.map(|v| factor * v))
}

pub(super) fn pressures(mass: &[Pair], old: &[Pair], new: &[Pair], drift: f64) -> Result<Vec<f64>> {
    let n = mass.len();
    if n == 0 || !n.is_multiple_of(2) || old.len() != n || new.len() != n {
        return Err("invalid paired layer inventory".into());
    }
    let mut result = Vec::with_capacity(n);
    for i in (0..n).step_by(2) {
        let pair = [i, i + 1];
        result.extend(allocate(
            pair.map(|j| mass[j].gas),
            pair.map(|j| width(old, j).gas),
            pair.map(|j| width(new, j).gas),
            drift,
        )?);
    }
    Ok(result)
}

/// Express the applied pressure in the original H convention so that
/// both the thermal work and the step entropy checks use the same law.
pub(super) fn stress(e: f64, h0: f64, h1: f64, extra: f64) -> Result<Stress> {
    let pressure = secant(e, h0, h1)? + extra;
    let ratio = (h1 / h0).powf(1. - GAMMA);
    let heat = extra * (h0 - h1) * (0.5 + 0.5 / ratio);
    if !(extra >= 0.
        && (h0 > h1 || extra == 0.)
        && pressure.is_finite()
        && ratio > 0.
        && ratio.is_finite()
        && heat >= 0.
        && heat.is_finite())
    {
        return Err("invalid paired work".into());
    }
    Ok(Stress {
        pressure,
        ratio,
        heat,
    })
}
