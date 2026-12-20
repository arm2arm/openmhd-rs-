//! Predicted A and phi for a mixed tick on an unchanged incidence graph.
//! Derive subscriptions from the checked parent stencil keys.
//! Never depend on a rank having the current fit for a remote cell.
use super::*;
use parallel::halo::RowRoutes;

/// Derive all receiver lists from the canonical graph, including on idle ranks.
pub(super) fn expand(op: &SharedFaceCurl3, previous: &[Vec<usize>]) -> Result<Vec<Vec<usize>>> {
    let mesh = op.mesh();
    if mesh.cells().len() != previous.len() {
        return Err("unmatched potential and gas catalogues".into());
    }
    let mut next = previous.to_vec();
    for f in mesh.face_endpoints() {
        let r = f.right.ok_or("incomplete periodic potential face")?;
        next[f.left].extend_from_slice(&previous[r]);
        next[r].extend_from_slice(&previous[f.left]);
    }
    for ranks in &mut next {
        ranks.sort_unstable();
        ranks.dedup();
    }
    Ok(next)
}

/// A physical curl and its geometric derivative use endpoint fits.
/// Include the centre, even when absent from its own fit, and each
/// gas shadow's own potential and cleaning scalar.
pub(super) fn samples(
    op: &SharedFaceCurl3,
    gas: &HaloPlan,
    targets: &[Vec<usize>],
) -> Result<HaloPlan> {
    if targets.len() != op.mesh().cells().len() || targets.len() != gas.owners().len() {
        return Err("unmatched potential target and gas catalogues".into());
    }
    let rings = (0..targets.len())
        .map(|i| op.routing_ring(i))
        .collect::<Option<Vec<_>>>();
    if let Some(graph) = rings {
        // Gas shadows need their own A and phi even outside a local fit.
        let shadows =
            (0..targets.len()).flat_map(|i| gas.receivers(i).iter().map(move |&r| (i, r)));
        let needs = grouped(&graph, targets).chain(shadows);
        return Ok(HaloPlan::new(gas.owners().to_vec(), needs)?);
    }
    explicit_samples(op, gas, targets)
}

fn explicit_samples(
    op: &SharedFaceCurl3,
    gas: &HaloPlan,
    targets: &[Vec<usize>],
) -> Result<HaloPlan> {
    let needs = targets.iter().enumerate().flat_map(|(i, ranks)| {
        let samples = std::iter::once(i).chain(op.routing_owners(i));
        samples
            .flat_map(move |j| ranks.iter().map(move |&rank| (j, rank)))
            .chain(gas.receivers(i).iter().map(move |&rank| (i, rank)))
    });
    Ok(HaloPlan::new(gas.owners().to_vec(), needs)?)
}

/// Compute the union of receiver sets, never coefficients. Each ordinal
/// of a periodic neighbour denotes the same transferable state in every
/// image. Each request includes its centre. Starting a depth-two request
/// one round later than a depth-three request gives precisely its radius,
/// even if both requests reach the same cell along different paths.
fn grouped<'a>(
    graph: &'a [(u8, &'a [usize])],
    targets: &[Vec<usize>],
) -> impl Iterator<Item = (usize, usize)> + 'a {
    use std::collections::BTreeMap;
    let mut groups = BTreeMap::<usize, Vec<(usize, u64)>>::new();
    for (i, ranks) in targets.iter().enumerate() {
        for &rank in ranks {
            let group = groups.entry(rank / 64).or_default();
            if group.last().is_none_or(|&(j, _)| j != i) {
                group.push((i, 0));
            }
            group.last_mut().expect("group seeded").1 |= 1u64 << (rank % 64);
        }
    }

    // Only the active rows of each word are visited. Do not allocate an
    // Ncells by Nranks bitmap or scan every cell for each group of 64.
    let mut current = vec![0u64; graph.len()];
    let mut next = vec![0u64; graph.len()];
    let mut active = Vec::new();
    let mut touched = Vec::new();
    groups.into_iter().flat_map(move |(word, seeds)| {
        let depth = seeds.iter().map(|&(i, _)| graph[i].0).max().unwrap_or(0);
        for remaining in (1..=depth).rev() {
            for &(i, mask) in &seeds {
                if graph[i].0 == remaining {
                    if current[i] == 0 {
                        active.push(i);
                    }
                    current[i] |= mask;
                }
            }
            for &i in &active {
                let bits = current[i];
                for &j in graph[i].1 {
                    if next[j] == 0 {
                        touched.push(j);
                    }
                    next[j] |= bits;
                }
            }
            // Merge only after the whole round. In-place propagation
            // would make the radius depend on the input order.
            for j in touched.drain(..) {
                if current[j] == 0 {
                    active.push(j);
                }
                current[j] |= std::mem::take(&mut next[j]);
            }
        }
        let rows: Vec<_> = active
            .drain(..)
            .map(|i| (i, std::mem::take(&mut current[i])))
            .collect();
        rows.into_iter().flat_map(move |(i, mut bits)| {
            std::iter::from_fn(move || {
                if bits == 0 {
                    return None;
                }
                let rank = word * 64 + bits.trailing_zeros() as usize;
                bits &= bits - 1;
                Some((i, rank))
            })
        })
    })
}

pub(super) fn subscriptions(op: &SharedFaceCurl3, gas: &HaloPlan) -> Result<HaloPlan> {
    let cells: Vec<_> = gas.owners().iter().map(|&r| vec![r]).collect();
    let donors = expand(op, &cells)?;
    if op.owner_slopes() {
        return samples(op, gas, &donors);
    }
    let slopes = expand(op, &donors)?;
    samples(op, gas, &slopes)
}

/// Build one receiver word at a time for the local delivery lists. The
/// target centres come from the physical face graph. The subsequent
/// expansion uses only the independently checked magnetic stencil graph.
pub(super) struct PeerGraph<'a> {
    op: &'a SharedFaceCurl3,
    owners: &'a [usize],
    gas: &'a RowRoutes,
    depth: Option<u8>,
}

fn union<const C: usize>(row: &mut [u64; C], bits: [u64; C]) {
    for (entry, add) in row.iter_mut().zip(bits) {
        *entry |= add;
    }
}

fn propagate<'a, const C: usize>(
    depth: u8,
    rows: &mut [[u64; C]],
    scratch: &mut [[u64; C]],
    ring: impl Fn(usize) -> Option<(u8, &'a [usize])>,
    seed: impl Fn(usize) -> [u64; C],
) -> std::result::Result<(), String> {
    // A centre joins at its own radius. Each round reads only
    // the preceding round. End in rows at either depth (2 or 3).
    for remaining in (1..=depth).rev() {
        let (from, to) = if remaining % 2 == 1 {
            (&*scratch, &mut *rows)
        } else {
            (&*rows, &mut *scratch)
        };
        to.fill([0; C]);
        for (i, &prior) in from.iter().enumerate() {
            let (radius, neighbours) = ring(i).ok_or("lost magnetic ring")?;
            let mut bits = if remaining == depth { [0; C] } else { prior };
            if radius == remaining {
                union(&mut bits, seed(i));
            }
            if bits != [0; C] {
                union(&mut to[i], bits);
                for &j in neighbours {
                    union(&mut to[j], bits);
                }
            }
        }
    }
    Ok(())
}

impl<'a> PeerGraph<'a> {
    pub(super) fn new(
        op: &'a SharedFaceCurl3,
        owners: &'a [usize],
        gas: &'a RowRoutes,
    ) -> Result<Self> {
        let n = owners.len();
        if n != op.mesh().cells().len() || n != gas.count() {
            return Err("unmatched potential and gas catalogues".into());
        }
        Ok(Self {
            op,
            owners,
            gas,
            // The checked graph is immutable and already present in the
            // operator. Avoid allocating a second table of borrowed rows.
            depth: (0..n).try_fold(0u8, |d, i| Some(d.max(op.routing_ring(i)?.0))),
        })
    }

    pub(super) fn vector(&self, inspect: impl FnMut(usize, &[u64])) -> Result<RowRoutes> {
        let [a] = self.samples::<1>(inspect)?;
        Ok(a)
    }

    pub(super) fn pair(&self, inspect: impl FnMut(usize, &[u64])) -> Result<[RowRoutes; 2]> {
        self.samples(inspect)
    }

    /// The vector needs donor slopes, while the scalar starts at owned cells.
    /// Both propagate through the same fit graph, with separate masks.
    fn samples<const C: usize>(
        &self,
        mut inspect: impl FnMut(usize, &[u64]),
    ) -> Result<[RowRoutes; C]> {
        let rank = self.gas.rank();
        let size = self.gas.send().len();
        let op = self.op;
        let owners = self.owners;
        let rounds = if op.owner_slopes() { 1 } else { 2 };
        let mut targets = vec![0u64; owners.len()];
        let mut scratch = vec![[0u64; C]; owners.len()];
        let mut routes = RowRoutes::cell_mask_channels(rank, size, owners, |word, rows| {
            let bit = |r: usize| if r / 64 == word { 1u64 << (r % 64) } else { 0 };
            for (t, &owner) in targets.iter_mut().zip(owners) {
                *t = bit(owner);
            }
            for round in 1..=rounds {
                for (temp, &t) in scratch.iter_mut().zip(&targets) {
                    temp[0] = t;
                }
                for f in op.mesh().face_endpoints() {
                    let r = f.right.ok_or("incomplete periodic potential face")?;
                    scratch[f.left][0] |= targets[r];
                    scratch[r][0] |= targets[f.left];
                }
                for (t, temp) in targets.iter_mut().zip(&scratch) {
                    *t = temp[0];
                }
                if word == rank / 64 {
                    inspect(round, &targets);
                }
            }
            let seed = |i: usize| {
                let mut bits = [bit(owners[i]); C];
                bits[0] = targets[i];
                bits
            };
            if let Some(depth) = self.depth {
                propagate(depth, rows, &mut scratch, |i| op.routing_ring(i), seed)?;
            } else {
                for i in 0..owners.len() {
                    let bits = seed(i);
                    if bits != [0; C] {
                        union(&mut rows[i], bits);
                        for j in op.routing_owners(i) {
                            union(&mut rows[j], bits);
                        }
                    }
                }
            }
            Ok(())
        })?;
        for route in &mut routes {
            route.include(self.gas)?;
        }
        Ok(routes)
    }
}

/// Compact selection for a dense closing state or an opening witness.
pub(super) fn vector_plan(
    op: &SharedFaceCurl3,
    owners: &[usize],
    gas: &CellPlan,
) -> Result<CellPlan> {
    Ok(match gas {
        CellPlan::Global(p) => CellPlan::Global(subscriptions(op, p)?),
        CellPlan::Local(p) => CellPlan::Local(PeerGraph::new(op, owners, p)?.vector(|_, _| {})?),
    })
}

impl CellMap {
    pub(super) fn predict_potential(
        &self,
        layout: &dyn Transport,
        op: &SharedFaceCurl3,
        gas: &CellPlan,
        tick: u32,
        cells: &[CellState3],
        stencil: &mut Stencil,
    ) -> Result<std::time::Duration> {
        let start = std::time::Instant::now();
        let rank = layout.local_rank();
        let n = self.owner.len();
        let compute = |i: usize| -> std::result::Result<[f64; 6], String> {
            let s = self
                .slot
                .get(i)
                .ok_or("potential requested from non-owner")?;
            let c = cells[s];
            let [x, y, z] = c.potential;
            Ok([i as f64, f64::from(tick), x, y, z, c.phi])
        };
        // Mark exactly the expected ordinals before unpacking. A missing
        // or additional row is a collective error even on an empty rank.
        let mut slots = vec![usize::MAX; n];
        let (elapsed, rows) = match agreed(layout, vector_plan(op, &self.owner, gas))? {
            CellPlan::Local(plan) => {
                for &i in plan.kept().iter().chain(plan.recv().iter().flatten()) {
                    slots[i] = 0;
                }
                (
                    start.elapsed(),
                    layout.predict_local_potential(&plan, &compute)?,
                )
            }
            CellPlan::Global(plan) => {
                for (i, slot) in slots.iter_mut().enumerate() {
                    if plan.wanted(i, rank) {
                        *slot = 0;
                    }
                }
                (start.elapsed(), layout.predict_potential(&plan, &compute)?)
            }
        };
        let unpack = (|| -> Result<()> {
            let mut a = Vec::with_capacity(rows.len());
            let mut phi = Vec::with_capacity(rows.len());
            let mut packet = rows.into_iter();
            for (i, slot) in slots.iter_mut().enumerate() {
                if *slot == usize::MAX {
                    continue;
                }
                let (key, row) = packet.next().ok_or("missing potential prediction")?;
                if key != i
                    || row[0] != i as f64
                    || row[1] != f64::from(tick)
                    || !row.iter().all(|v| v.is_finite())
                {
                    return Err("invalid moving potential predictor".into());
                }
                *slot = a.len();
                a.push([row[2], row[3], row[4]]);
                phi.push([row[5]]);
            }
            if packet.next().is_some()
                || op.targets() != Some(self.global.as_slice())
                || stencil.gas.iter().any(|&i| slots[i] >= a.len())
            {
                return Err("wrong moving potential coverage".into());
            }
            // Verify every indexed limiter and slope access before any
            // rank enters the next collective, including on empty ranks.
            for i in 0..n {
                if op.needs_slope(i) {
                    let fit = op.fit(i)?;
                    if slots[i] >= a.len() || fit.owners.iter().any(|&j| slots[j] >= a.len()) {
                        return Err("missing potential fit sample".into());
                    }
                }
            }
            stencil.potential_slots = Some(slots);
            stencil.a = a;
            stencil.phi = phi;
            Ok(())
        })();
        agreed(layout, unpack)?;
        Ok(elapsed)
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    use moving_mesh::three_d::{Boundary3, Domain3, Generator3, Image3, fit::SampleKey3};

    #[test]
    fn paired_fit_walk_matches_explicit_paths_and_discards_old_masks() -> Result<()> {
        // The last vertex is disconnected. The first is a repeated
        // periodic neighbour. Exercise both parities of the last pass.
        let graph: [&[usize]; 7] = [&[1, 1], &[2, 3], &[4], &[5], &[0], &[2], &[6]];
        let mut rows = vec![[u64::MAX; 2]; graph.len()];
        let mut scratch = rows.clone();
        let seed = |i: usize| [1u64 << i, 1u64 << (63 - i)];
        for depth in [3u8, 2, 3] {
            let radius = |i: usize| if i & 1 == 0 { depth } else { 2 };
            let mut reference = vec![[0u64; 2]; graph.len()];
            for source in 0..graph.len() {
                let mut seen = std::collections::BTreeSet::from([source]);
                for _ in 0..radius(source) {
                    for j in seen.clone() {
                        seen.extend(graph[j].iter().copied());
                    }
                }
                for j in seen {
                    reference[j][0] |= seed(source)[0];
                    reference[j][1] |= seed(source)[1];
                }
            }
            let visits = std::cell::Cell::new(0usize);
            propagate(
                depth,
                &mut rows,
                &mut scratch,
                |i| {
                    visits.set(visits.get() + 1);
                    Some((radius(i), graph[i]))
                },
                seed,
            )?;
            assert_eq!(visits.get(), usize::from(depth) * graph.len());
            assert_eq!(rows, reference);
        }
        assert!(propagate(3, &mut rows, &mut scratch, |_| None, seed).is_err());
        Ok(())
    }

    #[test]
    fn receiver_groups_match_independent_walks_across_words_and_depths() {
        use std::collections::BTreeSet;
        // Directed edges, periodic repeats, a disconnected vertex and
        // overlap between shallow and deep paths for the same rank.
        let graph: [(u8, &[usize]); 9] = [
            (2, &[1, 1]),
            (3, &[2, 3]),
            (2, &[3]),
            (3, &[4]),
            (2, &[5, 5]),
            (3, &[6]),
            (2, &[7]),
            (3, &[0]),
            (2, &[8]),
        ];
        for start in 0..graph.len() {
            let mut requests = vec![vec![]; graph.len()];
            requests[start] = vec![0, 63, 64, 65, 127, 128, 64, 4097];
            requests[(start + 3) % graph.len()].extend([63, 128, 192]);
            let mut reference = BTreeSet::new();
            for (i, ranks) in requests.iter().enumerate() {
                let mut seen = BTreeSet::from([i]);
                for _ in 0..graph[i].0 {
                    for j in seen.clone() {
                        seen.extend(graph[j].1.iter().copied());
                    }
                }
                for j in seen {
                    reference.extend(ranks.iter().map(|&r| (j, r)));
                }
            }
            let actual: Vec<_> = grouped(&graph, &requests).collect();
            assert_eq!(actual.len(), reference.len());
            assert_eq!(actual.into_iter().collect::<BTreeSet<_>>(), reference);
        }
        assert_eq!(grouped(&graph, &vec![vec![]; graph.len()]).count(), 0);
    }

    // Optional single-process timing on the same validated fit keys.
    // The rank labels below exercise one and two words. No MPI calls
    // or physical updates are included. Timing is never a pass condition.
    fn measure_planning(op: &SharedFaceCurl3, gas: &HaloPlan) -> Result<()> {
        use std::{hint::black_box, time::Instant};
        for labels in [4, 8, 96] {
            let origins: Vec<_> = (0..gas.owners().len()).map(|i| vec![i % labels]).collect();
            let targets = expand(op, &origins)?;
            let build = |fast| {
                if fast {
                    samples(op, gas, &targets)
                } else {
                    explicit_samples(op, gas, &targets)
                }
            };
            let baseline = build(false)?;
            let candidate = build(true)?;
            for i in 0..gas.owners().len() {
                assert_eq!(candidate.receivers(i), baseline.receivers(i));
            }
            for round in 0..8 {
                for fast in [round % 2 != 0, round % 2 == 0] {
                    let start = Instant::now();
                    for _ in 0..32 {
                        black_box(build(fast)?);
                    }
                    let ns = start.elapsed().as_nanos();
                    println!("MAGPLAN {labels} {round} {} 32 {ns}", u8::from(fast));
                }
            }
        }
        Ok(())
    }

    #[test]
    fn corner_halo_matches_dense_curl_and_omits_distant_samples() -> Result<()> {
        // Permute the IDs so that no geometric neighbourhood is an ID range.
        let sites = (0..512)
            .map(|i| {
                let j = (73 * i) % 512;
                Generator3 {
                    id: SampleKey3::from_words(9, i, Image3::ZERO).owner,
                    position: [j % 8, j / 8 % 8, j / 64].map(|x| (x as f64 + 0.5) / 8.),
                    winding: Image3::ZERO,
                }
            })
            .collect::<Vec<_>>();
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let product = HalfSpaceOracle3::try_supported_product(domain, &sites)?.unwrap();
        let geometry = product.geometry();
        let full = SharedFaceCurl3::from_validated(geometry)?;
        let cut = SharedFaceCurl3::for_cells(
            full.mesh().clone(),
            geometry,
            &full,
            &[0],
            &[9],
            None,
            false,
        )?;
        let n = sites.len();
        let mut owners = vec![1; n];
        owners[0] = 0;
        let gas = HaloPlan::new(owners, [(27, 2), (27, 2), (9, 0)])?;
        let incident: Vec<_> = full
            .mesh()
            .face_endpoints()
            .enumerate()
            .filter_map(|(j, f)| (f.left == 0 || f.right == Some(0)).then_some(j))
            .collect();
        let compressed = SharedFaceCurl3::for_limiter(
            full.mesh().clone(),
            geometry,
            &full.window_keys(true)?,
            &[0],
            &[9],
            Some(&incident),
            true,
            true,
        )?;
        assert!((0..n).all(|i| compressed.routing_ring(i).is_some()));
        // The same permutations exercise a full fit, an explicit cut and
        // a checked first-ring graph. Include a second word, an idle rank,
        // a duplicate receiver and a gas-only shadow.
        let wide = HaloPlan::new(
            (0..n).map(|i| (i * 37) % 65).collect(),
            [(27, 65), (27, 65), (9, 63), (0, 64), (9, 0)],
        )?;
        for op in [&full, &cut, &compressed] {
            let reference = subscriptions(op, &wide)?;
            for rank in [0, 1, 63, 64, 65, 66] {
                let local = RowRoutes::cell_masks(rank, 67, wide.owners(), |word, masks| {
                    for (i, bits) in masks.iter_mut().enumerate() {
                        for &r in wide.receivers(i) {
                            if r / 64 == word {
                                *bits |= 1u64 << (r % 64);
                            }
                        }
                    }
                    Ok(())
                })?;
                let graph = PeerGraph::new(op, wide.owners(), &local)?;
                let plan = graph.vector(|_, _| {})?;
                let [joint, scalar] = graph.pair(|_, _| {})?;
                assert_eq!(joint.signature(), plan.signature());
                assert_eq!(joint.send(), plan.send());
                assert_eq!(joint.recv(), plan.recv());
                assert_eq!(joint.kept(), plan.kept());
                let scalar_owners = wide.owners().iter().map(|&r| vec![r]).collect::<Vec<_>>();
                let phi = samples(op, &wide, &scalar_owners)?;
                for (i, &owner) in wide.owners().iter().enumerate() {
                    let keys = if owner == rank {
                        scalar.kept()
                    } else {
                        &scalar.recv()[owner]
                    };
                    assert_eq!(keys.binary_search(&i).is_ok(), phi.wanted(i, rank));
                }
                super::super::inputs::check_peer(op, &wide, &local)?;
                let mut want = plan.kept().to_vec();
                for (other, received) in plan.recv().iter().enumerate() {
                    let keys: Vec<_> = (0..n)
                        .filter(|&i| {
                            other != rank && wide.owners()[i] == other && reference.wanted(i, rank)
                        })
                        .collect();
                    assert_eq!(*received, keys);
                    want.extend_from_slice(received);
                    let send: Vec<_> = (0..n)
                        .filter(|&i| {
                            other != rank && wide.owners()[i] == rank && reference.wanted(i, other)
                        })
                        .collect();
                    assert_eq!(plan.send()[other], send);
                }
                want.sort_unstable();
                assert_eq!(
                    want,
                    (0..n)
                        .filter(|&i| reference.wanted(i, rank))
                        .collect::<Vec<_>>()
                );
            }
        }
        if std::env::var_os("OPENMHD_MEASURE_MAGNETIC_PLAN").is_some() {
            measure_planning(&compressed, &gas)?;
        }
        let mut targets: Vec<_> = (0..n).map(|i| vec![i % 96]).collect();
        for _ in 0..3 {
            let grouped = samples(&compressed, &gas, &targets)?;
            let explicit = explicit_samples(&full, &gas, &targets)?;
            for i in 0..n {
                assert_eq!(grouped.receivers(i), explicit.receivers(i));
            }
            targets = expand(&compressed, &targets)?;
        }
        assert!(samples(&compressed, &gas, &targets[1..]).is_err());
        let plan = subscriptions(&cut, &gas)?;
        plan.validate(4)?;
        let selected = |rank| (0..n).filter(|&i| plan.wanted(i, rank)).collect::<Vec<_>>();
        assert_eq!(selected(2), [27]);
        assert!(selected(3).is_empty());
        let local = selected(0);
        assert!(local.len() < n && local.contains(&9));
        inputs::check_corner(&cut, &gas, &local)?;
        let input: Vec<_> = sites
            .iter()
            .map(|s| s.position.map(|x| (x * 3.1).cos()))
            .collect();
        let rows: Vec<_> = local.iter().map(|&i| input[i]).collect();
        let mut slots = vec![usize::MAX; n];
        for (k, &i) in local.iter().enumerate() {
            slots[i] = k;
        }
        for i in 0..n {
            if cut.needs_slope(i) {
                assert!(slots[i] < rows.len());
                assert!(cut.fit(i)?.owners.iter().all(|&j| slots[j] < rows.len()));
            }
        }
        assert_eq!(
            cut.partial_field(&[0], &slots, &rows)?,
            [full.apply(&input)?[0]]
        );
        slots[cut.routing_owners(0).next().unwrap()] = usize::MAX;
        assert!(cut.partial_field(&[0], &slots, &rows).is_err());
        Ok(())
    }
}
