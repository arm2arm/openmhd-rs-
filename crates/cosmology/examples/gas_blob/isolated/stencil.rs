//! Reciprocal boundary forces guided by the negative centered potential gradient.
use super::*;
use live::LIMIT;

pub(crate) fn run(args: &[String]) -> Result<()> {
    let [seed, spin, n] = args else {
        return Err("expected --stencil-seam guide|zero plus|minus 8|16".into());
    };
    let opts = options(Rule::Stencil, seed, spin, n, "record.faces", "work.txt")?;
    torque::check_paths([opts.surface, opts.work])?;
    evolve(opts, &format!("stencil {seed} {spin}"), None)
}

/// One normal direction belongs to one pair, even on a box corner.
struct Pair {
    i: usize,
    j: usize,
    k: usize,
    reduced: f64,
    opposite: f64,
    mismatch: f64,
}

fn pairs_for(cells: &[CellState3], field: &ShortForces, grid: Grid) -> Result<Vec<Pair>> {
    let (n, h) = (grid.side, grid.dt() / 2.);
    if cells.len() != n.pow(3)
        || field.acceleration.len() != cells.len()
        || field.potential.len() != cells.len()
        || cells
            .iter()
            .any(|c| !c.conserved[0].is_finite() || c.conserved[0] <= 0.)
    {
        return Err("invalid stencil inventory or mass".into());
    }
    let mut pairs = Vec::with_capacity(3 * n * n);
    let p = &field.potential;
    for (i, j, k) in opening::seams(n) {
        let stride = [1, n, n * n][k];
        let (a, b) = (field.acceleration[i][k], field.acceleration[j][k]);
        let (m, s) = (cells[i].conserved[0], cells[j].conserved[0]);
        // Cell i has j on its left, and cell j has i on its right.
        let left = (p[j] - p[i + stride]) * n as f64 / 2.;
        let right = (p[j - stride] - p[i]) * n as f64 / 2.;
        let reduced = m * s / (m + s);
        let opposite = h * (m * a - s * b) / 2.;
        let mismatch = h * ((a - b) - (left - right));
        if ![reduced, opposite, mismatch]
            .into_iter()
            .all(f64::is_finite)
            || reduced <= 0.
        {
            return Err("invalid potential difference".into());
        }
        pairs.push(Pair {
            i,
            j,
            k,
            reduced,
            opposite,
            mismatch,
        });
    }
    Ok(pairs)
}

fn apply(
    cells: &[CellState3],
    field: &ShortForces,
    grid: Grid,
    shifts: impl Iterator<Item = (Pair, f64)>,
) -> Result<Vec<Vec3>> {
    let h = grid.dt() / 2.;
    let mut a = field.acceleration.clone();
    let mut residual = 0.;
    for (pair, change) in shifts {
        let Pair {
            i, j, k, opposite, ..
        } = pair;
        if !change.is_finite() || change < opposite.min(0.) || change > opposite.max(0.) {
            return Err(format!("seam shift {change} outside interval to {opposite}").into());
        }
        let (m, n) = (cells[i].conserved[0], cells[j].conserved[0]);
        a[i][k] -= change / (h * m);
        a[j][k] += change / (h * n);
        residual += h
            * (m * (a[i][k] - field.acceleration[i][k]) + n * (a[j][k] - field.acceleration[j][k]))
                .abs();
    }
    if !residual.is_finite() || residual >= LIMIT {
        return Err("nonreciprocal stencil correction".into());
    }
    Ok(a)
}

pub(super) fn opening_force(
    cells: &[CellState3],
    field: &ShortForces,
    grid: Grid,
) -> Result<Vec<Vec3>> {
    let pairs = pairs_for(cells, field, grid)?;
    apply(
        cells,
        field,
        grid,
        pairs.into_iter().map(|p| {
            let shift = p.reduced * p.mismatch;
            (p, shift)
        }),
    )
}

struct Interval {
    pair: Pair,
    raw: f64,
    desired: f64,
    max_fraction: f64,
}
impl Interval {
    fn new(pair: Pair, raw: f64) -> Result<Self> {
        let desired = raw - pair.mismatch;
        let width = pair.opposite / pair.reduced;
        let max_fraction = if width != 0. {
            (raw / width).clamp(0., 1.)
        } else {
            0.
        };
        if ![raw, desired, width].into_iter().all(f64::is_finite)
            || (max_fraction > 0. && raw * desired <= 0.)
        {
            return Err("invalid or reversed relative velocity on stencil interval".into());
        }
        Ok(Self {
            pair,
            raw,
            desired,
            max_fraction,
        })
    }
    fn shift(&self, x: f64) -> f64 {
        if self.max_fraction == 0. {
            return 0.;
        }
        let fraction = ((self.raw - x * self.desired) * self.pair.reduced / self.pair.opposite)
            .clamp(0., self.max_fraction);
        fraction * self.pair.opposite
    }
    fn saving(&self, x: f64) -> f64 {
        let amount = self.shift(x);
        amount * (self.raw - 0.5 * amount / self.pair.reduced)
    }
}

/// Projection onto the independent saving intervals has a monotone total saving.
/// At fixed kinetic energy, closest to x times the target for any positive x
/// also means closest to the target in the reduced-mass norm.
fn solve(rows: &[Interval], need: f64) -> Result<(f64, f64)> {
    let total = |x| rows.iter().map(|p| p.saving(x)).sum::<f64>();
    let cap = total(0.);
    let mut lo = 0.;
    let mut hi = rows
        .iter()
        .filter(|p| p.max_fraction > 0.)
        .map(|p| p.raw / p.desired)
        .fold(1., f64::max);
    if ![cap, need, hi, total(hi)].into_iter().all(f64::is_finite)
        || need <= LIMIT
        || cap - need <= LIMIT
        || total(hi) > need
    {
        return Err(
            format!("invalid stencil saving: need {need}, capacity {cap}, upper {hi}").into(),
        );
    }
    for _ in 0..64 {
        let x = lo + (hi - lo) * 0.5;
        if total(x) > need {
            lo = x;
        } else {
            hi = x;
        }
    }
    let x = lo + (hi - lo) * 0.5;
    let err = (total(x) - need).abs();
    if x <= 0. || !err.is_finite() || err >= LIMIT {
        return Err("stencil root residual".into());
    }
    Ok((x, cap))
}

pub(super) fn closing(
    cells: &[CellState3],
    field: &ShortForces,
    grid: Grid,
    target: f64,
) -> Result<(f64, Vec<Vec3>)> {
    let pairs = pairs_for(cells, field, grid)?;
    let h = grid.dt() / 2.;
    let mut work = 0.;
    let mut velocity = Vec::with_capacity(cells.len());
    for (cell, &g) in cells.iter().zip(&field.acceleration) {
        let [m, px, py, pz, _] = cell.conserved;
        let p = [px, py, pz];
        let dv = g.map(|v| h * v);
        work += dot(p, dv) + 0.5 * m * dot(dv, dv);
        velocity.push(std::array::from_fn::<_, 3, _>(|k| p[k] / m + dv[k]));
    }
    let rows = pairs
        .into_iter()
        .map(|pair| {
            let relative = velocity[pair.i][pair.k] - velocity[pair.j][pair.k];
            Interval::new(pair, relative)
        })
        .collect::<Result<Vec<_>>>()?;
    let need = work - target;
    let (x, capacity) = solve(&rows, need)?;
    let g = apply(
        cells,
        field,
        grid,
        rows.into_iter().map(|p| {
            let shift = p.shift(x);
            (p.pair, shift)
        }),
    )?;
    eprintln!("saving {need} {capacity} {x}");
    Ok((x, g))
}

#[cfg(test)]
mod tests {
    use super::*;
    fn pair(u: f64, delta: f64) -> Pair {
        Pair {
            i: 0,
            j: 1,
            k: 0,
            reduced: 1.,
            opposite: u,
            mismatch: delta,
        }
    }
    #[test]
    fn closest_admissible_pair() -> Result<()> {
        // At x=0.5 the two raw velocities 4 and -2 become 3 and -0.5.
        // First interval saturates. Total savings 3.5 + 1.875.
        let rows = [
            Interval::new(pair(1., 2.), 4.)?,
            Interval::new(pair(-2., -1.), -2.)?,
        ];
        let (x, capacity) = solve(&rows, 5.375)?;
        assert!((x - 0.5).abs() < 1e-14);
        assert_eq!(capacity, 5.5);
        assert_eq!(rows[0].shift(x), 1.);
        assert!((rows[1].shift(x) + 1.5).abs() < 1e-14);
        Ok(())
    }
    #[test]
    fn reject_reversed_or_missing_saving() -> Result<()> {
        assert!(Interval::new(pair(2., 2.), 1.).is_err());
        let rows = [Interval::new(pair(2., 1.), 2.)?];
        for d in [0., 2., 3., f64::NAN] {
            assert!(solve(&rows, d).is_err());
        }
        let fixed = Interval::new(pair(-2., 1.), 2.)?;
        assert_eq!(fixed.saving(0.), 0.);
        Ok(())
    }
    #[test]
    fn periodic_stencil_keeps_pair_force() -> Result<()> {
        let grid = Grid { side: 8, steps: 32 };
        let gas = spinning_gas(grid, Spin::Plus, Seed::Guide)?;
        let raw = field(&gas, false)?;
        let g = opening_force(gas.cells(), &raw, grid)?;
        let (i, j) = (0, 7);
        let phi = &raw.potential;
        let delta = 4. * (phi[j] - phi[1] - phi[6] + phi[i]);
        assert!((g[i][0] - g[j][0] - delta).abs() < LIMIT);
        assert_eq!(g[73], raw.acceleration[73]);
        Ok(())
    }
}
