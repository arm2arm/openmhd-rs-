//! Compute each smooth limiter once. Neighbouring cells receive its
//! limited gradient directly from the owner.
use super::*;
use mhd_io::{Decoder, Encoder, digest};

type Slope = [Vec3; 3];

struct Plan {
    send: Vec<Vec<usize>>,
    recv: Vec<Vec<usize>>,
}

impl Plan {
    /// One row per real donor and destination, even for multiple images.
    /// The numerical limiter still visits every individual incidence.
    fn build(op: &SharedFaceCurl3, r: routing::Route<'_>, donors: &[usize]) -> Result<Self> {
        let rank = r.transport.local_rank();
        let size = r.transport.rank_count().get();
        let ids = op.targets().ok_or("missing limiter owners")?;
        let mesh = op.mesh();
        if rank >= size
            || r.cells.len() != mesh.cells().len()
            || !ids
                .iter()
                .copied()
                .eq((0..r.cells.len()).filter(|&i| r.cells[i] == rank))
            || !donors
                .iter()
                .copied()
                .eq((0..r.cells.len()).filter(|&i| op.donor(i)))
        {
            return Err("unmatched limiter cut".into());
        }
        let mut send = vec![Vec::new(); size];
        let mut recv = vec![Vec::new(); size];
        for &i in ids {
            for &(j, forward) in mesh.incidences(i) {
                let f = mesh.endpoints_at(j);
                let peer = if forward {
                    f.right.ok_or("incomplete limiter face")?
                } else {
                    f.left
                };
                let dest = r.cells[peer];
                if dest >= size || !op.donor(peer) {
                    return Err("missing limiter neighbour".into());
                }
                if dest != rank && send[dest].last() != Some(&i) {
                    send[dest].push(i);
                }
            }
        }
        for &i in donors {
            let from = r.cells[i];
            if from != rank {
                recv.get_mut(from).ok_or("invalid limiter source")?.push(i);
            }
        }
        Ok(Self { send, recv })
    }
}

/// Bind the exact float bits to this route, trajectory and substep. Omit
/// empty packets, including the loopback on a purely local cell.
fn encode(
    key: &[u8; 32],
    from: usize,
    to: usize,
    ids: &[usize],
    slots: &[usize],
    rows: &[Slope],
) -> Vec<u8> {
    if ids.is_empty() {
        return Vec::new();
    }
    let mut w = Encoder::new();
    w.u64(u64::from_le_bytes(*b"OMHSLOP1"));
    w.usize(from);
    w.usize(to);
    for &i in ids {
        w.usize(i);
        for v in rows[slots[i]] {
            w.floats(&v);
        }
    }
    let mut data = w.finish();
    data.extend_from_slice(&digest(&[key, &data]));
    data
}

fn decode(
    key: &[u8; 32],
    from: usize,
    to: usize,
    ids: &[usize],
    data: &[u8],
    slots: &[usize],
    rows: &mut [Slope],
) -> Result<()> {
    if ids.is_empty() && data.is_empty() {
        return Ok(());
    }
    if ids.is_empty() || data.len() < 56 {
        return Err("wrong magnetic slope coverage".into());
    }
    let (body, seal) = data.split_at(data.len() - 32);
    let mut d = Decoder::new(body);
    if digest(&[key, body]) != seal
        || d.take(8)? != b"OMHSLOP1"
        || d.usize()? != from
        || d.usize()? != to
    {
        return Err("changed or stale magnetic slope packet".into());
    }
    for &i in ids {
        if d.usize()? != i {
            return Err("wrong magnetic slope ordinal".into());
        }
        for v in &mut rows[slots[i]] {
            *v = d.floats()?;
            if !v.iter().all(|x| x.is_finite()) {
                return Err("nonfinite magnetic slope".into());
            }
        }
    }
    d.finish()?;
    Ok(())
}

pub(super) fn exchange(
    op: &SharedFaceCurl3,
    r: routing::Route<'_>,
    trajectory: [u8; 32],
    donors: &[usize],
    slots: &[usize],
    evaluate: impl Fn(usize) -> Slope + Sync + Send,
) -> Result<(Vec<Slope>, [usize; 4])> {
    let layout = r.transport;
    let rank = layout.local_rank();
    let plan = Plan::build(op, r, donors);
    layout.agree_bytes(&[u8::from(plan.is_ok())])?;
    let plan = plan?;
    let ids = op.targets().ok_or("missing limiter targets")?;
    let local = parallel::map(ids.len(), |k| evaluate(ids[k]));
    let valid = local.iter().flatten().flatten().all(|x| x.is_finite());
    layout.agree_bytes(&[u8::from(valid)])?;
    if !valid {
        return Err("nonfinite owner slope".into());
    }
    let mut rows = vec![[[0.; 3]; 3]; donors.len()];
    for (&i, value) in ids.iter().zip(local) {
        rows[slots[i]] = value;
    }
    let key = digest(&[
        b"moving-owner-slopes-v1",
        &r.tick.to_le_bytes(),
        &trajectory,
    ]);
    let send: Vec<_> = plan
        .send
        .iter()
        .enumerate()
        .map(|(to, list)| encode(&key, rank, to, list, slots, &rows))
        .collect();
    let received = layout.direct_messages(&send);
    let checked = (|| -> Result<()> {
        let received = received?;
        if received.len() != plan.recv.len() {
            return Err("incomplete magnetic slope sources".into());
        }
        for (from, (list, packet)) in plan.recv.iter().zip(&received).enumerate() {
            decode(&key, from, rank, list, packet, slots, &mut rows)?;
        }
        Ok(())
    })();
    layout.agree_bytes(&[u8::from(checked.is_ok())])?;
    checked?;
    let counts = [
        ids.len(),
        donors.len(),
        plan.send.iter().map(Vec::len).sum(),
        plan.recv.iter().map(Vec::len).sum(),
    ];
    Ok((rows, counts))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn slope_delivery_checks_exact_bits_order_clock_and_destination() -> Result<()> {
        let key = [7; 32];
        let slots = [usize::MAX, 1, usize::MAX, 0];
        let mut src = [[[1.25; 3]; 3], [[-0.; 3]; 3]];
        let wire = encode(&key, 0, 3, &[1, 3], &slots, &src);
        let mut dst = [[[0.; 3]; 3]; 2];
        decode(&key, 0, 3, &[1, 3], &wire, &slots, &mut dst)?;
        assert_eq!(dst, src);
        assert!(dst[1][0][0].is_sign_negative());
        assert!(decode(&key, 0, 3, &[1, 3], &[], &slots, &mut dst).is_err());
        assert!(decode(&key, 0, 3, &[], &wire, &slots, &mut dst).is_err());
        assert!(decode(&key, 0, 3, &[3, 1], &wire, &slots, &mut dst).is_err());
        assert!(decode(&key, 0, 3, &[1], &wire, &slots, &mut dst).is_err());
        assert!(decode(&[8; 32], 0, 3, &[1, 3], &wire, &slots, &mut dst).is_err());
        assert!(decode(&key, 0, 2, &[1, 3], &wire, &slots, &mut dst).is_err());
        assert!(decode(&key, 1, 3, &[1, 3], &wire, &slots, &mut dst).is_err());
        let mut damaged = wire;
        damaged[32] ^= 1;
        assert!(decode(&key, 0, 3, &[1, 3], &damaged, &slots, &mut dst).is_err());
        src[0][1][2] = f64::NAN;
        let bad = encode(&key, 0, 3, &[1, 3], &slots, &src);
        assert!(decode(&key, 0, 3, &[1, 3], &bad, &slots, &mut dst).is_err());
        decode(&key, 0, 3, &[], &[], &[], &mut [])?;
        Ok(())
    }
}
