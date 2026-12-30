//! Exact integer reductions of binary64 transfers and nonnegative reservoirs.
use super::CosmicError;
use mhd_parallel::peers::Peers;

// A binary64 number is an integer times 2^-1074. Its top bit is at most
// 2097. 68 base-2^32 digits also cover 64 bits of particle count. Signed
// digits have magnitude below 2^32 on entry to MPI, so i32::MAX ranks
// plus carry fit in i64. Each digit represents a multiple of 2^(32 i).
const DIGITS: usize = 68;
const BASE: i64 = 1 << 32;
const MASK: i64 = BASE - 1;

/// Stream each physical cell contribution before a rank subtotal can
/// round it away. Storage and collective width are independent of cell count.
pub(super) struct Columns<const N: usize>(Vec<[i64; DIGITS]>);

impl<const N: usize> Columns<N> {
    pub fn new() -> Self {
        Self(vec![[0; DIGITS]; N])
    }

    pub fn push(&mut self, values: [f64; N]) -> Result<(), CosmicError> {
        if values.iter().any(|x| !x.is_finite()) {
            return Err(CosmicError::Setup("nonfinite divided source contribution"));
        }
        for (digits, value) in self.0.iter_mut().zip(values) {
            insert(digits, value);
        }
        Ok(())
    }

    pub fn reduce(mut self, peers: &dyn Peers, lost: CosmicError) -> Result<[f64; N], CosmicError> {
        peers.sum(self.0.as_flattened_mut()).map_err(|_| lost)?;
        let mut result = [0.; N];
        for (value, digits) in result.iter_mut().zip(&mut self.0) {
            // The serial source starts each field at positive zero.
            *value = finish(
                digits,
                0.,
                CosmicError::Setup("divided source budget overflow"),
            )?;
        }
        Ok(result)
    }
}

fn insert(digits: &mut [i64], x: f64) {
    if x == 0. {
        return;
    }
    let bits = x.to_bits();
    let exponent = ((bits >> 52) & 0x7ff) as usize;
    let significand = bits & ((1 << 52) - 1) | (u64::from(exponent > 0) << 52);
    let shift = exponent.saturating_sub(1);
    let mut carry = i128::from(significand) << (shift % 32);
    if x.is_sign_negative() {
        carry = -carry;
    }
    for digit in &mut digits[shift / 32..] {
        if carry == 0 {
            break;
        }
        carry += i128::from(*digit);
        *digit = (carry % i128::from(BASE)) as i64;
        carry /= i128::from(BASE);
    }
    debug_assert_eq!(carry, 0);
}

pub(super) fn nonnegative(
    p: Option<&dyn Peers>,
    values: impl Iterator<Item = f64>,
    lost: CosmicError,
    overflow: CosmicError,
) -> Result<f64, CosmicError> {
    // Rust sums an empty f64 iterator to -0. Only an explicit +0 can
    // change the sign when the integer total is zero. Keep one flag per
    // rank in the same collective so empty apertures also match by bits.
    let mut words = [0_i64; DIGITS + 1];
    for mass in values {
        let bits = mass.to_bits();
        words[DIGITS] |= i64::from(bits == 0);
        insert(&mut words[..DIGITS], mass);
    }
    if let Some(peers) = p {
        peers.sum(&mut words).map_err(|_| lost)?;
    }
    let zero = if words[DIGITS] == 0 { -0.0 } else { 0.0 };
    finish(&mut words[..DIGITS], zero, overflow)
}

fn finish(digits: &mut [i64], zero: f64, overflow: CosmicError) -> Result<f64, CosmicError> {
    // First keep signed remainders. The highest nonzero digit determines
    // the sign. Subtract any lower opposite signs before rounding once.
    for i in 1..DIGITS {
        digits[i] += digits[i - 1] / BASE;
        digits[i - 1] %= BASE;
    }
    let Some(top) = digits.iter().rev().find(|&&n| n != 0) else {
        return Ok(zero);
    };
    let negative = *top < 0;
    let mut carry = 0;
    for digit in &mut *digits {
        let v = (if negative { -*digit } else { *digit }) + carry;
        *digit = v & MASK;
        carry = v >> 32;
    }
    debug_assert_eq!(carry, 0);
    let i = digits
        .iter()
        .rposition(|&n| n != 0)
        .expect("nonzero exact sum");
    let top = 32 * i + digits[i].ilog2() as usize;
    if top > 2097 {
        return Err(overflow);
    }
    // Round exactly once, nearest with ties to even. For subnormals
    // shift is zero. A carry into the exponent is intentional.
    let shift = top.saturating_sub(52);
    let at = shift / 32;
    let word =
        digits[at] as u128 | ((digits[at + 1] as u128) << 32) | ((digits[at + 2] as u128) << 64);
    let high = (word >> (shift % 32)) as u64;
    let up = shift > 0 && {
        let (i, bit) = ((shift - 1) / 32, 1 << ((shift - 1) % 32));
        let sticky = digits[i] & (bit - 1) != 0 || digits[..i].iter().any(|&v| v != 0);
        digits[i] & bit != 0 && (sticky || high & 1 != 0)
    };
    let mass = f64::from_bits(((shift as u64) << 52) + high + u64::from(up));
    mass.is_finite()
        .then_some(if negative { -mass } else { mass })
        .ok_or(overflow)
}

#[cfg(test)]
mod tests {
    use super::*;
    use mhd_parallel::peers::{current, local};

    const LOST: CosmicError = CosmicError::Setup("lost test peer");

    #[test]
    fn signed_cancellation_subnormals_and_ties_round_once() {
        let tiny = f64::from_bits(1);
        let half = f64::EPSILON * 0.5;
        let small = f64::MIN_POSITIVE;
        // A partial sum can exceed MAX. Cancellation must happen before
        // rounding, even when the answer lies at the opposite exponent.
        let rows = [
            [f64::MAX, -f64::MAX, small, -small, 1., -1., -1., 1., 0.],
            [
                f64::MAX,
                -f64::MAX,
                -small.next_down(),
                small.next_down(),
                half,
                -half,
                -half,
                -half * 0.5,
                -0.,
            ],
            [-f64::MAX, f64::MAX, 0., 0., tiny, -tiny, 0., -tiny, 0.],
            [-f64::MAX, f64::MAX, 0., 0., 0., 0., 0., 0., 0.],
            [-tiny, tiny, 0., 0., 0., 0., 0., 0., 0.],
        ];
        let expected = [
            -tiny,
            tiny,
            tiny,
            -tiny,
            1_f64.next_up(),
            -1_f64.next_up(),
            -1.,
            1_f64.next_down(),
            0.,
        ];
        for size in [1, 2, 3, 6] {
            for reverse in [false, true] {
                for result in local::run(size, |rank| {
                    let peers = current().unwrap();
                    let mut columns = Columns::new();
                    for i in (rank..rows.len()).step_by(size) {
                        columns
                            .push(rows[if reverse { rows.len() - 1 - i } else { i }])
                            .unwrap();
                    }
                    columns.reduce(&*peers, LOST).unwrap()
                }) {
                    assert_eq!(result.map(f64::to_bits), expected.map(f64::to_bits));
                }
            }
        }
    }

    #[test]
    fn nonfinite_row_is_atomic_and_global_overflow_rejects_all() {
        for valid in local::run(3, |rank| {
            let peers = current().unwrap();
            let mut columns = Columns::new();
            for bad in [f64::NAN, f64::INFINITY, f64::NEG_INFINITY] {
                assert!(columns.push([1., bad]).is_err());
            }
            columns.push([rank as f64, 1.]).unwrap();
            assert_eq!(columns.reduce(&*peers, LOST).unwrap(), [3., 3.]);
            for sign in [1., -1.] {
                let mut huge = Columns::new();
                if rank != 1 {
                    huge.push([sign * f64::MAX]).unwrap();
                }
                assert!(huge.reduce(&*peers, LOST).is_err());
            }
            true
        }) {
            assert!(valid);
        }
    }
}
