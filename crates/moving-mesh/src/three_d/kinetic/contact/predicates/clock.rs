//! Physical timestep placement inside a certified positive face component (CL6).
mod face_presence;
mod partition;
pub use partition::MacroPartition3;
#[cfg(test)]
mod tests;
use super::{KineticPredicate3, TransientTriangle3};
use crate::three_d::{
    GeometryError3,
    exact::D,
    kinetic::{
        CircuitRoots3, DyadicRoot3, Result,
        polynomial::{Polynomial, sign_at_root},
    },
};
use std::cmp::Ordering;

/// How to place physical stages on a branch with a certified positive face.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
#[repr(u8)]
pub enum FaceSampling3 {
    Uniform = 0,
    Witness = 1,
    ContactRefined = 2,
}

impl std::str::FromStr for FaceSampling3 {
    type Err = GeometryError3;

    fn from_str(s: &str) -> Result<Self> {
        match s {
            "uniform" => Ok(Self::Uniform),
            "witness" => Ok(Self::Witness),
            "contact-refined" => Ok(Self::ContactRefined),
            _ => Err(GeometryError3::InvalidTopology(
                "unknown face sampling mode",
            )),
        }
    }
}

/// The tick represents the exact product H * tick / 2^fraction_bits.
/// The two binary64 arguments have separate single-rounding contracts.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct StageTime3 {
    pub tick: u32,
    pub fraction_bits: u8,
    pub elapsed_arg: f64,
    pub time_arg: f64,
}

/// The predictor advances by step_arg. Each endpoint contributes half this
/// duration to the corrector's trapezoidal physical exchange.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct HeunInterval3 {
    pub begin: StageTime3,
    pub end: StageTime3,
    pub step_arg: f64,
    pub endpoint_weight: f64,
}

/// Base levels of the opt-in coarse schedule. The registered refinement
/// triplet starts at level 8 and does not use them.
const COARSE_LEVELS: std::ops::RangeInclusive<u8> = 3..=7;
/// Uniform nodes alone need no room for guards around an event.
const UNIFORM_LEVELS: std::ops::RangeInclusive<u8> = 1..=7;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct DyadicClock3 {
    start: f64,
    duration: f64,
    bits: u8,
}

impl DyadicClock3 {
    /// Cap a macro interval at the requested terminal time. Split the final
    /// pair when a full-sized step would leave a tail shorter than this clock
    /// can resolve at all three refinement levels.
    pub fn capped(start: f64, maximum: f64, end: f64, time_unit: f64) -> Result<Self> {
        if !maximum.is_finite() || maximum <= 0. || !end.is_finite() || end <= start {
            return Err(GeometryError3::InvalidTopology(
                "invalid capped event clock",
            ));
        }
        let remaining = end - start;
        let limited = maximum.min(remaining);
        let stop = start + limited;
        let half = 0.5 * remaining;
        let duration = if limited > half
            && (stop > end || (stop < end && Self::new(stop, end - stop, time_unit).is_err()))
        {
            half
        } else {
            limited
        };
        Self::new(start, duration, time_unit)
    }

    /// Use the finest clock whose exact quantum is at least
    /// max(H/2^20, 128 ε max(|t0|, H, T_unit)). Levels 8, 9 and 10 are required.
    pub fn new(start: f64, duration: f64, time_unit: f64) -> Result<Self> {
        if !start.is_finite()
            || !duration.is_finite()
            || duration <= 0.
            || !time_unit.is_finite()
            || time_unit <= 0.
            || !(start + duration).is_finite()
        {
            return Err(GeometryError3::InvalidTopology(
                "invalid physical event clock",
            ));
        }
        let h = D::from_f64(duration);
        let min_clock =
            D::from_f64(start.abs().max(duration).max(time_unit)).mul(&D::dyadic(1, 45))?;
        for bits in (10..=20).rev() {
            if h.mul(&D::dyadic(1, bits))?.cmp(&min_clock)? != Ordering::Less {
                let clock = Self {
                    start,
                    duration,
                    bits,
                };
                clock.interval(0, 1)?;
                return Ok(clock);
            }
        }
        Err(GeometryError3::Unrepresentable(
            "initial physical event levels 8/9/10",
        ))
    }

    pub fn fraction_bits(&self) -> u8 {
        self.bits
    }

    pub fn ticks(&self) -> u32 {
        1 << self.bits
    }

    pub fn stage(&self, tick: u32) -> Result<StageTime3> {
        if tick > self.ticks() {
            return Err(GeometryError3::InvalidTopology(
                "physical event tick outside macrostep",
            ));
        }
        let fraction = f64::from(tick) / f64::from(self.ticks());
        // The fused operation here is for the absolute clock only: RN(t0+H*s).
        // The cloud separately multiplies its speed by elapsed_arg before adding.
        Ok(StageTime3 {
            tick,
            fraction_bits: self.bits,
            elapsed_arg: self.duration * fraction,
            time_arg: self.duration.mul_add(fraction, self.start),
        })
    }

    pub fn interval(&self, begin: u32, end: u32) -> Result<HeunInterval3> {
        if begin >= end {
            return Err(GeometryError3::InvalidTopology(
                "nonpositive event interval",
            ));
        }
        let step = self.stage(end - begin)?.elapsed_arg;
        let begin = self.stage(begin)?;
        let end = self.stage(end)?;
        let weight = 0.5 * step;
        if begin.time_arg >= end.time_arg || weight <= 0. || !weight.is_finite() {
            return Err(GeometryError3::Unrepresentable(
                "positive Heun time or weight",
            ));
        }
        Ok(HeunInterval3 {
            begin,
            end,
            step_arg: step,
            endpoint_weight: weight,
        })
    }

    /// Enclose the signed difference between the actual Heun step and the
    /// exact physical duration H * (end - begin) / 2^bits.
    pub fn step_roundoff(&self, begin: u32, end: u32) -> Result<[f64; 2]> {
        let step = self.interval(begin, end)?.step_arg;
        let ticks = end - begin;
        let fraction = f64::from(ticks) / f64::from(self.ticks());
        let residual = (-self.duration).mul_add(fraction, step);
        let expected = D::from_f64(self.duration).mul(&D::dyadic(u64::from(ticks), self.bits))?;
        let exact = D::from_f64(step).sub(&expected)?;
        // The fused residual has one rounding. A residual below the normal
        // range can need two adjacent words, even when the rounded value is zero.
        let above = |x: f64| {
            if x == 0. {
                f64::from_bits(1)
            } else if x < 0. {
                f64::from_bits(x.to_bits() - 1)
            } else {
                f64::from_bits(x.to_bits() + 1)
            }
        };
        Ok(match exact.cmp(&D::from_f64(residual))? {
            Ordering::Less => [-above(-residual), residual],
            Ordering::Equal => [residual; 2],
            Ordering::Greater => [residual, above(residual)],
        })
    }

    /// Uniform nodes and compulsory interior stages on one common grid.
    /// Supplement the uniform grid using the certified outer bounds of one
    /// face component. The component's original witness is always retained.
    pub(crate) fn component_knots(
        &self,
        level: u8,
        bounds: [[u64; 2]; 2],
        root_bits: u8,
        witness: u32,
    ) -> Result<Vec<u32>> {
        if !(8..=self.bits).contains(&level) {
            return Err(GeometryError3::InvalidTopology(
                "invalid contact refinement level",
            ));
        }
        let (left, right) = component_guards(self.ticks(), bounds, root_bits, witness)?;
        if left == 0 && right == self.ticks() {
            return Ok(vec![witness]);
        }
        Ok(refine_guarded_interval(*self, level, witness, left, right))
    }

    /// Opt-in guards for a uniform grid below the registered level 8. Birth,
    /// death and the compulsory witness are kept on the same quantum. A
    /// component shorter than a few base strides is split into at least
    /// 2^(base - 1) parts, unless the clock quantum is reached first. A longer
    /// one takes the base stride, so its interior adds no fine nodes.
    pub(crate) fn coarse_component_knots(
        &self,
        base: u8,
        bounds: [[u64; 2]; 2],
        root_bits: u8,
        witness: u32,
    ) -> Result<Vec<u32>> {
        if !COARSE_LEVELS.contains(&base) {
            return Err(GeometryError3::InvalidTopology("invalid coarse base level"));
        }
        let (left, right) = component_guards(self.ticks(), bounds, root_bits, witness)?;
        if left == 0 && right == self.ticks() {
            return Ok(vec![witness]);
        }
        let parts = 1u32 << (base - 1);
        let limit = ((right - left) / parts).clamp(1, self.ticks() >> base);
        Ok(guarded_knots(
            self.ticks(),
            1 << limit.ilog2(),
            witness,
            left,
            right,
        ))
    }

    /// Uniform nodes below level 8 with every supplied event node retained.
    pub fn coarse_branch(&self, base: u8, witnesses: &[u32]) -> Result<Vec<u32>> {
        let allowed = if witnesses.is_empty() {
            UNIFORM_LEVELS
        } else {
            COARSE_LEVELS
        };
        if !allowed.contains(&base) {
            return Err(GeometryError3::InvalidTopology("invalid coarse base level"));
        }
        self.uniform_with(base, witnesses)
    }

    pub fn branch(&self, level: u8, witnesses: &[u32]) -> Result<Vec<u32>> {
        if !(8..=self.bits).contains(&level) {
            return Err(GeometryError3::InvalidTopology(
                "invalid physical branch level or witness",
            ));
        }
        self.uniform_with(level, witnesses)
    }

    fn uniform_with(&self, level: u8, witnesses: &[u32]) -> Result<Vec<u32>> {
        if witnesses.iter().any(|&k| k == 0 || k >= self.ticks()) {
            return Err(GeometryError3::InvalidTopology(
                "invalid physical branch level or witness",
            ));
        }
        let shift = self.bits - level;
        let mut knots: Vec<_> = (0..=1u32 << level).map(|k| k << shift).collect();
        knots.extend_from_slice(witnesses);
        knots.sort_unstable();
        knots.dedup();
        Ok(knots)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum MissedStage3 {
    /// This coordinate is between two valid ticks of its own macrostep.
    OutsideLocalGrid,
    /// The rounded absolute or elapsed clock placed this sample outside.
    TimeOutsideComponent,
    /// The all-halfspace test on the materialized cloud found no positive face.
    CloudFaceAbsent,
}

/// A clock selection records each rejected candidate and can explicitly lack
/// an interior stage. A positive choice still requires its actual backend
/// face, state and weighted rate in an accepted physical update.
pub struct FaceClockSelection3<T> {
    pub chosen: Option<(StageTime3, T)>,
    pub rejected: Vec<(StageTime3, MissedStage3)>,
}

struct Window<'a> {
    polynomial: &'a Polynomial,
    roots: [DyadicRoot3; 2],
    bits: u8,
    inner_sign: i8,
}

impl<'a> Window<'a> {
    fn new(p: &'a KineticPredicate3, bits: u8, sign: i8) -> Result<Self> {
        let invalid =
            || GeometryError3::InvalidTopology("clock requires one certified positive interval");
        let CircuitRoots3::Isolated {
            roots,
            start_sign,
            end_sign,
            ..
        } = p.roots(bits)?
        else {
            return Err(invalid());
        };
        let [a, b] = <[DyadicRoot3; 2]>::try_from(roots).map_err(|_| invalid())?;
        if a.multiplicity != 1
            || b.multiplicity != 1
            || a.upper >= b.lower
            || start_sign != -sign
            || end_sign != -sign
            || sign == 0
        {
            return Err(invalid());
        }
        Ok(Self {
            polynomial: &p.0,
            roots: [a, b],
            bits,
            inner_sign: sign,
        })
    }

    // Compare the sum of the two algebraic roots with q. This orders pairs
    // of grid points by distance from their exact midpoint, including a tie.
    fn sum_cmp(&self, q: &D) -> Result<Ordering> {
        let [a, b] = self.roots;
        let exact = a.lower == a.upper && b.lower == b.upper;
        let edge = |v| D::dyadic(v, self.bits);
        let lo = edge(a.lower + b.lower).cmp(q)?;
        if lo != Ordering::Less {
            return Ok(if lo == Ordering::Equal && !exact {
                Ordering::Greater
            } else {
                lo
            });
        }
        let hi = edge(a.upper + b.upper).cmp(q)?;
        if hi != Ordering::Greater {
            return Ok(if hi == Ordering::Equal && !exact {
                Ordering::Less
            } else {
                hi
            });
        }
        if let [_, linear, square] = self.polynomial.coefficients() {
            // Vieta's formula, with the sign of the quadratic coefficient.
            return Ok((linear.neg().sub(&square.mul(q)?)?.sign() * square.sign()).cmp(&0));
        }
        let reflected_arg = Polynomial::new(vec![q.clone(), D::one().neg()]);
        let relative_to = |v| -> Result<i8> {
            let probe = reflected_arg.add(&Polynomial::new(vec![edge(v).neg()]))?;
            sign_at_root(&probe, self.polynomial, 0, self.bits)
        };
        let lower = relative_to(b.lower)?;
        if b.lower == b.upper {
            return Ok(0.cmp(&lower));
        }
        if lower <= 0 {
            return Ok(Ordering::Greater);
        }
        if relative_to(b.upper)? >= 0 {
            return Ok(Ordering::Less);
        }
        // q-a lies strictly inside the isolator for b. Its only possible
        // zero there is b itself; gcd gives true equality at a shared root.
        let mut reflected = Polynomial::zero();
        for c in self.polynomial.coefficients().iter().rev() {
            reflected = reflected
                .mul(&reflected_arg)?
                .add(&Polynomial::new(vec![c.clone()]))?;
        }
        Ok((sign_at_root(&reflected, self.polynomial, 0, self.bits)? * self.inner_sign).cmp(&0))
    }

    fn contains_elapsed(&self, n: &D, h: &D) -> Result<bool> {
        if n.sign() < 0 || n.cmp(h)? == Ordering::Greater {
            return Ok(false);
        }
        let [a, b] = self.roots;
        let limit = |tag| h.mul(&D::dyadic(tag, self.bits));
        if n.cmp(&limit(a.upper)?)? == Ordering::Greater
            && n.cmp(&limit(b.lower)?)? == Ordering::Less
        {
            return Ok(true);
        }
        if n.cmp(&limit(a.lower)?)? != Ordering::Greater
            || n.cmp(&limit(b.upper)?)? != Ordering::Less
        {
            return Ok(false);
        }
        // Evaluate H^degree P(n/H) without rounding n/H.
        let mut rev = self.polynomial.coefficients().iter().rev();
        let mut value = rev
            .next()
            .ok_or(GeometryError3::SingularIntersection)?
            .clone();
        let mut power = D::one();
        for c in rev {
            power = power.mul(h)?;
            value = value.mul(n)?.add(&c.mul(&power)?)?;
        }
        Ok(value.sign() == self.inner_sign)
    }

    fn select<T>(
        &self,
        clock: DyadicClock3,
        cloud: impl FnMut(StageTime3) -> Result<Option<T>>,
    ) -> Result<FaceClockSelection3<T>> {
        self.select_where(clock, |_| true, cloud)
    }

    fn select_where<T>(
        &self,
        clock: DyadicClock3,
        allowed: impl Fn(u32) -> bool,
        mut cloud: impl FnMut(StageTime3) -> Result<Option<T>>,
    ) -> Result<FaceClockSelection3<T>> {
        let [a, b] = self.roots;
        let stride = 1u64 << (self.bits - clock.bits);
        let first = (a.lower / stride + 1) as u32;
        let last = (b.upper.div_ceil(stride) - 1) as u32;
        let start = D::from_f64(clock.start);
        let duration = D::from_f64(clock.duration);
        nearest_stage(
            clock,
            first,
            last,
            |q| self.sum_cmp(q),
            |t| {
                if !allowed(t.tick) {
                    return Ok(Err(MissedStage3::OutsideLocalGrid));
                }
                let elapsed = D::from_f64(t.elapsed_arg);
                let absolute = D::from_f64(t.time_arg).sub(&start)?;
                if !self.contains_elapsed(&elapsed, &duration)?
                    || !self.contains_elapsed(&absolute, &duration)?
                {
                    return Ok(Err(MissedStage3::TimeOutsideComponent));
                }
                Ok(cloud(t)?.ok_or(MissedStage3::CloudFaceAbsent))
            },
        )
    }
}

/// Search by exact distance to the component midpoint, breaking ties
/// toward the smaller clock word. The caller tests its own time and cloud.
fn nearest_stage<T>(
    clock: DyadicClock3,
    first: u32,
    last: u32,
    sum_cmp: impl Fn(&D) -> Result<Ordering>,
    mut inspect: impl FnMut(StageTime3) -> Result<std::result::Result<T, MissedStage3>>,
) -> Result<FaceClockSelection3<T>> {
    let mut report = FaceClockSelection3 {
        chosen: None,
        rejected: Vec::new(),
    };
    if first > last {
        return Ok(report);
    }
    let mut lo = first;
    let mut hi = last + 1;
    while lo < hi {
        let mid = lo + (hi - lo) / 2;
        if sum_cmp(&D::dyadic(u64::from(2 * mid), clock.bits))? == Ordering::Less {
            hi = mid;
        } else {
            lo = mid + 1;
        }
    }
    let (mut left, mut right) = (
        lo.checked_sub(1).filter(|&k| k >= first),
        (lo <= last).then_some(lo),
    );
    while left.is_some() || right.is_some() {
        let take_left = match (left, right) {
            (Some(l), Some(r)) => {
                sum_cmp(&D::dyadic(u64::from(l + r), clock.bits))? != Ordering::Greater
            }
            (Some(_), None) => true,
            _ => false,
        };
        let tick = if take_left {
            let k = left.unwrap();
            left = k.checked_sub(1).filter(|&v| v >= first);
            k
        } else {
            let k = right.unwrap();
            right = (k < last).then_some(k + 1);
            k
        };
        let t = clock.stage(tick)?;
        match inspect(t)? {
            Ok(evidence) => {
                report.chosen = Some((t, evidence));
                break;
            }
            Err(reason) => report.rejected.push((t, reason)),
        }
    }
    Ok(report)
}

impl TransientTriangle3<'_> {
    /// Extra knots for the physical integrator. The witness comes from
    /// choose_clock_stage on this same trajectory and clock.
    pub fn compulsory_ticks(
        &self,
        clock: DyadicClock3,
        level: u8,
        witness: u32,
        sampling: FaceSampling3,
    ) -> Result<Vec<u32>> {
        if self.vertices[0].planes.duration.to_bits() != clock.duration.to_bits() {
            return Err(GeometryError3::EpochMismatch);
        }
        if !(8..=clock.bits).contains(&level)
            || witness == 0
            || witness >= clock.ticks()
            || self
                .contact_polynomial
                .sign_at_dyadic(u64::from(witness), clock.bits)?
                != self.determinant_sign
        {
            return Err(GeometryError3::InvalidTopology(
                "invalid contact witness or level",
            ));
        }
        match sampling {
            FaceSampling3::Uniform => Ok(Vec::new()),
            FaceSampling3::Witness => Ok(vec![witness]),
            FaceSampling3::ContactRefined => {
                contact_ticks(clock, level, self.roots, self.fraction_bits, witness)
            }
        }
    }

    /// Choose a target-interior tick using only the path certificate and an
    /// exact positive-face test on its materialized cloud. A failed predicate
    /// returns its error. Fluid states and backend success never order ticks.
    pub fn choose_clock_stage<T>(
        &self,
        clock: DyadicClock3,
        cloud: impl FnMut(StageTime3) -> Result<Option<T>>,
    ) -> Result<FaceClockSelection3<T>> {
        if self.vertices[0].planes.duration.to_bits() != clock.duration.to_bits() {
            return Err(GeometryError3::EpochMismatch);
        }
        Window::new(
            &self.contact_polynomial,
            self.fraction_bits.max(clock.bits),
            self.determinant_sign,
        )?
        .select(clock, cloud)
    }
}

fn contact_ticks(
    clock: DyadicClock3,
    level: u8,
    [birth, death]: [DyadicRoot3; 2],
    root_bits: u8,
    witness: u32,
) -> Result<Vec<u32>> {
    if !(8..=clock.bits).contains(&level) {
        return Err(GeometryError3::InvalidTopology("invalid contact window"));
    }
    let (left, right) = contact_guards(clock.ticks(), [birth, death], root_bits, witness)?;
    Ok(refine_guarded_interval(clock, level, witness, left, right))
}

fn refine_guarded_interval(
    clock: DyadicClock3,
    level: u8,
    witness: u32,
    left: u32,
    right: u32,
) -> Vec<u32> {
    let grid = clock.ticks();
    // Anchor the fine grid at macro time zero. The event guards, witness
    // and earlier knots then survive level doubling, including saturation.
    let intervals = 32u32 << (level - 8);
    let stride_limit = ((right - left) / intervals).clamp(1, grid >> level);
    guarded_knots(grid, 1 << stride_limit.ilog2(), witness, left, right)
}

fn guarded_knots(grid: u32, stride: u32, witness: u32, left: u32, right: u32) -> Vec<u32> {
    let mut knots = vec![left, witness, right];
    knots.extend((left.next_multiple_of(stride)..right).step_by(stride as usize));
    knots.retain(|&k| k != 0 && k != grid);
    knots.sort_unstable();
    knots.dedup();
    knots
}

fn contact_guards(
    grid: u32,
    [birth, death]: [DyadicRoot3; 2],
    root_bits: u8,
    witness: u32,
) -> Result<(u32, u32)> {
    if birth.multiplicity != 1 || death.multiplicity != 1 {
        return Err(GeometryError3::InvalidTopology("invalid contact window"));
    }
    component_guards(
        grid,
        [[birth.lower, birth.upper], [death.lower, death.upper]],
        root_bits,
        witness,
    )
}

fn component_guards(
    grid: u32,
    [[a, b], [c, d]]: [[u64; 2]; 2],
    root_bits: u8,
    witness: u32,
) -> Result<(u32, u32)> {
    if !(1..=60).contains(&root_bits) || a > b || b >= c || c > d || d > 1u64 << root_bits {
        return Err(GeometryError3::InvalidTopology("invalid contact window"));
    }
    let denominator = 1u128 << root_bits;
    let left = (u128::from(a) * u128::from(grid) / denominator) as u32;
    let right = (u128::from(d) * u128::from(grid)).div_ceil(denominator) as u32;
    if witness <= left || witness >= right {
        return Err(GeometryError3::Unrepresentable(
            "no interior contact witness",
        ));
    }
    Ok((left, right))
}
