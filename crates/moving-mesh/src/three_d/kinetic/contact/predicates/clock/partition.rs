use super::{
    DyadicClock3, DyadicRoot3, FaceClockSelection3, GeometryError3, HeunInterval3, Result,
    StageTime3, TransientTriangle3, Window, contact_guards,
};
use crate::three_d::exact::D;
use std::cmp::Ordering;

/// Equal physical macrosteps on one prescribed affine trajectory. Coordinates refer to
/// the original path. Admissible stages and time-resolution limits belong to each macrostep.
#[derive(Debug)]
pub struct MacroPartition3 {
    path: DyadicClock3,
    local: Vec<DyadicClock3>,
}

impl MacroPartition3 {
    pub fn new(start: f64, duration: f64, time_unit: f64, count: u32) -> Result<Self> {
        if !matches!(count, 1 | 2 | 4)
            || !duration.is_finite()
            || duration <= 0.
            || !(start + duration).is_finite()
        {
            return Err(GeometryError3::InvalidTopology(
                "invalid event macro partition",
            ));
        }
        let h = duration / f64::from(count);
        if D::from_f64(h)
            .mul(&D::dyadic(u64::from(count), 0))?
            .cmp(&D::from_f64(duration))?
            != Ordering::Equal
        {
            return Err(GeometryError3::Unrepresentable(
                "equal physical macro durations",
            ));
        }
        let local: Vec<_> = (0..count)
            .map(|j| {
                let fraction = f64::from(j) / f64::from(count);
                DyadicClock3::new(duration.mul_add(fraction, start), h, time_unit)
            })
            .collect::<Result<_>>()?;
        let bits = count.ilog2() as u8 + local.iter().map(|c| c.bits).max().unwrap();
        Ok(Self {
            path: DyadicClock3 {
                start,
                duration,
                bits,
            },
            local,
        })
    }

    pub fn fraction_bits(&self) -> u8 {
        self.path.bits
    }

    fn width(&self) -> u32 {
        self.path.ticks() / self.local.len() as u32
    }

    /// Endpoints are shared by adjacent macrosteps in the original trajectory chart.
    pub fn spans(&self) -> impl Iterator<Item = (u32, u32, DyadicClock3)> + '_ {
        let width = self.width();
        self.local.iter().enumerate().map(move |(j, &clock)| {
            let begin = j as u32 * width;
            (begin, begin + width, clock)
        })
    }

    fn contains_tick(&self, tick: u32) -> bool {
        if tick >= self.path.ticks() {
            return tick == self.path.ticks();
        }
        let width = self.width();
        let stride = width >> self.local[(tick / width) as usize].bits;
        tick.is_multiple_of(stride)
    }

    pub fn stage(&self, tick: u32) -> Result<StageTime3> {
        if !self.contains_tick(tick) {
            return Err(GeometryError3::InvalidTopology(
                "stage outside its local clock",
            ));
        }
        self.path.stage(tick)
    }

    pub fn interval(&self, first: u32, last: u32) -> Result<HeunInterval3> {
        if last <= first
            || !self.contains_tick(first)
            || !self.contains_tick(last)
            || first / self.width() != (last - 1) / self.width()
        {
            return Err(GeometryError3::InvalidTopology(
                "invalid physical macro interval",
            ));
        }
        self.path.interval(first, last)
    }

    pub fn choose_clock_stage<T>(
        &self,
        face: &TransientTriangle3<'_>,
        cloud: impl FnMut(StageTime3) -> Result<Option<T>>,
    ) -> Result<FaceClockSelection3<T>> {
        if face.vertices[0].planes.duration.to_bits() != self.path.duration.to_bits() {
            return Err(GeometryError3::EpochMismatch);
        }
        Window::new(
            &face.contact_polynomial,
            face.fraction_bits.max(self.path.bits),
            face.determinant_sign,
        )?
        .select_where(self.path, |k| self.contains_tick(k), cloud)
    }

    pub fn branch(
        &self,
        face: &TransientTriangle3<'_>,
        level: u8,
        witness: u32,
    ) -> Result<Vec<u32>> {
        if face.vertices[0].planes.duration.to_bits() != self.path.duration.to_bits() {
            return Err(GeometryError3::EpochMismatch);
        }
        if !self.contains_tick(witness)
            || face
                .contact_polynomial
                .sign_at_dyadic(u64::from(witness), self.path.bits)?
                != face.determinant_sign
        {
            return Err(GeometryError3::InvalidTopology(
                "invalid macro contact witness",
            ));
        }
        self.knots(face.roots, face.fraction_bits, level, witness)
    }

    pub(super) fn knots(
        &self,
        roots: [DyadicRoot3; 2],
        root_bits: u8,
        level: u8,
        witness: u32,
    ) -> Result<Vec<u32>> {
        let (left, right) = contact_guards(self.path.ticks(), roots, root_bits, witness)?;
        if !self.contains_tick(witness) || self.local.iter().any(|c| !(8..=c.bits).contains(&level))
        {
            return Err(GeometryError3::InvalidTopology(
                "unsupported local event level or witness",
            ));
        }
        let width = self.width();
        let mut knots = Vec::new();
        for (begin, end, local) in self.spans() {
            knots.extend((begin..=end).step_by((width >> level) as usize));
            let lo = left.max(begin);
            let hi = right.min(end);
            if lo <= hi {
                // Round only the two outer guards. Include every admissible local tick
                // between them, even when contact straddles a macro boundary.
                let stride = width >> local.bits;
                let first = lo - lo % stride;
                let last = hi.next_multiple_of(stride);
                knots.extend((first..=last).step_by(stride as usize));
            }
        }
        knots.sort_unstable();
        knots.dedup();
        Ok(knots)
    }
}
