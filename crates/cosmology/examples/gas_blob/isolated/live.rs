//! Live 8³ pilot. Only normal components at opposite seam pairs may change.
use super::*;

pub(super) const LIMIT: f64 = 1e-10;

pub(crate) fn run(args: &[String]) -> Result<()> {
    let [seed, spin] = args else {
        return Err("expected --live-seam guide|zero plus|minus".into());
    };
    let opts = options(Rule::Live, seed, spin, "8", "record.faces", "work.txt")?;
    torque::check_paths([opts.surface, opts.work])?;
    evolve(opts, &format!("live {seed} {spin}"), None)
}

/// Small root on the increasing part of the attainable saving curve.
fn factor(a: f64, b: f64, d: f64) -> Result<f64> {
    if ![a, b, d].into_iter().all(f64::is_finite)
        || b < 0.
        || 2. * b > a + LIMIT
        || d <= LIMIT
        || a - b - d <= LIMIT
    {
        return Err(format!(
            "unsupported seam saving: required {d}, capacity {}, a {a}, b {b}",
            a - b
        )
        .into());
    }
    let x = 2. * d / (a + (a * a - 4. * b * d).sqrt());
    if !x.is_finite() || x <= 0. || x > 1. || (x * (a - b * x) - d).abs() >= LIMIT {
        return Err("invalid seam saving root".into());
    }
    Ok(x)
}

pub(super) fn closing(
    cells: &[CellState3],
    g: &[Vec3],
    grid: Grid,
    target: f64,
) -> Result<(f64, Vec<Vec3>)> {
    let h = grid.dt() / 2.;
    if cells.len() != grid.side.pow(3) || cells.len() != g.len() || !target.is_finite() {
        return Err("invalid seam closing inventory or work".into());
    }
    let mut raw = 0.;
    let mut velocity = Vec::with_capacity(cells.len());
    for (cell, &accel) in cells.iter().zip(g) {
        let [m, px, py, pz, _] = cell.conserved;
        if !m.is_finite() || m <= 0. {
            return Err("invalid seam mass".into());
        }
        let p = [px, py, pz];
        let dv = accel.map(|v| h * v);
        raw += dot(p, dv) + 0.5 * m * dot(dv, dv);
        velocity.push(std::array::from_fn::<_, 3, _>(|k| p[k] / m + dv[k]));
    }
    let mut shifts = Vec::with_capacity(3 * grid.side.pow(2));
    let (mut a, mut b) = (0., 0.);
    for (i, j, k) in opening::seams(grid.side) {
        let (m, n) = (cells[i].conserved[0], cells[j].conserved[0]);
        let u = 0.5 * h * (m * g[i][k] - n * g[j][k]);
        let linear = u * (velocity[i][k] - velocity[j][k]);
        let quadratic = 0.5 * u * u * (1. / m + 1. / n);
        if !linear.is_finite() || !quadratic.is_finite() {
            return Err("nonfinite seam pair".into());
        }
        // Maximize each concave pair curve over the registered interval.
        let t = if quadratic > 0. {
            (linear / (2. * quadratic)).clamp(0., 1.)
        } else {
            0.
        };
        a += linear * t;
        b += quadratic * t * t;
        shifts.push((i, j, k, t * u));
    }
    let d = raw - target;
    let x = factor(a, b, d)?;
    let mut result = g.to_vec();
    let mut residual = 0.;
    for (i, j, k, u) in shifts {
        let (m, n) = (cells[i].conserved[0], cells[j].conserved[0]);
        result[i][k] -= x * u / (h * m);
        result[j][k] += x * u / (h * n);
        residual += h * (m * (result[i][k] - g[i][k]) + n * (result[j][k] - g[j][k])).abs();
    }
    if !residual.is_finite() || residual >= LIMIT {
        return Err("unbalanced seam closing".into());
    }
    eprintln!("saving {d} {} {x}", a - b);
    Ok((x, result))
}

fn entropy(gas: &PeriodicMhd3) -> f64 {
    gas.cells()
        .iter()
        .zip(gas.primitives())
        .map(|(c, q)| c.conserved[0] * (q.pressure.ln() - GAMMA * q.density.ln()) / (GAMMA - 1.))
        .sum()
}

pub(super) struct Guard {
    initial: f64,
    energy: f64,
    entropy: f64,
}
impl Guard {
    pub(super) fn new(gas: &PeriodicMhd3, u: f64) -> Self {
        let energy = totals(gas.cells())[4] + u;
        Self {
            initial: energy,
            energy,
            entropy: entropy(gas),
        }
    }
    pub(super) fn accept(
        &mut self,
        gas: &PeriodicMhd3,
        budget: &Budget,
        step: &Accepted,
    ) -> Result<()> {
        let joint = totals(gas.cells())[4] + step.field.energy;
        let s = entropy(gas);
        let work = step.work.opening.iter().sum::<f64>() + step.work.closing.iter().sum::<f64>()
            - step.work.face.iter().sum::<f64>();
        for (label, v) in [
            ("work", work),
            ("step energy", joint - self.energy),
            ("energy", joint - self.initial),
            ("mass", budget.mass_error),
            ("momentum", budget.momentum_error),
            ("gas energy", budget.energy_error),
            ("kick", budget.kick_error),
            ("mean field", budget.mean_drift),
        ] {
            if !v.is_finite() || v.abs() >= LIMIT {
                return Err(format!("live {label} defect {v}").into());
            }
        }
        let ds = s - self.entropy;
        if !ds.is_finite() || ds < -LIMIT || budget.min_density <= 0. || budget.min_pressure <= 0. {
            return Err(format!("invalid live state, entropy change {ds}").into());
        }
        self.energy = joint;
        self.entropy = s;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn exact_saving() {
        assert_eq!(factor(4., 2., 1.5).unwrap(), 0.5);
        assert_eq!(factor(2., 0., 1.).unwrap(), 0.5);
    }
    #[test]
    fn rejects_missing_margin() {
        for d in [f64::NAN, -1., 0., LIMIT, 2. - LIMIT / 2., 2., 3.] {
            assert!(factor(4., 2., d).is_err());
        }
        assert!(factor(3., 2., 0.5).is_err());
    }
    #[test]
    fn guard_rejects_bad_energy_and_entropy() -> Result<()> {
        let grid = Grid { side: 8, steps: 32 };
        let mut gas = spinning_gas(grid, Spin::Plus, Seed::Guide)?;
        let mut budget = Budget::new(&gas, Seed::Guide, grid);
        let start = field(&gas, false)?;
        let mut check = Guard::new(&gas, start.energy);
        let step = advance(&mut gas, &mut budget, &start, Rule::Live, false, 0.5)?;
        check.accept(&gas, &budget, &step)?;
        check.energy += 1.;
        assert!(check.accept(&gas, &budget, &step).is_err());
        check.energy = totals(gas.cells())[4] + step.field.energy;
        check.entropy += 1.;
        assert!(check.accept(&gas, &budget, &step).is_err());
        Ok(())
    }
}
