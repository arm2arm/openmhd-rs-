//! Test-only magnetic jump detector on an unordered adjacency graph.
//! See benchmarks/m2/inclined-tube/recovery/pressure-contrast/PROTOCOL.md.
use crate::moving3::Result;
use mhd_core::{Vec3, dot};

pub(in crate::moving3) struct Choice {
    pub(in crate::moving3) strong: Vec<bool>,
    pub(in crate::moving3) restore: Vec<bool>,
}

/// Mark the strong side of a factor-two magnetic pressure transition.
/// Only cell fields and the two owner indices of each shared face enter.
pub(in crate::moving3) fn choose(field: &[Vec3], owners: &[[usize; 2]]) -> Result<Choice> {
    let mut power = Vec::with_capacity(field.len());
    for &b in field {
        let p = dot(b, b);
        if !p.is_finite() || (b != [0.; 3] && !p.is_normal()) {
            return Err("unrepresentable local magnetic pressure".into());
        }
        power.push(p);
    }
    let mut low = power.clone();
    let mut high = power.clone();
    for &[i, j] in owners {
        if i >= field.len() || j >= field.len() {
            return Err("unmatched magnetic face owner".into());
        }
        low[i] = low[i].min(power[j]);
        low[j] = low[j].min(power[i]);
        high[i] = high[i].max(power[j]);
        high[j] = high[j].max(power[i]);
    }
    let strong: Vec<_> = (0..field.len())
        .map(|i| {
            let half = 0.5 * high[i];
            low[i] < half && power[i] >= half
        })
        .collect();
    // The existing shared-face observer calls reverting to Drift "restore".
    let restore = owners
        .iter()
        .map(|&[i, j]| !(strong[i] || strong[j]))
        .collect();
    Ok(Choice { strong, restore })
}

#[test]
fn contrast() -> Result<()> {
    let chain = [[0, 1], [1, 2], [2, 3]];
    let null = choose(&[[0.; 3]; 4], &chain)?;
    assert_eq!(null.strong, [false; 4]);
    assert_eq!(null.restore, [true; 3]);
    let rotating = [[1., 0., 0.], [0., -1., 0.], [0., 0., 1.], [-1., 0., 0.]];
    assert_eq!(choose(&rotating, &chain)?.restore, [true; 3]);
    // The first cell sees a minimum exactly at half and remains unmarked.
    // The second is exactly at half but also sees a zero neighbor.
    let boundary = [[1., 1., 0.], [1., 0., 0.], [0.; 3], [0.; 3]];
    let choice = choose(&boundary, &chain)?;
    assert_eq!(choice.strong, [false, true, false, false]);
    assert_eq!(choice.restore, [false, false, true]);
    let tail = [2., 1., 0.5, 0.125].map(|x| [x, 0., 0.]);
    let choice = choose(&tail, &chain)?;
    assert_eq!(choice.strong, [true, false, false, false]);
    assert_eq!(choice.restore, [false, true, true]);
    Ok(())
}

#[test]
fn symmetry() -> Result<()> {
    let fields = [
        [1., -2., 0.5],
        [1., 1., 0.],
        [0., 0., 0.5],
        [0., 1., 0.],
        [0.; 3],
    ];
    let owners = [[0, 2], [1, 3], [0, 1], [4, 2], [3, 4]];
    let base = choose(&fields, &owners)?;
    assert!(base.restore.contains(&true) && base.restore.contains(&false));
    let rotated = fields.map(|[x, y, z]| [-8. * z, -8. * x, -8. * y]);
    let mut reversed = owners.map(|[i, j]| [j, i]);
    reversed.reverse();
    let other = choose(&rotated, &reversed)?;
    assert_eq!(base.strong, other.strong);
    assert!(base.restore.iter().eq(other.restore.iter().rev()));
    Ok(())
}

#[test]
fn invalid() {
    assert!(choose(&[[0.; 3]], &[[0, 1]]).is_err());
    for x in [f64::NAN, f64::INFINITY, f64::MAX, f64::MIN_POSITIVE] {
        assert!(choose(&[[x, 0., 0.]], &[]).is_err());
    }
}
