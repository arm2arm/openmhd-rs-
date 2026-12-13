//! Backtrace the last post-edit factors using unwrapped centroid motion.
//! Each evaluation starts at the same origin. A hydro subdivision therefore
//! cannot add a second interpolation to a path with the same endpoint.
use super::{CicBalance, Columns, Error, ValidatedGeometry3, VolumeCic, allocate, positive};
use crate::Vec3;
use galaxy_types::CellId;
use moving_mesh::three_d::{Boundary3, Domain3, Image3};
use std::num::NonZeroUsize;

/// Absolute centroid in the chart of the original generator, plus the
/// generator's integer winding. Keep the integer separate even for long runs.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct CicAnchor {
    pub id: CellId,
    pub centroid: Vec3,
    pub winding: Image3,
}

#[derive(Clone, Debug)]
pub struct CicOrigin {
    domain: Domain3,
    anchors: Vec<CicAnchor>,
}

impl CicOrigin {
    /// Capture the geometry immediately after fitting the reference factors.
    pub fn new(geometry: &ValidatedGeometry3) -> Result<Self, Error> {
        let mut anchors = Vec::new();
        anchors
            .try_reserve_exact(geometry.cells().len())
            .map_err(|_| Error::Allocation)?;
        for c in geometry.cells() {
            anchors.push(CicAnchor {
                id: c.generator.id,
                centroid: std::array::from_fn(|k| c.generator.position[k] + c.centroid_offset[k]),
                winding: c.generator.winding,
            });
        }
        Self::restore(geometry, anchors)
    }

    pub fn anchors(&self) -> &[CicAnchor] {
        &self.anchors
    }

    /// Check the saved identities against the current owner list. The outer
    /// checkpoint must also bind the original PM box, factors and fit epoch.
    pub fn restore(geometry: &ValidatedGeometry3, anchors: Vec<CicAnchor>) -> Result<Self, Error> {
        let domain = geometry.domain();
        if domain.boundary != Boundary3::Periodic
            || domain.anchor != [0.; 3]
            || domain.width != [domain.width[0]; 3]
            || geometry.cells().len() != anchors.len()
        {
            return Err(Error::Invalid("transport domain or anchor count"));
        }
        for (c, a) in geometry.cells().iter().zip(&anchors) {
            // Periodic self images bound each offset to half a box.
            if a.id != c.generator.id
                || a.centroid.iter().any(|&v| {
                    let x = v / domain.width[0];
                    !(-0.5..=1.5).contains(&x)
                })
            {
                return Err(Error::Invalid("transport origin"));
            }
        }
        Ok(Self { domain, anchors })
    }

    fn displacements(&self, geometry: &ValidatedGeometry3) -> Result<Vec<Vec3>, Error> {
        if self.domain != geometry.domain() || self.anchors.len() != geometry.cells().len() {
            return Err(Error::Invalid("stale transport origin"));
        }
        let length = self.domain.width[0];
        let mut delta = allocate(self.anchors.len(), [0.; 3])?;
        for ((anchor, c), dx) in self.anchors.iter().zip(geometry.cells()).zip(&mut delta) {
            if anchor.id != c.generator.id {
                return Err(Error::Invalid("transport changed owner"));
            }
            for (k, v) in dx.iter_mut().enumerate() {
                let wraps = i128::from(c.generator.winding.0[k]) - i128::from(anchor.winding.0[k]);
                if wraps.abs() > (1_i128 << 50) {
                    return Err(Error::Nonrepresentable("transport winding"));
                }
                let x = c.generator.position[k] + c.centroid_offset[k];
                *v = (x - anchor.centroid[k]) + wraps as f64 * length;
                if !v.is_finite() {
                    return Err(Error::Nonrepresentable("transport displacement"));
                }
            }
        }
        Ok(delta)
    }
}

impl<'a> CicBalance<'a> {
    /// Evaluate the transported factors and the matching volume assignment.
    /// Keep `self` and `origin` until the next successful edit. Use the
    /// returned assignment for deposition and both species' force calculation.
    /// This estimates displacement from mesh motion, not from face mass flux.
    pub fn transported(
        &self,
        origin: &CicOrigin,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        max_nodes: usize,
    ) -> Result<(Self, VolumeCic<'a>), Error> {
        self.transported_at(origin, geometry, masses, self.grid_origin, max_nodes)
    }

    /// Evaluate on a translating PM grid. Both the current node-zero
    /// position and the position saved with the factors must be unwrapped.
    /// A pure bulk displacement of all matter and the grid then leaves
    /// the factors unchanged, even if they cross different periodic seams.
    pub fn transported_at(
        &self,
        origin: &CicOrigin,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        grid_origin: Vec3,
        max_nodes: usize,
    ) -> Result<(Self, VolumeCic<'a>), Error> {
        let rows = self.mesh.volume_cic_at(geometry, grid_origin, max_nodes)?;
        rows.validate(geometry, masses)?;
        let mut delta = origin.displacements(geometry)?;
        for dx in &mut delta {
            for k in 0..3 {
                dx[k] -= grid_origin[k] - self.grid_origin[k];
            }
        }
        if self.b.iter().all(|&x| x == 1.) || delta.iter().all(|d| *d == [0.; 3]) {
            let current = Self {
                grid_origin,
                ..self.clone()
            };
            return Ok((current, self.apply(rows)?));
        }
        let columns = Columns::new(&rows)?;
        let n = self.mesh.side;
        let h = self.mesh.cell_width;
        let mut b = allocate(self.b.len(), 0.)?;
        mhd_parallel::fill_indexed(&mut b, NonZeroUsize::new(256).unwrap(), |j| {
            let mut weight = 0.;
            let mut motion = [0.; 3];
            for &(i, v) in &columns.nodes[columns.start[j]..columns.start[j + 1]] {
                let m = masses[i] * v;
                weight += m;
                for (d, x) in motion.iter_mut().zip(delta[i]) {
                    *d += m * x;
                }
            }
            let node = [j % n, j / n % n, j / (n * n)];
            let x = std::array::from_fn(|k| node[k] as f64 * h - motion[k] / weight);
            if !(weight.is_finite() && weight > 0.) || x.iter().any(|t| !t.is_finite()) {
                return f64::NAN;
            }
            self.mesh
                .stencil(x)
                .iter()
                .map(|&(i, w)| w * self.b[i])
                .sum()
        });
        let mut max = 0.0_f64;
        for &v in &b {
            max = max.max(positive(v, "transported PM factor")?);
        }
        for v in &mut b {
            *v /= max;
        }
        let moved = Self::from_factors_at(self.mesh, b, grid_origin)?;
        let assignment = moved.apply(rows)?;
        Ok((moved, assignment))
    }
}
