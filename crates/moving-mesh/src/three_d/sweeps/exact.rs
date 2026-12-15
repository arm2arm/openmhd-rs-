//! Order-independent scalar sums of rounded binary64 terms. A graph row
//! occurs once, so there are at most u32::MAX terms over all ranks.
//! Base 2^31 bounds every signed reduction by (2^31 - 1) * (2^32 - 1).
//! 69 digits cover 2098 binary64 bits in units of 2^-1074 plus 32 carry bits.
use super::SweepError3;
use mhd_parallel::reduction::Reductions;

const BITS: usize = 31;
const MASK: i64 = (1 << BITS) - 1;
const WORDS: usize = 69;

fn digits(values: impl Iterator<Item = f64>) -> [i64; WORDS + 1] {
    let mut bins = [0; WORDS + 1];
    for x in values {
        if !x.is_finite() {
            bins[WORDS] = 1;
            continue;
        }
        let bits = x.to_bits();
        let exp = ((bits >> 52) & 2047) as usize;
        let shift = exp.saturating_sub(1);
        let mantissa = (bits & ((1 << 52) - 1)) | (u64::from(exp != 0) << 52);
        let mut value = u128::from(mantissa) << (shift % BITS);
        let sign = if x.is_sign_negative() { -1 } else { 1 };
        for bin in &mut bins[shift / BITS..][..3] {
            *bin += sign * ((value as i64) & MASK);
            value >>= BITS;
        }
    }
    bins
}

fn magnitude(bins: &[i64; WORDS + 1], sign: i64, out: &mut [u32; WORDS]) -> i64 {
    let mut carry = 0;
    for (&word, slot) in bins.iter().zip(out) {
        let v = sign * word + carry;
        *slot = (v & MASK) as u32;
        carry = v >> BITS;
    }
    carry
}

fn rounded(bins: [i64; WORDS + 1]) -> Result<f64, SweepError3> {
    if bins[WORDS] != 0 {
        return Err(SweepError3::NonFinite);
    }
    let mut a = [0; WORDS];
    let sign = if magnitude(&bins, 1, &mut a) < 0 {
        if magnitude(&bins, -1, &mut a) != 0 {
            return Err(SweepError3::NonFinite);
        }
        1u64 << 63
    } else {
        0
    };
    let Some(i) = a.iter().rposition(|&w| w != 0) else {
        return Ok(0.);
    };
    let top = i * BITS + a[i].ilog2() as usize;
    if top > 2097 {
        return Err(SweepError3::NonFinite);
    }
    let skip = top.saturating_sub(52);
    let at = skip / BITS;
    let lane = |k: usize| u128::from(a.get(at + k).copied().unwrap_or_default());
    let mut m = ((lane(0) | (lane(1) << BITS) | (lane(2) << (2 * BITS))) >> (skip % BITS)) as u64;
    if skip > 0 {
        let j = (skip - 1) / BITS;
        let half = 1u32 << ((skip - 1) % BITS);
        let sticky = a[j] & (half - 1) != 0 || a[..j].iter().any(|&v| v != 0);
        if a[j] & half != 0 && (sticky || m & 1 != 0) {
            m += 1;
        }
    }
    // m already contains the leading bit for normal values. A carry
    // out of m rounds into the next exponent, including overflow.
    let x = f64::from_bits(sign | (((skip as u64) << 52) + m));
    if x.is_finite() {
        Ok(x)
    } else {
        Err(SweepError3::NonFinite)
    }
}

pub(super) fn sum<L: Reductions>(
    layout: &L,
    values: impl Iterator<Item = f64>,
) -> Result<f64, SweepError3> {
    rounded(layout.sum_words(digits(values)))
}

#[cfg(test)]
mod tests {
    use super::*;
    fn total(x: &[f64]) -> Result<f64, SweepError3> {
        rounded(digits(x.iter().copied()))
    }

    #[test]
    fn exact_reduction_cancels_across_ranks_and_exponent_range() {
        let tiny = f64::from_bits(1);
        let a = digits([f64::MAX, 1., -tiny].into_iter());
        let b = digits([-1., -f64::MAX].into_iter());
        assert_eq!(
            rounded(std::array::from_fn(|i| a[i] + b[i])).unwrap(),
            -tiny
        );
        for exponent in 0..2047u64 {
            for mantissa in [0, 1, (1 << 52) - 1] {
                let x = f64::from_bits((exponent << 52) | mantissa);
                assert_eq!(total(&[x]).unwrap(), x);
                assert_eq!(total(&[-x]).unwrap(), -x);
                assert_eq!(total(&[x, -x]).unwrap(), 0.);
            }
        }
    }

    #[test]
    fn exact_reduction_rounds_ties_and_rejects_overflow() {
        let eps = f64::EPSILON;
        let tiny = f64::from_bits(1);
        assert_eq!(total(&[1., eps / 2.]).unwrap(), 1.);
        assert_eq!(total(&[1., eps / 2., tiny]).unwrap(), 1. + eps);
        assert_eq!(total(&[1. + eps, eps / 2.]).unwrap(), 1. + 2. * eps);
        assert_eq!(total(&[-1., eps / 4., tiny]).unwrap(), -1. + eps / 2.);
        assert_eq!(total(&[f64::MAX, -tiny]).unwrap(), f64::MAX);
        for bad in [f64::NAN, f64::INFINITY, f64::MAX] {
            assert_eq!(total(&[bad, f64::MAX]), Err(SweepError3::NonFinite));
        }
    }
}
