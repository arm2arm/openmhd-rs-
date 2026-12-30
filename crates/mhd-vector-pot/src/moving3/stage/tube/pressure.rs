//! Test-only magnetic jump detector on an unordered adjacency graph.
//! See benchmarks/m2/inclined-tube/recovery/pressure-contrast/PROTOCOL.md.
use crate::moving3::Result;
use mhd_core::{Vec3, dot};

pub(in crate::moving3) struct Choice {
    pub(in crate::moving3) marked: Vec<bool>,
    pub(in crate::moving3) restore: Vec<bool>,
}

fn pressure(field: &[Vec3]) -> Result<Vec<f64>> {
    let mut power = Vec::with_capacity(field.len());
    for &b in field {
        let p = dot(b, b);
        if !p.is_finite() || (b != [0.; 3] && !p.is_normal()) {
            return Err("unrepresentable local magnetic pressure".into());
        }
        power.push(p);
    }
    Ok(power)
}

// Each pass only reads its input. In-place propagation during a face
// traversal would depend on face ordering and change the stencil radius.
fn maxima(power: &[f64], owners: &[[usize; 2]]) -> Result<Vec<f64>> {
    let mut high = power.to_vec();
    for &[i, j] in owners {
        if i >= power.len() || j >= power.len() {
            return Err("unmatched magnetic face owner".into());
        }
        high[i] = high[i].max(power[j]);
        high[j] = high[j].max(power[i]);
    }
    Ok(high)
}

fn incident(marked: Vec<bool>, owners: &[[usize; 2]]) -> Choice {
    let restore = owners
        .iter()
        .map(|&[i, j]| !(marked[i] || marked[j]))
        .collect();
    Choice { marked, restore }
}

/// Historical one-sided pressure contrast.
pub(in crate::moving3) fn choose(field: &[Vec3], owners: &[[usize; 2]]) -> Result<Choice> {
    let power = pressure(field)?;
    let high = maxima(&power, owners)?;
    let mut low = power.clone();
    for &[i, j] in owners {
        low[i] = low[i].min(power[j]);
        low[j] = low[j].min(power[i]);
    }
    let strong: Vec<_> = (0..field.len())
        .map(|i| {
            let half = 0.5 * high[i];
            low[i] < half && power[i] >= half
        })
        .collect();
    Ok(incident(strong, owners))
}

/// Resolve both sides of a pressure drop near the local peak.
/// See benchmarks/m2/inclined-tube/recovery/pressure-interface/PROTOCOL.md.
pub(in crate::moving3) fn interface(field: &[Vec3], owners: &[[usize; 2]]) -> Result<Choice> {
    let power = pressure(field)?;
    let peak = maxima(&maxima(&power, owners)?, owners)?;
    let mut marked = vec![false; field.len()];
    for &[i, j] in owners {
        let low = power[i].min(power[j]);
        let high = power[i].max(power[j]);
        if low < 0.5 * high && high >= 0.5 * peak[i].max(peak[j]) {
            marked[i] = true;
            marked[j] = true;
        }
    }
    Ok(incident(marked, owners))
}

#[test]
fn contrast() -> Result<()> {
    let chain = [[0, 1], [1, 2], [2, 3]];
    let null = choose(&[[0.; 3]; 4], &chain)?;
    assert_eq!(null.marked, [false; 4]);
    assert_eq!(null.restore, [true; 3]);
    let rotating = [[1., 0., 0.], [0., -1., 0.], [0., 0., 1.], [-1., 0., 0.]];
    assert_eq!(choose(&rotating, &chain)?.restore, [true; 3]);
    // The first cell sees a minimum exactly at half and remains unmarked.
    // The second is exactly at half but also sees a zero neighbor.
    let boundary = [[1., 1., 0.], [1., 0., 0.], [0.; 3], [0.; 3]];
    let choice = choose(&boundary, &chain)?;
    assert_eq!(choice.marked, [false, true, false, false]);
    assert_eq!(choice.restore, [false, false, true]);
    let tail = [2., 1., 0.5, 0.125].map(|x| [x, 0., 0.]);
    let choice = choose(&tail, &chain)?;
    assert_eq!(choice.marked, [true, false, false, false]);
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
    assert_eq!(base.marked, other.marked);
    assert!(base.restore.iter().eq(other.restore.iter().rev()));
    Ok(())
}

#[test]
fn invalid() {
    assert!(choose(&[[0.; 3]], &[[0, 1]]).is_err());
    assert!(interface(&[[0.; 3]], &[[0, 1]]).is_err());
    for x in [f64::NAN, f64::INFINITY, f64::MAX, f64::MIN_POSITIVE] {
        assert!(choose(&[[x, 0., 0.]], &[]).is_err());
        assert!(interface(&[[x, 0., 0.]], &[]).is_err());
    }
}

#[test]
fn bounds() -> Result<()> {
    let chain = [[0, 1], [1, 2], [2, 3]];
    assert_eq!(interface(&[[0.; 3]; 4], &chain)?.restore, [true; 3]);
    let rotation = [[1., 0., 0.], [0., -1., 0.], [0., 0., 1.], [-1., 0., 0.]];
    assert_eq!(interface(&rotation, &chain)?.restore, [true; 3]);
    // The first drop is exactly two and does not qualify. The second
    // starts at half of the stencil peak and marks both its owners.
    let boundary = [[1., 1., 0.], [1., 0., 0.], [0.; 3], [0.; 3]];
    let c = interface(&boundary, &chain)?;
    assert_eq!(c.marked, [false, true, true, false]);
    assert_eq!(c.restore, [false; 3]);
    Ok(())
}

#[test]
fn reach() -> Result<()> {
    // At 2--3 the high point at 0 is two edges away. At 3--4 it
    // is out of reach, but cell 1 still sets the peak for that drop. Isolated cell 6 is never marked.
    let edges = [[0, 1], [1, 2], [2, 3], [3, 4], [4, 5]];
    let b = [4., 1., 1., 0.5, 0., 0., 10.].map(|x| [x, 0., 0.]);
    let c = interface(&b, &edges)?;
    assert_eq!(c.marked, [true, true, false, false, false, false, false]);
    let plateau = [4., 1., 1., 1., 0., 0., 10.].map(|x| [x, 0., 0.]);
    let c = interface(&plateau, &edges)?;
    assert_eq!(c.marked, [true, true, false, true, true, false, false]);
    let rotated = plateau.map(|[x, y, z]| [-8. * y, -8. * z, -8. * x]);
    let mut reversed = edges.map(|[i, j]| [j, i]);
    reversed.reverse();
    let other = interface(&rotated, &reversed)?;
    assert_eq!(c.marked, other.marked);
    assert!(c.restore.iter().eq(other.restore.iter().rev()));
    Ok(())
}
