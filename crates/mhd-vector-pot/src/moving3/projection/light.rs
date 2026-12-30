//! The normal product in single precision.
//!
//! The matrix has about 220 entries per cell and does not fit into a cache, so
//! memory limits the product. An entry takes 14 bytes here in place of 28,
//! and messages between processes are half as long. The solve uses this
//! product for its directions only. It measures the residual with the
//! complete product after every fall by [`FALL`] and at the end, and
//! continues from there.
//!
//! Blocks, columns and the order of all sums are those of the complete
//! product, so the values do not depend on processes or threads.
use super::one_pass::{Block, Private};
use super::*;

/// Fall of the residual after which it is measured again. Rounding of the
/// weights perturbs the residual by about 1e-5 of its last measured value.
pub(super) const FALL: f64 = 1e-4;

/// Three components and an unused lane.
pub(super) type Single = [f32; 4];

/// A vector of one cell in a message, and in the private values of a block.
pub(super) trait Triple: Copy + Default + Send + Sync {
    /// Message words for `count` vectors.
    fn words(count: usize) -> usize;
    fn write(values: impl ExactSizeIterator<Item = Self>) -> Vec<f64>;
    fn read(message: &[f64], at: usize) -> Self;
    fn wide(self) -> Vec3;
}

impl Triple for Vec3 {
    fn words(count: usize) -> usize {
        3 * count
    }
    fn write(values: impl ExactSizeIterator<Item = Self>) -> Vec<f64> {
        let mut message = Vec::with_capacity(Self::words(values.len()));
        for value in values {
            message.extend(value);
        }
        message
    }
    fn read(message: &[f64], at: usize) -> Self {
        std::array::from_fn(|c| message[3 * at + c])
    }
    fn wide(self) -> Vec3 {
        self
    }
}

impl Triple for Single {
    fn words(count: usize) -> usize {
        (3 * count).div_ceil(2)
    }
    /// Two numbers share a word.
    fn write(values: impl ExactSizeIterator<Item = Self>) -> Vec<f64> {
        let mut message = Vec::with_capacity(Self::words(values.len()));
        let mut first = None;
        for v in values.flat_map(|[x, y, z, _]| [x, y, z]) {
            let bits = u64::from(v.to_bits());
            match first.take() {
                None => first = Some(bits),
                Some(high) => message.push(f64::from_bits(high << 32 | bits)),
            }
        }
        message.extend(first.map(|high| f64::from_bits(high << 32)));
        message
    }
    fn read(message: &[f64], at: usize) -> Self {
        let value = |k: usize| {
            let word = message[k / 2].to_bits();
            f32::from_bits((word >> (32 * (1 - k % 2))) as u32)
        };
        [value(3 * at), value(3 * at + 1), value(3 * at + 2), 0.]
    }
    fn wide(self) -> Vec3 {
        [self[0].into(), self[1].into(), self[2].into()]
    }
}

/// The nearest power of two below a positive number.
fn power_below(value: f64) -> f64 {
    f64::from_bits(value.to_bits() & (0x7ff << 52))
}

/// Positions in the columns of a block. Few blocks need the long form.
enum Slots {
    Short(Vec<u16>),
    Long(Vec<u32>),
}

/// Entries of one block. Each weight is multiplied by the root of the volume
/// of its row, so the volumes do not enter the product.
pub(super) struct Light {
    slots: Slots,
    weights: Vec<[f32; 3]>,
}

impl Light {
    /// Scale that brings all weights below one, from the diagonal of the
    /// complete matrix. It is a power of two.
    pub(super) fn unit(screen: &ScreenedCurl) -> Option<f64> {
        let peak = screen
            .diagonal
            .iter()
            .flatten()
            .fold(0_f64, |a, &b| a.max(b));
        let unit = 0.5 * power_below(peak.sqrt().recip());
        (unit.is_normal() && (unit * unit).is_normal()).then_some(unit)
    }

    pub(super) fn new(block: &Block, volumes: &[f64], unit: f64) -> Self {
        let slots = block.slots();
        let short: Option<_> = slots.iter().map(|&s| u16::try_from(s).ok()).collect();
        let mut weights = Vec::with_capacity(slots.len());
        for (i, row) in block.weights() {
            let scale = unit * volumes[i].sqrt();
            weights.extend(row.iter().map(|g| g.map(|g| (scale * g) as f32)));
        }
        Self {
            slots: short.map_or_else(|| Slots::Long(slots.to_vec()), Slots::Short),
            weights,
        }
    }

    pub(super) fn entry(&self, i: usize) -> (usize, Single) {
        let slot = match &self.slots {
            Slots::Short(s) => usize::from(s[i]),
            Slots::Long(s) => s[i] as usize,
        };
        (slot, padded(self.weights[i]))
    }

    /// The part of the scaled Cᵀ V C x from these rows.
    pub(super) fn apply(&self, block: &Block, x: &[Single], private: &mut Private<Single>) {
        let (input, sums) = private.start(block, x);
        match &self.slots {
            Slots::Short(slots) => self.pass(block, slots, usize::from, input, sums),
            Slots::Long(slots) => self.pass(block, slots, |s| s as usize, input, sums),
        }
    }

    fn pass<S: Copy>(
        &self,
        block: &Block,
        slots: &[S],
        place: impl Fn(S) -> usize,
        input: &[Single],
        sums: &mut [Single],
    ) {
        let mut begin = 0;
        for &end in block.ends() {
            let end = end as usize;
            let slots = &slots[begin..end];
            let weights = &self.weights[begin..end];
            begin = end;
            let mut curl = [0.; 4];
            for (&slot, &g) in slots.iter().zip(weights) {
                curl = plus(curl, turn(padded(g), input[place(slot)]));
            }
            for (&slot, &g) in slots.iter().zip(weights) {
                let sum = &mut sums[place(slot)];
                *sum = plus(*sum, turn(curl, padded(g)));
            }
        }
    }
}

/// Scale for a vector of about this length, and back.
pub(super) fn scales(size: f64, unit: f64) -> Option<(f64, f64)> {
    let scale = power_below(size.recip());
    let back = (scale * unit * unit).recip();
    (scale.is_normal() && back.is_normal()).then_some((scale, back))
}

pub(super) fn narrow(v: Vec3, scale: f64) -> Single {
    let [x, y, z] = v.map(|v| (scale * v) as f32);
    [x, y, z, 0.]
}

#[inline(always)]
fn padded([x, y, z]: [f32; 3]) -> Single {
    [x, y, z, 0.]
}
#[inline(always)]
pub(super) fn plus(a: Single, b: Single) -> Single {
    std::array::from_fn(|k| a[k] + b[k])
}
/// The cross product. The compiler keeps the four lanes in one register.
#[inline(always)]
pub(super) fn turn(a: Single, b: Single) -> Single {
    let next = |v: Single| [v[1], v[2], v[0], v[3]];
    let last = |v: Single| [v[2], v[0], v[1], v[3]];
    let (a1, a2, b1, b2) = (next(a), last(a), next(b), last(b));
    std::array::from_fn(|k| a1[k] * b2[k] - a2[k] * b1[k])
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn messages_keep_the_bits() {
        let value = |k: usize| ((k * k) as f64 + 0.3).sin() * 10_f64.powi(k as i32 - 3);
        for count in 0..6 {
            let wide: Vec<Vec3> = (0..count)
                .map(|i| std::array::from_fn(|c| value(3 * i + c)))
                .collect();
            let single: Vec<_> = wide.iter().map(|&v| narrow(v, 0.25)).collect();
            let messages = (
                Triple::write(wide.iter().copied()),
                Triple::write(single.iter().copied()),
            );
            assert_eq!(messages.0.len(), Vec3::words(count));
            assert_eq!(messages.1.len(), Single::words(count));
            for i in 0..count {
                assert_eq!(<Vec3 as Triple>::read(&messages.0, i), wide[i]);
                assert_eq!(<Single as Triple>::read(&messages.1, i), single[i]);
            }
        }
    }

    #[test]
    fn scales_are_exact() {
        for size in [1e-200, 3e-9, 0.7, 1., 5e100] {
            let (scale, back) = scales(size, 0.125).unwrap();
            assert!(size * scale <= 1. && size * scale > 0.24, "{size}");
            assert_eq!(scale * back * 0.125 * 0.125, 1.);
            assert_eq!(scale.to_bits() << 12, 0);
        }
        assert!(scales(0., 1.).is_none() && scales(f64::NAN, 1.).is_none());
        assert!(scales(f64::INFINITY, 1.).is_none() && scales(1e300, 1e-10).is_none());
    }

    #[test]
    fn turning_is_the_cross_product() {
        let (a, b) = ([1., -2., 0.5], [3., 0.25, -4.]);
        let expected = cross(a, b);
        assert_eq!(turn(narrow(a, 1.), narrow(b, 1.)).wide(), expected);
    }
}
