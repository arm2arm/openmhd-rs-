//! Ordered accumulation of sparse vector contributions from independent cells or faces.
use mhd_io::{Decoder, Encoder};
use moving_mesh::{
    parallel::{self, layout::Layout},
    three_d::{Vec3, fit::FitError3},
};
use std::num::NonZeroUsize;

pub(super) type Contributions = Vec<(usize, Vec3)>;

fn commit(out: &mut [Vec3], entries: Contributions) -> Result<(), FitError3> {
    for (j, value) in entries {
        let target = out.get_mut(j).ok_or(FitError3::InvalidSample)?;
        for (sum, term) in target.iter_mut().zip(value) {
            *sum += term;
        }
    }
    Ok(())
}

fn finish(out: Vec<Vec3>) -> Result<Vec<Vec3>, FitError3> {
    if out.iter().flatten().all(|v| v.is_finite()) {
        Ok(out)
    } else {
        Err(FitError3::NonFinite)
    }
}

pub(super) fn local(
    n: usize,
    jobs: usize,
    compute: impl Fn(usize) -> Result<Contributions, FitError3> + Sync + Send,
) -> Result<Vec<Vec3>, FitError3> {
    let mut out = vec![[0.; 3]; n];
    parallel::visit_ordered(
        jobs,
        NonZeroUsize::new(64).unwrap(),
        NonZeroUsize::MIN,
        compute,
        |_, result| commit(&mut out, result?),
    )?;
    finish(out)
}

pub(super) fn ranked<L: Layout>(
    n: usize,
    owners: &[usize],
    layout: &L,
    compute: impl Fn(usize) -> Result<Contributions, FitError3> + Sync + Send,
) -> Result<Vec<Vec3>, String> {
    exchange(n, owners, layout, compute, false)?.ok_or_else(|| "missing operator rows".into())
}

pub(super) fn ranked_to_root<L: Layout>(
    n: usize,
    owners: &[usize],
    layout: &L,
    compute: impl Fn(usize) -> Result<Contributions, FitError3> + Sync + Send,
) -> Result<Option<Vec<Vec3>>, String> {
    exchange(n, owners, layout, compute, true)
}

fn exchange<L: Layout>(
    n: usize,
    owners: &[usize],
    layout: &L,
    compute: impl Fn(usize) -> Result<Contributions, FitError3> + Sync + Send,
    root_only: bool,
) -> Result<Option<Vec<Vec3>>, String> {
    let mut out = (!root_only || layout.rank() == 0).then(|| vec![[0.; 3]; n]);
    for (window, ranks) in owners.chunks(64).enumerate() {
        let encode = |j| {
            let entries = compute(64 * window + j).map_err(|e| e.to_string())?;
            let mut e = Encoder::new();
            e.usize(entries.len());
            for (cell, v) in entries {
                e.usize(cell);
                e.floats(&v);
            }
            Ok(e.finish())
        };
        let packets = if root_only {
            layout.packets_to_root(ranks, encode)?
        } else {
            Some(layout.packets(ranks, encode)?)
        };
        let added = match (out.as_mut(), packets) {
            (Some(out), Some(packets)) if packets.len() == ranks.len() => append(out, packets),
            (None, None) => Ok(()),
            _ => Err("incomplete or misrouted operator packets".into()),
        };
        if root_only {
            layout.agree_result(added)?;
        } else {
            added?;
        }
    }
    let result = out.map(finish).transpose().map_err(|e| e.to_string());
    if root_only {
        layout.agree_result(result)
    } else {
        result
    }
}

fn append(out: &mut [Vec3], packets: Vec<Vec<u8>>) -> Result<(), String> {
    for packet in packets {
        let mut d = Decoder::new(&packet);
        let count = d.count(32)?;
        let entries = (0..count)
            .map(|_| Ok((d.usize()?, d.floats()?)))
            .collect::<Result<_, String>>()?;
        d.finish()?;
        commit(out, entries).map_err(|e| e.to_string())?;
    }
    Ok(())
}
