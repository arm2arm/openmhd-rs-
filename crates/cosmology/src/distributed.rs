//! Synchronized, rank-owned collisionless evolution with the 3D CIC slab solve.
//! Particle IDs increase across contiguous rank slices. No rank needs a global
//! particle array. The rank ordering preserves the serial deposit order.
use super::{
    ComovingParticle, ComovingSystem, EntityId, FlatLambdaCdm, ParticleMesh, SlabWork, Vec3,
    positive, wrap,
};
use crate::mesh::joined;
use mhd_io::{Decoder, Encoder};
use mhd_parallel::reduction::Reductions;

type Result<T> = std::result::Result<T, String>;

/// A local particle slice and its cached endpoint accelerations. All ranks
/// participate in construction and every step, including empty owners.
pub struct DistributedPm<'a, L: Reductions> {
    layout: &'a L,
    local: ComovingSystem,
    count: usize,
    work: SlabWork,
}

/// Fold just the mass, count and last ID. The serial mass check sums by ID,
/// so a tree reduction of partial sums would change its rounding.
fn catalogue(layout: &impl Reductions, local: &[ComovingParticle], expected: f64) -> Result<usize> {
    let path: Vec<_> = (0..layout.ranks().get()).collect();
    let result = layout.ordered_fold(&path, &[0; 32], &|_, bytes| {
        let mut d = Decoder::new(bytes);
        let mut count = d.usize()?;
        let mut mass = d.float()?;
        let mut last = EntityId::new(d.u64()?, d.u64()?);
        d.finish()?;
        for p in local {
            let id = p.id().entity();
            if count != 0 && id <= last {
                return Err("particle IDs must be strictly increasing across rank slices".into());
            }
            last = id;
            count = count.checked_add(1).ok_or("particle count overflow")?;
            mass += p.mass();
        }
        let mut e = Encoder::new();
        e.usize(count);
        e.float(mass);
        e.u64(last.namespace());
        e.u64(last.counter());
        Ok(e.finish())
    })?;
    let mut d = Decoder::new(&result);
    let count = d.usize()?;
    let mass = d.float()?;
    if !mass.is_finite() || (mass / expected - 1.).abs() > 1e-6 {
        return Err("particle mass sum for the declared cosmology".into());
    }
    Ok(count)
}

impl<'a, L: Reductions> DistributedPm<'a, L> {
    /// Local rows must form a single sorted catalogue in rank order. Supply
    /// comoving positions and specific canonical momentum q = a v_pec.
    pub fn new(
        layout: &'a L,
        background: FlatLambdaCdm,
        side: usize,
        length: f64,
        scale_factor: f64,
        mut particles: Vec<ComovingParticle>,
    ) -> Result<Self> {
        let mut key = Encoder::new();
        key.string("synchronized-comoving-cic-v1");
        key.floats(&background.parameters());
        key.usize(side);
        key.float(length);
        key.float(scale_factor);
        layout.agree(&key.finish())?;
        background.hubble(scale_factor).map_err(|e| e.to_string())?;
        let mesh = joined(
            layout,
            ParticleMesh::new(side, length).map_err(|e| e.to_string()),
        )?;
        let expected = positive(
            background.mean_density_today() * length.powi(3),
            "comoving box mass",
        )
        .map_err(|e| e.to_string())?;
        let count = catalogue(layout, &particles, expected)?;
        for p in &mut particles {
            p.position = p.position.map(|x| wrap(x, length));
        }
        let (force, work) =
            mesh.distributed_mesh_forces(layout, &particles, background.gravitational_constant())?;
        let local = ComovingSystem {
            background,
            mesh,
            scale_factor,
            particles,
            force,
            block_mesh_force: None,
            block_short_range: None,
        };
        Ok(Self {
            layout,
            local,
            count,
            work,
        })
    }

    pub fn particles(&self) -> &[ComovingParticle] {
        self.local.particles()
    }
    pub fn forces(&self) -> &[Vec3] {
        self.local.forces()
    }
    pub fn scale_factor(&self) -> f64 {
        self.local.scale_factor()
    }
    pub fn global_count(&self) -> usize {
        self.count
    }
    pub fn last_work(&self) -> SlabWork {
        self.work
    }

    /// Symmetric KDK. Reject an invalid local drift or final kick on every
    /// rank before publishing the candidate epoch, particles or cached force.
    pub fn step_to(&mut self, end: f64) -> Result<()> {
        let l = self.layout;
        let old = &self.local;
        let mut key = Encoder::new();
        key.string("synchronized-comoving-cic-step-v1");
        key.float(old.scale_factor);
        key.float(end);
        l.agree(&key.finish())?;
        let (first, drift, last) = old
            .background
            .step_factors(old.scale_factor, end)
            .map_err(|e| e.to_string())?;
        let mut next = joined(
            l,
            l.with_local_team(|| old.kick_drift(first, drift))
                .and_then(|r| r.map_err(|e| e.to_string())),
        )?;
        let (force, work) =
            old.mesh
                .distributed_mesh_forces(l, &next, old.background.gravitational_constant())?;
        joined(
            l,
            ComovingSystem::finish_kick(&mut next, &force, last).map_err(|e| e.to_string()),
        )?;
        self.local.commit_step(end, next, force);
        self.work = work;
        Ok(())
    }
}
