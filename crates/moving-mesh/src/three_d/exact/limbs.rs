//! Little-endian 32-bit limbs for one dyadic significand. Short values
//! live inline, so the frequent small products and sums of the kinetic
//! predicates need no heap allocation. Longer values move to a vector.
//! The storage changes neither the limb values nor their length.
use std::{
    fmt,
    ops::{Deref, DerefMut},
};

/// Covers the coefficient sizes of the owner-path minors on the
/// registered C02 windows. Longer values use the heap.
const INLINE: usize = 16;

#[derive(Clone)]
pub(super) enum Limbs {
    Inline { len: u8, data: [u32; INLINE] },
    Heap(Vec<u32>),
}

impl Limbs {
    pub(super) const fn new() -> Self {
        Self::Inline {
            len: 0,
            data: [0; INLINE],
        }
    }

    pub(super) fn with_capacity(capacity: usize) -> Self {
        if capacity <= INLINE {
            Self::new()
        } else {
            Self::Heap(Vec::with_capacity(capacity))
        }
    }

    pub(super) fn zeroed(len: usize) -> Self {
        if len <= INLINE {
            Self::Inline {
                len: len as u8,
                data: [0; INLINE],
            }
        } else {
            Self::Heap(vec![0; len])
        }
    }

    pub(super) fn from_slice(words: &[u32]) -> Self {
        let mut limbs = Self::with_capacity(words.len());
        for &word in words {
            limbs.push(word);
        }
        limbs
    }

    pub(super) fn push(&mut self, word: u32) {
        match self {
            Self::Inline { len, data } if usize::from(*len) < INLINE => {
                data[usize::from(*len)] = word;
                *len += 1;
            }
            Self::Inline { data, .. } => {
                let mut words = Vec::with_capacity(2 * INLINE);
                words.extend_from_slice(data);
                words.push(word);
                *self = Self::Heap(words);
            }
            Self::Heap(words) => words.push(word),
        }
    }

    pub(super) fn pop(&mut self) -> Option<u32> {
        match self {
            Self::Inline { len, data } => {
                let last = usize::from(*len).checked_sub(1)?;
                *len -= 1;
                Some(data[last])
            }
            Self::Heap(words) => words.pop(),
        }
    }

    /// Discard the `count` least significant limbs.
    pub(super) fn remove_low(&mut self, count: usize) {
        let len = self.len();
        self.copy_within(count..len, 0);
        match self {
            Self::Inline { len: stored, .. } => *stored = (len - count) as u8,
            Self::Heap(words) => words.truncate(len - count),
        }
    }
}

impl Deref for Limbs {
    type Target = [u32];
    fn deref(&self) -> &[u32] {
        match self {
            Self::Inline { len, data } => &data[..usize::from(*len)],
            Self::Heap(words) => words,
        }
    }
}

impl DerefMut for Limbs {
    fn deref_mut(&mut self) -> &mut [u32] {
        match self {
            Self::Inline { len, data } => &mut data[..usize::from(*len)],
            Self::Heap(words) => words,
        }
    }
}

impl fmt::Debug for Limbs {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_list().entries(self.iter()).finish()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn inline_and_spilled_limbs_keep_order_and_length() {
        let mut limbs = Limbs::new();
        let reference: Vec<u32> = (1..=2 * INLINE as u32 + 3).collect();
        for (i, &word) in reference.iter().enumerate() {
            limbs.push(word);
            assert_eq!(&limbs[..], &reference[..=i]);
            assert_eq!(matches!(limbs, Limbs::Heap(_)), i >= INLINE);
        }
        limbs.remove_low(INLINE + 1);
        assert_eq!(&limbs[..], &reference[INLINE + 1..]);
        assert_eq!(limbs.pop(), reference.last().copied());

        for len in [0, 1, INLINE - 1, INLINE] {
            let words: Vec<u32> = (0..len as u32)
                .map(|w| w.wrapping_mul(0x9e37_79b9))
                .collect();
            let mut inline = Limbs::from_slice(&words);
            assert!(matches!(inline, Limbs::Inline { .. }));
            assert_eq!(&inline[..], &words[..]);
            assert_eq!(&Limbs::zeroed(len)[..], &vec![0; len][..]);
            inline.remove_low(len / 2);
            assert_eq!(&inline[..], &words[len / 2..]);
            while inline.pop().is_some() {}
            assert!(inline.is_empty() && inline.pop().is_none());
        }
        assert!(matches!(Limbs::zeroed(INLINE + 1), Limbs::Heap(_)));
        assert_eq!(format!("{:?}", Limbs::from_slice(&[3, 1])), "[3, 1]");
    }
}
