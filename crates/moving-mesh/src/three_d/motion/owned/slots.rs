/// Both inputs are sorted and unique. Retain one row when the same
/// face is both an incident face and a locally assigned flux job.
pub(super) fn union(mut a: &[usize], mut b: &[usize]) -> Vec<usize> {
    let mut ids = Vec::with_capacity(a.len() + b.len());
    while let ([x, left @ ..], [y, right @ ..]) = (a, b) {
        ids.push(*x.min(y));
        if x <= y {
            a = left;
        }
        if y <= x {
            b = right;
        }
    }
    ids.extend_from_slice(a);
    ids.extend_from_slice(b);
    ids
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn incident_and_producer_union_is_canonical() {
        assert_eq!(union(&[1, 5, 6], &[0, 1, 4, 6, 8]), [0, 1, 4, 5, 6, 8]);
        assert_eq!(union(&[], &[1, 2]), [1, 2]);
        assert_eq!(union(&[7], &[]), [7]);
        assert!(union(&[], &[]).is_empty());
    }
}
