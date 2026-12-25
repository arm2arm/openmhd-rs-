//! Sorted planes that meet at a vertex. Cutting a cell copies its vertices
//! many times, so the usual three or four planes live inline.
use std::ops::Deref;

const INLINE: usize = 6;

#[derive(Clone)]
pub(super) enum Support {
    Inline { len: usize, data: [usize; INLINE] },
    Heap(Vec<usize>),
}

impl Default for Support {
    fn default() -> Self {
        Self::Inline {
            len: 0,
            data: [0; INLINE],
        }
    }
}

impl Deref for Support {
    type Target = [usize];

    fn deref(&self) -> &[usize] {
        match self {
            Self::Inline { len, data } => &data[..*len],
            Self::Heap(planes) => planes,
        }
    }
}

impl Support {
    /// Adds a plane in order, unless it is present.
    pub(super) fn insert(&mut self, plane: usize) {
        let Err(at) = self.binary_search(&plane) else {
            return;
        };
        match self {
            Self::Inline { len, data } if *len < INLINE => {
                data.copy_within(at..*len, at + 1);
                data[at] = plane;
                *len += 1;
            }
            Self::Inline { data, .. } => {
                let mut planes = data.to_vec();
                planes.insert(at, plane);
                *self = Self::Heap(planes);
            }
            Self::Heap(planes) => planes.insert(at, plane),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn planes_stay_sorted_and_unique_across_the_inline_limit() {
        let mut support = Support::default();
        let mut expected = Vec::new();
        for k in 0..40 {
            let plane = 17 * k % 23;
            support.insert(plane);
            expected.push(plane);
            expected.sort_unstable();
            expected.dedup();
            assert_eq!(support[..], expected);
            assert_eq!(support.clone()[..], expected);
        }
        assert!(matches!(support, Support::Heap(_)));
    }
}
