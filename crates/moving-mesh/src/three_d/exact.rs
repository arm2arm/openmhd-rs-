//! Independently written bounded signed dyadic arithmetic for predicates.
//! A value is sign * little-endian integer * 2^exponent. No float predicate
//! tolerance, epsilon snapping, random perturbation or third-party code.
use super::GeometryError3;
use std::cmp::Ordering;
pub(super) mod bounds;
mod limbs;
use limbs::Limbs;

const MAX_WORDS: usize = 1024;
type Result<T> = std::result::Result<T, GeometryError3>;

#[derive(Clone, Debug)]
pub(crate) struct D {
    sign: i8,
    words: Limbs,
    exponent: i32,
}

impl D {
    pub fn zero() -> Self {
        Self {
            sign: 0,
            words: Limbs::new(),
            exponent: 0,
        }
    }
    pub fn one() -> Self {
        Self::from_f64(1.0)
    }

    /// Exact unsigned numerator divided by a power of two, including tags
    /// and image indices too large to pass through binary64 unchanged.
    pub fn dyadic(numerator: u64, fraction_bits: u8) -> Self {
        let mut value = Self {
            sign: 1,
            words: Limbs::from_slice(&[numerator as u32, (numerator >> 32) as u32]),
            exponent: -i32::from(fraction_bits),
        };
        value.normalize();
        value
    }

    /// Caller validates finite input first; no arithmetic rounding occurs here.
    pub fn from_f64(x: f64) -> Self {
        let bits = x.to_bits();
        let e = ((bits >> 52) & 2047) as i32;
        let fraction = bits & ((1_u64 << 52) - 1);
        let significand = if e == 0 {
            fraction
        } else {
            fraction | (1_u64 << 52)
        };
        if significand == 0 {
            return Self::zero();
        }
        let mut result = Self {
            sign: if bits >> 63 == 0 { 1 } else { -1 },
            words: Limbs::from_slice(&[significand as u32, (significand >> 32) as u32]),
            exponent: if e == 0 { -1074 } else { e - 1023 - 52 },
        };
        result.normalize();
        result
    }

    fn normalize(&mut self) {
        while self.words.last() == Some(&0) {
            self.words.pop();
        }
        if self.words.is_empty() {
            *self = Self::zero();
            return;
        }
        let whole = self.words.iter().take_while(|v| **v == 0).count();
        if whole != 0 {
            self.words.remove_low(whole);
            self.exponent += (32 * whole) as i32;
        }
        let shift = self.words[0].trailing_zeros();
        if shift != 0 {
            let last = self.words.len() - 1;
            for i in 0..last {
                self.words[i] = (self.words[i] >> shift) | (self.words[i + 1] << (32 - shift));
            }
            self.words[last] >>= shift;
            self.exponent += shift as i32;
            if self.words[last] == 0 {
                self.words.pop();
            }
        }
    }

    /// Lossless sign, binary exponent and unsigned little-endian 32-bit limbs.
    pub(super) fn components(&self) -> (i8, i32, &[u32]) {
        (
            self.sign,
            if self.sign == 0 { 0 } else { self.exponent },
            &self.words[..],
        )
    }

    /// The value with these [`D::components`].
    pub(super) fn from_components(sign: i8, exponent: i32, words: &[u32]) -> Result<Self> {
        if words.len() > MAX_WORDS || !(-1..=1).contains(&sign) || (sign == 0) != words.is_empty() {
            return Err(GeometryError3::InvalidTopology("exact number"));
        }
        let mut value = Self {
            sign,
            words: Limbs::from_slice(words),
            exponent,
        };
        value.normalize();
        Ok(value)
    }

    pub fn sign(&self) -> i8 {
        self.sign
    }
    pub fn neg(&self) -> Self {
        let mut r = self.clone();
        r.sign = -r.sign;
        r
    }
    pub fn half(&self) -> Self {
        let mut r = self.clone();
        r.exponent -= 1;
        r
    }

    /// Remove positive common content from a row of exact polynomial coefficients.
    /// Every nonzero significand is odd, so aligning to the smallest exponent
    /// cannot change their odd gcd.
    pub(super) fn remove_common_content(coefficients: &mut [Self]) -> Result<()> {
        let mut nonzero = coefficients.iter().filter(|value| value.sign != 0);
        let Some(first) = nonzero.next() else {
            return Ok(());
        };
        let mut gcd = first.odd_magnitude();
        let mut exponent = first.exponent;
        for value in nonzero {
            exponent = exponent.min(value.exponent);
            if gcd.words[..] != [1] {
                gcd = gcd.odd_gcd(value.odd_magnitude())?;
            }
        }
        for value in coefficients.iter_mut().filter(|value| value.sign != 0) {
            if gcd.words[..] != [1] {
                value.words = value.odd_magnitude().quotient_words(&gcd)?;
            }
            value.exponent = value
                .exponent
                .checked_sub(exponent)
                .ok_or(GeometryError3::ResourceLimit("polynomial content exponent"))?;
        }
        Ok(())
    }

    fn odd_magnitude(&self) -> Self {
        Self {
            sign: 1,
            words: self.words.clone(),
            exponent: 0,
        }
    }

    fn odd_gcd(mut self, mut other: Self) -> Result<Self> {
        // The difference between unequal odd integers is even. Normalization
        // has already removed its trailing powers of two after subtraction.
        while self.words[..] != [1] && other.words[..] != [1] {
            match self.cmp(&other)? {
                Ordering::Less => std::mem::swap(&mut self, &mut other),
                Ordering::Equal => return Ok(self),
                Ordering::Greater => {}
            }
            self = self.sub(&other)?;
            self.exponent = 0;
        }
        Ok(Self::one())
    }

    fn quotient_words(mut self, divisor: &Self) -> Result<Limbs> {
        // Subtract the greatest integer power-of-two multiple that fits.
        // The remainder stays exact even when normalization moves its twos
        // into the exponent.
        let mut quotient = Limbs::zeroed(self.words.len());
        let mut shifted = divisor.clone();
        while self.sign != 0 {
            let mut bit = self.leading_exponent() - divisor.leading_exponent();
            shifted.exponent = bit as i32;
            if shifted.cmp(&self)?.is_gt() {
                bit -= 1;
                shifted.exponent -= 1;
            }
            let bit = usize::try_from(bit).map_err(|_| {
                GeometryError3::InvalidTopology("inexact polynomial content quotient")
            })?;
            quotient[bit / 32] |= 1 << (bit % 32);
            self = self.sub(&shifted)?;
        }
        while quotient.last() == Some(&0) {
            quotient.pop();
        }
        Ok(quotient)
    }

    fn shifted_layout(&self, exponent: i32) -> Result<(usize, usize, usize)> {
        let bits = self
            .exponent
            .checked_sub(exponent)
            .and_then(|bits| usize::try_from(bits).ok())
            .ok_or(GeometryError3::ResourceLimit("dyadic exponent alignment"))?;
        let whole = bits / 32;
        let shift = bits % 32;
        let length = self.words.len() + whole + usize::from(shift != 0);
        if length > MAX_WORDS {
            return Err(GeometryError3::ResourceLimit("dyadic words"));
        }
        Ok((whole, shift, length))
    }

    pub fn add(&self, other: &Self) -> Result<Self> {
        self.add_signed(other, other.sign)
    }

    pub fn sub(&self, other: &Self) -> Result<Self> {
        self.add_signed(other, -other.sign)
    }

    fn add_signed(&self, other: &Self, other_sign: i8) -> Result<Self> {
        if self.sign == 0 {
            let mut result = other.clone();
            result.sign = other_sign;
            return Ok(result);
        }
        if other_sign == 0 {
            return Ok(self.clone());
        }
        let exponent = self.exponent.min(other.exponent);
        let (left_whole, left_bits, left_len) = self.shifted_layout(exponent)?;
        let (right_whole, right_bits, right_len) = other.shifted_layout(exponent)?;
        let length = left_len.max(right_len);
        // Both magnitudes on the common exponent, zero-padded to one length.
        let mut words = Limbs::zeroed(length);
        self.write_aligned(left_whole, left_bits, &mut words);
        let mut right = Limbs::zeroed(length);
        other.write_aligned(right_whole, right_bits, &mut right);
        let mut sign = self.sign;
        if self.sign == other_sign {
            let mut carry = 0_u64;
            for (a, &b) in words.iter_mut().zip(right.iter()) {
                let sum = u64::from(*a) + u64::from(b) + carry;
                *a = sum as u32;
                carry = sum >> 32;
            }
            if carry != 0 {
                if length + 1 > MAX_WORDS {
                    return Err(GeometryError3::ResourceLimit("dyadic words"));
                }
                words.push(carry as u32);
            }
        } else {
            let mut borrow = 0_u64;
            for (a, &b) in words.iter_mut().zip(right.iter()) {
                let difference = u64::from(*a)
                    .wrapping_sub(u64::from(b))
                    .wrapping_sub(borrow);
                *a = difference as u32;
                borrow = difference >> 63;
            }
            // A final borrow means |other| > |self|: negate the two's
            // complement to recover the magnitude, with the other sign.
            if borrow != 0 {
                let mut carry = 1_u64;
                for a in words.iter_mut() {
                    let sum = u64::from(!*a) + carry;
                    *a = sum as u32;
                    carry = sum >> 32;
                }
                sign = other_sign;
            }
        }
        let mut result = Self {
            sign,
            words,
            exponent,
        };
        result.normalize();
        Ok(result)
    }

    pub fn mul(&self, other: &Self) -> Result<Self> {
        if self.sign == 0 || other.sign == 0 {
            return Ok(Self::zero());
        }
        if self.words.len() + other.words.len() > MAX_WORDS {
            return Err(GeometryError3::ResourceLimit("dyadic product words"));
        }
        let right = &other.words[..];
        let mut words = Limbs::zeroed(self.words.len() + right.len());
        for (i, &a) in self.words.iter().enumerate() {
            let row = &mut words[i..=i + right.len()];
            let mut carry = 0_u64;
            for (slot, &b) in row.iter_mut().zip(right) {
                let product = u64::from(a) * u64::from(b) + u64::from(*slot) + carry;
                *slot = product as u32;
                carry = product >> 32;
            }
            row[right.len()] = carry as u32;
        }
        let mut result = Self {
            sign: self.sign * other.sign,
            words,
            exponent: self.exponent + other.exponent,
        };
        result.normalize();
        Ok(result)
    }

    /// Write the magnitude shifted left by 32 * whole + bits into `out`,
    /// whose length is at least the layout length.
    fn write_aligned(&self, whole: usize, bits: usize, out: &mut [u32]) {
        let target = &mut out[whole..];
        if bits == 0 {
            target[..self.words.len()].copy_from_slice(&self.words);
            return;
        }
        let mut lower = 0_u32;
        for (slot, &word) in target.iter_mut().zip(self.words.iter()) {
            *slot = (word << bits) | (lower >> (32 - bits));
            lower = word;
        }
        target[self.words.len()] = lower >> (32 - bits);
    }

    pub fn cmp(&self, other: &Self) -> Result<Ordering> {
        if self.sign == 0 || other.sign == 0 {
            return Ok(self.sign.cmp(&other.sign));
        }
        // Opposite signs previously formed a magnitude sum. Keep its exact
        // limb-budget check, including a possible carry into another word.
        if self.sign != other.sign {
            return Ok(self.sub(other)?.sign.cmp(&0));
        }
        let magnitude = if self.exponent == other.exponent {
            self.words
                .len()
                .cmp(&other.words.len())
                .then_with(|| self.words.iter().rev().cmp(other.words.iter().rev()))
        } else {
            let exponent = self.exponent.min(other.exponent);
            let (left_words, left_bits, left_len) = self.shifted_layout(exponent)?;
            let (right_words, right_bits, right_len) = other.shifted_layout(exponent)?;
            self.leading_exponent()
                .cmp(&other.leading_exponent())
                .then_with(|| {
                    let length = left_len.max(right_len);
                    self.aligned_words(left_words, left_bits, length)
                        .rev()
                        .cmp(other.aligned_words(right_words, right_bits, length).rev())
                })
        };
        Ok(if self.sign < 0 {
            magnitude.reverse()
        } else {
            magnitude
        })
    }

    // Visit virtual shifted limbs. The significand stays in its original allocation,
    // and both operands can use the same zero-padded length.
    fn aligned_words(
        &self,
        whole: usize,
        bits: usize,
        length: usize,
    ) -> impl DoubleEndedIterator<Item = u32> + Clone + '_ {
        (0..length).map(move |index| {
            let Some(index) = index.checked_sub(whole) else {
                return 0;
            };
            let current = self.words.get(index).copied().unwrap_or(0);
            if bits == 0 {
                return current;
            }
            let lower = index
                .checked_sub(1)
                .and_then(|index| self.words.get(index).copied())
                .unwrap_or(0);
            (current << bits) | (lower >> (32 - bits))
        })
    }

    fn leading_exponent(&self) -> i64 {
        i64::from(self.exponent) + self.significant_bits() as i64
    }

    fn significant_bits(&self) -> usize {
        32 * (self.words.len() - 1) + (32 - self.words.last().unwrap().leading_zeros()) as usize
    }

    fn bit(&self, index: usize) -> bool {
        self.words
            .get(index / 32)
            .is_some_and(|word| *word & (1_u32 << (index % 32)) != 0)
    }

    /// The leading 53 bits and the exponent of the last one of them.
    fn leading(&self) -> (f64, i32) {
        let bits = self.significant_bits();
        let shift = bits.saturating_sub(53);
        // At most 53 bits remain above the shift. They touch three words.
        let word = |k: usize| u128::from(self.words.get(shift / 32 + k).copied().unwrap_or(0));
        let window = word(0) | (word(1) << 32) | (word(2) << 64);
        (
            (window >> (shift % 32)) as u64 as f64,
            self.exponent + shift as i32,
        )
    }

    /// Close to the value, or not a normal number outside the range of f64.
    pub(super) fn rounded(&self) -> f64 {
        if self.sign == 0 {
            return 0.;
        }
        let (mantissa, exponent) = self.leading();
        if !(-1000..=1000).contains(&exponent) {
            return f64::NAN;
        }
        f64::from(self.sign) * mantissa * 2_f64.powi(exponent)
    }

    /// Round an exact dyadic once to binary64, choosing even at a tie.
    /// A nonzero value outside the finite representable range rejects.
    pub fn rounded_binary64(&self) -> Result<f64> {
        if self.sign == 0 {
            return Ok(0.);
        }
        let length = self.significant_bits();
        let exponent = i64::from(self.exponent);
        let mut quantum = (exponent + length as i64 - 53).max(-1074);
        let dropped = (quantum - exponent).max(0) as usize;
        let retained = (dropped..length)
            .rev()
            .fold(0_u64, |acc, k| (acc << 1) | u64::from(self.bit(k)));
        let mut significand = retained << (exponent - quantum).max(0);
        // The normalized nonzero integer has bit zero set. If at least
        // two bits are discarded, a set guard bit has a sticky bit too.
        if dropped > 0 && self.bit(dropped - 1) && (dropped > 1 || significand & 1 != 0) {
            significand += 1;
        }
        if significand == 1_u64 << 53 {
            significand >>= 1;
            quantum += 1;
        }
        let biased = quantum + 1075;
        if significand == 0 || biased >= 2047 {
            return Err(GeometryError3::Unrepresentable("rounded dyadic output"));
        }
        let magnitude = if significand < 1_u64 << 52 {
            significand
        } else {
            ((biased as u64) << 52) | (significand - (1_u64 << 52))
        };
        Ok(f64::from_bits(magnitude | (u64::from(self.sign < 0) << 63)))
    }

    /// Floating output only: top-53-bit truncation on each operand, ordinary
    /// division and binary scaling. No correctly-rounded-ratio or propagated
    /// error-enclosure claim, particularly in subnormal/extreme-scale regimes.
    pub fn ratio(&self, denominator: &Self) -> Result<f64> {
        if denominator.sign == 0 {
            return Err(GeometryError3::SingularIntersection);
        }
        if self.sign == 0 {
            return Ok(0.0);
        }
        let (a, ae) = self.leading();
        let (b, be) = denominator.leading();
        let result = f64::from(self.sign * denominator.sign) * (a / b) * 2.0_f64.powi(ae - be);
        if !result.is_finite() || result == 0.0 {
            return Err(GeometryError3::Unrepresentable("exact rational output"));
        }
        Ok(result)
    }

    /// Return the exact quotient if it has a finite binary64 representation.
    pub(super) fn exact_quotient_f64(&self, denominator: f64) -> Result<Option<f64>> {
        if !denominator.is_finite() || denominator <= 0. {
            return Err(GeometryError3::InvalidTopology("positive dyadic divisor"));
        }
        let scale = Self::from_f64(denominator);
        let divisor = u128::from(scale.words[0])
            + (u128::from(scale.words.get(1).copied().unwrap_or(0)) << 32);
        let mut quotient = self.clone();
        quotient.exponent -= scale.exponent;
        let mut remainder = 0;
        for word in quotient.words.iter_mut().rev() {
            let dividend = (remainder << 32) + u128::from(*word);
            *word = (dividend / divisor) as u32;
            remainder = dividend % divisor;
        }
        if remainder != 0 {
            return Ok(None);
        }
        quotient.normalize();
        let value = quotient.rounded_binary64()?;
        Ok((Self::from_f64(value).cmp(&quotient)? == Ordering::Equal).then_some(value))
    }
}

pub(crate) fn dot(a: &[D; 3], b: &[D; 3]) -> Result<D> {
    a[0].mul(&b[0])?
        .add(&a[1].mul(&b[1])?)?
        .add(&a[2].mul(&b[2])?)
}

pub(crate) fn det(rows: &[[D; 3]; 3]) -> Result<D> {
    det_of(rows.each_ref().map(|row| row.each_ref()))
}

/// The same first-row cofactor expansion as `det`, over borrowed entries.
pub(crate) fn det_of(rows: [[&D; 3]; 3]) -> Result<D> {
    let minor = |a: usize, b: usize| {
        rows[1][a]
            .mul(rows[2][b])?
            .sub(&rows[1][b].mul(rows[2][a])?)
    };
    rows[0][0]
        .mul(&minor(1, 2)?)?
        .sub(&rows[0][1].mul(&minor(0, 2)?)?)?
        .add(&rows[0][2].mul(&minor(0, 1)?)?)
}

#[derive(Clone, Debug)]
pub(crate) struct Point {
    pub numerator: [D; 3],
    pub denominator: D,
}

/// Solve three plane equations in homogeneous coordinates. Cramer's four
/// determinants share the six two-column minors of the last two rows.
pub(super) fn plane_intersection([a, b, c]: [&[D; 3]; 3], [ha, hb, hc]: [&D; 3]) -> Result<Point> {
    let minor = |u: [&D; 2], v: [&D; 2]| u[0].mul(v[1])?.sub(&u[1].mul(v[0])?);
    let yz = minor([&b[1], &b[2]], [&c[1], &c[2]])?;
    let leading = a[0].mul(&yz)?;
    let xz = minor([&b[0], &b[2]], [&c[0], &c[2]])?;
    let partial = leading.sub(&a[1].mul(&xz)?)?;
    let xy = minor([&b[0], &b[1]], [&c[0], &c[1]])?;
    let mut denominator = partial.add(&a[2].mul(&xy)?)?;
    if denominator.sign == 0 {
        return Err(GeometryError3::SingularIntersection);
    }

    let leading = ha.mul(&yz)?;
    let hz = minor([hb, &b[2]], [hc, &c[2]])?;
    let partial = leading.sub(&a[1].mul(&hz)?)?;
    let yh = minor([&b[1], hb], [&c[1], hc])?;
    let x = partial.sub(&a[2].mul(&yh)?)?;

    let partial = a[0].mul(&hz)?.sub(&ha.mul(&xz)?)?;
    let xh = minor([&b[0], hb], [&c[0], hc])?;
    let y = partial.add(&a[2].mul(&xh)?)?;
    let z = a[0].mul(&yh)?.sub(&a[1].mul(&xh)?)?.add(&ha.mul(&xy)?)?;

    let mut numerator = [x, y, z];
    if denominator.sign < 0 {
        denominator.sign = -denominator.sign;
        for component in &mut numerator {
            component.sign = -component.sign;
        }
    }
    Ok(Point {
        numerator,
        denominator,
    })
}

impl Point {
    pub fn same(&self, other: &Self) -> Result<bool> {
        for a in 0..3 {
            if self.compare_axis(other, a)? != Ordering::Equal {
                return Ok(false);
            }
        }
        Ok(true)
    }

    pub fn compare_axis(&self, other: &Self, axis: usize) -> Result<Ordering> {
        // Copies of one vertex share their point.
        if std::ptr::eq(self, other) {
            return Ok(Ordering::Equal);
        }
        if let Some(order) = bounds::order(self, other, axis) {
            return Ok(order);
        }
        self.numerator[axis]
            .mul(&other.denominator)?
            .cmp(&other.numerator[axis].mul(&self.denominator)?)
    }

    pub fn translated(&self, offset: &[D; 3]) -> Result<Self> {
        let mut numerator = self.numerator.clone();
        for a in 0..3 {
            numerator[a] = numerator[a].add(&offset[a].mul(&self.denominator)?)?;
        }
        Ok(Self {
            numerator,
            denominator: self.denominator.clone(),
        })
    }

    pub fn scaled_f64(&self, length: &D) -> Result<[f64; 3]> {
        let denominator = self.denominator.mul(length)?;
        Ok([
            self.numerator[0].ratio(&denominator)?,
            self.numerator[1].ratio(&denominator)?,
            self.numerator[2].ratio(&denominator)?,
        ])
    }

    /// Form (self - origin) / length before either homogeneous point is rounded.
    pub fn scaled_displacement(&self, origin: &Self, length: &D) -> Result<[f64; 3]> {
        let denominator = self.denominator.mul(&origin.denominator)?.mul(length)?;
        let coordinate = |i: usize| {
            self.numerator[i]
                .mul(&origin.denominator)?
                .sub(&origin.numerator[i].mul(&self.denominator)?)?
                .ratio(&denominator)
        };
        Ok([coordinate(0)?, coordinate(1)?, coordinate(2)?])
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn polynomial_content_divides_odd_multiword_factors_and_common_power() {
        let large_odd = D::from_f64(2f64.powi(660)).add(&D::one()).unwrap();
        let scale = large_odd.mul(&D::from_f64(0.375)).unwrap();
        let expected = [D::from_f64(-9.), D::zero(), D::from_f64(10.)];
        let mut row = expected.clone().map(|value| value.mul(&scale).unwrap());
        D::remove_common_content(&mut row).unwrap();
        for (result, reference) in row.iter().zip(&expected) {
            assert_eq!(result.cmp(reference).unwrap(), Ordering::Equal);
        }
    }

    #[test]
    fn shared_plane_minors_match_four_direct_determinants() {
        let next = f64::from_bits(1_f64.to_bits() + 1);
        let tiny = f64::from_bits(1);
        let matrices = [
            [[1., 0., 0.], [0., 1., 0.], [0., 0., 1.]],
            [[4., 1., 0.5], [-2., 3., 1.], [1., -4., 2.]],
            [[1., 1., 1.], [1., next, 1.], [1., 1., next]],
            [[tiny, 0., 0.], [0., f64::MAX, 0.], [0., 0., -1.]],
            [[1., 2., 3.], [2., 4., 6.], [1., 1., 1.]],
        ];
        for matrix in matrices {
            let rows = matrix.map(|row| row.map(D::from_f64));
            for order in [
                [0, 1, 2],
                [1, 2, 0],
                [2, 0, 1],
                [1, 0, 2],
                [0, 2, 1],
                [2, 1, 0],
            ] {
                let selected = order.map(|index| rows[index].clone());
                let denominator = det(&selected).unwrap();
                for values in [[-2.5, 1.25, 3.], [0., 0., 0.], [tiny, -1., next]] {
                    let offsets = order.map(|index| D::from_f64(values[index]));
                    let point = plane_intersection(selected.each_ref(), offsets.each_ref());
                    if denominator.sign() == 0 {
                        assert!(matches!(point, Err(GeometryError3::SingularIntersection)));
                        continue;
                    }
                    let point = point.unwrap();
                    let positive = |value: D| {
                        if denominator.sign() < 0 {
                            value.neg()
                        } else {
                            value
                        }
                    };
                    assert_eq!(
                        point.denominator.components(),
                        positive(denominator.clone()).components()
                    );
                    for (axis, coordinate) in point.numerator.iter().enumerate() {
                        let replaced = std::array::from_fn(|row| {
                            let mut replaced = selected[row].clone();
                            replaced[axis] = offsets[row].clone();
                            replaced
                        });
                        let expected = positive(det(&replaced).unwrap());
                        assert_eq!(coordinate.components(), expected.components());
                    }
                }
            }
        }
    }

    #[test]
    fn virtual_limb_arithmetic_matches_signed_integer_reference() {
        // Express both operands in units of 2^-65. Their sums and differences
        // fit in i128 even across several alignment boundaries.
        let scaled_integer = |value: &D| {
            let (sign, exponent, limbs) = value.components();
            let integer = limbs
                .iter()
                .rev()
                .fold(0_i128, |prefix, &limb| (prefix << 32) + i128::from(limb));
            i128::from(sign) * (integer << (65 + exponent))
        };
        let mut values = vec![(0, D::zero())];
        for offset in [0, 1, 31, 32, 33, 63, 64, 65] {
            for magnitude in [1, (1 << 32) - 1, (1 << 32) + 1, (1 << 54) + 3] {
                let dyadic = D::dyadic(magnitude, 65 - offset);
                let integer = i128::from(magnitude) << offset;
                values.push((integer, dyadic.clone()));
                values.push((-integer, dyadic.neg()));
            }
        }
        for (a, left) in &values {
            for (b, right) in &values {
                assert_eq!(scaled_integer(&left.add(right).unwrap()), a + b);
                assert_eq!(scaled_integer(&left.sub(right).unwrap()), a - b);
            }
        }
    }

    #[test]
    fn virtual_limb_arithmetic_preserves_alignment_and_carry_limits() {
        let unit = D::one();
        let mut top_word = unit.clone();
        top_word.exponent = (32 * (MAX_WORDS - 1)) as i32;
        let exact = top_word.add(&unit).unwrap();
        assert_eq!(exact.words.len(), MAX_WORDS);
        assert_eq!(exact.words.first(), Some(&1));
        assert_eq!(exact.words.last(), Some(&1));

        top_word.exponent += 1;
        assert!(matches!(
            top_word.sub(&unit),
            Err(GeometryError3::ResourceLimit("dyadic words"))
        ));
        let full = D {
            sign: 1,
            words: Limbs::from_slice(&[u32::MAX; MAX_WORDS]),
            exponent: 0,
        };
        assert!(matches!(
            full.add(&unit),
            Err(GeometryError3::ResourceLimit("dyadic words"))
        ));
        assert_eq!(full.sub(&full).unwrap().components(), (0, 0, &[][..]));
    }

    #[test]
    fn aligned_comparison_matches_subtraction_at_limb_boundaries() {
        let unit = D::one();
        let mut values = vec![D::zero(), unit.clone(), unit.neg()];
        for exponent in [-1, -31, -32, -33, -63, -64, -1074] {
            let epsilon = D::from_f64(if exponent == -1074 {
                f64::from_bits(1)
            } else {
                2_f64.powi(exponent)
            });
            let difference = unit.sub(&epsilon).unwrap();
            let sum = unit.add(&epsilon).unwrap();
            values.extend([
                epsilon.clone(),
                epsilon.neg(),
                difference.clone(),
                difference.neg(),
                sum.clone(),
                sum.neg(),
            ]);
        }
        for exponent in [32 * MAX_WORDS - 32, 32 * MAX_WORDS - 31, 32 * MAX_WORDS] {
            let mut large = unit.clone();
            large.exponent = exponent as i32;
            values.push(large.neg());
            values.push(large);
        }
        for left in &values {
            for right in &values {
                assert_eq!(
                    left.cmp(right),
                    left.sub(right).map(|difference| difference.sign().cmp(&0)),
                    "{left:?} versus {right:?}"
                );
            }
        }
    }

    #[test]
    fn dyadic_binary64_rounding_keeps_ties_sticky_bits_and_subnormals() {
        let even = D::one();
        let odd = D::from_f64(f64::from_bits(1_f64.to_bits() + 1));
        let half_ulp = D::dyadic(1, 53);
        let rounded = |x: D| x.rounded_binary64().unwrap().to_bits();
        assert_eq!(rounded(even.add(&half_ulp).unwrap()), 1_f64.to_bits());
        assert_eq!(rounded(odd.add(&half_ulp).unwrap()), 1_f64.to_bits() + 2);
        assert_eq!(
            rounded(even.add(&D::dyadic(3, 54)).unwrap()),
            1_f64.to_bits() + 1
        );
        assert_eq!(
            rounded(even.sub(&D::dyadic(1, 54)).unwrap()),
            1_f64.to_bits()
        );
        let tiny = D::from_f64(f64::from_bits(1));
        assert!(tiny.half().rounded_binary64().is_err());
        assert_eq!(rounded(tiny.add(&tiny.half()).unwrap()), 2);
        assert_eq!(
            rounded(tiny.add(&tiny.half()).unwrap().neg()),
            (1_u64 << 63) | 2
        );
        let normal = D::from_f64(f64::MIN_POSITIVE);
        assert_eq!(
            rounded(normal.sub(&tiny.half()).unwrap()),
            f64::MIN_POSITIVE.to_bits()
        );
        let largest = D::from_f64(f64::MAX);
        let carry = D::from_f64(f64::from_bits(1993_u64 << 52));
        assert!(largest.add(&carry).unwrap().rounded_binary64().is_err());
    }

    #[test]
    fn exact_cancellation_retains_below_binary64_ulp_terms() {
        // Exact integer identity (2^53 + 1) - 2^53 = 1; binary64 addition
        // alone would lose the 1. This tests the predicate representation.
        let large = D::from_f64(9_007_199_254_740_992.0);
        let result = large.add(&D::one()).unwrap().sub(&large).unwrap();
        assert_eq!(result.cmp(&D::one()).unwrap(), Ordering::Equal);
        assert_eq!(result.sub(&D::one()).unwrap().sign(), 0);
    }

    #[test]
    fn dyadic_subnormal_and_signed_zero_decode_exactly() {
        let tiny = D::from_f64(f64::from_bits(1));
        let twice = D::from_f64(f64::from_bits(2));
        assert_eq!(
            tiny.add(&tiny).unwrap().cmp(&twice).unwrap(),
            Ordering::Equal
        );
        assert_eq!(tiny.add(&tiny.neg()).unwrap().sign(), 0);
        let negative_tiny = D::from_f64(f64::from_bits((1_u64 << 63) | 1));
        assert_eq!(negative_tiny.sign(), -1);
        assert_eq!(negative_tiny.cmp(&tiny.neg()).unwrap(), Ordering::Equal);
        assert_eq!(
            D::from_f64(-1.5).cmp(&D::from_f64(1.5).neg()).unwrap(),
            Ordering::Equal
        );
        assert_eq!(D::from_f64(-0.0).sign(), 0);
        assert_eq!(D::from_f64(0.0).sign(), 0);
    }

    #[test]
    fn integer_product_carry_matches_binomial_identity() {
        // a=2^32-1, so (a+1)^2-a^2-2a-1 = 0 exactly.
        let a = D::from_f64(4_294_967_295.0);
        let b = D::from_f64(4_294_967_296.0);
        let residual = b
            .mul(&b)
            .unwrap()
            .sub(&a.mul(&a).unwrap())
            .unwrap()
            .sub(&a.add(&a).unwrap())
            .unwrap()
            .sub(&D::one())
            .unwrap();
        assert_eq!(residual.sign(), 0);

        // Construct 2^64-1 by exact operations, never a rounded f64 literal.
        // Its two full limbs force overlapping product rows and carry addition.
        let two64 = b.mul(&b).unwrap();
        let multi = two64.sub(&D::one()).unwrap();
        assert_eq!(multi.exponent, 0);
        assert_eq!(multi.words[..], [u32::MAX; 2]);
        let square = multi.mul(&multi).unwrap();
        // Independent power-of-two decodes give the binomial reference
        // (2^64-1)^2 = 2^128-2^65+1, without another multi-limb product.
        let two128 = D::from_f64(f64::from_bits((1023_u64 + 128) << 52));
        let two65 = D::from_f64(f64::from_bits((1023_u64 + 65) << 52));
        let expected = two128.sub(&two65).unwrap().add(&D::one()).unwrap();
        assert_eq!(square.cmp(&expected).unwrap(), Ordering::Equal);
        assert_eq!(square.exponent, 0);
        assert_eq!(square.words[..], [1, 0, u32::MAX - 1, u32::MAX]);

        // Borrow through four words: 2^128-1 = sum_{k=0}^3 (2^32-1)*2^(32*k).
        let borrowed = two128.sub(&D::one()).unwrap();
        assert_eq!(borrowed.exponent, 0);
        assert_eq!(borrowed.words[..], [u32::MAX; 4]);
        // A half-bit alignment yields 2^128-1/2 = (2^129-1)*2^-1;
        // adding the remaining half then carries back to the power of two.
        let aligned = borrowed.add(&D::one().half()).unwrap();
        assert_eq!(aligned.exponent, -1);
        assert_eq!(
            aligned.words[..],
            [u32::MAX, u32::MAX, u32::MAX, u32::MAX, 1]
        );
        assert_eq!(
            aligned.add(&D::one().half()).unwrap().cmp(&two128).unwrap(),
            Ordering::Equal
        );
    }

    /// The virtual-limb sum and the schoolbook product used before the
    /// slice loops, kept here as an independent reference.
    fn reference_add_signed(left: &D, right: &D, right_sign: i8) -> Result<D> {
        if left.sign == 0 {
            let mut result = right.clone();
            result.sign = right_sign;
            return Ok(result);
        }
        if right_sign == 0 {
            return Ok(left.clone());
        }
        let exponent = left.exponent.min(right.exponent);
        let (left_whole, left_bits, left_len) = left.shifted_layout(exponent)?;
        let (right_whole, right_bits, right_len) = right.shifted_layout(exponent)?;
        let length = left_len.max(right_len);
        let a = left.aligned_words(left_whole, left_bits, length);
        let b = right.aligned_words(right_whole, right_bits, length);
        let same_sign = left.sign == right_sign;
        let (a, b, sign) = if same_sign {
            (a, b, left.sign)
        } else {
            match left
                .leading_exponent()
                .cmp(&right.leading_exponent())
                .then_with(|| a.clone().rev().cmp(b.clone().rev()))
            {
                Ordering::Less => (b, a, right_sign),
                Ordering::Equal => return Ok(D::zero()),
                Ordering::Greater => (a, b, left.sign),
            }
        };
        let mut words = Vec::new();
        let mut carry = 0_i64;
        for (x, y) in a.zip(b) {
            let value = if same_sign {
                i64::from(x) + i64::from(y) + carry
            } else {
                i64::from(x) - i64::from(y) - carry
            };
            words.push(value as u32);
            carry = if same_sign {
                value >> 32
            } else {
                i64::from(value < 0)
            };
        }
        if same_sign && carry != 0 {
            words.push(carry as u32);
        }
        if words.len() > MAX_WORDS {
            return Err(GeometryError3::ResourceLimit("dyadic words"));
        }
        let mut result = D {
            sign,
            words: Limbs::from_slice(&words),
            exponent,
        };
        result.normalize();
        Ok(result)
    }

    fn reference_mul(left: &D, right: &D) -> D {
        if left.sign == 0 || right.sign == 0 {
            return D::zero();
        }
        let mut words = vec![0_u32; left.words.len() + right.words.len()];
        for (i, &a) in left.words.iter().enumerate() {
            let mut carry = 0_u64;
            for (j, &b) in right.words.iter().enumerate() {
                let product = u64::from(a) * u64::from(b) + u64::from(words[i + j]) + carry;
                words[i + j] = product as u32;
                carry = product >> 32;
            }
            words[i + right.words.len()] = carry as u32;
        }
        let mut result = D {
            sign: left.sign * right.sign,
            words: Limbs::from_slice(&words),
            exponent: left.exponent + right.exponent,
        };
        result.normalize();
        result
    }

    #[test]
    fn slice_arithmetic_matches_virtual_limb_reference_across_inline_spill() {
        // Deterministic multiword operands, from one limb to beyond the
        // inline capacity, with dense, sparse and all-ones limb patterns.
        let mut state = 0x2545_f491_4f6c_dd1d_u64;
        let mut next = || {
            state ^= state << 13;
            state ^= state >> 7;
            state ^= state << 17;
            state
        };
        let mut values = vec![D::zero(), D::one(), D::one().neg()];
        for length in [1, 2, 3, 7, 15, 16, 17, 31, 40] {
            for pattern in 0..3 {
                let words: Vec<u32> = (0..length)
                    .map(|_| match pattern {
                        0 => next() as u32,
                        1 => u32::MAX,
                        _ => (next() as u32) & 0x8000_0001,
                    })
                    .collect();
                let mut value = D {
                    sign: if next() % 2 == 0 { 1 } else { -1 },
                    words: Limbs::from_slice(&words),
                    exponent: (next() % 200) as i32 - 100,
                };
                value.normalize();
                // A neighbour one unit away cancels all but its lowest limbs.
                values.push(value.add(&D::from_f64(2f64.powi(value.exponent))).unwrap());
                values.push(value);
            }
        }
        for left in &values {
            for right in &values {
                for sign in [right.sign, -right.sign] {
                    assert_eq!(
                        left.add_signed(right, sign).unwrap().components(),
                        reference_add_signed(left, right, sign)
                            .unwrap()
                            .components(),
                        "{left:?} {sign} {right:?}"
                    );
                }
                assert_eq!(
                    left.mul(right).unwrap().components(),
                    reference_mul(left, right).components()
                );
            }
        }
    }

    #[test]
    fn determinant_orientation_and_exact_coplanar_contact() {
        let rows = [[1.0, 1.0, 1.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]].map(|r| r.map(D::from_f64));
        assert_eq!(det(&rows).unwrap().cmp(&D::one()).unwrap(), Ordering::Equal);
        let swapped = [rows[1].clone(), rows[0].clone(), rows[2].clone()];
        assert_eq!(det(&swapped).unwrap().sign(), -1);
        let flat = [rows[0].clone(), rows[1].clone(), rows[0].clone()];
        assert_eq!(det(&flat).unwrap().sign(), 0);
    }
}
