//! Constrain the gas masses at PM nodes during a zero-duration cell edit.
//! The stationary assignment leaves factors in the grid frame. The opt-in
//! transported assignment samples them relative to the most recent edit.
mod transport;
use super::{Error, ParticleMesh, ValidatedGeometry3, Vec3, VolumeCic, positive};
use crate::mesh::allocate;
use mhd_parallel::fill_indexed;
use std::num::NonZeroUsize;
pub use transport::{CicAnchor, CicOrigin};

const TOL: f64 = 1.0e-12;

/// An experimental correction to the volume weights. One scalar per PM node,
/// independent of the number of cells or the number of prior edits.
#[derive(Clone)]
pub struct CicBalance<'a> {
    mesh: &'a ParticleMesh,
    grid_origin: Vec3,
    b: Vec<f64>,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct RemapReport {
    pub iterations: usize,
    /// Largest absolute relative error in the re-deposited gas node masses.
    pub residual: f64,
}

impl VolumeCic<'_> {
    /// Deposit only the gas. Particles must not move during a pure remap.
    pub fn gas_nodes(
        &self,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
    ) -> Result<Vec<f64>, Error> {
        self.validate(geometry, masses)?;
        if self.mesh.cells > self.nodes {
            return Err(Error::Invalid("incomplete periodic node coverage"));
        }
        let mut out = allocate(self.mesh.cells, 0.)?;
        for (row, &mass) in self.rows.iter().zip(masses) {
            for &(j, w) in row {
                out[j] += mass * w;
            }
        }
        for &x in &out {
            positive(x, "gas node mass")?;
        }
        Ok(out)
    }
}

impl<'a> CicBalance<'a> {
    pub fn new(mesh: &'a ParticleMesh, max_grid_nodes: usize) -> Result<Self, Error> {
        if mesh.planar || mesh.split.is_some() {
            return Err(Error::Invalid("remap requires unsplit 3D PM"));
        }
        if mesh.cells > max_grid_nodes {
            return Err(Error::Allocation);
        }
        Ok(Self {
            mesh,
            grid_origin: [0.; 3],
            b: allocate(mesh.cells, 1.)?,
        })
    }

    /// The caller must bind the restart to its PM dimensions, box and epoch.
    pub fn from_factors(mesh: &'a ParticleMesh, factors: Vec<f64>) -> Result<Self, Error> {
        Self::from_factors_at(mesh, factors, [0.; 3])
    }

    /// Restore factors at the unwrapped node-zero position of the fit.
    pub fn from_factors_at(
        mesh: &'a ParticleMesh,
        factors: Vec<f64>,
        grid_origin: Vec3,
    ) -> Result<Self, Error> {
        mesh.grid_offset(grid_origin)?;
        if mesh.planar
            || mesh.split.is_some()
            || factors.len() != mesh.cells
            || !factors.contains(&1.)
            || factors.iter().any(|&v| !(v > 0. && v <= 1.))
        {
            return Err(Error::Invalid("PM remap factors"));
        }
        Ok(Self {
            mesh,
            grid_origin,
            b: factors,
        })
    }

    pub fn grid_origin(&self) -> Vec3 {
        self.grid_origin
    }

    pub fn factors(&self) -> &[f64] {
        &self.b
    }

    /// The same row deposits mass and gathers acceleration and potential.
    pub fn assignment(
        &self,
        geometry: &ValidatedGeometry3,
        max_nodes: usize,
    ) -> Result<VolumeCic<'a>, Error> {
        self.apply(
            self.mesh
                .volume_cic_at(geometry, self.grid_origin, max_nodes)?,
        )
    }

    fn apply(&self, mut rows: VolumeCic<'a>) -> Result<VolumeCic<'a>, Error> {
        if self.b.iter().all(|&x| x == 1.) {
            return Ok(rows);
        }
        for row in &mut rows.rows {
            let norm = positive(sum(row, &self.b), "remap row normalization")?;
            for (j, v) in row {
                *v = positive(*v * self.b[*j] / norm, "normalized remap weight")?;
            }
        }
        Ok(rows)
    }

    /// Fit a new assignment to pre-edit gas node masses. Build a private trial
    /// so exhaustion or missing support cannot modify the previous factors.
    pub fn remap(
        &self,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        target: &[f64],
        max_nodes: usize,
        max_iterations: usize,
    ) -> Result<(Self, RemapReport), Error> {
        if target.len() != self.mesh.cells {
            return Err(Error::Invalid("PM target size"));
        }
        let total = mass_sum(target)?;
        if (mass_sum(masses)? / total - 1.).abs() > TOL {
            return Err(Error::Invalid("remap changed gas mass"));
        }
        let raw = self
            .mesh
            .volume_cic_at(geometry, self.grid_origin, max_nodes)?;
        raw.validate(geometry, masses)?;
        let columns = Columns::new(&raw)?;
        let mut norm = allocate(masses.len(), 0.)?;
        let mut q = allocate(target.len(), 0.)?;
        let mut b = allocate(target.len(), 0.)?;
        b.copy_from_slice(&self.b);
        for iterations in 0..=max_iterations {
            // Preserve row and owner order independently of the worker count.
            fill_indexed(&mut norm, NonZeroUsize::new(64).unwrap(), |i| {
                sum(&raw.rows[i], &b)
            });
            fill_indexed(&mut q, NonZeroUsize::new(512).unwrap(), |j| {
                columns.nodes[columns.start[j]..columns.start[j + 1]]
                    .iter()
                    .map(|&(i, v)| masses[i] * (v * b[j] / norm[i]))
                    .sum::<f64>()
            });
            let mut residual = 0.0_f64;
            for (&t, &x) in target.iter().zip(&q) {
                positive(x, "PM remap deposition")?;
                residual = residual.max((x / t - 1.).abs());
            }
            if residual <= TOL {
                return Ok((
                    Self::from_factors_at(self.mesh, b, self.grid_origin)?,
                    RemapReport {
                        iterations,
                        residual,
                    },
                ));
            }
            if iterations == max_iterations {
                break;
            }
            let mut largest = 0.0_f64;
            for ((x, &t), &mass) in b.iter_mut().zip(target).zip(&q) {
                *x = positive(*x * (t / mass), "PM remap iteration")?;
                largest = largest.max(*x);
            }
            for x in &mut b {
                *x = positive(*x / largest, "PM factor normalization")?;
            }
        }
        Err(Error::Nonrepresentable("PM remap did not converge"))
    }
}

fn sum(row: &[(usize, f64)], b: &[f64]) -> f64 {
    row.iter().map(|&(j, v)| v * b[j]).sum()
}

// Avoid accumulated roundoff in the mass feasibility test on large grids.
fn mass_sum(m: &[f64]) -> Result<f64, Error> {
    let (mut s, mut c) = (0., 0.);
    for &v in m {
        let increment = positive(v, "PM remap mass")? - c;
        let next = s + increment;
        c = (next - s) - increment;
        s = next;
    }
    positive(s, "PM remap total")
}

/// Transpose once. Each worker can then reduce one grid node without locks.
/// The total number of entries is bounded by the validated node budget.
struct Columns {
    start: Vec<usize>,
    nodes: Vec<(usize, f64)>,
}

impl Columns {
    fn new(raw: &VolumeCic<'_>) -> Result<Self, Error> {
        let n = raw.mesh.cells;
        let mut start = allocate(n + 1, 0_usize)?;
        for row in &raw.rows {
            for &(j, _) in row {
                start[j] += 1;
            }
        }
        if start[..n].contains(&0) {
            return Err(Error::Invalid("missing PM support"));
        }
        for j in 1..=n {
            start[j] += start[j - 1];
        }
        let mut nodes = allocate(start[n], (0, 0.))?;
        for (i, row) in raw.rows.iter().enumerate().rev() {
            for &(j, v) in row {
                start[j] -= 1;
                nodes[start[j]] = (i, v);
            }
        }
        Ok(Self { start, nodes })
    }
}
