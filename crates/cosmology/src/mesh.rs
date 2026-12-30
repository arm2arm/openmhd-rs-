mod energy;
mod interlace;
mod slabs;
mod volume;
use crate::{
    ComovingParticle, ComovingSystem, Error, FlatLambdaCdm, Multipole, ShortForces, Vec3,
    finite_vector, positive,
    split::{
        GaussianSplit, ShortRange,
        tree::{self, Opening},
    },
    wrap,
};
pub use energy::MeshEnergy;
use rayon::prelude::*;
use rustfft::{Fft, FftPlanner, num_complex::Complex64};
pub(crate) use slabs::joined;
pub use slabs::{SlabBinding, SlabWork, slab_range};
use std::{f64::consts::PI, sync::Arc};
pub use volume::{
    BetweenVolumes, CicAnchor, CicBalance, CicOrigin, CicWindow, FaceMomentum, HeldVolumeKicks,
    RemapReport, ShortCross, ShortGas, SlabKicks, TreePmKick, TreePmKicks, VolumeCic, VolumeEnergy,
    VolumeForces, VolumeInteractions, VolumeKick, VolumeKickBins, VolumeShort, VolumeSnapshot,
    VolumeStreamWork, VolumeTreePm,
};

// Transpose eight neighbouring lines at a time for contiguous grid access.
const FFT_BATCH: usize = 8;
const FFT_TILE_CELLS: usize = 1 << 21; // 32 MiB for complex f64

#[derive(Clone, Copy)]
enum Assignment {
    Cic,
    Tsc,
}

/// Periodic mesh with matched mass assignment and force gather.
/// The planar reduction retains only modes with k_z = 0.
pub struct ParticleMesh {
    side: usize,
    cells: usize,
    planar: bool,
    box_length: f64,
    cell_width: f64,
    wave_numbers: Vec<f64>,
    forward: Arc<dyn Fft<f64>>,
    inverse: Arc<dyn Fft<f64>>,
    split: Option<GaussianSplit>,
    pub(crate) opening: Option<Opening>,
    assignment: Assignment,
}

impl ParticleMesh {
    pub fn new(side: usize, box_length: f64) -> Result<Self, Error> {
        Self::build(side, box_length, false)
    }

    /// A z-invariant density in a periodic cube. Each 2D particle is one
    /// column of length L carrying the full column mass. Supply z = q_z = 0.
    /// The expansion law, box mass and Poisson scale remain three-dimensional.
    pub fn planar(side: usize, box_length: f64) -> Result<Self, Error> {
        Self::build(side, box_length, true)
    }

    fn build(side: usize, box_length: f64, planar: bool) -> Result<Self, Error> {
        if side < 3 {
            return Err(Error::Invalid(
                "mesh dimension with no resolved gradient modes",
            ));
        }
        let cells = side
            .checked_pow(if planar { 2 } else { 3 })
            .ok_or(Error::Allocation)?;
        // Check the largest individual buffer before planning the transforms.
        std::alloc::Layout::array::<Complex64>(cells).map_err(|_| Error::Allocation)?;
        positive(box_length, "periodic comoving box length")?;
        positive(box_length.powi(3), "comoving box volume")?;
        let cell_width = positive(box_length / side as f64, "force cell width")?;
        let fundamental = positive(2.0 * PI / box_length, "fundamental wavenumber")?;
        positive(fundamental * fundamental, "squared fundamental wavenumber")?;
        positive(
            3.0 * (fundamental * (side / 2) as f64).powi(2),
            "largest squared wavenumber",
        )?;
        let wave_numbers = (0..side)
            .map(|index| {
                let mode = if index <= side / 2 {
                    index as f64
                } else {
                    -((side - index) as f64)
                };
                fundamental * mode
            })
            .collect();
        let mut planner = FftPlanner::new();
        Ok(Self {
            side,
            cells,
            planar,
            box_length,
            cell_width,
            wave_numbers,
            forward: planner.plan_fft_forward(side),
            inverse: planner.plan_fft_inverse(side),
            split: None,
            opening: None,
            assignment: Assignment::Cic,
        })
    }

    /// Use a Gaussian-filtered, CIC-compensated mesh with a periodic local
    /// correction. Softening is a comoving Plummer-equivalent spline length.
    pub fn gaussian_split(side: usize, box_length: f64, softening: f64) -> Result<Self, Error> {
        Self::with_split(side, box_length, softening, Assignment::Cic, None)
    }

    /// Use the same Gaussian split with matched triangular-shaped-cloud weights.
    pub fn gaussian_split_tsc(side: usize, box_length: f64, softening: f64) -> Result<Self, Error> {
        Self::with_split(side, box_length, softening, Assignment::Tsc, None)
    }

    /// One instantaneous direct TSC force measurement with Gaussian filter
    /// exp[-(k r_s)²]. The comoving r_s must span at least 1.5 cells. The
    /// larger of 8 r_s and 2.8 softening must fit inside the periodic half-box.
    /// Return the ID-sorted, wrapped catalogue with its matching accelerations.
    /// The diagnostic mesh is never exposed for stepping or restart.
    pub fn initial_tsc_forces(
        side: usize,
        box_length: f64,
        softening: f64,
        smoothing: f64,
        background: FlatLambdaCdm,
        scale_factor: f64,
        particles: Vec<ComovingParticle>,
    ) -> Result<(Vec<ComovingParticle>, Vec<Vec3>), Error> {
        Self::tsc_trajectory(
            side,
            box_length,
            softening,
            smoothing,
            background,
            &[scale_factor],
            particles,
        )
    }

    /// Direct TSC refinement diagnostic at a fixed comoving Gaussian length.
    /// The first epoch labels the input. Each subsequent epoch is a shared
    /// [`ComovingSystem::step_to`] boundary. Return the synchronized final
    /// catalogue and force without exposing this split to other integrators.
    pub fn tsc_trajectory(
        side: usize,
        box_length: f64,
        softening: f64,
        smoothing: f64,
        background: FlatLambdaCdm,
        epochs: &[f64],
        particles: Vec<ComovingParticle>,
    ) -> Result<(Vec<ComovingParticle>, Vec<Vec3>), Error> {
        let Some((&start, steps)) = epochs.split_first() else {
            return Err(Error::Invalid("missing initial epoch"));
        };
        if epochs.windows(2).any(|p| !p[1].is_finite() || p[1] <= p[0]) {
            return Err(Error::Invalid("non-increasing or invalid trajectory epoch"));
        }
        let mesh = Self::with_split(
            side,
            box_length,
            softening,
            Assignment::Tsc,
            Some(smoothing),
        )?;
        let mut system = ComovingSystem::new(background, mesh, start, particles)?;
        for &end in steps {
            system.step_to(end)?;
        }
        Ok((system.particles, system.force))
    }

    fn with_split(
        side: usize,
        box_length: f64,
        softening: f64,
        assignment: Assignment,
        smoothing: Option<f64>,
    ) -> Result<Self, Error> {
        let mut mesh = Self::new(side, box_length)?;
        let power = match assignment {
            Assignment::Cic => 4,
            Assignment::Tsc => 6,
        };
        let waves = &mesh.wave_numbers;
        let dx = mesh.cell_width;
        mesh.split = Some(match smoothing {
            Some(r) => GaussianSplit::at_length(waves, dx, box_length, softening, power, r)?,
            None => GaussianSplit::new(waves, dx, box_length, softening, power)?,
        });
        mesh.assignment = assignment;
        Ok(mesh)
    }

    /// Truncate the short force at a chosen number of Gaussian widths r_s
    /// instead of the default 8. The pair count grows with the cube of it.
    /// The screened force omitted at 6 widths is 4.4e-4 of the point force.
    pub fn with_short_cutoff(mut self, widths: f64) -> Result<Self, Error> {
        if !(4.0..=8.0).contains(&widths) {
            return Err(Error::Invalid(
                "short cutoff outside 4 to 8 Gaussian widths",
            ));
        }
        self.split
            .as_mut()
            .ok_or(Error::Invalid("short cutoff requires a Gaussian split"))?
            .truncate(widths);
        Ok(self)
    }

    /// Select a mutual octree for just the local part of a 3D Gaussian split.
    /// Theta is the sum of bounding radii divided by center separation at
    /// opening. Zero opens every pair. The direct bucket solver is the default.
    pub fn with_octree(mut self, theta: f64, order: Multipole) -> Result<Self, Error> {
        if self.split.is_none() {
            return Err(Error::Invalid("octree requires Gaussian split"));
        }
        self.opening = Some(Opening::new(theta, order)?);
        Ok(self)
    }

    /// Opt in to bounded, ordered batches of reciprocal short-tree jobs.
    /// Choose the same virtual width on restart, independently of the
    /// number of Rayon workers. One lane preserves serial addition order.
    /// The separate Peano–Hilbert rank-share protocol is unchanged.
    pub fn with_tree_lanes(mut self, lanes: std::num::NonZeroUsize) -> Result<Self, Error> {
        self.opening
            .as_mut()
            .ok_or(Error::Invalid("tree lanes require an octree"))?
            .lanes = lanes;
        Ok(self)
    }

    /// Diagnostic for the screened short-range correction, excluding PM.
    pub fn tree_short(
        &self,
        particles: &[ComovingParticle],
        gravity: f64,
    ) -> Result<ShortForces, Error> {
        self.tree_bin(particles, gravity, None)
    }

    pub(crate) fn tree_bin(
        &self,
        particles: &[ComovingParticle],
        gravity: f64,
        bins: Option<(&[u8], u8)>,
    ) -> Result<ShortForces, Error> {
        let opening = self
            .opening
            .ok_or(Error::Invalid("missing octree opening"))?;
        let split = self
            .split
            .as_ref()
            .ok_or(Error::Invalid("missing Gaussian split"))?;
        tree::calculate(
            split,
            self.box_length,
            particles,
            gravity,
            opening,
            bins,
            None,
        )
    }

    /// One Peano–Hilbert share of the reciprocal short force. Sum the
    /// acceleration, potential, energy and interaction counts of all ranks.
    /// The caller must pass the same particle order and configuration on
    /// every rank. Each rank rebuilds the same tree. No MPI calls here.
    pub fn tree_share(
        &self,
        particles: &[ComovingParticle],
        gravity: f64,
        rank: usize,
        ranks: std::num::NonZeroUsize,
    ) -> Result<ShortForces, Error> {
        let opening = self
            .opening
            .ok_or(Error::Invalid("missing octree opening"))?;
        let split = self
            .split
            .as_ref()
            .ok_or(Error::Invalid("missing Gaussian split"))?;
        tree::calculate(
            split,
            self.box_length,
            particles,
            gravity,
            opening,
            None,
            Some((rank, ranks)),
        )
    }

    /// Long force to add exactly once to the summed tree shares.
    pub fn tree_long(
        &self,
        particles: &[ComovingParticle],
        gravity: f64,
    ) -> Result<Vec<Vec3>, Error> {
        if self.opening.is_none() {
            return Err(Error::Invalid("missing octree opening"));
        }
        self.mesh_forces(particles, gravity)
    }

    pub fn box_length(&self) -> f64 {
        self.box_length
    }

    pub fn cells_per_axis(&self) -> usize {
        self.side
    }

    pub(crate) fn uses_tsc(&self) -> bool {
        matches!(self.assignment, Assignment::Tsc)
    }

    pub(crate) fn short_kernel(&self) -> Option<crate::split::ShortRangeKernel> {
        self.split.as_ref().map(|split| split.kernel)
    }

    pub(crate) fn comoving_softening(&self) -> Option<f64> {
        self.split.as_ref().map(|split| split.softening)
    }

    /// Evaluate -grad_x(a Φ) in input order. The zero Fourier mode is omitted.
    pub fn forces(
        &self,
        particles: &[ComovingParticle],
        gravitational_constant: f64,
    ) -> Result<Vec<Vec3>, Error> {
        let long_range = self.mesh_forces(particles, gravitational_constant)?;
        self.complete_forces(particles, gravitational_constant, &long_range)
    }

    pub(crate) fn mesh_forces(
        &self,
        particles: &[ComovingParticle],
        gravitational_constant: f64,
    ) -> Result<Vec<Vec3>, Error> {
        if self.planar {
            if particles
                .iter()
                .any(|p| p.position()[2] != 0.0 || p.canonical_momentum()[2] != 0.0)
            {
                return Err(Error::Invalid("planar columns require z = q_z = 0"));
            }
            return self.mesh_forces_with(particles, gravitational_constant, |x| {
                // With z=0 the lower four CIC weights carry all the mass.
                let corners = self.stencil(x);
                std::array::from_fn::<_, 4, _>(|i| corners[i])
            });
        }
        match self.assignment {
            Assignment::Cic => {
                self.mesh_forces_with(particles, gravitational_constant, |x| self.stencil(x))
            }
            Assignment::Tsc => {
                self.mesh_forces_with(particles, gravitational_constant, |x| self.tsc_stencil(x))
            }
        }
    }

    fn mesh_forces_with<const N: usize>(
        &self,
        particles: &[ComovingParticle],
        gravitational_constant: f64,
        stencil: impl Fn(Vec3) -> [(usize, f64); N] + Sync + Send,
    ) -> Result<Vec<Vec3>, Error> {
        let stencils = mhd_parallel::map(particles.len(), |i| stencil(particles[i].position()));
        self.assigned_forces(
            &stencils,
            particles.iter().map(ComovingParticle::mass),
            gravitational_constant,
            interlace::Transfer::single(self.split.as_ref().map(|s| s.filter.as_slice())),
        )
    }

    fn force_scale(&self, gravitational_constant: f64) -> Result<f64, Error> {
        let volume = self.box_length.powi(3);
        positive(
            4.0 * PI * gravitational_constant / volume,
            "Fourier force scale",
        )
    }

    // Both representations share the same transform and transpose gather.
    // Point-only calls keep their array stencils, with no per-point allocations.
    fn assigned_forces<S: AsRef<[(usize, f64)]> + Sync>(
        &self,
        stencils: &[S],
        masses: impl Iterator<Item = f64>,
        gravitational_constant: f64,
        transfer: interlace::Transfer<'_>,
    ) -> Result<Vec<Vec3>, Error> {
        let coefficient = self.force_scale(gravitational_constant)?;
        let zero = Complex64::new(0.0, 0.0);
        let mut mass = allocate(self.cells, zero)?;
        let extra = |i: usize| {
            let pair = transfer.pair.as_ref()?;
            let j = i.checked_sub(stencils.len() - pair.points.len())?;
            pair.points.get(j)
        };
        for (i, (m, stencil)) in masses.zip(stencils).enumerate() {
            interlace::deposit(&mut mass, m, stencil.as_ref(), extra(i));
        }
        let mut long_range = allocate(stencils.len(), [0.0; 3])?;
        self.deposited_force_axes(mass, coefficient, &transfer, |axis, work| {
            let gather = |(i, (force, stencil)): (usize, (&mut Vec3, &S))| {
                force[axis] = interlace::gather(work, stencil.as_ref(), extra(i));
            };
            if mhd_parallel::team_size() > 1 {
                long_range
                    .par_iter_mut()
                    .zip(stencils)
                    .enumerate()
                    .for_each(gather);
            } else {
                long_range
                    .iter_mut()
                    .zip(stencils)
                    .enumerate()
                    .for_each(gather);
            }
            Ok(())
        })?;
        Ok(long_range)
    }

    // Consume each component before reusing the inverse transform buffer.
    fn deposited_force_axes(
        &self,
        mut mass: Vec<Complex64>,
        coefficient: f64,
        transfer: &interlace::Transfer<'_>,
        mut gather: impl FnMut(usize, &[Complex64]) -> Result<(), Error>,
    ) -> Result<(), Error> {
        let zero = Complex64::new(0.0, 0.0);
        if mass.iter().any(|m| !m.re.is_finite() || !m.im.is_finite()) {
            return Err(Error::Nonrepresentable("deposited mesh mass"));
        }

        let scratch_len = self
            .forward
            .get_inplace_scratch_len()
            .max(self.inverse.get_inplace_scratch_len());
        let mut scratch = allocate(scratch_len, zero)?;
        let mut line = allocate(self.side, zero)?;
        let mut tile = self.fft_tile()?;
        transform(
            self.side,
            self.forward.as_ref(),
            &mut mass,
            &mut line,
            &mut scratch,
            &mut tile,
        );
        if mass.iter().any(|z| !z.re.is_finite() || !z.im.is_finite()) {
            return Err(Error::Nonrepresentable("mesh mass spectrum"));
        }
        mass[0] = zero;
        if let Some(pair) = &transfer.pair {
            pair.shift.combine(&mut mass);
        }
        if let Some(weights) = transfer.filter {
            apply_filter(self.side, weights, &mut mass);
        }

        let mut work = allocate(self.cells, zero)?;
        let dimensions = if self.planar { 2 } else { 3 };
        for axis in 0..dimensions {
            self.spectral_force(&mass, &mut work, axis, coefficient);
            if let Some(pair) = &transfer.pair {
                pair.shift.pack(&mut work);
            }
            transform(
                self.side,
                self.inverse.as_ref(),
                &mut work,
                &mut line,
                &mut scratch,
                &mut tile,
            );
            gather(axis, &work)?;
        }
        Ok(())
    }

    pub(crate) fn short_range(
        &self,
        particles: &[ComovingParticle],
    ) -> Result<Option<ShortRange>, Error> {
        self.split
            .as_ref()
            .map(|split| ShortRange::new(split, self.box_length, particles))
            .transpose()
    }

    pub(crate) fn combine_tree(short: &[Vec3], long: &[Vec3]) -> Result<Vec<Vec3>, Error> {
        if short.len() != long.len() {
            return Err(Error::Invalid("inconsistent TreePM force lengths"));
        }
        short
            .iter()
            .zip(long)
            .map(|(a, b)| {
                finite_vector(std::array::from_fn(|k| a[k] + b[k]), "TreePM acceleration")
            })
            .collect()
    }

    pub(crate) fn complete_forces(
        &self,
        particles: &[ComovingParticle],
        gravitational_constant: f64,
        long_range: &[Vec3],
    ) -> Result<Vec<Vec3>, Error> {
        if self.opening.is_some() {
            let short = self.tree_short(particles, gravitational_constant)?;
            return Self::combine_tree(&short.acceleration, long_range);
        }
        let short = self.short_range(particles)?;
        Self::complete_forces_with_index(
            particles,
            gravitational_constant,
            long_range,
            short.as_ref(),
        )
    }

    pub(crate) fn complete_forces_with_index(
        particles: &[ComovingParticle],
        gravitational_constant: f64,
        long_range: &[Vec3],
        short: Option<&ShortRange>,
    ) -> Result<Vec<Vec3>, Error> {
        mhd_parallel::map(particles.len(), |i| {
            let mut force = long_range[i];
            if let Some(short) = short {
                for (value, g) in
                    force
                        .iter_mut()
                        .zip(short.acceleration(i, particles, gravitational_constant))
                {
                    *value += g;
                }
            }
            finite_vector(force, "particle-mesh force")
        })
        .into_iter()
        .collect()
    }

    fn stencil(&self, position: Vec3) -> [(usize, f64); 8] {
        let axes = position.map(|x| {
            let u = wrap(x, self.box_length) / self.cell_width;
            let base = u.floor();
            let upper = u - base;
            let index = base as usize % self.side;
            ([index, (index + 1) % self.side], [1.0 - upper, upper])
        });
        std::array::from_fn(|corner| {
            let (x, y, z) = (corner & 1, (corner >> 1) & 1, corner >> 2);
            let index = axes[0].0[x] + self.side * (axes[1].0[y] + self.side * axes[2].0[z]);
            let weight = axes[0].1[x] * axes[1].1[y] * axes[2].1[z];
            (index, weight)
        })
    }

    fn tsc_stencil(&self, position: Vec3) -> [(usize, f64); 27] {
        let axes = position.map(|x| {
            let scaled = wrap(x, self.box_length) / self.cell_width;
            let center = scaled.round();
            let d = scaled - center;
            let node = center as usize % self.side;
            let left = if node == 0 { self.side - 1 } else { node - 1 };
            (
                [left, node, (node + 1) % self.side],
                [
                    0.5 * (0.5 - d).powi(2),
                    0.75 - d * d,
                    0.5 * (0.5 + d).powi(2),
                ],
            )
        });
        std::array::from_fn(|point| {
            let (x, y, z) = (point % 3, point / 3 % 3, point / 9);
            let index = axes[0].0[x] + self.side * (axes[1].0[y] + self.side * axes[2].0[z]);
            let weight = axes[0].1[x] * axes[1].1[y] * axes[2].1[z];
            (index, weight)
        })
    }

    fn fft_tile(&self) -> Result<Vec<Complex64>, Error> {
        let n = self.side;
        let cells = if self.planar || n < 32 || mhd_parallel::team_size() == 1 {
            0
        } else {
            // Use complete batches. Never allocate a second cube to transpose.
            let batches = (FFT_TILE_CELLS / n).min(n * n / 2) / FFT_BATCH;
            batches * FFT_BATCH * n
        };
        allocate(cells, Complex64::new(0.0, 0.0))
    }

    fn force_mode(&self, mass: Complex64, index: [usize; 3], axis: usize, scale: f64) -> Complex64 {
        let k = index.map(|i| self.wave_numbers[i]);
        // The even-mesh Nyquist mode contributes to Poisson's denominator
        // and has zero gradient along its own axis.
        if k[axis] == 0.0 || (self.side % 2 == 0 && index[axis] == self.side / 2) {
            Complex64::new(0.0, 0.0)
        } else {
            let k2 = k.iter().map(|value| value * value).sum::<f64>();
            // The inverse FFT is unnormalized. Input mass per node
            // contributes the 1/L³ factor in scale.
            Complex64::new(0.0, scale * (k[axis] / k2)) * mass
        }
    }

    fn spectral_force(&self, mass: &[Complex64], field: &mut [Complex64], axis: usize, scale: f64) {
        let n = self.side;
        let fill = |(row, (mass, field)): (usize, (&[Complex64], &mut [Complex64]))| {
            let (y, z) = (row % n, row / n);
            for (x, (mass, value)) in mass.iter().zip(field).enumerate() {
                *value = self.force_mode(*mass, [x, y, z], axis, scale);
            }
        };
        if mhd_parallel::team_size() > 1 {
            mass.par_chunks_exact(n)
                .zip(field.par_chunks_exact_mut(n))
                .enumerate()
                .for_each(fill);
        } else {
            mass.chunks_exact(n)
                .zip(field.chunks_exact_mut(n))
                .enumerate()
                .for_each(fill);
        }
    }
}

fn apply_filter(n: usize, filter: &[f64], mass: &mut [Complex64]) {
    let apply = |(row, line): (usize, &mut [Complex64])| {
        let weight = filter[row % n] * filter[row / n];
        for (value, w) in line.iter_mut().zip(filter) {
            *value *= weight * w;
        }
    };
    if mhd_parallel::team_size() > 1 {
        mass.par_chunks_mut(n).enumerate().for_each(apply);
    } else {
        mass.chunks_mut(n).enumerate().for_each(apply);
    }
}

fn allocate<T: Clone>(size: usize, value: T) -> Result<Vec<T>, Error> {
    let mut buffer = Vec::new();
    buffer
        .try_reserve_exact(size)
        .map_err(|_| Error::Allocation)?;
    buffer.resize(size, value);
    Ok(buffer)
}

fn transform(
    n: usize,
    fft: &dyn Fft<f64>,
    grid: &mut [Complex64],
    line: &mut [Complex64],
    scratch: &mut [Complex64],
    tile: &mut [Complex64],
) {
    if !tile.is_empty() {
        transform_parallel(n, fft, grid, tile);
        return;
    }
    // Consecutive x-lines can be transformed as a batch.
    fft.process_with_scratch(grid, scratch);
    let planes = grid.len() / (n * n);
    for z in 0..planes {
        for x in 0..n {
            transform_line(fft, grid, line, scratch, z * n * n + x, n);
        }
    }
    if planes == 1 {
        return;
    }
    for base in 0..n * n {
        transform_line(fft, grid, line, scratch, base, n * n);
    }
}

fn transform_parallel(
    n: usize,
    fft: &dyn Fft<f64>,
    grid: &mut [Complex64],
    tile: &mut [Complex64],
) {
    let plane_cells = n * n;
    let scratch_len = fft.get_inplace_scratch_len();
    let zero = Complex64::new(0.0, 0.0);
    // Each worker owns a complete horizontal plane. Batch the y lines
    // to reuse cache lines even at large power-of-two row strides.
    grid.par_chunks_mut(plane_cells).for_each_init(
        || (vec![zero; n * FFT_BATCH], vec![zero; scratch_len]),
        |(buffer, scratch), plane| {
            fft.process_with_scratch(plane, scratch);
            for start in (0..n).step_by(FFT_BATCH) {
                let width = FFT_BATCH.min(n - start);
                let lines = &mut buffer[..width * n];
                gather_lines(plane, n, start, n, lines);
                fft.process_with_scratch(lines, scratch);
                scatter_lines(plane, n, start, n, lines, 0);
            }
        },
    );

    // In z the gather owns disjoint column batches and the scatter owns
    // disjoint groups of planes. Finish reading a tile before writing any
    // of its columns back. No coefficient or reduction changes order.
    let tile_columns = tile.len() / n;
    for start in (0..plane_cells).step_by(tile_columns) {
        let width = tile_columns.min(plane_cells - start);
        let values = &mut tile[..width * n];
        values
            .par_chunks_mut(n * FFT_BATCH)
            .enumerate()
            .for_each_init(
                || vec![zero; scratch_len],
                |scratch, (batch, lines)| {
                    gather_lines(grid, plane_cells, start + batch * FFT_BATCH, n, lines);
                    fft.process_with_scratch(lines, scratch);
                },
            );
        grid.par_chunks_mut(plane_cells * FFT_BATCH)
            .enumerate()
            .for_each(|(batch, planes)| {
                scatter_lines(planes, plane_cells, start, n, values, batch * FFT_BATCH);
            });
    }
}

fn gather_lines(
    grid: &[Complex64],
    stride: usize,
    start: usize,
    n: usize,
    lines: &mut [Complex64],
) {
    for (i, row) in grid.chunks_exact(stride).enumerate() {
        for (line, value) in lines.chunks_exact_mut(n).zip(&row[start..]) {
            line[i] = *value;
        }
    }
}

fn scatter_lines(
    grid: &mut [Complex64],
    stride: usize,
    start: usize,
    n: usize,
    lines: &[Complex64],
    offset: usize,
) {
    for (column, line) in lines.chunks_exact(n).enumerate() {
        for (row, value) in grid.chunks_exact_mut(stride).zip(&line[offset..]) {
            row[start + column] = *value;
        }
    }
}

fn transform_line(
    fft: &dyn Fft<f64>,
    grid: &mut [Complex64],
    line: &mut [Complex64],
    scratch: &mut [Complex64],
    base: usize,
    stride: usize,
) {
    for (i, slot) in line.iter_mut().enumerate() {
        *slot = grid[base + i * stride];
    }
    fft.process_with_scratch(line, scratch);
    for (i, value) in line.iter().enumerate() {
        grid[base + i * stride] = *value;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn column(id: usize, mass: f64, x: Vec3, qz: f64) -> ComovingParticle {
        let id = crate::ParticleId::new(crate::EntityId::new(1, id as u64));
        ComovingParticle::from_canonical_momentum(id, mass, x, [0.0, 0.0, qz]).unwrap()
    }

    #[test]
    fn planar_matches_a_uniform_stack_in_three_dimensions() {
        for side in [7, 8, 32] {
            let square = ParticleMesh::planar(side, 1.0).unwrap();
            let cube = ParticleMesh::new(side, 1.0).unwrap();
            let points = [
                column(1, 0.3, [-0.03, 0.68, 0.0], 0.0),
                column(2, 0.5, [0.08, 0.76, 0.0], 0.0),
                column(3, 0.2, [0.44, 1.41, 0.0], 0.0),
            ];
            let mut layers = Vec::new();
            for z in 0..side {
                for p in points {
                    let [x, y, _] = p.position();
                    layers.push(column(
                        layers.len() + 1,
                        p.mass() / side as f64,
                        [x, y, z as f64 / side as f64],
                        0.0,
                    ));
                }
            }
            let reduced = square.forces(&points, 1.0).unwrap();
            let full = cube.forces(&layers, 1.0).unwrap();
            assert!(reduced[0][0].abs() > 0.1);
            for (g, reference) in reduced.iter().cycle().zip(full) {
                assert_eq!(g[2], 0.0);
                for (value, target) in g.iter().zip(reference) {
                    assert!((value - target).abs() < 2e-12);
                }
            }
            for axis in 0..2 {
                let net = points
                    .iter()
                    .zip(&reduced)
                    .map(|(p, g)| p.mass() * g[axis])
                    .sum::<f64>();
                assert!(net.abs() < 1e-13);
            }
        }
    }

    #[test]
    fn planar_rejects_out_of_plane_states_and_unresolved_meshes() {
        assert!(ParticleMesh::planar(2, 1.0).is_err());
        let mesh = ParticleMesh::planar(8, 1.0).unwrap();
        for p in [
            column(1, 1.0, [0.0, 0.0, 0.1], 0.0),
            column(2, 1.0, [0.0; 3], 0.2),
        ] {
            assert!(mesh.forces(&[p], 1.0).is_err());
        }
    }

    #[test]
    fn periodic_tsc_stencil_preserves_weight_and_first_moment() {
        let mesh = ParticleMesh::new(8, 1.0).unwrap();
        for point in [[1.0 / 64.0, 0.125, 0.5], [63.0 / 64.0, 0.9375, 0.015625]] {
            let stencil = mesh.tsc_stencil(point);
            assert_eq!(
                stencil,
                mesh.tsc_stencil([point[0] + 1.0, point[1] - 1.0, point[2] + 2.0])
            );
            let mut weight = 0.0;
            let mut moment = [0.0; 3];
            for (index, w) in stencil {
                assert!(w >= 0.0);
                weight += w;
                let coordinate = [
                    index % mesh.side,
                    index / mesh.side % mesh.side,
                    index / (mesh.side * mesh.side),
                ];
                for (value, (node, x)) in moment.iter_mut().zip(coordinate.into_iter().zip(point)) {
                    let delta = node as f64 * mesh.cell_width - x;
                    *value += w * (delta - delta.round());
                }
            }
            assert!((weight - 1.0).abs() <= 2e-15);
            assert!(moment.into_iter().all(|value| value.abs() < 2e-16));
        }
    }

    #[test]
    fn odd_mesh_transform_round_trips_three_axes() {
        let mesh = ParticleMesh::new(5, 1.0).unwrap();
        let signal: Vec<_> = (0..mesh.cells)
            .map(|i| Complex64::new((i as f64).sin(), (i as f64 / 3.0).cos()))
            .collect();
        let mut work = signal.clone();
        let mut line = vec![Complex64::default(); mesh.side];
        let scratch_len = mesh
            .forward
            .get_inplace_scratch_len()
            .max(mesh.inverse.get_inplace_scratch_len());
        let mut scratch = vec![Complex64::default(); scratch_len];
        transform(
            mesh.side,
            mesh.forward.as_ref(),
            &mut work,
            &mut line,
            &mut scratch,
            &mut [],
        );
        transform(
            mesh.side,
            mesh.inverse.as_ref(),
            &mut work,
            &mut line,
            &mut scratch,
            &mut [],
        );
        for (reference, measured) in signal.into_iter().zip(work) {
            assert!((reference - measured / mesh.cells as f64).norm() < 3e-15);
        }
    }

    #[test]
    fn parallel_fft_preserves_every_serial_coefficient() {
        for n in [32, 33] {
            let mesh = ParticleMesh::new(n, 1.0).unwrap();
            let signal: Vec<_> = (0..mesh.cells)
                .map(|i| Complex64::new((i % 131) as f64 / 128.0, (i % 23) as f64 / 16.0))
                .collect();
            for fft in [&mesh.forward, &mesh.inverse] {
                let zero = Complex64::new(0.0, 0.0);
                let mut serial = signal.clone();
                let mut parallel = signal.clone();
                let mut line = vec![zero; n];
                let mut scratch = vec![zero; fft.get_inplace_scratch_len()];
                transform(
                    n,
                    fft.as_ref(),
                    &mut serial,
                    &mut line,
                    &mut scratch,
                    &mut [],
                );
                mhd_parallel::with_threads(2, || {
                    let mut tile = mesh.fft_tile().unwrap();
                    assert!(!tile.is_empty() && tile.len() < mesh.cells);
                    transform(
                        n,
                        fft.as_ref(),
                        &mut parallel,
                        &mut line,
                        &mut scratch,
                        &mut tile,
                    );
                })
                .unwrap();
                for (a, b) in serial.into_iter().zip(parallel) {
                    assert_eq!(
                        [a.re.to_bits(), a.im.to_bits()],
                        [b.re.to_bits(), b.im.to_bits()]
                    );
                }
            }
        }
    }
}
