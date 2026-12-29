//! A diagnostic for reflection-symmetric infall, not a 3D gravity kernel.
//! Hold transport and its measured work fixed. Change the closing kick of
//! each reflected pair by equal and opposite impulses to isolate how much
//! of the observed entropy defect was introduced by the two gravity kicks.
use super::{Field, PeriodicMhd3, Result, Vec3};

#[derive(Default)]
pub(super) struct Stats {
    original_heat: f64,
    corrected_heat: f64,
    impulse: f64,
    adjustment: f64,
    imbalance: f64,
}

impl Stats {
    pub(super) fn columns(&self) -> [(&'static str, f64); 5] {
        [
            ("original_heat_l1", self.original_heat),
            ("corrected_heat_l1", self.corrected_heat),
            ("closing_impulse_l1", self.impulse),
            ("impulse_change_l1", self.adjustment),
            ("impulse_imbalance_l1", self.imbalance),
        ]
    }
}

/// For post-kick relative velocity d and reduced mass μ, a further
/// impulse (+J, -J) adds d J + J²/(2 μ) to the pair's kinetic energy.
/// Choose the root nearest J = 0 without subtracting nearly equal speeds.
fn adjust(d: f64, mu: f64, energy: f64) -> Result<f64> {
    if !d.is_finite() || !(mu > 0. && mu.is_finite()) || !energy.is_finite() {
        return Err("invalid reflected pair".into());
    }
    if energy == 0. {
        return Ok(0.);
    }
    let square = d * d + 2. * energy / mu;
    if d == 0. || !square.is_finite() || square < 0. {
        return Err("no unique feasible impulse for the measured layer work".into());
    }
    let impulse = 2. * energy / (d + square.sqrt().copysign(d));
    if !impulse.is_finite() {
        return Err("nonfinite reflected impulse".into());
    }
    Ok(impulse)
}

pub(super) fn closing(
    gas: &PeriodicMhd3,
    field: &Field,
    dt: f64,
    pending: &[f64],
) -> Result<(Vec<Vec3>, Stats)> {
    let n = field
        .layer_faces
        .as_ref()
        .ok_or("expected layer gravity")?
        .len();
    let cells = gas.cells();
    if !matches!(n, 8 | 16 | 32 | 64)
        || cells.len() != n.pow(3)
        || pending.len() != cells.len()
        || field.force.len() != 2 * cells.len()
        || !(dt > 0. && dt.is_finite())
    {
        return Err("invalid layer impulse inventory".into());
    }
    let mut force = field.force.clone();
    let mut stats = Stats::default();
    for row in (0..cells.len()).step_by(n) {
        for x in 0..n / 2 {
            let pair = [row + x, row + n - 1 - x];
            let [ml, mr] = pair.map(|i| cells[i].conserved[0]);
            let speed = |i: usize| cells[i].conserved[1] / cells[i].conserved[0];
            let trial = |i: usize| speed(i) + dt * field.force[i][0];
            let [l, r] = pair;
            if (ml / mr - 1.).abs() > 1e-10
                || (speed(l) + speed(r)).abs() > 1e-10
                || (field.force[l][0] + field.force[r][0]).abs() > 1e-10
                || pair.iter().any(|&i| field.force[i][1..] != [0., 0.])
            {
                return Err("paired impulse requires reflection-symmetric infall".into());
            }
            // pending = measured face work less the actual opening kick.
            // No gas energy, particle impulse or next-step field is changed.
            let heat = |i: usize, impulse: f64| {
                pending[i] - impulse * (speed(i) + 0.5 * impulse / cells[i].conserved[0])
            };
            let original = |i: usize| cells[i].conserved[0] * (dt * field.force[i][0]);
            let [a, b] = pair.map(|i| heat(i, original(i)));
            let change = adjust(trial(l) - trial(r), ml * mr / (ml + mr), a + b)?;
            stats.original_heat += a.abs() + b.abs();
            let mut net = 0.;
            for (i, correction) in [(l, change), (r, -change)] {
                let m = cells[i].conserved[0];
                force[i][0] += correction / (dt * m);
                let actual = m * (dt * force[i][0]);
                let difference = actual - original(i);
                stats.impulse += original(i).abs();
                stats.adjustment += difference.abs();
                stats.corrected_heat += heat(i, actual).abs();
                net += difference;
            }
            stats.imbalance += net.abs();
        }
    }
    Ok((force, stats))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn nearest_root_keeps_relative_direction_and_rejects_impossible_work() -> Result<()> {
        let mu = 2. * 3. / (2. + 3.);
        for d in [-2., 2.] {
            for energy in [-1., -1e-20, 0., 1e-20, 1.] {
                let j = adjust(d, mu, energy)?;
                assert_eq!((d + j / mu).signum(), d.signum());
                assert!((d * j + j * j / (2. * mu) - energy).abs() <= 1e-14 * energy.abs());
            }
        }
        assert_eq!(adjust(0., mu, 0.)?, 0.);
        assert!(adjust(0., mu, 1.).is_err());
        assert!(adjust(2., mu, -3.).is_err());
        assert!(adjust(2., 0., 1.).is_err());
        assert!(adjust(2., mu, f64::NAN).is_err());
        Ok(())
    }
}
