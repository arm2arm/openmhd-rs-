//! Ground ordinal zero. The rows and face neighbors are in the same order
//! as the serial graph even when the Peano-Hilbert cut is non-contiguous.
use super::super::{sparse, sum};
use super::*;

struct Neighbor {
    slot: usize,
    weight: f64,
    left: bool,
}

struct Matrix<'a, L> {
    layout: &'a L,
    route: Option<Box<dyn RepeatedRows<1> + 'a>>,
    columns: &'a [usize],
    ids: &'a [usize],
    rows: Vec<Vec<Neighbor>>,
}

impl<L: Reductions> Matrix<'_, L> {
    fn halo(&self, x: &[f64]) -> Result<Vec<f64>> {
        match &self.route {
            None => Ok(x.to_vec()),
            Some(r) => {
                let local: Vec<_> = x.iter().map(|&v| [v]).collect();
                let rows = r.apply(&local).map_err(SweepError3::Distribution)?;
                Ok(rows.into_iter().map(|[v]| v).collect())
            }
        }
    }

    fn connected(&self) -> Result<()> {
        let mut reached: Vec<_> = self.ids.iter().map(|&i| f64::from(i == 0)).collect();
        loop {
            let peers = self.halo(&reached)?;
            let mut changed = false;
            for (known, neighbors) in reached.iter_mut().zip(&self.rows) {
                if *known == 0. && neighbors.iter().any(|e| peers[e.slot] != 0.) {
                    *known = 1.;
                    changed = true;
                }
            }
            let [missing, progress] = self
                .layout
                .maxima([f64::from(reached.contains(&0.)), f64::from(changed)]);
            if missing == 0. {
                return Ok(());
            }
            if progress == 0. {
                return Err(SweepError3::SingularGraph);
            }
        }
    }

    fn iterative(&self, n: usize, defects: &[f64]) -> Result<(Vec<f64>, f64)> {
        let mut norm = 0_f64;
        let mut diagonal = Vec::with_capacity(self.ids.len());
        let mut rhs = Vec::with_capacity(self.ids.len());
        let mut ones = Vec::with_capacity(self.ids.len());
        for ((&i, row), &b) in self.ids.iter().zip(&self.rows).zip(defects) {
            if i == 0 {
                diagonal.push(1.);
                ones.push(0.);
                rhs.push(0.);
                continue;
            }
            let mut d = 0.;
            let mut off = 0.;
            for e in row {
                d += e.weight;
                if self.columns[e.slot] != 0 {
                    off += e.weight;
                }
            }
            norm = norm.max(d + off);
            diagonal.push(d);
            rhs.push(b);
            ones.push(1.);
        }
        let [norm] = self.layout.maxima([norm]);
        if !norm.is_finite() {
            return Err(SweepError3::NonFinite);
        }
        let x = sparse::pcg(self, &diagonal, norm, n - 1, &rhs)?;
        let witness = sparse::pcg(self, &diagonal, norm, n - 1, &ones)?;
        let [inv] = self.layout.maxima([witness.into_iter().fold(0., f64::max)]);
        Ok((x, norm * inv))
    }

    // Same crossover as the reference. Each rank keeps only its rows of
    // the small matrix. Stream one triangular pivot and both forward RHS
    // values per step, then two scalars per backward step. Store transposed
    // entries in the unused upper triangle for the ascending reverse dots.
    fn dense(&self, owners: &[usize], defects: &[f64]) -> Result<(Vec<f64>, f64)> {
        let n = owners.len();
        if n == 1 {
            return Ok((vec![0.; self.ids.len()], 1.));
        }
        let mut a = vec![vec![0.; n]; self.ids.len()];
        let mut norm = 0_f64;
        for ((row, &i), edges) in a.iter_mut().zip(self.ids).zip(&self.rows) {
            if i == 0 {
                continue;
            }
            for e in edges {
                let j = self.columns[e.slot];
                row[i] += e.weight;
                if j != 0 {
                    row[j] -= e.weight;
                }
            }
            norm = norm.max(sum(row[1..].iter().map(|x| x.abs())));
        }
        let [norm] = self.layout.maxima([norm]);
        let mut y = vec![[0.; 2]; n];
        let mut pivot = vec![0.; n + 2];
        for (k, &owner) in owners.iter().enumerate().skip(1) {
            if owner == self.layout.rank() {
                let j = self.ids.binary_search(&k).expect("validated cut");
                let row = &a[j];
                let diag = (row[k] - sum(row[1..k].iter().map(|x| x * x))).sqrt();
                pivot[1..k].copy_from_slice(&row[1..k]);
                pivot[k] = diag;
                for (u, rhs) in [defects[j], 1.].into_iter().enumerate() {
                    pivot[k + 1 + u] = (rhs - sum((1..k).map(|r| row[r] * y[r][u]))) / diag;
                }
            }
            self.layout.broadcast_row(owner, &mut pivot[1..k + 3]);
            if pivot[k] <= 0. || !pivot[1..k + 3].iter().all(|v| v.is_finite()) {
                return Err(SweepError3::SingularGraph);
            }
            y[k] = [pivot[k + 1], pivot[k + 2]];
            for (&i, row) in self.ids.iter().zip(&mut a) {
                if i == 0 {
                    continue;
                }
                row[k] = if i <= k {
                    pivot[i]
                } else {
                    (row[k] - sum((1..k).map(|j| row[j] * pivot[j]))) / pivot[k]
                };
            }
        }
        for k in (1..n).rev() {
            let owner = owners[k];
            let mut result = [0.; 2];
            if owner == self.layout.rank() {
                let row = &a[self.ids.binary_search(&k).expect("validated cut")];
                for (u, v) in result.iter_mut().enumerate() {
                    *v = (y[k][u] - sum((k + 1..n).map(|j| row[j] * y[j][u]))) / row[k];
                }
            }
            self.layout.broadcast_row(owner, &mut result);
            if !result.iter().all(|v| v.is_finite()) {
                return Err(SweepError3::NonFinite);
            }
            y[k] = result;
        }
        Ok((
            self.ids.iter().map(|&i| y[i][0]).collect(),
            norm * y.iter().map(|v| v[1]).fold(0., f64::max),
        ))
    }
}

impl<L: Reductions> sparse::Matrix for Matrix<'_, L> {
    fn reduce(&self, products: impl Iterator<Item = f64>) -> Result<f64> {
        exact::sum(self.layout, products)
    }
    fn maxima<const N: usize>(&self, local: [f64; N]) -> [f64; N] {
        self.layout.maxima(local)
    }
    fn apply(&self, x: &[f64], out: &mut [f64]) -> Result<()> {
        let peers = self.halo(x)?;
        let rows = &self.rows;
        let ids = self.ids;
        let evaluate = |i: usize| {
            let mut v = 0.;
            if ids[i] != 0 {
                for e in &rows[i] {
                    if e.left {
                        v += e.weight * (x[i] - peers[e.slot]);
                    } else {
                        v -= e.weight * (peers[e.slot] - x[i]);
                    }
                }
            }
            v
        };
        if out.len() >= 1024 {
            self.layout
                .with_local_team(|| {
                    mhd_parallel::fill_indexed(
                        out,
                        std::num::NonZeroUsize::new(128).unwrap(),
                        evaluate,
                    )
                })
                .map_err(SweepError3::Distribution)?;
        } else {
            for (i, v) in out.iter_mut().enumerate() {
                *v = evaluate(i);
            }
        }
        Ok(())
    }
}

pub(super) fn solve<L: Reductions>(
    ledger: &LocalSweeps3<'_, L>,
    ids: &[usize],
    defects: &[f64],
) -> Result<(Vec<f64>, f64)> {
    let n = ledger.plan.owners.len();
    let mut rows: Vec<Vec<_>> = (0..ids.len()).map(|_| vec![]).collect();
    for b in ledger.bonds.values().filter(|b| b.active()) {
        for (at, slot) in b.local.iter().enumerate() {
            if let Some(i) = *slot {
                rows[i].push(Neighbor {
                    slot: b.slots[1 - at],
                    weight: b.row.weight,
                    left: at == 0,
                });
            }
        }
    }
    let matrix = Matrix {
        layout: ledger.layout,
        route: ledger.route::<1>()?,
        columns: &ledger.plan.wanted,
        ids,
        rows,
    };
    matrix.connected()?;
    let (x, condition) = if n > 128 {
        matrix.iterative(n, defects)?
    } else {
        matrix.dense(ledger.plan.owners, defects)?
    };
    if !condition.is_finite() {
        return Err(SweepError3::NonFinite);
    }
    Ok((matrix.halo(&x)?, condition))
}
