//! Sweep corrections of peers that each know the faces of their own cells.
//!
//! The corrections need one solve on the graph of all cells. Each peer builds
//! the rows of its own cells and shares them, so nobody has to sort the edges of
//! the whole box again. Each repeats the short solve and corrects its own faces.
//! All numbers have the bits of [`super::balance_alone`].
use super::lattice::{self, Average, Offsets};
use super::sparse::GroundedGraph;
use super::*;
use std::num::NonZeroUsize;

/// Own rows in one message: the offsets of the average, then defect, volume
/// scale and number of entries of each cell, all weights, and all columns,
/// two in a word.
fn message(own: &Range<usize>, cells: &Cells, edges: &[Edge], side: usize) -> Vec<f64> {
    let rows = |e: &Edge| {
        [(e.left, e.right, e.raw), (e.right, e.left, -e.raw)]
            .into_iter()
            .filter(|row| own.contains(&row.0))
            .map(|(i, j, raw)| (i - own.start, j, raw))
    };
    let mut ends = vec![0; own.len() + 1];
    let mut flux = vec![Sum::default(); own.len()];
    let mut scales = cells.scales[own.clone()].to_vec();
    for (i, _, raw) in edges.iter().flat_map(rows) {
        ends[i + 1] += 1;
        flux[i].add(raw);
        scales[i] += raw.abs();
    }
    for i in 0..own.len() {
        ends[i + 1] += ends[i];
    }
    let mut next = ends.clone();
    let count = ends[own.len()];
    let (mut weights, mut columns) = (vec![0.; count], vec![0_u32; count]);
    for e in edges {
        for (i, j, _) in rows(e) {
            weights[next[i]] = e.weight;
            columns[next[i]] = j as u32;
            next[i] += 1;
        }
    }
    let mine = edges.iter().filter(|e| own.contains(&e.left));
    let mut out = Offsets::of(side, mine).0.to_vec();
    for (k, i) in own.clone().enumerate() {
        out.push(cells.change[i] - flux[k].get());
        out.push(scales[k]);
        out.push((ends[k + 1] - ends[k]) as f64);
    }
    out.extend(weights);
    out.extend(columns.chunks(2).map(|pair| {
        let high = pair.get(1).copied().unwrap_or(0);
        f64::from_bits(u64::from(high) << 32 | u64::from(pair[0]))
    }));
    out
}

/// The graph of all cells.
struct Whole {
    offsets: Offsets,
    defect: Vec<f64>,
    scales: Vec<f64>,
    ends: Vec<usize>,
    entries: Vec<(u32, f64)>,
}

impl Whole {
    fn read(messages: &[Vec<f64>], n: usize) -> Option<Self> {
        let size = messages.len();
        let mut whole = Self {
            offsets: Offsets::default(),
            defect: Vec::with_capacity(n),
            scales: Vec::with_capacity(n),
            ends: Vec::with_capacity(n + 1),
            entries: Vec::new(),
        };
        whole.ends.push(0);
        let mut rows = Vec::with_capacity(size);
        for (r, message) in messages.iter().enumerate() {
            let (offsets, rest) = message.split_at_checked(whole.offsets.0.len())?;
            whole
                .offsets
                .0
                .iter_mut()
                .zip(offsets)
                .for_each(|(a, b)| *a += b);
            let (cells, rest) = rest.split_at_checked(3 * peers::range(r, size, n).len())?;
            let start = *whole.ends.last()?;
            for &[defect, scale, count] in cells.as_chunks::<3>().0 {
                whole.defect.push(defect);
                whole.scales.push(scale);
                whole.ends.push(whole.ends.last()? + count as usize);
            }
            let count = whole.ends.last()? - start;
            let (weights, columns) = rest.split_at_checked(count)?;
            if columns.len() != count.div_ceil(2) {
                return None;
            }
            rows.push((weights, columns));
        }
        whole.entries = vec![(0, 0.); *whole.ends.last()?];
        let mut rest = &mut whole.entries[..];
        let mut parts = Vec::with_capacity(size);
        for (weights, columns) in rows {
            let (part, more) = rest.split_at_mut(weights.len());
            parts.push((part, weights, columns));
            rest = more;
        }
        mhd_parallel::update_indexed(
            &mut parts,
            NonZeroUsize::MIN,
            |_, (part, weights, columns)| {
                for (k, (slot, &weight)) in part.iter_mut().zip(*weights).enumerate() {
                    *slot = ((columns[k / 2].to_bits() >> (32 * (k % 2))) as u32, weight);
                }
            },
        );
        (whole.defect.len() == n && whole.entries.iter().all(|e| (e.0 as usize) < n))
            .then_some(whole)
    }

    fn connected(&self) -> bool {
        let mut seen = vec![false; self.defect.len()];
        let mut found = vec![0];
        seen[0] = true;
        let mut current = 0;
        while let Some(&i) = found.get(current) {
            for &(j, _) in &self.entries[self.ends[i]..self.ends[i + 1]] {
                if !std::mem::replace(&mut seen[j as usize], true) {
                    found.push(j as usize);
                }
            }
            current += 1;
        }
        found.len() == self.defect.len()
    }
}

/// The corrections of `edges`, those of the cells in `own` in key order.
/// `None` in every peer if the cells form no lattice or no connected graph.
/// Every peer returns an error if one has no edges after an error of its own.
pub(super) fn balance(
    peers: &dyn Peers,
    own: &Range<usize>,
    cells: &Cells,
    edges: Option<&[Edge]>,
    refine_above: f64,
) -> Result<Option<Balance>, SweepError3> {
    let failed = || SweepError3::Distribution("sweeps of a peer".into());
    let n = cells.owners.len();
    let Some(side) = lattice::side(n) else {
        mhd_parallel::profile::metric("sweep.fallback.no_lattice", 1);
        return Ok(None);
    };
    let out = edges.map_or_else(Vec::new, |edges| message(own, cells, edges, side));
    let messages = peers::share(peers, out).map_err(SweepError3::Distribution)?;
    if messages.iter().any(Vec::is_empty) {
        return Err(failed());
    }
    let edges = edges.ok_or_else(failed)?;
    let whole = Whole::read(&messages, n).ok_or_else(failed)?;
    if mhd_parallel::profile::active() {
        use mhd_parallel::profile::{capacity, metric};
        metric(
            "tmp.full.sweep_messages",
            messages.iter().map(capacity).sum(),
        );
        metric("tmp.full.sweep_entries", capacity(&whole.entries));
        metric("tmp.full.sweep_ends", capacity(&whole.ends));
        metric("tmp.full.sweep_defect", capacity(&whole.defect));
        metric("tmp.full.sweep_scales", capacity(&whole.scales));
        metric("sweep_entries", whole.entries.len());
    }
    drop(messages);
    let Some(average) = Average::new(side, &whole.offsets) else {
        mhd_parallel::profile::metric("sweep.fallback.no_average", 1);
        return Ok(None);
    };
    if !whole.connected() {
        mhd_parallel::profile::metric("sweep.fallback.disconnected", 1);
        return Ok(None);
    }
    let Whole {
        defect,
        scales,
        ends,
        entries,
        ..
    } = whole;
    let max_raw_relative_defect = cells.worst(&defect);
    let every = 0..n;
    let residual = compatible(cells.owners[0], every.clone(), &defect, &scales)?;
    let graph = GroundedGraph::from_rows(ends, entries)?;
    let Some(mut lambda) = lattice::solve(&defect, &graph, &average)? else {
        mhd_parallel::profile::metric("sweep.fallback.lattice_solve", 1);
        return Ok(None);
    };
    let mut corrections = vec![0.; edges.len()];
    let mut refinements = 0;
    let max_corrected_relative_defect = loop {
        let mut flux = vec![Sum::default(); own.len()];
        for (e, correction) in edges.iter().zip(&mut corrections) {
            let more = e.weight * (lambda[e.left] - lambda[e.right]);
            *correction = if refinements == 0 {
                more
            } else {
                *correction + more
            };
            let sweep = e.raw + *correction;
            for (i, sweep) in [(e.left, sweep), (e.right, -sweep)] {
                if own.contains(&i) {
                    flux[i - own.start].add(sweep);
                }
            }
        }
        let mine = own.clone().zip(flux);
        let mine = mine.map(|(i, f)| cells.change[i] - f.get()).collect();
        let write = |v: &f64, out: &mut Vec<f64>| out.push(*v);
        let mut remainder =
            peers::share_rows(peers, n, Some(mine), write, |w| w.float()).ok_or_else(failed)?;
        if let Some(worst) = cells.closed(&remainder, refine_above, refinements)? {
            break worst;
        }
        refinements += 1;
        spread(&mut remainder);
        compatible(cells.owners[0], every.clone(), &remainder, &scales)?;
        lambda = match lattice::solve(&remainder, &graph, &average)? {
            Some(lambda) => lambda,
            None => {
                mhd_parallel::profile::metric("sweep.fallback.refinement", 1);
                return Ok(None);
            }
        };
    };
    let mut largest = [cells.largest_correction(edges, &corrections)];
    peers
        .most(&mut largest)
        .map_err(SweepError3::Distribution)?;
    mhd_parallel::profile::metric("sweep.global.shared_rows", 1);
    Ok(Some(Balance {
        corrections,
        components: vec![ComponentSweep3 {
            anchor: cells.owners[0],
            count: n,
            raw_compatibility_residual: residual,
            grounded_condition_inf: f64::NAN,
        }],
        max_raw_relative_defect,
        max_corrected_relative_defect,
        max_relative_face_correction: largest[0],
    }))
}

#[cfg(test)]
mod tests {
    use super::*;
    use galaxy_types::EntityId;

    /// Cells with a change of volume that needs corrections, on a lattice
    /// whose cells `name` puts in some order.
    fn case(n: usize, name: impl Fn(usize) -> usize) -> (Cells, Vec<Edge>) {
        let (edges, defect) = lattice::tests::graph(n, name);
        let count = defect.len();
        let cells = Cells {
            owners: (0..count)
                .map(|i| CellId::new(EntityId::new(3, i as u64)))
                .collect(),
            change: defect.iter().map(|d| 1e-3 * d).collect(),
            scales: vec![2.; count],
            largest: vec![1.; count],
            smallest: vec![0.5; count],
        };
        (cells, edges)
    }

    fn shared(cells: &Cells, edges: &[Edge], size: usize) -> Vec<Option<Vec<(usize, u64)>>> {
        peers::local::run(size, |rank| {
            let own = peers::range(rank, size, cells.owners.len());
            let touches = |e: &Edge| own.contains(&e.left) || own.contains(&e.right);
            let at: Vec<_> = (0..edges.len()).filter(|&k| touches(&edges[k])).collect();
            let mine: Vec<_> = at.iter().map(|&k| edges[k]).collect();
            let peers = peers::current().unwrap();
            let found = balance(&*peers, &own, cells, Some(&mine), 0.).unwrap()?;
            let bits = found.corrections.iter().map(|c| c.to_bits());
            Some(at.into_iter().zip(bits).collect())
        })
    }

    #[test]
    fn peers_find_the_corrections_of_one_process() {
        let (cells, edges) = case(9, |i| i);
        let local = None::<(&Partition, &LocalLayout)>;
        let alone = balance_alone(&cells, &edges, local, 0., false).unwrap();
        for size in [2, 5] {
            for found in shared(&cells, &edges, size) {
                for (k, bits) in found.unwrap() {
                    assert_eq!(bits, alone.corrections[k].to_bits());
                }
            }
        }
    }

    #[test]
    fn peers_agree_to_leave_other_graphs_to_the_complete_solve() {
        let mut order: Vec<_> = (0..729).collect();
        order.sort_by_key(|i| (31 * i * i + 17 * i) % 1009);
        let (cells, edges) = case(9, |i| order[i]);
        assert!(shared(&cells, &edges, 3).iter().all(Option::is_none));
        // Two halves without a face between them.
        let (cells, mut edges) = case(10, |i| i);
        let half = |i: usize| i / 500;
        edges.retain(|e| half(e.left) == half(e.right));
        assert!(shared(&cells, &edges, 3).iter().all(Option::is_none));
        // No cubic number of cells.
        let (mut cells, _) = case(8, |i| i);
        cells.owners.pop();
        assert!(shared(&cells, &[], 2).iter().all(Option::is_none));
    }

    #[test]
    fn an_error_of_one_peer_reaches_all() {
        let (cells, edges) = case(8, |i| i);
        for failed in peers::local::run(3, |rank| {
            let own = peers::range(rank, 3, 512);
            let mine = (rank != 1).then_some(&edges[..]);
            let peers = peers::current().unwrap();
            balance(&*peers, &own, &cells, mine, 0.).is_err()
        }) {
            assert!(failed);
        }
    }
}
