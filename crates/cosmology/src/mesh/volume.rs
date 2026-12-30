//! Cell averages of cloud-in-cell shape functions on a periodic Voronoi mesh.
//! Each gas density is constant on one validated polyhedron. The optional
//! Gaussian long force uses the particle split without adding a short force.
mod adjoint;
mod balance;
mod between;
mod clocks;
mod integrate;
mod reference;
mod short;
mod short_cross;
mod short_gas;
mod stream;
use super::interlace::{Pair, Shift, Transfer};

pub use adjoint::FaceMomentum;
pub use balance::{CicAnchor, CicBalance, CicOrigin, RemapReport};
pub use between::{BetweenVolumes, VolumeSnapshot};
pub use clocks::{HeldVolumeKicks, SlabKicks, VolumeKick, VolumeKickBins};

pub use reference::{TreePmKick, TreePmKicks, VolumeTreePm};
pub use short::VolumeShort;
pub use short_cross::ShortCross;
pub use short_gas::ShortGas;
pub use stream::VolumeStreamWork;

use super::{ComovingParticle, Error, ParticleMesh, Vec3, allocate, positive};
use moving_mesh::three_d::{Boundary3, GeometryEpoch3, ValidatedGeometry3};
use std::num::NonZeroUsize;

/// Treatment of the matched scatter and gather windows inside a finite band.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CicWindow {
    /// Leave the CIC window in both operations.
    Raw,
    /// Divide out the unaliased CIC response of both operations.
    Compensated,
}

struct Band {
    limit: usize,
    window: CicWindow,
    filter: Vec<f64>,
    shift: Option<Shift>,
}

/// Sparse assignment in geometry order. Remake after every motion or edit.
/// Node numbers use x as the fastest axis. Images of the same node are summed.
pub struct VolumeCic<'a> {
    mesh: &'a ParticleMesh,
    // The same reduced origin is used in clipping and particle stencils.
    offset: Vec3,
    epoch: GeometryEpoch3,
    rows: Vec<Vec<(usize, f64)>>,
    nodes: usize,
    band: Option<Band>,
}

#[derive(Debug, PartialEq)]
pub struct VolumeForces {
    pub gas: Vec<Vec3>,
    pub particles: Vec<Vec3>,
}

/// Contributions of the two sources under one gravity law.
/// Both fields are accelerations, in the same target order as `forces`.
/// The three energies sum to the binding energy with point self terms removed.
#[derive(Debug, PartialEq)]
pub struct VolumeInteractions {
    pub from_gas: VolumeForces,
    pub from_particles: VolumeForces,
    pub gas_self: f64,
    /// Full cross energy, counted once.
    pub gas_particle: f64,
    pub particle_pairs: f64,
}

#[derive(Debug, PartialEq)]
pub struct VolumeEnergy {
    pub deposited: f64,
    pub particle_diagonal: f64,
    /// Mass derivatives at fixed weights, after removing the particle diagonal.
    pub gas_potential: Vec<f64>,
    pub particle_potential: Vec<f64>,
}

impl ParticleMesh {
    /// Build volume-averaged CIC weights for an origin-anchored periodic cube.
    /// The budget bounds the sum of unwrapped node-box sizes, before clipping
    /// or compaction. It does not include the FFT buffers or input geometry.
    pub fn volume_cic(
        &self,
        geometry: &ValidatedGeometry3,
        max_nodes: usize,
    ) -> Result<VolumeCic<'_>, Error> {
        self.volume_cic_at(geometry, [0.; 3], max_nodes)
    }

    fn grid_offset(&self, origin: Vec3) -> Result<Vec3, Error> {
        // Keep sub-cell information when subtracting the origin. As in
        // clipping, reject coordinates too large to resolve grid planes.
        if origin
            .iter()
            .any(|&v| !v.is_finite() || (v / self.cell_width).abs() > (1_u64 << 50) as f64)
        {
            return Err(Error::Nonrepresentable("volume CIC grid origin"));
        }
        Ok(origin.map(|v| v % self.box_length))
    }

    /// Periodic volume and point CIC on the same displaced gravity grid.
    /// `origin` is the unwrapped position of node zero in physical box
    /// coordinates. The gas geometry and particle states stay in their
    /// original coordinates. Rebuild whenever the grid or geometry moves.
    pub fn volume_cic_at(
        &self,
        geometry: &ValidatedGeometry3,
        origin: Vec3,
        max_nodes: usize,
    ) -> Result<VolumeCic<'_>, Error> {
        if self.split.is_some() {
            return Err(Error::Invalid(
                "volume CIC requires matching periodic 3D PM",
            ));
        }
        self.volume_rows(geometry, origin, max_nodes)
    }

    /// Long part alone of the CIC Gaussian split, on the same origin as
    /// the particle mesh. The ordinary force, energy and block kick
    /// functions exclude short interactions. Use `treepm_reference`
    /// or `TreePmKicks` for the matched volume and point corrections.
    pub fn treepm_volume_long(
        &self,
        geometry: &ValidatedGeometry3,
        max_nodes: usize,
    ) -> Result<VolumeCic<'_>, Error> {
        if self.split.is_none() || !matches!(self.assignment, super::Assignment::Cic) {
            return Err(Error::Invalid("expected a Gaussian CIC split"));
        }
        self.volume_rows(geometry, [0.; 3], max_nodes)
    }

    fn volume_offset(&self, geometry: &ValidatedGeometry3, origin: Vec3) -> Result<Vec3, Error> {
        let domain = geometry.domain();
        if self.planar
            || domain.boundary != Boundary3::Periodic
            || domain.width != [self.box_length; 3]
            || domain.anchor != [0.; 3]
        {
            return Err(Error::Invalid(
                "volume CIC requires matching periodic 3D PM",
            ));
        }
        self.grid_offset(origin)
    }

    fn volume_point_stencil(&self, x: Vec3, offset: Vec3) -> [(usize, f64); 8] {
        self.stencil(std::array::from_fn(|k| x[k] - offset[k]))
    }

    fn volume_rows(
        &self,
        geometry: &ValidatedGeometry3,
        origin: Vec3,
        max_nodes: usize,
    ) -> Result<VolumeCic<'_>, Error> {
        let offset = self.volume_offset(geometry, origin)?;
        let count = geometry.cells().len();
        let bounds = |i| integrate::Bounds::new(geometry, i, self.cell_width, offset);
        let boxes = mhd_parallel::map(count, bounds)
            .into_iter()
            .collect::<Result<Vec<_>, _>>()?;
        let nodes = boxes.iter().try_fold(0_usize, |n, b| {
            n.checked_add(b.count)
                .filter(|&v| v <= max_nodes)
                .ok_or(Error::Allocation)
        })?;
        let rows = mhd_parallel::map_indexed(count, NonZeroUsize::MIN, |i| {
            boxes[i].integrate(geometry, i, self)
        })
        .into_iter()
        .collect::<Result<Vec<_>, _>>()?;
        Ok(VolumeCic {
            mesh: self,
            offset,
            epoch: geometry.epoch(),
            rows,
            nodes,
            band: None,
        })
    }
}

impl VolumeCic<'_> {
    /// Restrict this gas and particle solve to a cube of signed Fourier
    /// modes, with each component at most `limit` in absolute value.
    /// Exclude the zero mode and all Nyquist planes. This replaces any
    /// earlier selection on the same weights. Reapply after rebuilding.
    ///
    /// Optional compensation inverts the two CIC hats in the principal
    /// band. Aliases and distortions from transported weights remain.
    /// No short-range contribution is supplied by this diagnostic.
    pub fn with_band(self, limit: usize, window: CicWindow) -> Result<Self, Error> {
        self.configure_band(limit, window, false)
    }

    fn configure_band(
        mut self,
        limit: usize,
        window: CicWindow,
        interlaced: bool,
    ) -> Result<Self, Error> {
        if self.is_treepm_long() {
            return Err(Error::Invalid(
                "cannot replace the Gaussian split with a band",
            ));
        }
        let n = self.mesh.side;
        if limit == 0 || limit > (n - 1) / 2 {
            return Err(Error::Invalid("volume CIC mode bound"));
        }
        let mut filter = allocate(n, 0.)?;
        filter[0] = 1.;
        for i in 1..=limit {
            let x = std::f64::consts::PI * i as f64 / n as f64;
            let w = match window {
                CicWindow::Raw => 1.,
                CicWindow::Compensated => (x / x.sin()).powi(4),
            };
            filter[i] = w;
            filter[n - i] = w;
        }
        self.band = Some(Band {
            limit,
            window,
            filter,
            shift: if interlaced {
                Some(Shift::new(n, limit)?)
            } else {
                None
            },
        });
        Ok(self)
    }

    /// Whether this map uses the compensated Gaussian long kernel.
    pub fn is_treepm_long(&self) -> bool {
        self.mesh.split.is_some()
    }

    /// The finite band, if any. Gaussian and unfiltered solves have no band.
    pub fn band(&self) -> Option<(usize, CicWindow)> {
        self.band.as_ref().map(|b| (b.limit, b.window))
    }

    /// Compensate a finite band and average particle CIC rows at the base
    /// origin and at the body-diagonal half-cell shift. Gas rows stay fixed.
    /// Calling `with_band` again returns to the single lattice.
    pub fn with_interlaced_band(self, limit: usize) -> Result<Self, Error> {
        self.configure_band(limit, CicWindow::Compensated, true)
    }

    pub fn interlaces_particles(&self) -> bool {
        self.band.as_ref().is_some_and(|b| b.shift.is_some())
    }

    fn transfer(&self, particles: &[ComovingParticle]) -> Transfer<'_> {
        self.transfer_for(particles, !particles.is_empty())
    }

    fn transfer_for(&self, particles: &[ComovingParticle], have_points: bool) -> Transfer<'_> {
        let Some(band) = &self.band else {
            return Transfer::single(self.mesh.split.as_ref().map(|s| s.filter.as_slice()));
        };
        let pair = band.shift.as_ref().filter(|_| have_points).map(|shift| {
            let points = mhd_parallel::map(particles.len(), |i| {
                let x = particles[i].position();
                self.mesh.stencil(std::array::from_fn(|k| {
                    crate::wrap(x[k] - self.offset[k], self.mesh.box_length)
                        - 0.5 * self.mesh.cell_width
                }))
            });
            Pair { shift, points }
        });
        Transfer {
            filter: Some(&band.filter),
            pair,
        }
    }

    fn point_stencil(&self, x: Vec3) -> [(usize, f64); 8] {
        self.mesh.volume_point_stencil(x, self.offset)
    }

    pub fn rows(&self) -> &[Vec<(usize, f64)>] {
        &self.rows
    }

    pub fn node_bound(&self) -> usize {
        self.nodes
    }

    fn validate(&self, geometry: &ValidatedGeometry3, masses: &[f64]) -> Result<(), Error> {
        if self.epoch != geometry.epoch() || self.rows.len() != masses.len() {
            return Err(Error::Invalid("stale volume CIC geometry or mass count"));
        }
        for &m in masses {
            positive(m, "gas mass")?;
        }
        Ok(())
    }

    /// The gas receives the transpose gather of the same weights that
    /// deposited its mass. Dark matter uses eight nodes on each chosen grid.
    pub fn forces(
        &self,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        particles: &[ComovingParticle],
        gravity: f64,
    ) -> Result<VolumeForces, Error> {
        self.validate(geometry, masses)?;
        self.gather(
            masses,
            particles,
            particles.iter().map(ComovingParticle::mass),
            gravity,
        )
    }

    /// Collective long force on slab-distributed grids. The upstream gas
    /// map and mass slice are common, checked in full, then partitioned by
    /// slab_range in geometry order. Supply only the local disjoint particle
    /// slice. Both returned force arrays contain only this rank's rows.
    pub fn distributed_forces(
        &self,
        layout: &impl mhd_parallel::reduction::Reductions,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        local: &[ComovingParticle],
        gravity: f64,
    ) -> Result<(VolumeForces, super::SlabWork), String> {
        use super::slabs::joined;
        layout.agree(b"pm-slab-volume-v1")?;
        joined(
            layout,
            self.validate(geometry, masses).map_err(|e| e.to_string()),
        )?;
        self.slab_gather(
            layout,
            masses,
            local,
            local.iter().map(ComovingParticle::mass),
            gravity,
            &[],
        )
    }

    // Only the clock code can zero inactive sources. Public inputs still
    // require positive masses, and zeroed sources remain live targets.
    fn slab_gather(
        &self,
        layout: &impl mhd_parallel::reduction::Reductions,
        masses: &[f64],
        local: &[ComovingParticle],
        point_masses: impl ExactSizeIterator<Item = f64>,
        gravity: f64,
        clock: &[u8],
    ) -> Result<(VolumeForces, super::SlabWork), String> {
        self.with_slab_sources(layout, masses, local, point_masses, clock, |sources| {
            let (mut forces, work) = self.mesh.slab_forces(layout, gravity, sources)?;
            let particles = forces.split_off(super::slab_range(masses.len(), layout).len());
            Ok((
                VolumeForces {
                    gas: forces,
                    particles,
                },
                work,
            ))
        })
    }

    /// Collective binding energy in serial summation order. Gas self binding
    /// stays in the quadratic form, and only the particle diagonal is removed.
    /// Supply the common gas map and masses and a disjoint rank-major point
    /// slice, as for distributed_forces. Empty ranks participate.
    pub fn distributed_binding(
        &self,
        layout: &impl mhd_parallel::reduction::Reductions,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        local: &[ComovingParticle],
        gravity: f64,
    ) -> Result<(super::SlabBinding, super::SlabWork), String> {
        layout.agree(b"pm-slab-volume-binding-v1")?;
        super::slabs::joined(
            layout,
            self.validate(geometry, masses).map_err(|e| e.to_string()),
        )?;
        self.with_slab_sources(
            layout,
            masses,
            local,
            local.iter().map(ComovingParticle::mass),
            &[],
            |sources| self.mesh.slab_binding(layout, gravity, sources),
        )
    }

    fn with_slab_sources<T>(
        &self,
        layout: &impl mhd_parallel::reduction::Reductions,
        masses: &[f64],
        local: &[ComovingParticle],
        point_masses: impl ExactSizeIterator<Item = f64>,
        clock: &[u8],
        apply: impl FnOnce(super::slabs::Sources<'_>) -> Result<T, String>,
    ) -> Result<T, String> {
        use super::slabs::{Sources, joined, slab_range};
        debug_assert_eq!(point_masses.len(), local.len());
        let mut header = mhd_io::Encoder::new();
        if !clock.is_empty() {
            header.bytes(clock);
        }
        header.floats(&self.offset);
        header.boolean(self.interlaces_particles());
        // The long multiplier alone cannot distinguish two softenings.
        if let Some(epsilon) = self.mesh.comoving_softening() {
            header.float(epsilon);
        }
        header.usize(self.rows.len());
        let volume = mhd_io::digest_rows(
            &[&header.finish()],
            self.rows.iter().zip(masses),
            |w, (row, &mass)| {
                w.float(mass);
                w.usize(row.len());
                for &(j, v) in row {
                    w.usize(j);
                    w.float(v);
                }
            },
        );
        let gas: Vec<_> = slab_range(masses.len(), layout)
            .map(|i| (self.rows[i].as_slice(), masses[i]))
            .collect();
        // A rank with no local particles may still own shifted grid planes.
        let have_points = layout.sum_words([i64::from(!local.is_empty())])[0] > 0;
        let (stencils, transfer) = joined(
            layout,
            layout.with_local_team(|| {
                (
                    mhd_parallel::map(local.len(), |i| self.point_stencil(local[i].position())),
                    self.transfer_for(local, have_points),
                )
            }),
        )?;
        let sources = Sources {
            gas: &gas,
            points: stencils
                .iter()
                .zip(point_masses)
                .map(|(r, m)| (r.as_slice(), m))
                .collect(),
            transfer,
            volume: Some(volume),
        };
        apply(sources)
    }

    fn gather(
        &self,
        masses: &[f64],
        particles: &[ComovingParticle],
        point_masses: impl Iterator<Item = f64>,
        gravity: f64,
    ) -> Result<VolumeForces, Error> {
        let points = mhd_parallel::map(particles.len(), |i| {
            self.point_stencil(particles[i].position())
        });
        let rows: Vec<_> = self
            .rows
            .iter()
            .map(Vec::as_slice)
            .chain(points.iter().map(|p| p.as_slice()))
            .collect();
        let m = masses.iter().copied().chain(point_masses);
        let mut gas = self
            .mesh
            .assigned_forces(&rows, m, gravity, self.transfer(particles))?;
        if gas.iter().flatten().any(|g| !g.is_finite()) {
            return Err(Error::Nonrepresentable("volume CIC acceleration"));
        }
        let particles = gas.split_off(masses.len());
        Ok(VolumeForces { gas, particles })
    }

    /// Resolve gas and point sources before gathering, retaining both target
    /// catalogues. This diagnostic costs two field and two energy solves.
    /// It uses the same periodic origin and geometry epoch as the joint solve.
    pub fn interactions(
        &self,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        particles: &[ComovingParticle],
        gravity: f64,
    ) -> Result<VolumeInteractions, Error> {
        self.validate(geometry, masses)?;
        // A zero source still has a nonzero row for the transpose gather.
        let zero = vec![0.; masses.len()];
        let from_gas = self.gather(masses, particles, particles.iter().map(|_| 0.), gravity)?;
        let from_particles = self.gather(
            &zero,
            particles,
            particles.iter().map(ComovingParticle::mass),
            gravity,
        )?;
        let gas_self = self.energy(geometry, masses, &[], gravity)?.deposited;
        let (points, on_gas) = self.mesh.energy_with(
            particles,
            gravity,
            |x| self.point_stencil(x),
            &self.rows,
            &zero,
            self.transfer(particles),
        )?;
        let gas_particle: f64 = masses.iter().zip(on_gas).map(|(m, phi)| m * phi).sum();
        if !gas_particle.is_finite() {
            return Err(Error::Nonrepresentable("volume CIC cross energy"));
        }
        Ok(VolumeInteractions {
            from_gas,
            from_particles,
            gas_self,
            gas_particle,
            particle_pairs: points.pairs(),
        })
    }

    /// The gas self binding is retained. The spectral acceleration need not
    /// equal the position derivative of this discrete potential energy.
    pub fn energy(
        &self,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        particles: &[ComovingParticle],
        gravity: f64,
    ) -> Result<VolumeEnergy, Error> {
        self.validate(geometry, masses)?;
        let (e, gas_potential) = self.mesh.energy_with(
            particles,
            gravity,
            |x| self.point_stencil(x),
            &self.rows,
            masses,
            self.transfer(particles),
        )?;
        Ok(VolumeEnergy {
            deposited: e.deposited,
            particle_diagonal: e.diagonal,
            gas_potential,
            particle_potential: e.potential,
        })
    }
}

#[cfg(test)]
mod tests;
