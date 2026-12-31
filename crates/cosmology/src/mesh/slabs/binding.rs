//! Scalar volume binding on distributed grids. The compact lag table
//! removes self-interactions. Point queries also invert the density field.
use super::{exchange::transpose_block, *};

/// Global values on each participating rank. Gas is a continuous source.
/// Only the point particles have their assignment self term removed.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct SlabBinding {
    pub deposited: f64,
    pub particle_diagonal: f64,
}

impl SlabBinding {
    pub fn binding(&self) -> f64 {
        self.deposited - self.particle_diagonal
    }
}

// CIC support spans one cell in each direction. For a half-cell shift
// the two stencil origins may differ by one additional node. Enumerate
// unique periodic lags (also for meshes with fewer than five nodes).
struct Lags {
    n: usize,
    slots: Vec<usize>,
    values: Vec<Complex64>,
}

impl Lags {
    fn collect(l: &impl Reductions, cut: &Cut, grid: &[Complex64]) -> Self {
        let n = cut.n;
        let slots: Vec<_> = (0..n).filter(|&j| j.min(n - j) <= 2).collect();
        let k = slots.len();
        let mut values = Vec::with_capacity(k * k * k);
        // The inverse layout has local x on the outside, then z and y.
        for &x in &slots {
            let (owner, index) = cut.address[x];
            let mut row = vec![0.; 2 * k * k];
            if owner == l.rank() {
                for (i, &z) in slots.iter().enumerate() {
                    for (j, &y) in slots.iter().enumerate() {
                        let v = grid[(index * n + z) * n + y];
                        let a = 2 * (i * k + j);
                        row[a] = v.re;
                        row[a + 1] = v.im;
                    }
                }
            }
            l.broadcast_row(owner, &mut row);
            values.extend(
                row.as_chunks::<2>()
                    .0
                    .iter()
                    .map(|p| Complex64::new(p[0], p[1])),
            );
        }
        Self { n, slots, values }
    }

    fn product(&self, target: &[Entry], source: &[Entry], shifted: bool) -> Result<f64> {
        let n = self.n;
        let k = self.slots.len();
        let mut result = 0.;
        let index = |a: usize, b: usize| {
            self.slots
                .binary_search(&((a % n + n - b % n) % n))
                .map_err(|_| "invalid volume CIC self lag")
        };
        for &(a, x) in target {
            for &(b, y) in source {
                let i = index(a, b)?;
                let j = index(a / n, b / n)?;
                let z = index(a / n / n, b / n / n)?;
                let v = self.values[(i * k + z) * k + j];
                result += x * y * if shifted { v.im } else { v.re };
            }
        }
        Ok(result)
    }

    fn diagonal(
        &self,
        sources: &Sources<'_>,
        mut specific: Option<&mut Vec<f64>>,
    ) -> Result<Vec<f64>> {
        let mut terms = Vec::with_capacity(sources.points.len());
        for (i, &(row, m)) in sources.points.iter().enumerate() {
            let mut u = self.product(row, row, false)?;
            if let Some(pair) = &sources.transfer.pair {
                let other = &pair.points[i];
                u = 0.25
                    * (u + self.product(other, other, false)?
                        + 2. * self.product(other, row, true)?);
            }
            let own = m * u;
            if let Some(values) = specific.as_mut() {
                values[i] -= own;
                if !values[i].is_finite() {
                    return Err("nonfinite distributed PM potential".into());
                }
            }
            terms.push(0.5 * m * own);
        }
        Ok(terms)
    }
}

impl ParticleMesh {
    pub(in crate::mesh) fn slab_binding(
        &self,
        l: &impl Reductions,
        gravity: f64,
        sources: Sources<'_>,
    ) -> Result<(SlabBinding, SlabWork)> {
        self.slab_energy(l, gravity, sources, None)
    }

    /// As the scalar binding, optionally also returning one self-subtracted
    /// potential per point in local input order. The extra inverse transform
    /// and sample exchange are only needed for a point potential query.
    pub(super) fn slab_energy(
        &self,
        l: &impl Reductions,
        gravity: f64,
        sources: Sources<'_>,
        mut specific: Option<&mut Vec<f64>>,
    ) -> Result<(SlabBinding, SlabWork)> {
        let label: &[u8] = if specific.is_some() {
            b"pm-slab-specific-v1"
        } else {
            b"pm-slab-binding-v1"
        };
        let (exchange, scale) = self.slab_plan(l, gravity, &sources, label)?;
        // Only point_energy requests the specific potential.
        debug_assert!(
            specific.is_none() || (sources.gas.is_empty() && sources.transfer.pair.is_none())
        );
        let n = self.side;
        let z = Cut::new(n, l, false);
        let y = Cut::new(n, l, sources.transfer.pair.is_some());
        let input = sources.deposit(&exchange, &z)?;
        let mut modes = self.slab_spectrum(&exchange, &z, &y, input, &sources.transfer)?;
        let mut kernel = joined(
            l,
            allocate(y.len(), Complex64::default()).map_err(|e| e.to_string()),
        )?;
        let mut potential = if specific.is_some() {
            Some(joined(
                l,
                allocate(y.len(), Complex64::default()).map_err(|e| e.to_string()),
            )?)
        } else {
            None
        };
        for (i, &b) in y.local().iter().enumerate() {
            for c in 0..n {
                for a in 0..n {
                    let j = (i * n + c) * n + a;
                    let p = [a, b, c];
                    let mut weight = 0.;
                    if p != [0; 3] {
                        let square = p.iter().map(|&q| self.wave_numbers[q].powi(2)).sum::<f64>();
                        weight = -scale / square;
                        if let Some(f) = sources.transfer.filter {
                            weight *= (f[b] * f[c]) * f[a];
                        }
                    }
                    // Apply the spectral filter once to the kernel, never
                    // to the density before squaring its modulus.
                    if let Some(values) = &mut potential {
                        values[j] = modes[j] * weight;
                    }
                    modes[j] = Complex64::new(modes[j].norm_sqr() * weight, 0.);
                    kernel[j] = Complex64::new(weight, 0.);
                    if let Some(pair) = &sources.transfer.pair {
                        kernel[j] *= 1. + Complex64::new(0., 1.) * pair.shift.factor(p);
                    }
                }
            }
        }
        // Restore serial z, y, x order before accumulating. Broadcasting
        // two running scalars per rank avoids a full-grid gather or a
        // rank-dependent regrouping of the floating-point sum.
        let terms = transpose_block(&exchange, &y, &z, modes, self.side, false, 8)?;
        let grid = self.inverse_kernel(&exchange, &z, &y, kernel)?;
        let lags = Lags::collect(l, &z, &grid);
        drop(grid);
        let mut extra_nodes = 0;
        let mut extra_lines = 0;
        if let (Some(values), Some(out)) = (potential, specific.as_deref_mut()) {
            let grid = self.inverse_kernel(&exchange, &z, &y, values)?;
            let (rows, sampled) = sources.sample(&exchange, &z, &[grid])?;
            extra_nodes = sampled;
            extra_lines = 2 * z.len() + y.len();
            *out = rows.into_flattened();
        }
        let self_terms = joined(l, lags.diagonal(&sources, specific))?;
        // Match the serial f64 sum identity, including the sign of
        // the diagonal for a gas-only box with no particle terms.
        let mut totals = [std::iter::empty::<f64>().sum::<f64>(); 2];
        for owner in 0..l.ranks().get() {
            if owner == l.rank() {
                for v in &terms {
                    totals[0] += v.re;
                }
                for &v in &self_terms {
                    totals[1] += v;
                }
            }
            l.broadcast_row(owner, &mut totals);
        }
        let energy = SlabBinding {
            deposited: 0.5 * totals[0],
            particle_diagonal: totals[1],
        };
        if !totals.iter().all(|v| v.is_finite()) || !energy.binding().is_finite() {
            return Err("nonfinite distributed PM binding".into());
        }
        let work = SlabWork {
            sources: sources.gas.len() + sources.points.len(),
            deposited_nodes: z.len(),
            spectral_nodes: y.len(),
            inverse_nodes: z.len(),
            sampled_nodes: lags.values.len() + extra_nodes,
            fft_lines: (4 * z.len() + 2 * y.len() + extra_lines) / n,
        };
        Ok((energy, work))
    }
}
