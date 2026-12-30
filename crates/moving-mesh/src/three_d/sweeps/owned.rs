//! Synchronized periodic sweeps on increasing, disjoint ID ranges.
//! Only the two incident ranks see a cut face. A compact range directory
//! replaces the ordinal and owner arrays of the mixed-clock solver.
use super::{
    Balance, CLOSURE, ComponentSweep3, FaceKey3, REFINEMENTS, Sum, SweepError3, exact, sparse,
};
use galaxy_types::{CellId, EntityId};
use mhd_parallel::{
    peers::{self, PeerLayout, Peers},
    reduction::Reductions,
};
use std::{cell::Cell, sync::Arc, time::Instant};

mod endpoint;
pub use endpoint::{OwnedFaceSweep3, OwnedSweeps3};
mod graph;
pub(super) mod near;
use graph::Graph;
type Result<T> = std::result::Result<T, SweepError3>;

#[derive(Debug, Clone, Copy, Default)]
pub struct SweepStats3 {
    pub rows: usize,
    pub entries: usize,
    pub ghosts: usize,
    pub produced_edges: usize,
    pub graph_bytes: usize,
    pub peak_vector_bytes: usize,
    pub peak_message_bytes: usize,
    /// Directed data messages, excluding collective reductions.
    pub sent_bytes: usize,
    pub received_bytes: usize,
    pub iterations: usize,
    pub refinements: usize,
    /// Largest accepted true residual among the solves, in volume units.
    pub residual: f64,
    pub worst_rank_seconds: f64,
}

struct Team {
    peers: Arc<dyn Peers>,
    layout: PeerLayout,
    traffic: Cell<[usize; 3]>,
}

impl Team {
    fn new(peers: Arc<dyn Peers>) -> Self {
        Self {
            layout: PeerLayout::new(peers.clone()),
            peers,
            traffic: Cell::default(),
        }
    }

    /// Every local validation ends in a vote before the next communication.
    fn vote<T>(&self, result: Option<T>) -> Result<T> {
        if self.layout.maxima([f64::from(result.is_none())])[0] != 0. {
            return Err(SweepError3::ExchangeCatalog);
        }
        result.ok_or(SweepError3::ExchangeCatalog)
    }

    fn exchange(&self, out: Vec<Vec<f64>>, counts: Option<&[usize]>) -> Result<Vec<Vec<f64>>> {
        let bytes = |rows: &[Vec<f64>]| rows.iter().map(|r| r.len() * 8).sum::<usize>();
        let sent = bytes(&out);
        let incoming = match counts {
            Some(counts) => self.peers.exchange(out, counts),
            None => peers::exchange_sized(&*self.peers, out),
        };
        let incoming = self.vote(incoming.ok().filter(|rows| {
            rows.len() == self.peers.size()
                && counts.is_none_or(|c| rows.iter().map(Vec::len).eq(c.iter().copied()))
        }))?;
        let received = bytes(&incoming);
        let [a, b, peak] = self.traffic.get();
        self.traffic
            .set([a + sent, b + received, peak.max(sent + received)]);
        Ok(incoming)
    }

    fn directory(&self, cells: &[Volume]) -> Result<Directory> {
        let id = |c: &Volume| c.id;
        let mut summary = vec![cells.len() as f64];
        for cell in [cells.first(), cells.last()].into_iter().flatten() {
            summary.extend(id_words(cell.id));
        }
        let messages = peers::share(&*self.peers, summary).map_err(SweepError3::Distribution)?;
        let mut count = 0usize;
        let mut ranges = Vec::new();
        for (r, row) in messages.iter().enumerate() {
            if row.as_slice() == [0.] {
                continue;
            }
            let &[n, a, b, c, d] = row.as_slice() else {
                return Err(SweepError3::ExchangeCatalog);
            };
            let read = |x: f64, y: f64| CellId::new(EntityId::new(x.to_bits(), y.to_bits()));
            let (lo, hi) = (read(a, b), read(c, d));
            if lo > hi || ranges.last().is_some_and(|&(_, last, _)| last >= lo) {
                return Err(SweepError3::ExchangeCatalog);
            }
            ranges.push((lo, hi, r));
            count = count.saturating_add(n as usize);
        }
        self.vote(
            (cells.windows(2).all(|p| id(&p[0]) < id(&p[1]))
                && cells
                    .iter()
                    .all(|c| c.volumes.iter().all(|v| v.is_finite() && *v > 0.))
                && count > 0
                && u32::try_from(count).is_ok())
            .then_some(Directory { ranges, count }),
        )
    }
}

struct Directory {
    ranges: Vec<(CellId, CellId, usize)>,
    count: usize,
}

impl Directory {
    fn owner(&self, id: CellId) -> Option<usize> {
        let i = self.ranges.partition_point(|&(_, hi, _)| hi < id);
        let &(lo, _, rank) = self.ranges.get(i)?;
        (lo <= id).then_some(rank)
    }
}

fn id_words(id: CellId) -> [f64; 2] {
    [id.entity().namespace(), id.entity().counter()].map(f64::from_bits)
}

fn key_words(key: FaceKey3) -> Option<[f64; 7]> {
    let FaceKey3::Interior { lo, hi, hi_image } = key else {
        return None;
    };
    let [a, b] = id_words(lo);
    let [c, d] = id_words(hi);
    let [x, y, z] = hi_image.0.map(|i| f64::from_bits(i as u64));
    Some([a, b, c, d, x, y, z])
}

struct Volume {
    id: CellId,
    volumes: [f64; 2],
}

#[derive(Clone, Copy)]
struct Contact {
    key: FaceKey3,
    raw: f64,
    weight: f64,
}

fn solve(team: &Team, cells: &[Volume], faces: &[Contact]) -> Result<(Balance, SweepStats3)> {
    let _stage = mhd_parallel::profile::stage("sweep_owned");
    let start = Instant::now();
    let dir = team.directory(cells)?;
    let anchor = dir.ranges[0].0;
    let graph = Graph::new(team, &dir, cells, faces)?;
    let mut stats = graph.stats();
    let n = dir.count;
    let mut corrections = vec![0.; faces.len()];
    let mut scales: Vec<_> = cells.iter().map(|c| c.volumes[0] + c.volumes[1]).collect();
    for (i, j, _) in graph.incidences() {
        scales[i] += faces[j].raw.abs();
    }
    let bound = 128. * f64::EPSILON * exact::sum(&team.layout, scales.into_iter())?;
    let remainder = |delta: &[f64]| {
        let mut flux = vec![Sum::default(); cells.len()];
        for (i, j, sign) in graph.incidences() {
            flux[i].add(sign * (faces[j].raw + delta[j]));
        }
        cells
            .iter()
            .zip(flux)
            .map(|(c, f)| c.volumes[1] - c.volumes[0] - f.get())
            .collect::<Vec<_>>()
    };
    let worst = |rhs: &[f64]| {
        let peak = cells
            .iter()
            .zip(rhs)
            .map(|(c, d)| d.abs() / c.volumes[0].max(c.volumes[1]))
            .map(|x| if x.is_finite() { x } else { f64::INFINITY })
            .fold(0., f64::max);
        team.layout.maxima([peak])[0]
    };
    let mut rhs = remainder(&corrections);
    let before = worst(&rhs);
    let compatibility = exact::sum(&team.layout, rhs.iter().copied())?;
    let mut residual = compatibility;
    let after = loop {
        if residual.abs() > bound {
            return Err(SweepError3::IncompatibleComponent {
                anchor,
                residual,
                bound,
            });
        }
        // Remove the rounded mean before grounding, as on the lattice.
        let mean = residual / n as f64;
        for (c, b) in cells.iter().zip(&mut rhs) {
            *b = if c.id == anchor { 0. } else { *b - mean };
        }
        let (x, iterations, check) =
            sparse::solve_with_report(&graph, &graph.diagonal, graph.norm, n - 1, &rhs)?;
        stats.iterations += iterations;
        stats.residual = stats.residual.max(check);
        graph.correct(faces, &x, &mut corrections)?;
        rhs = remainder(&corrections);
        let after = worst(&rhs);
        if after <= CLOSURE {
            break after;
        }
        if !after.is_finite() || stats.refinements == REFINEMENTS {
            return Err(SweepError3::Distribution(format!(
                "unclosed owned volume: {after:e}"
            )));
        }
        stats.refinements += 1;
        residual = exact::sum(&team.layout, rhs.iter().copied())?;
    };
    let peak = graph
        .incidences()
        .map(|(i, j, _)| {
            let [a, b] = cells[i].volumes;
            corrections[j].abs() / a.min(b)
        })
        .fold(0., f64::max);
    let [largest, seconds] = team.layout.maxima([peak, start.elapsed().as_secs_f64()]);
    if !largest.is_finite() {
        return Err(SweepError3::NonFinite);
    }
    stats.worst_rank_seconds = seconds;
    [
        stats.sent_bytes,
        stats.received_bytes,
        stats.peak_message_bytes,
    ] = team.traffic.get();
    stats.record();
    Ok((
        Balance {
            corrections,
            components: vec![ComponentSweep3 {
                anchor,
                count: n,
                raw_compatibility_residual: compatibility,
                grounded_condition_inf: f64::NAN,
            }],
            max_raw_relative_defect: before,
            max_corrected_relative_defect: after,
            max_relative_face_correction: largest,
        },
        stats,
    ))
}

impl SweepStats3 {
    fn record(&self) {
        use mhd_parallel::profile::metric;
        metric("sweep.path.owned", 1);
        metric("sweep_rows", self.rows);
        metric("sweep_entries", self.entries);
        metric("sweep_ghosts", self.ghosts);
        metric("sweep_produced", self.produced_edges);
        metric("tmp.local.sweep_graph", self.graph_bytes);
        metric("tmp.local.sweep_vectors", self.peak_vector_bytes);
        metric("tmp.local.sweep_messages", self.peak_message_bytes);
        metric("sweep_sent_bytes", self.sent_bytes);
        metric("sweep_received_bytes", self.received_bytes);
        metric("sweep_iterations", self.iterations);
        metric("sweep_refinements", self.refinements);
        metric("sweep_residual_bits", self.residual.to_bits() as usize);
        metric("sweep_worst_ns", (self.worst_rank_seconds * 1e9) as usize);
    }
}

#[cfg(test)]
mod tests;
