//! Place compulsory stages using two independently isolated component endpoints.
use super::{DyadicClock3, FaceClockSelection3, MissedStage3, StageTime3, nearest_stage};
use crate::three_d::{
    GeometryError3,
    exact::D,
    kinetic::{
        Result,
        contact::{
            OwnerConstraint3,
            topology::{FaceTopologyEvent3, OwnerFaceTopology3, TopologyRootMember3},
        },
        polynomial::{Polynomial, sign_at_root},
    },
};
use std::cmp::Ordering;

struct RootTime<'a> {
    event: &'a FaceTopologyEvent3,
    bits: u8,
}

impl RootTime<'_> {
    fn exact(&self) -> bool {
        self.event.bounds[0] == self.event.bounds[1]
    }

    fn dyadic(&self, tag: u64) -> D {
        D::dyadic(tag, self.bits)
    }

    fn authority(&self) -> Result<&TopologyRootMember3> {
        self.event
            .members
            .first()
            .ok_or(GeometryError3::InvalidTopology(
                "algebraic component endpoint lacks a root predicate",
            ))
    }

    fn sign_of(&self, query: &Polynomial) -> Result<i8> {
        let member = self.authority()?;
        sign_at_root(query, &member.predicate.0, member.root_index, self.bits)
    }

    /// Compare scale × root with a dyadic value without dividing by scale.
    fn compare(&self, value: &D, scale: &D) -> Result<Ordering> {
        let [lo, hi] = self.event.bounds;
        let lower = scale.mul(&self.dyadic(lo))?.cmp(value)?;
        if self.exact() {
            return Ok(lower);
        }
        if lower != Ordering::Less {
            return Ok(Ordering::Greater);
        }
        if scale.mul(&self.dyadic(hi))?.cmp(value)? != Ordering::Greater {
            return Ok(Ordering::Less);
        }
        let query = Polynomial::new(vec![value.neg(), scale.clone()]);
        Ok(self.sign_of(&query)?.cmp(&0))
    }
}

/// Compare the sum of two algebraic times with a dyadic. Refine only when
/// the two isolators do not already settle the ordering.
fn component_sum_cmp(a: &RootTime<'_>, b: &RootTime<'_>, value: &D) -> Result<Ordering> {
    let one = D::one();
    if a.exact() {
        return b.compare(&value.sub(&a.dyadic(a.event.bounds[0]))?, &one);
    }
    if b.exact() {
        return a.compare(&value.sub(&b.dyadic(b.event.bounds[0]))?, &one);
    }
    let [lo, hi] = b.event.bounds;
    // Compare the reflected argument value - a with a dyadic.
    let reflected_cmp = |q: &D| -> Result<_> { Ok(a.compare(&value.sub(q)?, &one)?.reverse()) };
    if reflected_cmp(&b.dyadic(lo))? != Ordering::Greater {
        return Ok(Ordering::Greater);
    }
    if reflected_cmp(&b.dyadic(hi))? != Ordering::Less {
        return Ok(Ordering::Less);
    }

    // Only the chosen root of b's polynomial lies in this open bracket.
    // Equality of the sum is a common-root question after reflection.
    let reflected = Polynomial::new(vec![value.clone(), one.neg()]);
    let mut query = Polynomial::zero();
    for c in b.authority()?.predicate.0.coefficients().iter().rev() {
        query = query
            .mul(&reflected)?
            .add(&Polynomial::new(vec![c.clone()]))?;
    }
    if a.sign_of(&query)? == 0 {
        return Ok(Ordering::Equal);
    }

    let mut lower = lo;
    for bits in b.bits + 1..=60 {
        let mid = 2 * lower + 1;
        let point = D::dyadic(mid, bits);
        let right = b.compare(&point, &one)?;
        let left = reflected_cmp(&point)?;
        if right != left || right == Ordering::Equal {
            return Ok(right.cmp(&left));
        }
        lower = if right == Ordering::Greater {
            mid
        } else {
            2 * lower
        };
    }
    Err(GeometryError3::ResourceLimit(
        "unresolved component midpoint comparison",
    ))
}

impl OwnerFaceTopology3 {
    /// Select a strict-interior stage for one certified positive component.
    /// The callback tests positive face area in the actual rounded cloud.
    /// A later coupled step must also witness its face and weighted rate.
    pub fn choose_component_stage<T>(
        &self,
        key: OwnerConstraint3,
        occurrence: usize,
        clock: DyadicClock3,
        mut in_cloud: impl FnMut(StageTime3) -> Result<Option<T>>,
    ) -> Result<FaceClockSelection3<T>> {
        if self.duration.to_bits() != clock.duration.to_bits() {
            return Err(GeometryError3::EpochMismatch);
        }
        let component = self
            .components
            .get(&key)
            .and_then(|items| items.get(occurrence))
            .ok_or(GeometryError3::InvalidTopology(
                "unknown positive face component",
            ))?;
        let bits = self.fraction_bits;
        let a = RootTime {
            event: &self.events[component.start],
            bits,
        };
        let b = RootTime {
            event: &self.events[component.end],
            bits,
        };
        let [a_lo, a_hi] = a.event.bounds;
        let [b_lo, b_hi] = b.event.bounds;
        let width_lower =
            b_lo.checked_sub(a_hi)
                .filter(|&w| w > 0)
                .ok_or(GeometryError3::ResourceLimit(
                    "unresolved positive face width",
                ))?;
        let bracket_width = u128::from((a_hi - a_lo).max(b_hi - b_lo));
        if bracket_width * 10_000_000_000 > 1u128 << bits
            || bracket_width * 100_000_000 > u128::from(width_lower)
        {
            return Err(GeometryError3::ResourceLimit(
                "positive face root width exceeds E5",
            ));
        }

        let common_bits = bits.max(clock.bits);
        let root_stride = 1u64 << (common_bits - bits);
        let clock_stride = 1u64 << (common_bits - clock.bits);
        let first = (a_lo * root_stride / clock_stride + 1) as u32;
        let last = ((b_hi * root_stride).div_ceil(clock_stride) - 1) as u32;
        let start = D::from_f64(clock.start);
        let h = D::from_f64(clock.duration);
        nearest_stage(
            clock,
            first,
            last,
            |q| component_sum_cmp(&a, &b, q),
            |time| {
                let ideal = h.mul(&D::dyadic(u64::from(time.tick), clock.bits))?;
                let elapsed = D::from_f64(time.elapsed_arg);
                let absolute = D::from_f64(time.time_arg).sub(&start)?;
                for position in [&ideal, &elapsed, &absolute] {
                    if a.compare(position, &h)? != Ordering::Less
                        || b.compare(position, &h)? != Ordering::Greater
                    {
                        return Ok(Err(MissedStage3::TimeOutsideComponent));
                    }
                }
                Ok(in_cloud(time)?.ok_or(MissedStage3::CloudFaceAbsent))
            },
        )
    }
}
