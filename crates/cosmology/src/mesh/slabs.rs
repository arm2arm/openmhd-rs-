//! Distributed 3-D PM long force. Only the small plane directory is shared.
//! The caller owns disjoint source rows in rank-major order. MPI is called
//! only from the calling thread, never inside a rank's Rayon team.
mod binding;
mod bulk;
mod exchange;
mod grid;
mod half;
mod rows;

use super::{
    Assignment, ComovingParticle, Complex64, ParticleMesh, Vec3, allocate, interlace, positive,
};
use mhd_io::{Decoder, Encoder, digest};
use mhd_parallel::{layout::Layout, reduction::Reductions};
use std::ops::Range;

type Result<T> = std::result::Result<T, String>;
pub use binding::SlabBinding;

type Entry = (usize, f64);

/// Logical counts for this rank. Staging buffers and the process high-water
/// mark are separate from the number of grid nodes owned at each phase.
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub struct SlabWork {
    pub sources: usize,
    pub deposited_nodes: usize,
    pub spectral_nodes: usize,
    pub inverse_nodes: usize,
    pub sampled_nodes: usize,
    pub fft_lines: usize,
}

/// Contiguous rank ownership with the first remainder ranks one row larger.
pub fn slab_range(count: usize, layout: &impl Layout) -> Range<usize> {
    block(count, layout.rank(), layout.ranks().get())
}

fn block(count: usize, rank: usize, ranks: usize) -> Range<usize> {
    let (width, extra) = (count / ranks, count % ranks);
    let begin = rank * width + rank.min(extra);
    begin..begin + width + usize::from(rank < extra)
}

pub(crate) fn joined<T>(l: &impl Reductions, local: Result<T>) -> Result<T> {
    if l.sum_words([i64::from(local.is_err())])[0] != 0 {
        return Err(local
            .err()
            .unwrap_or_else(|| "another rank rejected the PM phase".into()));
    }
    local
}

struct Cut {
    n: usize,
    rank: usize,
    // Lists in ascending global plane order, plus the inverse directory.
    planes: Vec<Vec<usize>>,
    address: Vec<(usize, usize)>,
}

impl Cut {
    fn new(n: usize, layout: &impl Layout, conjugates: bool) -> Self {
        let rank = layout.rank();
        let size = layout.ranks().get();
        let mut planes = vec![Vec::new(); size];
        let mut address = vec![(0, 0); n];
        // Interlacing needs k and -k on the same rank for unpacking.
        let groups = if conjugates { n / 2 + 1 } else { n };
        for (r, list) in planes.iter_mut().enumerate() {
            for j in block(groups, r, size) {
                list.push(j);
                if conjugates && j != 0 && n - j != j {
                    list.push(n - j);
                }
            }
            list.sort_unstable();
            for (i, &j) in list.iter().enumerate() {
                address[j] = (r, i);
            }
        }
        Self {
            n,
            rank,
            planes,
            address,
        }
    }

    fn local(&self) -> &[usize] {
        &self.planes[self.rank]
    }

    fn len(&self) -> usize {
        self.local().len() * self.n * self.n
    }
}

fn stencils<const N: usize>(
    layout: &impl Reductions,
    local: &[ComovingParticle],
    stencil: impl Fn(Vec3) -> [Entry; N] + Sync + Send,
) -> Result<Vec<[Entry; N]>> {
    let rows = || mhd_parallel::map(local.len(), |i| stencil(local[i].position()));
    joined(layout, layout.with_local_team(rows))
}

impl ParticleMesh {
    /// Solve the periodic long force for a disjoint local slice. The serial
    /// order is the concatenation of the slices in rank order. Caller supplies
    /// each particle once. Do not include an additional tree short force here.
    /// All ranks, including those without particles, enter this collective.
    pub fn distributed_mesh_forces(
        &self,
        layout: &impl Reductions,
        local: &[ComovingParticle],
        gravity: f64,
    ) -> Result<(Vec<Vec3>, SlabWork)> {
        layout.agree(b"pm-slab-points-v1")?;
        match self.assignment {
            Assignment::Cic => self.distributed_points(layout, local, gravity, |x| self.stencil(x)),
            Assignment::Tsc => {
                self.distributed_points(layout, local, gravity, |x| self.tsc_stencil(x))
            }
        }
    }

    fn distributed_points<const N: usize>(
        &self,
        layout: &impl Reductions,
        local: &[ComovingParticle],
        gravity: f64,
        stencil: impl Fn(Vec3) -> [Entry; N] + Sync + Send,
    ) -> Result<(Vec<Vec3>, SlabWork)> {
        let rows = stencils(layout, local, stencil)?;
        self.slab_forces(layout, gravity, self.point_sources(&rows, local))
    }

    /// Potential energy of the mesh component for a disjoint local slice, with
    /// the bits of `mesh_energy` for the slices in rank order. All ranks call this.
    pub fn distributed_mesh_energy(
        &self,
        layout: &impl Reductions,
        local: &[ComovingParticle],
        gravity: f64,
    ) -> Result<SlabBinding> {
        self.point_energy(layout, local, gravity, None)
    }

    /// Return the global binding and local specific potentials of disjoint
    /// point particles in input order. Like [Self::mesh_energy], this removes
    /// the complete assignment self term and includes the gravitational
    /// constant. All ranks participate, even those with no input rows.
    pub fn distributed_mesh_potentials(
        &self,
        layout: &impl Reductions,
        local: &[ComovingParticle],
        gravity: f64,
    ) -> Result<(SlabBinding, Vec<f64>)> {
        let mut values = Vec::new();
        let energy = self.point_energy(layout, local, gravity, Some(&mut values))?;
        Ok((energy, values))
    }

    fn point_energy(
        &self,
        layout: &impl Reductions,
        local: &[ComovingParticle],
        gravity: f64,
        specific: Option<&mut Vec<f64>>,
    ) -> Result<SlabBinding> {
        let (energy, _) = match self.assignment {
            Assignment::Cic => {
                let rows = stencils(layout, local, |x| self.stencil(x))?;
                self.slab_energy(layout, gravity, self.point_sources(&rows, local), specific)
            }
            Assignment::Tsc => {
                let rows = stencils(layout, local, |x| self.tsc_stencil(x))?;
                self.slab_energy(layout, gravity, self.point_sources(&rows, local), specific)
            }
        }?;
        Ok(energy)
    }

    fn point_sources<'a, const N: usize>(
        &'a self,
        rows: &'a [[Entry; N]],
        local: &[ComovingParticle],
    ) -> Sources<'a> {
        let filter = self.split.as_ref().map(|s| s.filter.as_slice());
        Sources {
            gas: &[],
            points: (rows.iter().zip(local))
                .map(|(r, p)| (r.as_slice(), p.mass()))
                .collect(),
            transfer: interlace::Transfer::single(filter),
            volume: None,
        }
    }

    pub(super) fn slab_forces(
        &self,
        l: &impl Reductions,
        gravity: f64,
        sources: Sources<'_>,
    ) -> Result<(Vec<Vec3>, SlabWork)> {
        let (exchange, scale) = self.slab_plan(l, gravity, &sources, b"pm-slabs-v1")?;
        let z = Cut::new(self.side, l, false);
        let y = Cut::new(self.side, l, sources.transfer.pair.is_some());
        // The inverse x cut has the same directory as the forward z cut.
        let input = sources.deposit(&exchange, &z)?;
        let field = self.slab_grid(&exchange, &z, &y, input, &sources.transfer, scale)?;
        let (values, sampled_nodes) = sources.sample(&exchange, &z, &field)?;
        let work = SlabWork {
            sources: values.len(),
            deposited_nodes: z.len(),
            spectral_nodes: y.len(),
            inverse_nodes: z.len(),
            sampled_nodes,
            fft_lines: (2 * z.len() + y.len() + 3 * (y.len() + 2 * z.len())) / self.side,
        };
        Ok((values, work))
    }
    fn slab_plan<'l, L: Reductions>(
        &self,
        l: &'l L,
        gravity: f64,
        sources: &Sources<'_>,
        label: &[u8],
    ) -> Result<(exchange::Route<'l, L>, f64)> {
        let mut key = Encoder::new();
        key.usize(self.side);
        key.float(self.box_length);
        key.float(gravity);
        key.boolean(self.planar);
        key.boolean(matches!(self.assignment, Assignment::Tsc));
        key.boolean(sources.transfer.pair.is_some());
        key.boolean(sources.volume.is_some());
        if let Some(signature) = sources.volume {
            key.bytes(&signature);
        }
        if let Some(filter) = sources.transfer.filter {
            for &w in filter {
                key.float(w);
            }
        }
        let generation = digest(&[label, &key.finish()]);
        l.agree(&generation)?;
        if self.planar {
            return Err("PM slabs require a three-dimensional mesh".into());
        }
        let scale = positive(
            4.0 * std::f64::consts::PI * gravity / self.box_length.powi(3),
            "Fourier force scale",
        )
        .map_err(|e| e.to_string())?;
        let exchange = exchange::Route::new(l, generation);
        Ok((exchange, scale))
    }
}

pub(super) struct Sources<'a> {
    pub gas: &'a [(&'a [Entry], f64)],
    pub points: Vec<(&'a [Entry], f64)>,
    pub transfer: interlace::Transfer<'a>,
    pub volume: Option<[u8; 32]>,
}

#[cfg(test)]
mod tests;
