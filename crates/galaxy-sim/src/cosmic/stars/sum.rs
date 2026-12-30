//! Order-independent totals for positive masses and feedback reservoirs.
use super::CosmicError;
use mhd_parallel::peers::Peers;

// A binary64 number is an integer times 2^-1074. Its top bit is at most
// 2097. 68 base-2^32 digits also cover 64 bits of particle count. Each
// local digit fits in u32 before the reduction, so i32::MAX ranks plus
// carry fit in i64. Positive inputs only, checked before entry.
const DIGITS: usize = 68;
const MASK: i64 = 0xffff_ffff;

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
        let exponent = ((bits >> 52) & 0x7ff) as usize;
        let significand = bits & ((1 << 52) - 1) | (u64::from(exponent > 0) << 52);
        let shift = exponent.saturating_sub(1);
        let mut carry = (significand as u128) << (shift % 32);
        for digit in &mut words[shift / 32..DIGITS] {
            if carry == 0 {
                break;
            }
            carry += *digit as u128;
            *digit = (carry as i64) & MASK;
            carry >>= 32;
        }
    }
    if let Some(peers) = p {
        peers.sum(&mut words).map_err(|_| lost)?;
    }
    let digits = &mut words[..DIGITS];
    for i in 1..DIGITS {
        digits[i] += digits[i - 1] >> 32;
        digits[i - 1] &= MASK;
    }
    let Some(i) = digits.iter().rposition(|&n| n != 0) else {
        return Ok(if words[DIGITS] == 0 { -0.0 } else { 0.0 });
    };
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
    mass.is_finite().then_some(mass).ok_or(overflow)
}
