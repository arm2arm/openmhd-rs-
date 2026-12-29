//! Raw periodic CIC without retaining a gas or point assignment between passes.
use super::{ComovingParticle, Error, ParticleMesh, ValidatedGeometry3, Vec3, VolumeForces};
use super::{Transfer, allocate, integrate::Bounds, positive};
use crate::mesh::{Assignment, Complex64, interlace};
use std::num::NonZeroUsize;

/// Gas assignment counts for one pass. Deposition and all three transpose
/// gathers use the same sequence of batches. Point stencils are stack arrays.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct VolumeStreamWork {
    /// Number of consecutive groups of complete gas rows.
    pub batches_per_pass: usize,
    /// Largest sum of unwrapped node-box sizes in any one group.
    pub peak_batch_nodes: usize,
    /// Sum over all gas cells before clipping and periodic coalescing.
    pub nodes_per_pass: usize,
    /// Minimum admissible node budget for this geometry and grid origin.
    pub largest_row_nodes: usize,
    /// Sum of occupied (node, weight) entries after periodic coalescing.
    pub entries_per_pass: usize,
    /// Largest sum of occupied entries in a single batch.
    pub peak_batch_entries: usize,
}

impl ParticleMesh {
    /// Compute the same raw periodic 3D CIC acceleration as
    /// [`Self::volume_cic_at`] followed by [`super::VolumeCic::forces`].
    /// Rebuild the assignment four times, once to deposit and once for
    /// each force component. The grid origin is in comoving box coordinates.
    ///
    /// `max_nodes` bounds the sum of unwrapped gas node-box sizes in each
    /// batch. A single cell must fit or the call returns
    /// [`Error::Allocation`]. Clipping uses dense node scratch and sparse
    /// entries within that bound, plus row metadata, one pending box and
    /// polygon scratch. Geometry, input catalogues, FFT storage and returned
    /// accelerations are outside the budget. No point stencils are retained.
    pub fn stream_volume_forces(
        &self,
        geometry: &ValidatedGeometry3,
        origin: Vec3,
        masses: &[f64],
        particles: &[ComovingParticle],
        gravity: f64,
        max_nodes: usize,
    ) -> Result<(VolumeForces, VolumeStreamWork), Error> {
        if self.split.is_some() || !matches!(self.assignment, Assignment::Cic) {
            return Err(Error::Invalid("streamed volume forces require raw CIC"));
        }
        let offset = self.volume_offset(geometry, origin)?;
        if geometry.cells().len() != masses.len() {
            return Err(Error::Invalid("volume CIC gas mass count"));
        }
        for &m in masses {
            positive(m, "gas mass")?;
        }
        let coefficient = self.force_scale(gravity)?;
        let point = |p: &ComovingParticle| self.volume_point_stencil(p.position(), offset);
        let mut mass = allocate(self.cells, Complex64::default())?;
        let work = self.visit_volume_rows(geometry, offset, max_nodes, |i, row| {
            interlace::deposit(&mut mass, masses[i], row, None);
        })?;
        for p in particles {
            interlace::deposit(&mut mass, p.mass(), &point(p), None);
        }

        let mut forces = VolumeForces {
            gas: allocate(masses.len(), [0.; 3])?,
            particles: allocate(particles.len(), [0.; 3])?,
        };
        self.deposited_force_axes(mass, coefficient, &Transfer::single(None), |axis, field| {
            let replay = self.visit_volume_rows(geometry, offset, max_nodes, |i, row| {
                forces.gas[i][axis] = interlace::gather(field, row, None);
            })?;
            if replay != work {
                return Err(Error::Nonrepresentable("inconsistent volume CIC batches"));
            }
            for (force, p) in forces.particles.iter_mut().zip(particles) {
                force[axis] = interlace::gather(field, &point(p), None);
            }
            Ok(())
        })?;
        if forces
            .gas
            .iter()
            .chain(&forces.particles)
            .flatten()
            .any(|v| !v.is_finite())
        {
            return Err(Error::Nonrepresentable("volume CIC acceleration"));
        }
        Ok((forces, work))
    }

    fn visit_volume_rows(
        &self,
        geometry: &ValidatedGeometry3,
        offset: Vec3,
        max_nodes: usize,
        mut visit: impl FnMut(usize, &[(usize, f64)]),
    ) -> Result<VolumeStreamWork, Error> {
        let count = geometry.cells().len();
        let mut stream = (0..count)
            .map(|i| Bounds::new(geometry, i, self.cell_width, offset))
            .peekable();
        let mut work = VolumeStreamWork::default();
        let mut first = 0;
        while first < count {
            let mut boxes = Vec::new();
            let mut nodes = 0;
            // Leave just the first box that does not fit pending in the
            // iterator. Propagate a geometry error instead of deferring it.
            while let Some(next) =
                stream.next_if(|item| !matches!(item, Ok(b) if b.count > max_nodes - nodes))
            {
                let b = next?;
                nodes += b.count;
                work.largest_row_nodes = work.largest_row_nodes.max(b.count);
                boxes.try_reserve(1).map_err(|_| Error::Allocation)?;
                boxes.push(b);
            }
            if boxes.is_empty() {
                return Err(Error::Allocation);
            }
            work.nodes_per_pass = work
                .nodes_per_pass
                .checked_add(nodes)
                .ok_or(Error::Allocation)?;
            work.peak_batch_nodes = work.peak_batch_nodes.max(nodes);
            work.batches_per_pass += 1;

            // Clip independently, then traverse in the same order as the
            // stored operator. No floating-point reduction crosses workers.
            let mut rows = allocate(boxes.len(), Ok(Vec::new()))?;
            mhd_parallel::fill_indexed(&mut rows, NonZeroUsize::MIN, |j| {
                boxes[j].integrate(geometry, first + j, self)
            });
            let mut entries = 0;
            for row in rows {
                let row = row?;
                entries += row.len();
                visit(first, &row);
                first += 1;
            }
            // Each occupied entry came from at least one unwrapped node.
            work.entries_per_pass += entries;
            work.peak_batch_entries = work.peak_batch_entries.max(entries);
        }
        Ok(work)
    }
}
