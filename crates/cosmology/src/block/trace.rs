use crate::{ComovingParticle, Error, ParticleId, Vec3, finite_vector};

/// Actual states and kicks of one selected particle during a synchronized
/// block step. The particle clock can be slower than some of its pair clocks.
#[derive(Clone, Debug, PartialEq)]
pub struct BlockStepSample {
    pub bin: u8,
    pub start: ComovingParticle,
    pub end: ComovingParticle,
    /// Total synchronized accelerations g = -grad_x(a Φ).
    pub start_force: Vec3,
    pub end_force: Vec3,
    /// Long-range terms used for the two PM kicks.
    pub start_mesh_force: Vec3,
    pub end_mesh_force: Vec3,
    /// Specific canonical momentum immediately inside the two PM kicks.
    pub after_opening: Vec3,
    pub before_closing: Vec3,
    /// Realized changes in q after each short kick, summed by pair bin.
    /// Fused half-kicks count once. Components below `bin` are zero.
    pub short_impulses: Vec<Vec3>,
}

pub(super) fn select(
    particles: &[ComovingParticle],
    ids: &[ParticleId],
) -> Result<Vec<usize>, Error> {
    let mut indices = ids
        .iter()
        .map(|&id| {
            particles
                .binary_search_by_key(&id, ComovingParticle::id)
                .map_err(|_| Error::Invalid("unknown block trace particle"))
        })
        .collect::<Result<Vec<_>, _>>()?;
    indices.sort_unstable();
    if indices.windows(2).any(|p| p[0] == p[1]) {
        return Err(Error::Invalid("duplicate block trace particle"));
    }
    Ok(indices)
}

pub(super) struct ShortTrace {
    pub index: usize,
    pub opening: Vec3,
    pub previous: Vec3,
    pub impulses: Vec<Vec3>,
}

impl ShortTrace {
    pub fn new(index: usize, opening: Vec3, bins: usize) -> Self {
        Self {
            index,
            opening,
            previous: opening,
            impulses: vec![[0.; 3]; bins],
        }
    }

    pub fn observe(&mut self, bin: usize, q: Vec3) -> Result<(), Error> {
        let sum = &mut self.impulses[bin];
        for axis in 0..3 {
            sum[axis] += q[axis] - self.previous[axis];
        }
        finite_vector(*sum, "block trace impulse")?;
        self.previous = q;
        Ok(())
    }
}
